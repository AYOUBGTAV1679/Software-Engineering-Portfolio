"""Deterministic recovery-stroke interpolation ported from SpeedFinish.Recovery.

Upstream: Speed Telly Mod 1.7.13, developer DanielAtias.
GPL-3.0-only; see THIRD_PARTY_NOTICES.md.
Changes: Java arrays/records converted to validated Python data structures.
This module interpolates a prevalidated recovery schedule; it does not inspect
Minecraft world state, issue inputs, or automate placement.
"""
from __future__ import annotations
from dataclasses import dataclass


@dataclass
class RecoveryStroke:
    ticks: list[int]
    pitch: list[float]
    cap_last: bool = False
    skip_cap: bool = False
    rise: int = 1
    turnout_tick: int | None = None

    def __post_init__(self):
        if len(self.ticks) != len(self.pitch) or len(self.ticks) < 2:
            raise ValueError("ticks and pitch must have the same length (at least 2)")
        if any(isinstance(t, bool) or not isinstance(t, int) for t in self.ticks):
            raise ValueError("ticks must be integers")
        if any(b <= a for a, b in zip(self.ticks, self.ticks[1:])):
            raise ValueError("ticks must be strictly increasing")
        if any(not isinstance(p, (int, float)) for p in self.pitch):
            raise ValueError("pitch values must be numeric")
        self.pitch = [float(p) for p in self.pitch]
        if not 0 <= self.rise <= 3:
            raise ValueError("rise must be between 0 and 3")
        if self.turnout_tick is None:
            self.turnout_tick = self.ticks[-1]

    def peak_dip(self) -> float:
        return max((b-a)/(tb-ta) for a,b,ta,tb in zip(
            self.pitch, self.pitch[1:], self.ticks, self.ticks[1:]))

    def _contact_index(self, placed: int) -> int:
        if isinstance(placed, bool) or not isinstance(placed, int) or placed < 0:
            raise ValueError("placed must be a non-negative integer")
        index = placed + 1 if self.skip_cap and not self.cap_last and placed >= 3 else placed
        if index >= len(self.ticks):
            raise IndexError("placement index exceeds recovery schedule")
        return index

    def contact_tick(self, placed: int) -> int:
        return self.ticks[self._contact_index(placed)]

    def set_landing_pitch(self, sight: float) -> None:
        if not isinstance(sight, (int, float)):
            raise ValueError("sight must be numeric")
        start = self._contact_index(3)
        self.pitch[start:] = [float(sight)] * (len(self.pitch)-start)

    def _tangent(self, index: int) -> float:
        if index == 0 or index == len(self.pitch)-1:
            return 0.0
        left = (self.pitch[index]-self.pitch[index-1])/(self.ticks[index]-self.ticks[index-1])
        right = (self.pitch[index+1]-self.pitch[index])/(self.ticks[index+1]-self.ticks[index])
        return 2*left*right/(left+right) if left*right > 0 else 0.0

    def pitch_at(self, sample: float) -> float:
        if sample <= self.ticks[0]:
            return self.pitch[0]
        for i in range(1, len(self.ticks)):
            if sample <= self.ticks[i]:
                span = self.ticks[i]-self.ticks[i-1]
                t = max(0.0, (sample-self.ticks[i-1])/span)
                step = self.pitch[i]-self.pitch[i-1]
                slope_in = self._tangent(i-1)*span
                slope_out = self._tangent(i)*span
                return self.pitch[i-1] + t*(slope_in+t*(3*step-2*slope_in-slope_out
                    +t*(slope_in+slope_out-2*step)))
        return self.pitch[-1]


def placement_progress(t: float, ease: float) -> float:
    return t*t*t*(1-(1-ease)*t*(1-t))


def placement_slope(t: float, ease: float) -> float:
    return t*t*(3+(1-ease)*t*(5*t-4))


def placement_acceleration(t: float, ease: float) -> float:
    return t*(6+(1-ease)*t*(20*t-12))
