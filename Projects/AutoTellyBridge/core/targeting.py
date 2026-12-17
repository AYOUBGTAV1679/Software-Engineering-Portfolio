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

    def arm(self, selected_stack_count: int):
        if isinstance(selected_stack_count, bool) or int(selected_stack_count) < 1:
            raise ValueError("A positive selected-slot stack count is required")
        self.before = int(selected_stack_count)

    def verify(self, selected_stack_count: int) -> dict:
        if self.before is None:
            raise RuntimeError("Arm placement verification before clicking")
        after = int(selected_stack_count)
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
