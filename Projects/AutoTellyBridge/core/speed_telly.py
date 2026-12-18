"""Speed Telly placement geometry adapted from Speed Telly Mod 1.7.13.

The upstream mod performs live Minecraft raycasts and world-state checks. This
module ports its deterministic face/destination patterns for the external
controller; OCR observations are still not authoritative game-state access.
"""
from __future__ import annotations
from dataclasses import dataclass
from typing import Iterable

Vec3i = tuple[int, int, int]
DIRECTIONS: dict[str, Vec3i] = {
    "north": (0, 0, -1), "south": (0, 0, 1),
    "west": (-1, 0, 0), "east": (1, 0, 0),
}
FACE_OFFSETS: dict[str, Vec3i] = {
    **DIRECTIONS, "up": (0, 1, 0), "down": (0, -1, 0)
}
AIR_IDS = {"minecraft:air", "minecraft:cave_air", "minecraft:void_air"}


def _read_block_xyz(target) -> Vec3i | None:
    """Read an integer block coordinate without truncating malformed OCR values."""
    if not isinstance(target, dict):
        return None
    values = []
    for key in ("x", "y", "z"):
        value = target.get(key)
        if isinstance(value, bool):
            return None
        if isinstance(value, float) and (not value.is_integer()):
            return None
        if isinstance(value, str):
            value = value.strip()
            if not value or not value.lstrip("-").isdigit():
                return None
        try:
            values.append(int(value))
        except (TypeError, ValueError, OverflowError):
            return None
    return tuple(values)


def add(a: Vec3i, b: Vec3i) -> Vec3i:
    return (a[0] + b[0], a[1] + b[1], a[2] + b[2])


def scale(v: Vec3i, n: int) -> Vec3i:
    return (v[0] * n, v[1] * n, v[2] * n)


@dataclass(frozen=True)
class PlacementFace:
    """The support block and face the vanilla crosshair must hit."""
    anchor: Vec3i
    face: str

    @property
    def destination(self) -> Vec3i:
        return add(self.anchor, FACE_OFFSETS[self.face])


def build_plan(ledge: Vec3i, outward: str, pattern: str = "flat4",
               rise: int = 1) -> list[PlacementFace]:
    """Build the exact attachment-face sequence used by Speed Telly patterns.

    Patterns: flat4, speed5, flat_speed5, recovery4.
    """
    if outward not in DIRECTIONS:
        raise ValueError("outward must be north, south, east, or west")
    if pattern not in {"flat4", "speed5", "flat_speed5", "recovery4"}:
        raise ValueError("unknown Speed Telly pattern")
    if (not isinstance(ledge, (tuple, list)) or len(ledge) != 3
            or any(isinstance(value, bool) or not isinstance(value, int) for value in ledge)):
        raise ValueError("ledge must contain exactly three integer block coordinates")
    if isinstance(rise, bool) or not isinstance(rise, int) or not 1 <= rise <= 3:
        raise ValueError("rise must be an integer from 1 to 3")
    ledge = tuple(ledge)
    d = DIRECTIONS[outward]
    p = lambda n: add(ledge, scale(d, n))
    if pattern == "flat4":
        return [PlacementFace(p(i), outward) for i in range(4)]
    if pattern == "speed5":
        first = p(1)
        return [
            PlacementFace(ledge, outward),
            PlacementFace(first, "up"),
            PlacementFace(add(first, (0, 1, 0)), outward),
            PlacementFace(add(add(first, (0, 1, 0)), d), outward),
            PlacementFace(add(add(first, d), (0, 1, 0)), "up"),
        ]
    if pattern == "flat_speed5":
        first, second = p(1), p(2)
        return [
            PlacementFace(ledge, outward),
            PlacementFace(first, "up"),
            PlacementFace(first, outward),
            PlacementFace(second, "up"),
            PlacementFace(add(second, (0, 1, 0)), outward),
        ]
    result: list[PlacementFace] = []
    for index in range(4):
        if index < rise:
            result.append(PlacementFace(p(index), outward))
        elif index == rise:
            result.append(PlacementFace(p(rise), "up"))
        else:
            result.append(PlacementFace(add(p(index - 1), (0, 1, 0)), outward))
    return result


class SpeedTellyPlacementSequence:
    """Fail-closed, one-block-at-a-time placement state machine.

    It never clicks by itself. The caller may send one use input only after
    observe_support() returns ready_to_place, then must call use_sent().
    The next segment is unlocked only after stable OCR evidence of the expected
    destination block. A version-matched in-game adapter is needed for
    authoritative world-state verification.
    """
    def __init__(self, stable_samples: int = 2):
        if isinstance(stable_samples, bool) or not isinstance(stable_samples, int):
            raise ValueError("stable_samples must be a positive integer")
        if stable_samples < 1 or stable_samples > 20:
            raise ValueError("stable_samples must be between 1 and 20")
        self.stable_samples = stable_samples
        self.plan: list[PlacementFace] = []
        self.index = 0
        self.expected_block_id: str | None = None
        self.state = "idle"
        self._signature = None
        self._samples = 0
        self._support_signature = None
        self._support_samples = 0

    def reset(self):
        self.plan = []
        self.index = 0
        self.expected_block_id = None
        self.state = "idle"
        self._signature = None
        self._samples = 0
        self._support_signature = None
        self._support_samples = 0

    def arm(self, ledge: Vec3i, outward: str, pattern: str = "flat4",
            expected_block_id: str | None = None, rise: int = 1) -> dict:
        if expected_block_id is not None:
            if not isinstance(expected_block_id, str) or not expected_block_id.strip():
                raise ValueError("expected_block_id must be a non-empty block identifier")
            expected_block_id = expected_block_id.strip().lower()
            if not expected_block_id.startswith("minecraft:"):
                raise ValueError("expected_block_id must use a namespaced Minecraft identifier")
        self.plan = build_plan(ledge, outward, pattern, rise)
        self.index = 0
        self.expected_block_id = expected_block_id
        self.state = "awaiting_support_aim"
        self._signature = None
        self._samples = 0
        self._support_signature = None
        self._support_samples = 0
        return self.snapshot()

    @property
    def current(self) -> PlacementFace | None:
        return self.plan[self.index] if self.index < len(self.plan) else None

    def snapshot(self) -> dict:
        face = self.current
        return {
            "state": self.state, "pattern_blocks": len(self.plan),
            "confirmed_blocks": self.index,
            "expected_anchor": face.anchor if face else None,
            "expected_face": face.face if face else None,
            "expected_destination": face.destination if face else None,
        }

    def observe_support(self, target: dict, manual_face_confirmed: bool = False) -> dict:
        if self.state not in {"awaiting_support_aim", "ready_to_place"}:
            return {**self.snapshot(), "ready_to_place": False}
        face = self.current
        if face is None:
            self.state = "complete"
            return {**self.snapshot(), "ready_to_place": False}
        anchor = _read_block_xyz(target)
        hit_face = str(target.get("face") or "").lower() if isinstance(target, dict) else ""
        block_id = str(target.get("block_id") or "").lower() if isinstance(target, dict) else ""
        solid_support = bool(block_id and block_id not in AIR_IDS)
        signature = (anchor, hit_face, block_id)
        face_matches = hit_face == face.face or (not hit_face and bool(manual_face_confirmed))
        matches = anchor == face.anchor and face_matches and solid_support
        if matches and signature == self._support_signature:
            self._support_samples += 1
        elif matches:
            self._support_signature = signature
            self._support_samples = 1
        else:
            self._support_signature = None
            self._support_samples = 0
        ready = self._support_samples >= self.stable_samples
        self.state = "ready_to_place" if ready else "awaiting_support_aim"
        return {**self.snapshot(), "ready_to_place": ready,
                "support_samples": self._support_samples,
                "required_samples": self.stable_samples,
                "manual_face_confirmation_used": bool(not hit_face and manual_face_confirmed),
                "observed_anchor": anchor, "observed_face": hit_face,
                "observed_block_id": block_id or None}

    def use_sent(self) -> dict:
        if self.state != "ready_to_place":
            raise RuntimeError("Refusing placement: crosshair has not confirmed the expected support face")
        self.state = "awaiting_placement_confirmation"
        self._signature = None
        self._samples = 0
        self._support_signature = None
        self._support_samples = 0
        return self.snapshot()

    def observe_placed_block(self, target: dict) -> dict:
        if self.state != "awaiting_placement_confirmation":
            raise RuntimeError("No placement is awaiting confirmation")
        expected = self.current.destination
        xyz = _read_block_xyz(target)
        block_id = str(target.get("block_id") or "").lower() if isinstance(target, dict) else ""
        valid = xyz == expected and bool(block_id) and block_id not in AIR_IDS
        if self.expected_block_id:
            valid = valid and block_id == self.expected_block_id
        signature = (xyz, block_id)
        if valid and signature == self._signature:
            self._samples += 1
        elif valid:
            self._signature, self._samples = signature, 1
        else:
            self._signature, self._samples = None, 0
        confirmed = self._samples >= self.stable_samples
        if confirmed:
            self.index += 1
            self._signature, self._samples = None, 0
            self.state = "complete" if self.index == len(self.plan) else "awaiting_support_aim"
        return {
            **self.snapshot(), "confirmed": confirmed,
            "observed_xyz": xyz, "observed_block_id": block_id or None,
            "stable_samples": self._samples, "required_samples": self.stable_samples,
            "status": "block_confirmed" if confirmed else ("candidate_unstable" if valid else "placement_not_confirmed"),
        }
