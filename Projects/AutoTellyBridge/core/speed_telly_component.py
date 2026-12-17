"""Composable Speed Telly subsystem for AutoTellyBridge.

This integrates the already-ported upstream state/timing primitives as an
ADDITIONAL engine component. It does not replace Normal Telly or claim that
screen OCR is an authoritative Minecraft adapter.

Upstream-derived portions: DanielAtiasYT/speed-telly, GPL-3.0-only.
"""
from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Optional

from .game_adapter import SAMPLES_PER_TICK

from .upstream_speed_telly import BridgeCycle, BridgeStage, ClickCadence, SpeedPitch, TurnKeys


@dataclass(frozen=True)
class GameTick:
    """One authoritative observation from a future/version-specific game adapter."""
    tick: int
    grounded: bool
    vertical_velocity: float
    placed_below: bool = False
    standing_on_placement: bool = False
    below_bridge: bool = False
    camera_yaw: float = 0.0

    def __post_init__(self):
        if isinstance(self.tick, bool) or not isinstance(self.tick, int) or self.tick < 0:
            raise ValueError("tick must be a non-negative integer")
        for name in ("grounded", "placed_below", "standing_on_placement", "below_bridge"):
            if not isinstance(getattr(self, name), bool):
                raise ValueError(f"{name} must be boolean")
        for name in ("vertical_velocity", "camera_yaw"):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
                raise ValueError(f"{name} must be a finite number")


@dataclass(frozen=True)
class EngineFrame:
    stage: BridgeStage
    jump: bool
    backward: bool
    moving: bool
    forward: bool
    back: bool
    right: bool
    turn_sector: int
    placement_contacts_due: int


class SpeedTellyComponent:
    """Shared upstream-derived movement/timing component.

    Placement policy is injected separately so Normal Telly and Speed Telly
    can retain their own block placement rules and rates.
    """

    def __init__(self, placement_contacts_per_tick: int = 0, rng=None):
        self.cycle = BridgeCycle()
        self.cadence = ClickCadence(rng)
        self.pitch = SpeedPitch()
        self.turn = TurnKeys(rng)
        self.placement_contacts_per_tick = self._validate_contacts(placement_contacts_per_tick)
        self._first_sample = 0
        self._last_sample: Optional[int] = None
        self._last_tick: Optional[int] = None
        self._last_frame: Optional[EngineFrame] = None
        self._active = False

    @staticmethod
    def _validate_contacts(value: int) -> int:
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            raise ValueError("placement contacts per tick must be a non-negative integer")
        return value

    @staticmethod
    def _validate_sample(value: int) -> int:
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            raise ValueError("sample must be a non-negative integer")
        return value

    def start(self, first_sample: int = 0, contacts_per_tick: Optional[int] = None):
        first_sample = self._validate_sample(first_sample)
        rate = (self.placement_contacts_per_tick if contacts_per_tick is None
                else self._validate_contacts(contacts_per_tick))
        self.cycle.reset()
        self.cadence.start(first_sample, rate)
        self.pitch.clear()
        self._first_sample = first_sample
        self._last_sample = None
        self._last_tick = None
        self._last_frame = None
        self._active = True

    def stop(self):
        self.cycle.stop()
        self.pitch.clear()
        self._active = False
        self._last_frame = None

    def begin_turn(self, sample: int, toward_placement: bool, camera_yaw: float):
        self.turn.begin(sample, toward_placement, camera_yaw)

    def set_camera_pitch(self, start: int, end: int, from_pitch: float, to_pitch: float):
        self.pitch.lift(start, end, from_pitch, to_pitch)

    def sample_pitch(self, sample: int) -> float:
        return self.pitch.at(sample)

    def on_game_tick(self, observation: GameTick, sample_now: int) -> EngineFrame:
        if not self._active:
            raise RuntimeError("Speed Telly component is not started")
        if not isinstance(observation, GameTick):
            raise TypeError("observation must be a GameTick")
        sample_now = self._validate_sample(sample_now)
        expected_sample = (self._first_sample if self._last_sample is None
                           else self._last_sample + SAMPLES_PER_TICK)
        if sample_now != expected_sample:
            self.stop()
            raise ValueError(f"sample cadence mismatch; expected {expected_sample}, got {sample_now}")
        if self._last_tick is not None and observation.tick != self._last_tick + 1:
            self.stop()
            raise ValueError("game ticks must be consecutive; resync before continuing")

        self.cycle.tick(
            observation.grounded,
            observation.vertical_velocity,
            observation.placed_below,
            observation.standing_on_placement,
            observation.below_bridge,
        )
        self.turn.update(sample_now, observation.camera_yaw)
        due = self.cadence.contacts_through(sample_now)
        frame = EngineFrame(
            stage=self.cycle.stage,
            jump=self.cycle.jump,
            backward=self.cycle.backward,
            moving=self.cycle.moving,
            forward=self.turn.forward,
            back=self.turn.back,
            right=self.turn.right,
            turn_sector=self.turn.sector,
            placement_contacts_due=due,
        )
        self._last_tick = observation.tick
        self._last_sample = sample_now
        self._last_frame = frame
        return frame

    @property
    def active(self) -> bool:
        return self._active

    @property
    def last_frame(self) -> Optional[EngineFrame]:
        return self._last_frame
