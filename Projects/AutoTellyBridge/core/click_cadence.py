"""Deterministic click schedule for AutoTellyBridge.

Inspired by the timing interface of Speed Telly's ClickCadence, but deliberately
uses a user-selected fixed CPS in the 29–32 CPS range instead of upstream's randomized 36/38/39 CPS.
This module only schedules timestamps; it does not send mouse input.
GPL-3.0-only project context; see THIRD_PARTY_NOTICES.md.
"""
from __future__ import annotations
import math


class ClickCadence:
    SAMPLES_PER_SECOND = 8_000  # TurnPath uses 125-microsecond samples.

    MIN_CPS = 29.0
    MAX_CPS = 32.0

    def __init__(self, cps: float = 30.0):
        self.set_cps(cps)
        self._next_sample: float | None = None

    def set_cps(self, cps: float) -> None:
        if isinstance(cps, bool) or not isinstance(cps, (int, float)):
            raise TypeError("CPS must be numeric")
        if not math.isfinite(cps) or not self.MIN_CPS <= cps <= self.MAX_CPS:
            raise ValueError("CPS must be between 29 and 32")
        self.cps = float(cps)
        self._interval = self.SAMPLES_PER_SECOND / self.cps

    def start(self, sample: int) -> None:
        if isinstance(sample, bool) or not isinstance(sample, int) or sample < 0:
            raise ValueError("sample must be a non-negative integer")
        self._next_sample = float(sample)

    def next_contact(self) -> int:
        if self._next_sample is None:
            raise RuntimeError("cadence has not been started")
        return math.ceil(self._next_sample)

    def contact(self, index: int) -> int:
        if isinstance(index, bool) or not isinstance(index, int) or index < 0:
            raise ValueError("index must be a non-negative integer")
        if self._next_sample is None:
            raise RuntimeError("cadence has not been started")
        return math.ceil(self._next_sample + index * self._interval)

    def consume(self) -> int:
        current = self.next_contact()
        self._next_sample += self._interval
        return current

    def shift(self, samples: int) -> None:
        if isinstance(samples, bool) or not isinstance(samples, int):
            raise TypeError("shift must be an integer number of samples")
        if self._next_sample is None:
            raise RuntimeError("cadence has not been started")
        self._next_sample += samples
