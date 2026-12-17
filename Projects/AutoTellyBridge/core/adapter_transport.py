"""Loopback-only JSON-lines transport for a trusted Minecraft adapter.

This accepts snapshots from a separately implemented game adapter. It does not
discover or inspect Minecraft and never binds to a network-facing interface.
"""
from __future__ import annotations
import json
import socketserver
import threading
from typing import Callable, Optional

from .game_adapter import AdapterProtocolError, AdapterSession, MinecraftSnapshot

MAX_MESSAGE_BYTES = 64 * 1024

class _Handler(socketserver.StreamRequestHandler):
    def handle(self):
        owner = self.server.owner
        while True:
            raw = self.rfile.readline(MAX_MESSAGE_BYTES + 1)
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

class _LoopbackServer(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True
    def __init__(self, owner):
        self.owner = owner
        super().__init__(("127.0.0.1", 0), _Handler)

class AdapterTransport:
    """Owns a loopback server and validated snapshot session."""
    def __init__(self, game_version: str, on_snapshot: Callable[[MinecraftSnapshot], None]):
        if not callable(on_snapshot):
            raise TypeError("on_snapshot must be callable")
        self.session = AdapterSession(game_version)
        self.on_snapshot = on_snapshot
        self._server: Optional[_LoopbackServer] = None
        self._thread: Optional[threading.Thread] = None

    @property
    def address(self):
        if self._server is None:
            return None
        return self._server.server_address

    def start(self):
        if self._server is not None:
            raise RuntimeError("adapter transport is already running")
        self.session = AdapterSession(self.session.game_version)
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
