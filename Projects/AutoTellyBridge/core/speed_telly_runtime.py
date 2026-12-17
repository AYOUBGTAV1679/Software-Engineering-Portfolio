"""Runtime bridge: validated Minecraft snapshots -> upstream-derived Speed Telly core.

This layer emits engine frames only. A version-specific in-game adapter and a
permitted input/action dispatcher are still required for live gameplay.
"""
from __future__ import annotations

from typing import Callable, Optional

from .adapter_transport import AdapterTransport
from .game_adapter import MinecraftSnapshot
from .speed_telly_component import EngineFrame, GameTick, SpeedTellyComponent


class SpeedTellyRuntime:
    def __init__(
        self,
        game_version: str,
        on_frame: Optional[Callable[[EngineFrame], None]] = None,
        placement_contacts_per_tick: int = 0,
    ):
        self.game_version = game_version
        self.on_frame = on_frame or (lambda frame: None)
        self.engine = SpeedTellyComponent(placement_contacts_per_tick)
        self.transport = AdapterTransport(game_version, self._on_snapshot, self._on_transport_stopped)
        self._started = False
        self.last_frame: Optional[EngineFrame] = None

    def start(self):
        if self._started:
            raise RuntimeError("Speed Telly runtime is already started")
        self._started = True
        try:
            return self.transport.start()
        except Exception:
            self._started = False
            raise

    def _on_snapshot(self, snapshot: MinecraftSnapshot):
        if not self._started:
            raise RuntimeError("Speed Telly runtime is stopped")
        if not self.engine.active:
            self.engine.start(first_sample=snapshot.sample)
        observation = GameTick(
            tick=snapshot.tick,
            grounded=snapshot.grounded,
            vertical_velocity=snapshot.velocity[1],
            placed_below=snapshot.placement_accepted,
            standing_on_placement=snapshot.support_below,
            below_bridge=snapshot.below_bridge,
            camera_yaw=snapshot.camera_yaw,
        )
        try:
            frame = self.engine.on_game_tick(observation, snapshot.sample)
            self.last_frame = frame
            self.on_frame(frame)
            return frame
        except Exception:
            self.engine.stop()
            raise

    def _on_transport_stopped(self):
        # A producer disconnect or protocol failure invalidates the live state.
        # Stop the engine immediately instead of leaving stale movement frames active.
        if self._started:
            self._started = False
            self.engine.stop()
            self.last_frame = None

    def stop(self):
        self._started = False
        self.transport.close()
        self.engine.stop()
        self.last_frame = None

    @property
    def running(self):
        return self._started and self.transport.address is not None and self.transport.session.active
