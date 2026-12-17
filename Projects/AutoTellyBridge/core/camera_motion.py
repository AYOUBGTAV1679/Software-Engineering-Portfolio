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


def camera_progress(value: float, curve: str = "smooth", bias: float = 0.0) -> float:
    """Deterministic yaw/pitch trajectory shaping, independent of game state.

    The turn curve supports a small late/early timing bias; the pitch curve
    supports a restrained approach bias. These are comfort curves, not human
    imitation or anti-cheat concealment.
    """
    if curve not in {"smooth", "turn", "pitch"}:
        raise ValueError("unknown camera curve")
    if isinstance(bias, bool) or not isinstance(bias, (int, float)) or not math.isfinite(bias):
        raise ValueError("bias must be finite")
    if not -0.15 <= bias <= 0.15:
        raise ValueError("bias must be between -0.15 and 0.15")
    t = min(1.0, max(0.0, float(value)))
    if curve == "smooth":
        return smoothstep5(t)
    # A bounded time warp followed by the same endpoint-flat quintic curve.
    warped = t + float(bias) * t * (1.0 - t)
    return smoothstep5(warped)


def relative_steps(dx: int, dy: int, steps: int, curve: str = "smooth", bias: float = 0.0):
    """Yield integer relative mouse deltas whose sum exactly equals (dx, dy)."""
    for name, value in (("dx", dx), ("dy", dy), ("steps", steps)):
        if isinstance(value, bool) or not isinstance(value, int):
            raise TypeError(f"{name} must be an integer")
    if steps < 1 or steps > 240:
        raise ValueError("steps must be between 1 and 240")

    sent_x = sent_y = 0
    for index in range(1, steps + 1):
        eased = camera_progress(index / steps, curve=curve, bias=bias)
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
