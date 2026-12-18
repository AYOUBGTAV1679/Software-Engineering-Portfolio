"""Tick-driven bridge cycle adapted from Speed Telly Mod 1.7.13.

Upstream algorithm: dev.sprintbridge.core.BridgeCycle
Original developer: DanielAtias
License: GPL-3.0-only (see THIRD_PARTY_NOTICES.md and upstream LICENSE).

This is a behavior-preserving Python translation of the cycle state machine,
not a complete port of SprintBridge's adaptive movement/camera planner. The
caller supplies authoritative game observations and decides how to apply
ordinary inputs. No randomized timing or anti-cheat concealment is implemented.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum, auto


class Stage(Enum):
    IDLE = auto()
    RUN_UP = auto()
    RUN_UP_TAKEOFF = auto()
    RUN_UP_FLIGHT = auto()
    BRIDGE_TAKEOFF = auto()
    BRIDGE_FLIGHT = auto()
    PLACING = auto()
    LANDING = auto()
    STOPPED = auto()


@dataclass(frozen=True)
class CycleOutput:
    stage: Stage
    jump: bool
    backward: bool
    moving: bool
    can_finish_on_release: bool
    rebound: bool


class BridgeCycle:
    """One state transition per Minecraft movement tick."""

    def __init__(self) -> None:
        self.stage = Stage.IDLE
        self._jump = False
        self._rebound = False

    def reset(self) -> CycleOutput:
        self.stage = Stage.IDLE
        self._jump = False
        self._rebound = False
        return self.output()

    def stop(self) -> CycleOutput:
        self.stage = Stage.STOPPED
        self._jump = False
        self._rebound = False
        return self.output()

    def approach_ledge(self) -> CycleOutput:
        """Mark runway approach complete when already on the launch ledge."""
        if self.stage is Stage.IDLE:
            self.stage = Stage.RUN_UP_FLIGHT
        return self.output()

    def begin_placement(self) -> CycleOutput:
        if self.stage is Stage.BRIDGE_FLIGHT:
            self.stage = Stage.PLACING
        return self.output()

    def found_support(self) -> CycleOutput:
        if self.stage is Stage.PLACING:
            self.stage = Stage.LANDING
        return self.output()

    def tick(
        self,
        *,
        grounded: bool,
        vertical_velocity: float,
        placed_below: bool = False,
        standing_on_placement: bool = False,
        below_bridge: bool = False,
    ) -> CycleOutput:
        """Advance exactly one source-equivalent movement tick.

        Inputs must come from a version-matched game adapter. Missing or stale
        observations should stop the caller rather than be fabricated here.
        """
        self._jump = False
        self._rebound = False

        if self.stage is Stage.IDLE:
            if grounded:
                self.stage = Stage.RUN_UP

        elif self.stage is Stage.RUN_UP:
            if grounded:
                self._tap_for(Stage.RUN_UP_TAKEOFF)
            else:
                self.stop()

        elif self.stage is Stage.RUN_UP_TAKEOFF:
            if not grounded and vertical_velocity > 0:
                self.stage = Stage.RUN_UP_FLIGHT
            else:
                self.stop()

        elif self.stage is Stage.RUN_UP_FLIGHT:
            if grounded:
                self._tap_for(Stage.BRIDGE_TAKEOFF)

        elif self.stage is Stage.BRIDGE_TAKEOFF:
            if not grounded and vertical_velocity > 0:
                self.stage = Stage.BRIDGE_FLIGHT
            else:
                self.stop()

        elif self.stage is Stage.BRIDGE_FLIGHT:
            if grounded or below_bridge:
                self.stop()

        elif self.stage in (Stage.PLACING, Stage.LANDING):
            if grounded:
                if standing_on_placement:
                    self._tap_for(Stage.BRIDGE_TAKEOFF)
                    self._rebound = True
                else:
                    self.stop()
            elif below_bridge:
                self.stop()
            elif placed_below:
                self.found_support()

        return self.output()

    def _tap_for(self, next_stage: Stage) -> None:
        self._jump = True
        self.stage = next_stage

    def can_finish_on_release(self) -> bool:
        return (
            self.stage in (Stage.BRIDGE_FLIGHT, Stage.PLACING, Stage.LANDING)
            or (self.stage is Stage.BRIDGE_TAKEOFF and not self._rebound)
        )

    def output(self) -> CycleOutput:
        return CycleOutput(
            stage=self.stage,
            jump=self._jump,
            backward=self.stage is Stage.PLACING,
            moving=self.stage not in (Stage.IDLE, Stage.STOPPED),
            can_finish_on_release=self.can_finish_on_release(),
            rebound=self._rebound,
        )
