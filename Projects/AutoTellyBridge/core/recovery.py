"""Fail-closed recovery and landing state machine for external F3 observations.

F3 OCR is approximate; this module only produces conservative guidance and
never claims authoritative collision, grounded, or survival state.
"""
from __future__ import annotations

from dataclasses import dataclass
import math


@dataclass(frozen=True)
class RecoveryObservation:
    state: str
    vertical_velocity: float | None
    fall_detected: bool
    landing_candidate: bool
    landed_trend: bool
    stable_samples: int


class RecoveryMonitor:
    """Track descent then require sustained near-stationary Y observations."""

    def __init__(self, fall_threshold: float = 5.0, landing_velocity_limit: float = 0.65,
                 stable_samples: int = 5, stable_duration: float = 0.45,
                 position_tolerance: float = 0.08):
        if not math.isfinite(fall_threshold) or fall_threshold <= 0:
            raise ValueError("fall_threshold must be positive and finite")
        if not math.isfinite(landing_velocity_limit) or landing_velocity_limit <= 0:
            raise ValueError("landing_velocity_limit must be positive and finite")
        if isinstance(stable_samples, bool) or not isinstance(stable_samples, int) or stable_samples < 3:
            raise ValueError("stable_samples must be an integer >= 3")
        if not math.isfinite(stable_duration) or stable_duration <= 0:
            raise ValueError("stable_duration must be positive and finite")
        if not math.isfinite(position_tolerance) or position_tolerance <= 0:
            raise ValueError("position_tolerance must be positive and finite")
        self.fall_threshold = float(fall_threshold)
        self.landing_velocity_limit = float(landing_velocity_limit)
        self.required_samples = stable_samples
        self.stable_duration = float(stable_duration)
        self.position_tolerance = float(position_tolerance)
        self.reset()

    def reset(self):
        self._previous_y = None
        self._previous_t = None
        self._fall_count = 0
        self._saw_descent = False
        self._stable = []

    def note_descent(self):
        """Carry forward a valid descent observation from an earlier sampling phase.

        This does not create landing evidence; fresh, continuous stable samples
        are still required. Any invalid or stale observation clears this flag.
        """
        self._saw_descent = True

    def observe(self, y: float, timestamp: float) -> RecoveryObservation:
        if (isinstance(y, bool) or not isinstance(y, (int, float)) or not math.isfinite(y)
                or isinstance(timestamp, bool) or not isinstance(timestamp, (int, float))
                or not math.isfinite(timestamp)):
            self._previous_y = self._previous_t = None
            self._fall_count = 0
            self._saw_descent = False
            self._stable.clear()
            return RecoveryObservation("unknown", None, False, False, False, 0)

        velocity = None
        if self._previous_y is not None:
            dt = timestamp - self._previous_t
            if dt < 0.03 or dt > 0.75:
                # A duplicate, out-of-order, or stale OCR sample breaks the
                # evidence chain. A later stable reading must not inherit an
                # old descent observation and be mistaken for a landing.
                self._fall_count = 0
                self._saw_descent = False
                self._stable.clear()
            else:
                velocity = (float(y) - self._previous_y) / dt
                if not math.isfinite(velocity) or abs(velocity) > 100:
                    velocity = None
                    self._fall_count = 0
                    self._saw_descent = False
                    self._stable.clear()

        self._previous_y, self._previous_t = float(y), float(timestamp)
        if velocity is None:
            return RecoveryObservation("sampling", None, False, False, False, len(self._stable))

        if velocity <= -self.fall_threshold:
            self._fall_count += 1
            self._saw_descent = True
        else:
            self._fall_count = 0
            if velocity < -1.0:
                self._saw_descent = True

        fall_detected = self._fall_count >= 2
        landing_candidate = bool(self._saw_descent and abs(velocity) <= self.landing_velocity_limit)
        if landing_candidate:
            self._stable.append((float(timestamp), float(y)))
            if len(self._stable) > self.required_samples:
                self._stable.pop(0)
        else:
            self._stable.clear()

        landed = False
        if len(self._stable) >= self.required_samples:
            elapsed = self._stable[-1][0] - self._stable[0][0]
            ys = [point[1] for point in self._stable]
            landed = elapsed >= self.stable_duration and max(ys) - min(ys) <= self.position_tolerance

        state = "landed_trend" if landed else ("fall_detected" if fall_detected else
                ("descent" if self._saw_descent else "monitoring"))
        return RecoveryObservation(state, velocity, fall_detected, landing_candidate,
                                   landed, len(self._stable))
