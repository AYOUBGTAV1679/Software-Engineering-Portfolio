"""World-coordinate measurements and conservative fall-state detection from Minecraft Java F3."""
from __future__ import annotations
import math, re, time

_XYZ = re.compile(r"XYZ:\s*(-?\d+(?:\.\d+)?)\s*/\s*(-?\d+(?:\.\d+)?)\s*/\s*(-?\d+(?:\.\d+)?)", re.I)
_FACING = re.compile(r"Facing:\s*(north|south|east|west)", re.I)

def parse_f3_state(text: str) -> dict:
    xyz = _XYZ.search(text or "")
    if not xyz:
        raise ValueError("F3 XYZ coordinates were not readable")
    facing = _FACING.search(text or "")
    return {"x": float(xyz.group(1)), "y": float(xyz.group(2)),
            "z": float(xyz.group(3)), "facing": facing.group(1).lower() if facing else None}

def distance_3d(a: dict, b: dict) -> float:
    """Euclidean distance in Minecraft blocks between two world-coordinate points."""
    return math.sqrt(sum((float(a[k]) - float(b[k])) ** 2 for k in ("x", "y", "z")))

def horizontal_distance(a: dict, b: dict) -> float:
    return math.hypot(float(a["x"]) - float(b["x"]), float(a["z"]) - float(b["z"]))

class WorldStateTracker:
    """Estimate vertical motion from repeated F3 world coordinates (not screen flow)."""
    def __init__(self, fall_speed_threshold=3.0, required_samples=3):
        self.threshold = float(fall_speed_threshold)
        self.required_samples = max(2, int(required_samples))
        self.previous = None
        self.downward_samples = 0

    def reset(self):
        self.previous = None
        self.downward_samples = 0

    def update(self, state: dict, timestamp=None) -> dict:
        now = time.perf_counter() if timestamp is None else float(timestamp)
        velocity = None
        if self.previous is not None:
            old_state, old_time = self.previous
            dt = now - old_time
            if dt > 0:
                velocity = (float(state["y"]) - float(old_state["y"])) / dt
        if velocity is not None and velocity <= -self.threshold:
            self.downward_samples += 1
        else:
            self.downward_samples = 0
        falling = self.downward_samples >= self.required_samples
        self.previous = (dict(state), now)
        return {"vertical_velocity_blocks_per_second": velocity,
                "falling": falling,
                "confidence": "F3-coordinate trend; stairs, knockback and jumps can resemble descent",
                "world_position": {k: float(state[k]) for k in ("x", "y", "z")},
                "facing": state.get("facing")}
