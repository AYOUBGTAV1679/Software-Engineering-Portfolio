"""Local read-only telemetry client for an optional Minecraft companion adapter.

The companion runs inside a user-authorized private test world and publishes
authoritative player/target/world observations to 127.0.0.1. This client never
sends gameplay inputs or commands to the game.
"""
from __future__ import annotations

from dataclasses import dataclass
import json
import socket
import time
from typing import Any


PROTOCOL_VERSION = 1
MAX_MESSAGE_BYTES = 64 * 1024


class GameBridgeError(RuntimeError):
    """Raised when the local game telemetry bridge is unavailable or invalid."""


@dataclass(frozen=True)
class GameSnapshot:
    protocol: int
    game_version: str
    player: dict[str, Any]
    target: dict[str, Any] | None
    world: dict[str, Any]
    received_at: float

    @property
    def grounded(self) -> bool | None:
        value = self.player.get("grounded")
        return value if isinstance(value, bool) else None

    @property
    def velocity(self) -> tuple[float, float, float] | None:
        value = self.player.get("velocity")
        if not isinstance(value, list) or len(value) != 3:
            return None
        try:
            return tuple(float(v) for v in value)
        except (TypeError, ValueError):
            return None


class LocalGameBridge:
    """Fetch one authoritative snapshot from a loopback-only companion service."""

    def __init__(self, host: str = "127.0.0.1", port: int = 38741,
                 timeout: float = 0.35):
        if host not in ("127.0.0.1", "::1", "localhost"):
            raise ValueError("Game bridge is restricted to the local computer")
        if isinstance(port, bool) or not 1 <= int(port) <= 65535:
            raise ValueError("port must be between 1 and 65535")
        self.host = host
        self.port = int(port)
        self.timeout = max(0.05, min(float(timeout), 3.0))
        self.last_snapshot: GameSnapshot | None = None

    @staticmethod
    def _validate(payload: Any) -> GameSnapshot:
        if not isinstance(payload, dict):
            raise GameBridgeError("Bridge response must be a JSON object")
        if payload.get("protocol") != PROTOCOL_VERSION:
            raise GameBridgeError("Unsupported Minecraft bridge protocol version")
        player = payload.get("player")
        world = payload.get("world")
        target = payload.get("target")
        if not isinstance(player, dict) or not isinstance(world, dict):
            raise GameBridgeError("Bridge response is missing player/world state")
        for key in ("x", "y", "z"):
            if not isinstance(player.get(key), (int, float)) or isinstance(player.get(key), bool):
                raise GameBridgeError(f"Invalid player coordinate: {key}")
        if target is not None:
            if not isinstance(target, dict):
                raise GameBridgeError("target must be an object or null")
            for key in ("x", "y", "z", "face"):
                if key not in target:
                    raise GameBridgeError(f"Target is missing {key}")
        game_version = payload.get("game_version")
        if not isinstance(game_version, str) or not game_version.strip():
            raise GameBridgeError("Missing game_version")
        return GameSnapshot(
            protocol=PROTOCOL_VERSION,
            game_version=game_version.strip(),
            player=dict(player),
            target=dict(target) if target is not None else None,
            world=dict(world),
            received_at=time.monotonic(),
        )

    def read_snapshot(self) -> GameSnapshot:
        request = json.dumps({"protocol": PROTOCOL_VERSION, "op": "snapshot"}).encode() + b"\n"
        try:
            with socket.create_connection((self.host, self.port), timeout=self.timeout) as sock:
                sock.settimeout(self.timeout)
                sock.sendall(request)
                chunks = bytearray()
                while b"\n" not in chunks and len(chunks) <= MAX_MESSAGE_BYTES:
                    part = sock.recv(4096)
                    if not part:
                        break
                    chunks.extend(part)
                if len(chunks) > MAX_MESSAGE_BYTES:
                    raise GameBridgeError("Bridge response exceeded the size limit")
                line = bytes(chunks).split(b"\n", 1)[0]
                if not line:
                    raise GameBridgeError("Bridge returned an empty response")
                payload = json.loads(line.decode("utf-8"))
        except GameBridgeError:
            raise
        except (OSError, UnicodeError, json.JSONDecodeError) as exc:
            raise GameBridgeError(f"Cannot read local Minecraft bridge: {exc}") from exc
        snapshot = self._validate(payload)
        self.last_snapshot = snapshot
        return snapshot

    def is_fresh(self, max_age: float = 0.5) -> bool:
        return (self.last_snapshot is not None
                and time.monotonic() - self.last_snapshot.received_at <= max_age)
