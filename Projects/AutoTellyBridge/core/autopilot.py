"""Experimental external Telly autopilot.

Uses ordinary Win32 input and optional F3 OCR only. It cannot inspect Minecraft
world state; timed placement and fall-clutch actions are best-effort heuristics.
Use only in a private test world with a solid block stack selected.
"""
from __future__ import annotations

from dataclasses import dataclass
import threading
import time

from . import win_input as inp
from .vision import capture_game_frame, read_f3_coordinates, VisionUnavailable


@dataclass
class PilotConfig:
    hwnd: int
    cycles: int = 1
    jump_ms: int = 240
    turn_180_counts: int = 800
    pitch_down_counts: int = 110
    blocks_per_burst: int = 5
    place_interval_ms: int = 65
    sprint: bool = True
    fall_velocity_threshold: float = 5.0
    fall_samples: int = 2
    clutch_duration_ms: int = 700


class ExternalTellyPilot:
    """Calibrated timed cycle with OCR fall monitor and bounded emergency clutch."""

    def __init__(self, config: PilotConfig, callback=None):
        self.cfg = config
        self.callback = callback or (lambda message: None)
        self.stop_event = threading.Event()
        self.thread = None
        self.running = False
        self._previous_y = None
        self._previous_t = None
        self._fall_samples = 0
        self._clutch_used = False

    def _status(self, message):
        self.callback(message)

    def _guard(self):
        if self.stop_event.is_set():
            return False
        if not inp.user32.IsWindow(self.cfg.hwnd) or not inp.user32.IsWindowVisible(self.cfg.hwnd):
            self.stop_event.set()
            self._status("STOPPED: Minecraft window disappeared.")
            return False
        if inp.user32.GetForegroundWindow() != self.cfg.hwnd:
            self.stop_event.set()
            self._status("EMERGENCY STOP: Minecraft lost focus.")
            return False
        return True

    def _wait(self, milliseconds, monitor_fall=True):
        end = time.perf_counter() + max(0, milliseconds) / 1000.0
        next_sample = 0.0
        while time.perf_counter() < end and self._guard():
            now = time.perf_counter()
            if monitor_fall and now >= next_sample:
                next_sample = now + 0.14
                if self._sample_fall():
                    self._emergency_clutch()
                    return False
            self.stop_event.wait(min(0.015, max(0.0, end - time.perf_counter())))
        return self._guard()

    def _sample_fall(self):
        try:
            frame = capture_game_frame(self.cfg.hwnd)
            pos = read_f3_coordinates(frame)
        except Exception as exc:
            # Never continue moving without a functioning fall monitor.
            self.stop_event.set()
            self._status(f"F3 OCR lost; stopping automation: {exc}")
            return False
        now = time.perf_counter()
        if self._previous_y is not None and self._previous_t is not None:
            dt = max(0.01, now - self._previous_t)
            velocity = (pos["y"] - self._previous_y) / dt
            if velocity <= -abs(self.cfg.fall_velocity_threshold):
                self._fall_samples += 1
            else:
                self._fall_samples = 0
        self._previous_y, self._previous_t = pos["y"], now
        return self._fall_samples >= max(2, self.cfg.fall_samples)

    def _emergency_clutch(self):
        if self._clutch_used or self.stop_event.is_set():
            self.stop_event.set()
            return
        self._clutch_used = True
        self._status("FALL DETECTED: attempting one bounded block-clutch; verify solid blocks are selected.")
        inp.release_all()
        try:
            # The player must have a solid block selected and a calibrated downward
            # pitch. This is an emergency attempt, not a guaranteed save.
            inp.mouse_move_relative(0, self.cfg.pitch_down_counts)
            deadline = time.perf_counter() + self.cfg.clutch_duration_ms / 1000.0
            clicks = 0
            while time.perf_counter() < deadline and clicks < 12 and self._guard():
                inp.right_click()
                clicks += 1
                self.stop_event.wait(0.055)
        except Exception as exc:
            self._status(f"Clutch input failed: {exc}")
        finally:
            inp.release_all()
            self.stop_event.set()
            self._status("CLUTCH FINISHED: automation stopped; check whether the player survived.")

    def start(self):
        if self.running:
            return False
        self.stop_event.clear()
        self._previous_y = self._previous_t = None
        self._fall_samples = 0
        self._clutch_used = False
        self.running = True
        self.thread = threading.Thread(target=self._run, daemon=True, name="ExternalTellyAutopilot")
        self.thread.start()
        return True

    def stop(self):
        self.stop_event.set()
        inp.release_all()

    def _run(self):
        cfg = self.cfg
        try:
            self._status("AUTOPILOT: starting calibrated sprint-jump.")
            for cycle in range(max(1, min(20, cfg.cycles))):
                if not self._guard():
                    break
                self._status(f"Cycle {cycle + 1}/{cfg.cycles}: sprint-jump.")
                inp.key_down(inp.VK_W)
                if cfg.sprint:
                    inp.key_down(inp.VK_CTRL)
                inp.key_down(inp.VK_SPACE)
                if not self._wait(cfg.jump_ms):
                    break
                inp.key_up(inp.VK_SPACE)
                inp.key_up(inp.VK_W)
                inp.key_up(inp.VK_CTRL)
                self._status("Turning 180 degrees.")
                inp.mouse_move_relative(cfg.turn_180_counts, 0)
                if not self._wait(90):
                    break
                self._status("Aiming down and placing calibrated burst.")
                inp.key_down(inp.VK_S)
                inp.mouse_move_relative(0, cfg.pitch_down_counts)
                for _ in range(max(1, min(12, cfg.blocks_per_burst))):
                    if not self._guard():
                        break
                    inp.right_click()
                    if not self._wait(cfg.place_interval_ms):
                        break
                inp.key_up(inp.VK_S)
                if self.stop_event.is_set():
                    break
                # Restore the original pitch before restoring yaw.
                inp.mouse_move_relative(0, -cfg.pitch_down_counts)
                self._status("Returning camera to forward direction.")
                inp.mouse_move_relative(-cfg.turn_180_counts, 0)
                if not self._wait(180):
                    break
            if not self.stop_event.is_set():
                self._status("Timed cycles complete. Placement and landing must be checked in-game.")
        except Exception as exc:
            self._status(f"AUTOPILOT ERROR: {exc}")
        finally:
            inp.release_all()
            self.running = False
            if self.stop_event.is_set() and not self._clutch_used:
                self._status("AUTOPILOT STOPPED; all held inputs released.")
