"""Deterministic camera interpolation for comfortable, smooth desktop control.

This module intentionally does not randomize mouse paths, click timing, or input
cadence and must not be presented as an anti-cheat evasion mechanism.
"""
from __future__ import annotations

import math


def smoothstep5(value: float) -> float:
    """Quintic smoothstep with zero velocity and acceleration at both ends."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise TypeError("value must be a finite number")
    if not math.isfinite(value):
        raise ValueError("value must be finite")
    t = min(1.0, max(0.0, float(value)))
    return t * t * t * (t * (t * 6.0 - 15.0) + 10.0)


def relative_steps(dx: int, dy: int, steps: int):
    """Yield integer relative mouse deltas whose sum exactly equals (dx, dy)."""
    for name, value in (("dx", dx), ("dy", dy), ("steps", steps)):
        if isinstance(value, bool) or not isinstance(value, int):
            raise TypeError(f"{name} must be an integer")
    if steps < 1 or steps > 240:
        raise ValueError("steps must be between 1 and 240")

    sent_x = sent_y = 0
    for index in range(1, steps + 1):
        eased = smoothstep5(index / steps)
        target_x = round(dx * eased)
        target_y = round(dy * eased)
        delta_x, delta_y = target_x - sent_x, target_y - sent_y
        sent_x, sent_y = target_x, target_y
        yield delta_x, delta_y


CAMERA_COMFORT_PROFILES = {
    "responsive": (12, 160),
    "balanced": (16, 240),
    "gentle": (24, 420),
}


def comfort_profile(name: str) -> tuple[int, int]:
    """Return deterministic (interpolation steps, duration_ms) comfort settings.

    Profiles tune visual smoothness only; they do not alter click cadence or
    attempt to imitate a person or evade anti-cheat systems.
    """
    try:
        return CAMERA_COMFORT_PROFILES[name]
    except (KeyError, TypeError):
        raise ValueError("unknown camera comfort profile") from None
