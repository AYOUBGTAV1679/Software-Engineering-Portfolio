"""Two-point screen-space calibration for estimating distance to a visible platform edge.

This is a local empirical estimate, not 3-D reconstruction. It is valid only while
camera FOV/pitch, resolution, player height and platform plane remain comparable.
"""
from __future__ import annotations
import math

class EdgeDistanceCalibrator:
    def __init__(self, points=None):
        self.points = dict(points or {})
        self._slope = None
        self._intercept = None
        self._size = None
        if "a" in self.points and "b" in self.points:
            self.fit()

    @classmethod
    def from_dict(cls, data):
        if not isinstance(data, dict):
            return cls()
        return cls(data.get("points", {}))

    @property
    def ready(self):
        return "a" in self.points and "b" in self.points and self._slope is not None

    def set_point(self, label, screen_y, distance_blocks, width, height):
        if label not in ("a", "b"):
            raise ValueError("Calibration point must be 'a' or 'b'")
        if not all(math.isfinite(float(v)) for v in (screen_y, distance_blocks, width, height)):
            raise ValueError("Calibration values must be finite")
        if not 0 <= screen_y < height or not 0.25 <= distance_blocks <= 40:
            raise ValueError("Invalid screen position or known distance")
        self.points[label] = {"y": float(screen_y), "distance": float(distance_blocks),
                              "width": int(width), "height": int(height)}
        self._slope = self._intercept = None
        if "a" in self.points and "b" in self.points:
            self.fit()

    def fit(self):
        a, b = self.points["a"], self.points["b"]
        if (a["width"], a["height"]) != (b["width"], b["height"]):
            raise ValueError("Both calibration points must use the same screen resolution")
        dy = b["y"] - a["y"]
        dd = b["distance"] - a["distance"]
        if abs(dy) < 8 or abs(dd) < 0.25:
            raise ValueError("Calibration points must be visibly separated and have different known distances")
        self._slope = dd / dy
        self._intercept = a["distance"] - self._slope * a["y"]
        self._size = (a["width"], a["height"])
        return self

    def estimate(self, screen_y, width, height):
        if not self.ready:
            raise RuntimeError("Capture calibration points A and B first")
        if (int(width), int(height)) != self._size:
            raise ValueError("Screen resolution changed; recalibrate")
        value = self._slope * float(screen_y) + self._intercept
        # Outside the calibrated interval, extrapolation is too unreliable to report.
        ds = sorted((p["distance"] for p in self.points.values()))
        if value < ds[0] - 0.25 or value > ds[1] + 0.25:
            raise ValueError("Edge is outside the calibrated distance range")
        return max(0.0, value)

    def to_dict(self):
        return {"points": self.points}

    def status(self):
        if "a" not in self.points or "b" not in self.points:
            return "Distance calibration incomplete: capture A and B at two measured distances."
        if not self.ready:
            return "Distance calibration invalid: recapture A and B."
        a, b = self.points["a"], self.points["b"]
        return (f"Calibration ready: A={a['distance']:g} blocks, B={b['distance']:g} blocks. "
                "Estimate applies only to the calibrated view and distance interval.")
