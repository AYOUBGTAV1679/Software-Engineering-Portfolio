"""Timed desktop-input prototype; not a vision-guided Telly algorithm."""
from dataclasses import dataclass
import math
import threading
import time

from . import win_input as inp


@dataclass
class EngineConfig:
    block_count: int = 20
    sweep_pixels: int = 26
    sweep_seconds: float = 0.72
    place_interval: float = 0.22
    sprint: bool = True
    camera_sweep: bool = True


class BridgeEngine:
    def __init__(self, callback):
        self.callback = callback
        self._thread = None
        self._stop = threading.Event()
        self._pause = threading.Event()
        self._lock = threading.Lock()
        self.placements = 0  # Counts generated clicks, not confirmed blocks.
        self.total = 0
        self.running = False

    def _status(self, message):
        self.callback(message, self.placements, self.total)

    def _hold_movement(self, cfg):
        inp.key_down(inp.VK_W)
        if cfg.sprint:
            inp.key_down(inp.VK_CTRL)

    def start(self, cfg):
        with self._lock:
            if self.running:
                if self._pause.is_set():
                    self._pause.clear()
                    self._status("resuming")
                return
            self._stop.clear()
            self._pause.clear()
            self.placements = 0
            self.total = cfg.block_count
            self.running = True
            self._thread = threading.Thread(
                target=self._run, args=(cfg,), daemon=True,
                name="AutoTellyBridgeEngine")
            self._thread.start()

    def pause(self):
        if self.running and not self._pause.is_set():
            self._pause.set()
            inp.release_all()
            self._status("paused")

    def stop(self):
        self._stop.set()
        self._pause.clear()
        inp.release_all()
        if self.running:
            self._status("stopping")

    def _run(self, cfg):
        started = time.perf_counter()
        next_click = started
        previous_x = 0.0
        was_paused = False
        try:
            self._hold_movement(cfg)
            while not self._stop.is_set() and self.placements < cfg.block_count:
                if not inp.minecraft_is_foreground():
                    self._stop.set()
                    self._status("focus lost — stopped")
                    break

                if self._pause.is_set():
                    was_paused = True
                    time.sleep(0.03)
                    continue

                if was_paused:
                    # Pause releases all keys; restore movement on resume.
                    self._hold_movement(cfg)
                    was_paused = False
                    # Avoid an immediate burst of clicks after a long pause.
                    next_click = time.perf_counter() + cfg.place_interval

                now = time.perf_counter()
                if cfg.camera_sweep and cfg.sweep_pixels:
                    target = cfg.sweep_pixels * math.sin(
                        2 * math.pi * (now - started) / cfg.sweep_seconds)
                    dx = round(target - previous_x)
                    previous_x += dx
                    if dx:
                        inp.mouse_move_relative(int(dx), 0)

                if now >= next_click:
                    inp.right_click()
                    self.placements += 1
                    next_click = now + cfg.place_interval
                    self._status("running")
                time.sleep(0.008)

            if self.placements >= cfg.block_count and not self._stop.is_set():
                self._status("click sequence complete")
        except Exception as exc:
            self._stop.set()
            self._status(f"error: {exc}")
        finally:
            inp.release_all()
            with self._lock:
                self.running = False
                self._pause.clear()
            if self._stop.is_set():
                self._status("stopped")
