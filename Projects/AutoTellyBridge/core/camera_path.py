"""Tick-stepped camera path planner for the external Speed Telly workflow.

Inspired by the named upstream TurnPath / SpeedPitch / FlatLine components.
This is a deterministic adaptation, not a line-for-line source port and not
the upstream adaptive solver. It never randomizes movement or conceals automation.
"""
from __future__ import annotations

from dataclasses import dataclass
from .camera_motion import relative_steps


@dataclass(frozen=True)
class CameraStep:
    tick: int
    total_ticks: int
    dx: int
    dy: int
    phase: str


class CameraPath:
    """A bounded, deterministic camera path emitted one game tick at a time."""

    def __init__(self, yaw_counts: int, pitch_counts: int = 0,
                 ticks: int = 20, phase: str = "turn"):
        for name, value in (("yaw_counts", yaw_counts), ("pitch_counts", pitch_counts),
                            ("ticks", ticks)):
            if isinstance(value, bool) or not isinstance(value, int):
                raise ValueError(f"{name} must be an integer")
        if not -3000 <= yaw_counts <= 3000:
            raise ValueError("yaw_counts must be between -3000 and 3000")
        if not -600 <= pitch_counts <= 600:
            raise ValueError("pitch_counts must be between -600 and 600")
        if not 2 <= ticks <= 240:
            raise ValueError("ticks must be between 2 and 240")
        if phase not in {"turn", "pitch", "restore"}:
            raise ValueError("phase must be turn, pitch, or restore")
        self.phase = phase
        curve = "turn" if phase == "turn" else ("pitch" if phase == "pitch" else "smooth")
        bias = -0.06 if phase == "turn" else (0.04 if phase == "pitch" else 0.0)
        self._steps = iter(relative_steps(yaw_counts, pitch_counts, ticks, curve, bias))
        self.total_ticks = ticks
        self.tick_index = 0
        self.complete = False

    def next_tick(self) -> CameraStep | None:
        if self.complete:
            return None
        try:
            dx, dy = next(self._steps)
        except StopIteration:
            self.complete = True
            return None
        self.tick_index += 1
        if self.tick_index == self.total_ticks:
            self.complete = True
        return CameraStep(self.tick_index, self.total_ticks, dx, dy, self.phase)

    def drain(self) -> list[CameraStep]:
        result = []
        while True:
            step = self.next_tick()
            if step is None:
                return result
            result.append(step)
