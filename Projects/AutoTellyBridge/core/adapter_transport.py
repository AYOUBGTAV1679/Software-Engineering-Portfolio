"""Authenticated loopback JSON-lines transport for a trusted Minecraft adapter.

This accepts snapshots from a separately implemented game adapter. It does not
discover or inspect Minecraft and never binds to a network-facing interface.
"""
from __future__ import annotations

import hmac
import json
import math
import secrets
import socketserver
import threading
from typing import Callable, Optional

from .game_adapter import AdapterSession, MinecraftSnapshot

MAX_MESSAGE_BYTES = 64 * 1024
HANDSHAKE_TIMEOUT_SECONDS = 5
DEFAULT_PRODUCER_TIMEOUT_SECONDS = 2.0


class _Handler(socketserver.StreamRequestHandler):
    def handle(self):
        owner = self.server.owner
        self.request.settimeout(HANDSHAKE_TIMEOUT_SECONDS)

        # Authenticate before accepting any state. A rejected local client must
        # not be able to poison the active tick session.
        try:
            raw = self.rfile.readline(4097)
            if not raw or len(raw) > 4096:
                return
            hello = json.loads(raw.decode("utf-8"))
            supplied = hello.get("token") if isinstance(hello, dict) else None
            if not isinstance(supplied, str) or not hmac.compare_digest(
                supplied, owner.auth_token
            ):
                self.wfile.write(b'{"ok":false,"error":"authentication failed"}\n')
                return
            self.wfile.write(b'{"ok":true,"authenticated":true}\n')
            self.request.settimeout(owner.producer_timeout_seconds)
        except (OSError, UnicodeDecodeError, json.JSONDecodeError):
            return

        # Exactly one authenticated producer may own the ordered tick stream.
        if not owner._producer_lock.acquire(blocking=False):
            self.wfile.write(b'{"ok":false,"error":"producer already connected"}\n')
            return
        try:
            while True:
                try:
                    raw = self.rfile.readline(MAX_MESSAGE_BYTES + 1)
                except (OSError, TimeoutError):
                    return
                if not raw:
                    return
                if len(raw) > MAX_MESSAGE_BYTES:
                    self.wfile.write(b'{"ok":false,"error":"message too large"}\n')
                    owner.session.stop()
                    return
                try:
                    payload = json.loads(raw.decode("utf-8"))
                    snapshot = owner.session.accept(payload)
                    owner.on_snapshot(snapshot)
                    response = {"ok": True, "tick": snapshot.tick}
                except Exception as exc:
                    owner.session.stop()
                    response = {"ok": False, "error": str(exc)}
                    self.wfile.write((json.dumps(response) + "\n").encode("utf-8"))
                    return
                self.wfile.write((json.dumps(response) + "\n").encode("utf-8"))
        finally:
            owner.session.stop()
            try:
                owner.on_stopped()
            except Exception:
                pass
            owner._producer_lock.release()


class _LoopbackServer(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True

    def __init__(self, owner):
        self.owner = owner
        super().__init__(("127.0.0.1", 0), _Handler)


class AdapterTransport:
    """Owns a loopback server, one-time session token, and ordered snapshot session."""

    def __init__(self, game_version: str, on_snapshot: Callable[[MinecraftSnapshot], None], on_stopped: Optional[Callable[[], None]] = None, producer_timeout_seconds: float = DEFAULT_PRODUCER_TIMEOUT_SECONDS):
        if not callable(on_snapshot):
            raise TypeError("on_snapshot must be callable")
        if on_stopped is not None and not callable(on_stopped):
            raise TypeError("on_stopped must be callable")
        if isinstance(producer_timeout_seconds, bool) or not isinstance(producer_timeout_seconds, (int, float)) or not math.isfinite(producer_timeout_seconds) or producer_timeout_seconds <= 0:
            raise ValueError("producer_timeout_seconds must be a positive finite number")
        self.producer_timeout_seconds = float(producer_timeout_seconds)
        self.session = AdapterSession(game_version)
        self.on_snapshot = on_snapshot
        self.on_stopped = on_stopped or (lambda: None)
        self.auth_token: Optional[str] = None
        self._server: Optional[_LoopbackServer] = None
        self._thread: Optional[threading.Thread] = None
        self._producer_lock = threading.Lock()

    @property
    def address(self):
        if self._server is None:
            return None
        return self._server.server_address

    def start(self):
        if self._server is not None:
            raise RuntimeError("adapter transport is already running")
        self.session = AdapterSession(self.session.game_version)
        self.auth_token = secrets.token_urlsafe(32)
        self._server = _LoopbackServer(self)
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)
        self._thread.start()
        return self.address

    def close(self):
        server, self._server = self._server, None
        if server is not None:
            server.shutdown()
            server.server_close()
        self.session.stop()
        if self._thread is not None:
            self._thread.join(timeout=2)
            self._thread = None
        self.auth_token = None
