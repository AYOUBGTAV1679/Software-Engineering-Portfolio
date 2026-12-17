"""Strict input contract for a future version-specific Minecraft adapter."""
from __future__ import annotations
from dataclasses import dataclass
import math
from typing import Any, Mapping, Optional

PROTOCOL_VERSION = 1
SAMPLES_PER_TICK = 400
MAX_COLLISION_SHAPES = 256
SUPPORTED_SOURCE_VERSIONS = ("1.8.9", "1.21.11")

class AdapterProtocolError(ValueError):
    pass

def _number(value: Any, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise AdapterProtocolError(f"{name} must be numeric")
    try:
        value = float(value)
    except (OverflowError, ValueError):
        raise AdapterProtocolError(f"{name} must be a finite number") from None
    if not math.isfinite(value):
        raise AdapterProtocolError(f"{name} must be finite")
    return value

def _vector(value: Any, name: str, size: int = 3) -> tuple[float, ...]:
    if not isinstance(value, (list, tuple)) or len(value) != size:
        raise AdapterProtocolError(f"{name} must contain {size} numbers")
    return tuple(_number(v, f"{name}[{i}]") for i, v in enumerate(value))

@dataclass(frozen=True)
class MinecraftSnapshot:
    game_version: str
    tick: int
    sample: int
    position: tuple[float, float, float]
    velocity: tuple[float, float, float]
    grounded: bool
    sprinting: bool
    bounding_box: tuple[float, float, float, float, float, float]
    camera_yaw: float
    camera_pitch: float
    support_block: Optional[tuple[int, int, int]]
    collision_shapes: tuple[tuple[tuple[int, int, int], tuple[float, float, float, float, float, float]], ...]
    below_bridge: bool
    target_block: Optional[tuple[int, int, int]]
    target_face: Optional[str]
    target_hit: Optional[tuple[float, float, float]]
    placement_attempted: bool
    placement_accepted: bool
    support_below: bool

    @classmethod
    def from_payload(cls, payload: Mapping[str, Any]) -> "MinecraftSnapshot":
        if not isinstance(payload, Mapping):
            raise AdapterProtocolError("snapshot must be an object")
        protocol_version = payload.get("protocol_version")
        if isinstance(protocol_version, bool) or not isinstance(protocol_version, int) or protocol_version != PROTOCOL_VERSION:
            raise AdapterProtocolError("unsupported protocol version")
        version = payload.get("game_version")
        if version not in SUPPORTED_SOURCE_VERSIONS:
            raise AdapterProtocolError("no reviewed upstream source for this game version")
        tick, sample = payload.get("tick"), payload.get("sample")
        if isinstance(tick, bool) or not isinstance(tick, int) or tick < 0:
            raise AdapterProtocolError("tick must be a non-negative integer")
        if isinstance(sample, bool) or not isinstance(sample, int) or sample < 0:
            raise AdapterProtocolError("sample must be a non-negative integer")
        player, world, target, placement = (payload.get(k) for k in ("player", "world", "target", "placement"))
        if not all(isinstance(x, Mapping) for x in (player, world, target, placement)):
            raise AdapterProtocolError("player, world, target and placement objects are required")
        bool_fields = {
            "grounded": player.get("grounded"), "sprinting": player.get("sprinting"),
            "below_bridge": world.get("below_bridge"), "placement.attempted": placement.get("attempted"),
            "placement.accepted": placement.get("accepted"), "placement.support_below": placement.get("support_below"),
        }
        for name, value in bool_fields.items():
            if not isinstance(value, bool):
                raise AdapterProtocolError(f"{name} must be boolean")
        box = _vector(player.get("bounding_box"), "player.bounding_box", 6)
        if box[0] > box[3] or box[1] > box[4] or box[2] > box[5]:
            raise AdapterProtocolError("bounding box min coordinates exceed max")
        support, block = world.get("support_block"), target.get("block")
        raw_shapes = world.get("collision_shapes")
        if not isinstance(raw_shapes, list):
            raise AdapterProtocolError("world.collision_shapes must be a list")
        if len(raw_shapes) > MAX_COLLISION_SHAPES:
            raise AdapterProtocolError("too many collision shapes in one snapshot")
        shapes = []
        for index, shape in enumerate(raw_shapes):
            if not isinstance(shape, Mapping):
                raise AdapterProtocolError(f"world.collision_shapes[{index}] must be an object")
            coords = shape.get("block")
            if not isinstance(coords, (list, tuple)) or len(coords) != 3 or any(
                isinstance(v, bool) or not isinstance(v, int) for v in coords
            ):
                raise AdapterProtocolError(f"world.collision_shapes[{index}].block must be three integers")
            bounds = _vector(shape.get("bounds"), f"world.collision_shapes[{index}].bounds", 6)
            if bounds[0] > bounds[3] or bounds[1] > bounds[4] or bounds[2] > bounds[5]:
                raise AdapterProtocolError("collision shape min coordinates exceed max")
            shapes.append((tuple(coords), bounds))
        for name, value in (("world.support_block", support), ("target.block", block)):
            if value is not None and (
                not isinstance(value, (list, tuple)) or len(value) != 3 or
                any(isinstance(v, bool) or not isinstance(v, int) for v in value)
            ):
                raise AdapterProtocolError(f"{name} must be null or three integer coordinates")
        face, hit = target.get("face"), target.get("hit")
        if face is not None and (
            not isinstance(face, str) or
            face not in {"DOWN", "UP", "NORTH", "SOUTH", "WEST", "EAST"}
        ):
            raise AdapterProtocolError("target.face is not a Minecraft block face")
        if hit is not None:
            hit = _vector(hit, "target.hit")
        camera_pitch = _number(player.get("camera_pitch"), "player.camera_pitch")
        if not -90.0 <= camera_pitch <= 90.0:
            raise AdapterProtocolError("player.camera_pitch must be between -90 and 90")
        if (block is None) != (face is None) or (block is None) != (hit is None):
            raise AdapterProtocolError("target block, face and hit position must be present together")
        if placement["accepted"] and not placement["attempted"]:
            raise AdapterProtocolError("placement cannot be accepted unless attempted")
        return cls(
            version, tick, sample, _vector(player.get("position"), "player.position"),
            _vector(player.get("velocity"), "player.velocity"), player["grounded"], player["sprinting"],
            box, _number(player.get("camera_yaw"), "player.camera_yaw"),
            camera_pitch,
            tuple(support) if support is not None else None, tuple(shapes), world["below_bridge"],
            tuple(block) if block is not None else None, face, hit,
            placement["attempted"], placement["accepted"], placement["support_below"],
        )

class AdapterSession:
    """Fail-closed tick/sample sequence validator."""
    def __init__(self, game_version: str):
        if game_version not in SUPPORTED_SOURCE_VERSIONS:
            raise AdapterProtocolError("unsupported game version")
        self.game_version = game_version
        self.last_tick: Optional[int] = None
        self.last_sample: Optional[int] = None
        self.active = True

    def stop(self):
        self.active = False

    def accept(self, payload: Mapping[str, Any]) -> MinecraftSnapshot:
        if not self.active:
            raise AdapterProtocolError("adapter session is stopped")
        try:
            snap = MinecraftSnapshot.from_payload(payload)
        except (AdapterProtocolError, TypeError, ValueError, OverflowError):
            self.stop()
            raise
        if snap.game_version != self.game_version:
            self.stop()
            raise AdapterProtocolError("game version changed during session")
        if self.last_tick is not None and snap.tick != self.last_tick + 1:
            self.stop()
            raise AdapterProtocolError("tick gap/regression; resynchronization required")
        if self.last_sample is not None:
            expected_sample = self.last_sample + SAMPLES_PER_TICK
            if snap.sample != expected_sample:
                self.stop()
                raise AdapterProtocolError(
                    f"sample cadence mismatch; expected {expected_sample}, got {snap.sample}"
                )
        self.last_tick, self.last_sample = snap.tick, snap.sample
        return snap
