"""Faithful Python ports of selected platform-neutral Speed Telly core classes.

Source: DanielAtiasYT/speed-telly, GPL-3.0-only.
These classes are not a complete Minecraft engine: a game adapter must still
supply authoritative tick observations and dispatch inputs at 125 us samples.
"""
from __future__ import annotations

import random
from dataclasses import dataclass
from enum import Enum, auto

SAMPLES_PER_TICK = 400  # upstream TurnPath: 125-microsecond samples


class BridgeStage(Enum):
    IDLE = auto()
    RUN_UP = auto()
    RUN_UP_TAKEOFF = auto()
    RUN_UP_FLIGHT = auto()
    BRIDGE_TAKEOFF = auto()
    BRIDGE_FLIGHT = auto()
    PLACING = auto()
    LANDING = auto()
    STOPPED = auto()


class BridgeCycle:
    """Port of upstream BridgeCycle; call tick exactly once per movement tick."""
    def __init__(self):
        self.stage = BridgeStage.IDLE
        self._jump = False
        self._rebound = False

    def can_finish_on_release(self):
        return (self.stage in (BridgeStage.BRIDGE_FLIGHT, BridgeStage.PLACING,
                               BridgeStage.LANDING)
                or (self.stage is BridgeStage.BRIDGE_TAKEOFF and not self._rebound))

    def reset(self):
        self.stage = BridgeStage.IDLE
        self._jump = self._rebound = False

    def stop(self):
        self.stage = BridgeStage.STOPPED
        self._jump = False

    def tick(self, grounded, vertical_velocity, placed_below,
             standing_on_placement, below_bridge):
        self._jump = self._rebound = False
        s = self.stage
        if s is BridgeStage.IDLE:
            if grounded:
                self.stage = BridgeStage.RUN_UP
        elif s is BridgeStage.RUN_UP:
            if grounded:
                self._tap_for(BridgeStage.RUN_UP_TAKEOFF)
            else:
                self.stop()
        elif s is BridgeStage.RUN_UP_TAKEOFF:
            if not grounded and vertical_velocity > 0:
                self.stage = BridgeStage.RUN_UP_FLIGHT
            else:
                self.stop()
        elif s is BridgeStage.RUN_UP_FLIGHT:
            if grounded:
                self._tap_for(BridgeStage.BRIDGE_TAKEOFF)
        elif s is BridgeStage.BRIDGE_TAKEOFF:
            if not grounded and vertical_velocity > 0:
                self.stage = BridgeStage.BRIDGE_FLIGHT
            else:
                self.stop()
        elif s in (BridgeStage.PLACING, BridgeStage.LANDING):
            if grounded:
                if standing_on_placement:
                    self._tap_for(BridgeStage.BRIDGE_TAKEOFF)
                    self._rebound = True
                else:
                    self.stop()
            elif below_bridge:
                self.stop()
            elif placed_below:
                self.found_support()

    def approach_ledge(self):
        if self.stage is BridgeStage.IDLE:
            self.stage = BridgeStage.RUN_UP_FLIGHT

    def begin_placement(self):
        if self.stage is BridgeStage.BRIDGE_FLIGHT:
            self.stage = BridgeStage.PLACING

    def found_support(self):
        if self.stage is BridgeStage.PLACING:
            self.stage = BridgeStage.LANDING

    def _tap_for(self, next_stage):
        self._jump = True
        self.stage = next_stage

    @property
    def jump(self):
        return self._jump

    @property
    def backward(self):
        return self.stage is BridgeStage.PLACING

    @property
    def moving(self):
        return self.stage not in (BridgeStage.IDLE, BridgeStage.STOPPED)


class SpeedPitch:
    """Port of upstream SpeedPitch; angles are Minecraft camera pitch degrees."""
    def __init__(self):
        self.clear()

    def lift(self, start, end, from_pitch, to_pitch):
        self.active = True
        self.start, self.end = int(start), max(int(start) + 1, int(end))
        self.low_sight, self.high_sight = float(from_pitch), float(to_pitch)
        self.remaining_drop = 0.0
        self.approach_bias = 0.0
        self.descent = self.contact = float("inf")

    def approach(self, start, by, from_pitch, target, bias):
        self.lift(start, by, from_pitch, target)
        self.approach_bias = float(bias)
        self.descent = self.contact = self.end
        self.placement_sight = float(target)

    def look_toward_ground(self, start, near_ground, from_pitch, ground, reserve, duration):
        tail = min(reserve, max(0.0, ground - from_pitch) * .18)
        self.lift(start, near_ground, from_pitch, ground - tail)
        if tail == 0:
            return
        self.remaining_drop = tail
        self.follow_time = max(duration, tail * (self.end - self.start) /
                               (2 * (self.high_sight - self.low_sight)))

    def settle(self, at, by, pitch):
        self.descent = int(at)
        self.contact = max(int(at) + 1, int(by))
        self.placement_sight = float(pitch)

    @staticmethod
    def _smooth(sample, start, end):
        t = min(1.0, max(0.0, (sample - start) / (end - start)))
        return t * t * (3 - 2 * t)

    def finished(self, sample):
        return self.descent != float("inf") and sample >= self.contact

    def at(self, sample):
        if sample >= self.contact and self.descent == self.contact:
            return self.placement_sight
        fraction = self._smooth(sample, self.start, self.end)
        fraction += self.approach_bias * fraction * (1 - fraction)
        lifted = self.low_sight + (self.high_sight - self.low_sight) * fraction
        if self.remaining_drop > 0:
            if sample < self.end:
                t = max(0.0, (sample - self.start) / (self.end - self.start))
                lifted += (self.remaining_drop / self.follow_time *
                           (self.end - self.start) * t * t * (t - 1))
            else:
                elapsed = sample - self.end
                lifted += self.remaining_drop * elapsed / (self.follow_time + elapsed)
        if sample <= self.descent:
            return lifted
        return lifted + (self.placement_sight - lifted) * self._smooth(
            sample, self.descent, self.contact)

    def clear(self):
        self.active = False
        self.start = self.end = 0
        self.low_sight = self.high_sight = 0.0
        self.remaining_drop = self.approach_bias = 0.0
        self.descent = self.contact = float("inf")
        self.placement_sight = 0.0


class TurnKeys:
    """Port of upstream TurnKeys. update() consumes camera angle in degrees."""
    def __init__(self, rng=None):
        self._rng = rng or random.Random()
        self.sector = 0
        self.direction = 0
        self.due = 0
        self.timing_offset = 0

    def set_timing_offset(self, samples):
        self.timing_offset = int(samples)

    def begin(self, now, to_placement, current_angle):
        self.sector = max(0, min(4, int((current_angle / 45) + 0.5)))  # Java Math.round semantics
        self.direction = 1 if to_placement else -1
        self._schedule(now)

    def _schedule(self, now):
        self.due = int(now) + self.timing_offset + self._rng.randrange(400, 801)

    def update(self, now, angle):
        while self.direction and 0 <= self.sector + self.direction <= 4:
            boundary = 45 * (self.sector + self.direction * .5)
            beyond = (angle - boundary) * self.direction
            if beyond < -3 or (now < self.due and beyond < 3):
                break
            self.sector += self.direction
            self._schedule(now)

    @property
    def forward(self):
        return self.sector <= 1

    @property
    def back(self):
        return self.sector >= 3

    @property
    def right(self):
        return 0 < self.sector < 4


class ClickCadence:
    """Port of upstream ClickCadence; its stochastic schedule is injectable in tests."""
    RATES = (36, 38, 39)

    def __init__(self, rng=None):
        self._rng = rng or random.Random()
        self.contacts = [0.0] * 32
        self.head = 0
        self.spacing = 0.0

    def copy(self):
        result = ClickCadence(self._rng)
        result.contacts = self.contacts.copy()
        result.head = self.head
        result.spacing = self.spacing
        return result

    def start(self, sample, contacts_per_tick=0):
        self.spacing = (SAMPLES_PER_TICK / contacts_per_tick
                        if contacts_per_tick else 0.0)
        self.head = 0
        self.contacts[0] = float(sample)
        for i in range(1, len(self.contacts)):
            self.contacts[i] = self.contacts[i - 1] + self._interval()

    def _interval(self):
        if self.spacing > 0:
            return self.spacing
        return 8000.0 / self._rng.choice(self.RATES)

    def contact(self, index):
        import math
        return math.ceil(self.contacts[(self.head + index) % len(self.contacts)])

    @property
    def next_contact(self):
        return self.contact(0)

    def shift(self, samples):
        self.contacts = [x + samples for x in self.contacts]

    def consume(self):
        tail = (self.head + len(self.contacts) - 1) % len(self.contacts)
        self.contacts[self.head] = self.contacts[tail] + self._interval()
        self.head = (self.head + 1) % len(self.contacts)

    def contacts_through(self, sample):
        count = 0
        while self.next_contact <= sample:
            self.consume()
            count += 1
        return count
