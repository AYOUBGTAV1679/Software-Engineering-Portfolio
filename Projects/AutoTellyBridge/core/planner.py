"""Safety-first guided bridge session state.

This module tracks a user-confirmed workflow. It deliberately does not turn
unverified screen heuristics into movement or placement commands.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


class Phase(str, Enum):
    IDLE = "idle"
    CALIBRATION_REQUIRED = "calibration_required"
    READY = "ready"
    EDGE_CHECK = "edge_check"
    PLACEMENT_CONFIRMATION = "placement_confirmation"
    COMPLETE = "complete"
    ABORTED = "aborted"


@dataclass(frozen=True)
class SessionSnapshot:
    phase: Phase
    target_blocks: int
    confirmed_blocks: int
    remaining_blocks: int
    message: str


class GuidedBridgeSession:
    """Track destination length and explicit confirmations without game hooks."""

    def __init__(self, target_blocks: int):
        if not isinstance(target_blocks, int) or isinstance(target_blocks, bool):
            raise ValueError("target_blocks must be an integer")
        if not 1 <= target_blocks <= 256:
            raise ValueError("target_blocks must be between 1 and 256")
        self.target_blocks = target_blocks
        self.confirmed_blocks = 0
        self.phase = Phase.CALIBRATION_REQUIRED
        self.calibrated = False

    def calibrate(self, *, forward_key_confirmed: bool, safe_world_confirmed: bool):
        self._ensure_active()
        if not forward_key_confirmed or not safe_world_confirmed:
            raise ValueError("Confirm the forward direction and a permitted test world")
        self.calibrated = True
        self.phase = Phase.READY
        return self.snapshot("Calibration recorded. Ready for a manually supervised run.")

    def begin_edge_check(self):
        self._ensure_active()
        if not self.calibrated:
            raise RuntimeError("Calibrate the session before starting")
        if self.phase not in (Phase.READY, Phase.PLACEMENT_CONFIRMATION):
            raise RuntimeError(f"Cannot check edge while session is {self.phase.value}")
        self.phase = Phase.EDGE_CHECK
        return self.snapshot("Stop and visually confirm the platform edge before proceeding.")

    def confirm_edge(self, *, visually_confirmed: bool):
        self._ensure_active()
        if self.phase != Phase.EDGE_CHECK:
            raise RuntimeError("An edge check is not currently pending")
        if not visually_confirmed:
            self.phase = Phase.ABORTED
            return self.snapshot("Edge was not confirmed. Session aborted safely.")
        self.phase = Phase.PLACEMENT_CONFIRMATION
        return self.snapshot("Edge confirmed by user. Place one block, then confirm it.")

    def confirm_block_placed(self, *, visually_confirmed: bool):
        self._ensure_active()
        if self.phase != Phase.PLACEMENT_CONFIRMATION:
            raise RuntimeError("No block placement is awaiting confirmation")
        if not visually_confirmed:
            self.phase = Phase.ABORTED
            return self.snapshot("Block placement was not confirmed. Session aborted safely.")
        self.confirmed_blocks += 1
        if self.confirmed_blocks >= self.target_blocks:
            self.phase = Phase.COMPLETE
            message = "Target count reached. Session complete."
        else:
            self.phase = Phase.READY
            message = "Block confirmed. Ready for the next supervised edge check."
        return self.snapshot(message)

    def abort(self):
        if self.phase != Phase.COMPLETE:
            self.phase = Phase.ABORTED
        return self.snapshot("Session stopped.")

    def snapshot(self, message: str = "") -> SessionSnapshot:
        return SessionSnapshot(
            phase=self.phase,
            target_blocks=self.target_blocks,
            confirmed_blocks=self.confirmed_blocks,
            remaining_blocks=max(0, self.target_blocks - self.confirmed_blocks),
            message=message,
        )

    def _ensure_active(self):
        if self.phase in (Phase.COMPLETE, Phase.ABORTED):
            raise RuntimeError(f"Session is {self.phase.value}")

def estimate_telly_plan(bridge_distance: int, segment_length: int = 6,
                        blocks_per_turn: int = 3) -> dict:
    """Return a configurable practice estimate, not a game-state prediction."""
    for name, value, low, high in (
        ("bridge_distance", bridge_distance, 1, 256),
        ("segment_length", segment_length, 2, 10),
        ("blocks_per_turn", blocks_per_turn, 1, 8),
    ):
        if not isinstance(value, int) or isinstance(value, bool) or not low <= value <= high:
            raise ValueError(f"{name} must be an integer from {low} to {high}")
    cycles = (bridge_distance + segment_length - 1) // segment_length
    return {
        "cycles": cycles,
        "blocks": cycles * blocks_per_turn,
        "bridge_distance": bridge_distance,
        "segment_length": segment_length,
        "blocks_per_turn": blocks_per_turn,
    }
