"""F3 OCR helpers for world-space target and placement evidence.

This remains an external-vision adapter: OCR can fail and the F3 target is the
block currently looked at, not a guaranteed placement destination.
"""
from __future__ import annotations
import math
import re

_TARGET_PATTERNS = (
    re.compile(r"(?:Targeted Block|Looking at|Block)\s*:?\s*[\[({]?\s*(-?\d+)\s*[, ]\s*(-?\d+)\s*[, ]\s*(-?\d+)", re.I),
)
_FACE = re.compile(r"(?:Targeted\s+)?(?:Block\s+)?(?:Face|side)\s*:?\s*(down|up|north|south|east|west)", re.I)
_BLOCK_ID = re.compile(r"minecraft:[a-z0-9_./-]+", re.I)
_COUNT = re.compile(r"(?<!\d)(\d{1,3})(?!\d)")


def _read_block_xyz(target):
    """Return integer block coordinates, or None for malformed OCR input."""
    if not isinstance(target, dict):
        return None
    values = []
    for key in ("x", "y", "z"):
        value = target.get(key)
        if isinstance(value, bool) or (isinstance(value, float) and not value.is_integer()):
            return None
        if isinstance(value, str):
            value = value.strip()
            if not value or not re.fullmatch(r"-?\d+", value):
                return None
        try:
            values.append(int(value))
        except (TypeError, ValueError, OverflowError):
            return None
    return tuple(values)

def parse_targeted_block(text: str) -> dict | None:
    """Parse F3's targeted-block XYZ line across common Java debug layouts."""
    source = text or ""
    for pattern in _TARGET_PATTERNS:
        match = pattern.search(source)
        if match:
            nearby = source[match.start():match.start()+220]
            block_id = _BLOCK_ID.search(nearby)
            face = _FACE.search(nearby) or _FACE.search(source)
            return {"x": int(match.group(1)), "y": int(match.group(2)),
                    "z": int(match.group(3)),
                    "block_id": block_id.group(0).lower() if block_id else None,
                    "face": face.group(1).lower() if face else None}
    return None

def distance_to_target(player: dict, target: dict) -> dict:
    """Distance from player XYZ to the center of the targeted block."""
    dx = float(target["x"]) + .5 - float(player["x"])
    dy = float(target["y"]) + .5 - float(player["y"])
    dz = float(target["z"]) + .5 - float(player["z"])
    return {"horizontal_blocks": math.hypot(dx, dz),
            "distance_3d_blocks": math.sqrt(dx*dx + dy*dy + dz*dz),
            "delta_xyz": (dx, dy, dz)}

class PlacementEvidenceTracker:
    """Conservative Survival-mode evidence: selected stack count must decrease.

    This confirms item consumption only. It deliberately does not claim that
    the block landed at the intended coordinate; interactions can consume items.
    """
    def __init__(self):
        self.before = None

    @staticmethod
    def _read_count(value) -> int:
        if isinstance(value, bool):
            raise ValueError("Selected-slot stack count must be a positive integer")
        if isinstance(value, int):
            count = value
        elif isinstance(value, str) and value.strip().isdigit():
            count = int(value.strip())
        else:
            raise ValueError("Selected-slot stack count must be a positive integer")
        if count < 0:
            raise ValueError("Selected-slot stack count cannot be negative")
        return count

    def arm(self, selected_stack_count: int):
        count = self._read_count(selected_stack_count)
        if count < 1:
            raise ValueError("A positive selected-slot stack count is required")
        self.before = count

    def verify(self, selected_stack_count: int) -> dict:
        if self.before is None:
            raise RuntimeError("Arm placement verification before clicking")
        after = self._read_count(selected_stack_count)
        before = self.before
        self.before = after
        consumed = after == before - 1
        return {"item_consumed": consumed, "verified_placement": False,
                "before": before, "after": after,
                "status": "item_consumed_location_unverified" if consumed else "not_verified"}

def read_f3_debug_text(frame) -> str:
    """OCR the full debug overlay; requires Tesseract installed on Windows."""
    try:
        import cv2
        import pytesseract
    except ImportError as exc:
        raise RuntimeError("Install OpenCV, pytesseract and the Tesseract OCR application.") from exc
    if frame is None or getattr(frame, "ndim", 0) != 3:
        raise ValueError("Expected a captured color frame")
    h, w = frame.shape[:2]
    gray = cv2.cvtColor(frame[:, :, :3], cv2.COLOR_BGR2GRAY)
    gray = cv2.resize(gray, None, fx=1.6, fy=1.6, interpolation=cv2.INTER_CUBIC)
    # Sparse overlay text is better served by PSM 11 than a single text block.
    return pytesseract.image_to_string(gray, config="--psm 11")

def read_targeted_block(frame) -> tuple[dict, str]:
    from .world_state import parse_f3_state
    text = read_f3_debug_text(frame)
    player = parse_f3_state(text)
    target = parse_targeted_block(text)
    if target is None:
        raise RuntimeError("F3 player XYZ was read, but targeted block XYZ was not. Check Minecraft version and keep F3 visible.")
    return {"player": player, "target": target, "distance": distance_to_target(player, target)}, text

class TargetPlacementVerifier:
    """Confirm a placed block via F3's targeted-block raycast after placement.

    The reticle must remain on the newly placed block. This is a best-effort
    external OCR verifier, not a world-state API; callers should require stable
    consecutive observations and treat unreadable OCR as unavailable.
    """
    _FACE_OFFSETS = {
        "down": (0, -1, 0), "up": (0, 1, 0),
        "north": (0, 0, -1), "south": (0, 0, 1),
        "west": (-1, 0, 0), "east": (1, 0, 0),
    }

    def __init__(self, required_samples: int = 2):
        self.required_samples = max(1, int(required_samples))
        self.expected = None
        self.expected_block_id = None
        self._matching_samples = 0
        self._last_signature = None

    def reset(self):
        self.expected = None
        self.expected_block_id = None
        self._matching_samples = 0
        self._last_signature = None

    def arm(self, support_block: dict, expected_block_id: str | None = None):
        if not isinstance(support_block, dict):
            raise ValueError("A readable F3 support block is required")
        face = str(support_block.get("face") or "").lower()
        xyz = _read_block_xyz(support_block)
        if face not in self._FACE_OFFSETS or xyz is None:
            raise ValueError("Valid F3 block coordinates and target face are required")
        offset = self._FACE_OFFSETS[face]
        self.expected = tuple(xyz[i] + offset[i] for i in range(3))
        self.expected_block_id = expected_block_id.lower() if expected_block_id else None
        self._matching_samples = 0
        self._last_signature = None
        return {"expected_xyz": self.expected, "expected_block_id": self.expected_block_id}

    def observe(self, targeted_block: dict) -> dict:
        if self.expected is None:
            raise RuntimeError("Arm target placement verification before observing")
        xyz = _read_block_xyz(targeted_block)
        if xyz is None:
            self._matching_samples = 0
            self._last_signature = None
            return {"verified": False, "status": "target_unreadable", "expected_xyz": self.expected}
        block_id = str(targeted_block.get("block_id") or "").lower() if isinstance(targeted_block, dict) else ""
        is_solid_target = bool(block_id and block_id not in ("minecraft:air", "minecraft:cave_air", "minecraft:void_air"))
        id_matches = self.expected_block_id is None or block_id == self.expected_block_id
        matches = xyz == self.expected and is_solid_target and id_matches
        signature = (xyz, block_id)
        if matches and signature == self._last_signature:
            self._matching_samples += 1
        elif matches:
            self._matching_samples = 1
        else:
            self._matching_samples = 0
        self._last_signature = signature if matches else None
        verified = self._matching_samples >= self.required_samples
        return {"verified": verified,
                "status": "target_block_confirmed" if verified else ("candidate_not_stable" if matches else "target_mismatch"),
                "expected_xyz": self.expected, "observed_xyz": xyz,
                "observed_block_id": block_id or None,
                "matching_samples": self._matching_samples,
                "required_samples": self.required_samples}
