"""External Windows Telly controller with calibrated camera phases and landing guard.

This is desktop input automation, not an in-process Minecraft client. It uses
F3 OCR as an imperfect motion signal; it cannot guarantee block placement,
landing, or clutch success. Test only in a private world on a large platform.
"""
from __future__ import annotations

from dataclasses import dataclass
import threading
import time

from . import win_input as inp
from .vision import capture_game_frame, read_f3_coordinates, estimate_vertical_velocity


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
    landing_timeout_ms: int = 2600
    landing_stable_samples: int = 5
    landing_velocity_limit: float = 0.65
    landing_position_tolerance: float = 0.08
    camera_smooth_steps: int = 16
    camera_move_duration_ms: int = 240

    def __post_init__(self):
        """Reject unsafe or nonsensical timing/input values before any key is sent."""
        integer_ranges = {
            "hwnd": (1, 2**63 - 1),
            "cycles": (1, 20),
            "jump_ms": (100, 600),
            "turn_180_counts": (100, 3000),
            "pitch_down_counts": (0, 500),
            "blocks_per_burst": (1, 12),
            "place_interval_ms": (30, 250),
            "fall_samples": (2, 12),
            "clutch_duration_ms": (150, 5000),
            "landing_timeout_ms": (800, 10000),
            "landing_stable_samples": (3, 12),
            "camera_smooth_steps": (4, 40),
            "camera_move_duration_ms": (80, 1200),
        }
        for name, (minimum, maximum) in integer_ranges.items():
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, int):
                raise ValueError(f"{name} must be an integer")
            if not minimum <= value <= maximum:
                raise ValueError(f"{name} must be between {minimum} and {maximum}")
        if not isinstance(self.sprint, bool):
            raise ValueError("sprint must be a boolean")
        import math
        positive_floats = {
            "fall_velocity_threshold": (0.1, 100.0),
            "landing_velocity_limit": (0.01, 5.0),
            "landing_position_tolerance": (0.001, 0.5),
        }
        for name, (minimum, maximum) in positive_floats.items():
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise ValueError(f"{name} must be a finite number")
            if not math.isfinite(value) or not minimum <= value <= maximum:
                raise ValueError(f"{name} must be between {minimum} and {maximum}")


class ExternalTellyPilot:
    """Runs bounded jump/turn/aim/place/return phases and verifies a stable landing trend."""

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
        self._last_velocity = None
        self._saw_descent = False
        self.phase = "stopped"

    def _status(self, message):
        self.callback(message)

    def _set_phase(self, phase, message):
        self.phase = phase
        self._status(message)

    def _guard(self):
        """Fail closed and release held inputs as soon as the game is unavailable."""
        if self.stop_event.is_set():
            return False
        if not inp.user32.IsWindow(self.cfg.hwnd) or not inp.user32.IsWindowVisible(self.cfg.hwnd):
            self.stop_event.set()
            inp.release_all()
            self._status("STOPPED: Minecraft window disappeared; held inputs released.")
            return False
        if inp.user32.GetForegroundWindow() != self.cfg.hwnd:
            self.stop_event.set()
            inp.release_all()
            self._status("EMERGENCY STOP: Minecraft lost focus; held inputs released.")
            return False
        return True

    def _move_camera_smooth(self, dx, dy=0):
        """Move the camera along a deterministic eased path for smoother control.

        This is a comfort/precision profile, not anti-cheat concealment. It uses
        fixed timing and fixed interpolation; it does not add random humanization.
        """
        steps = self.cfg.camera_smooth_steps
        duration = self.cfg.camera_move_duration_ms / 1000.0
        sent_x = sent_y = 0
        started = time.perf_counter()
        for index in range(1, steps + 1):
            if not self._guard():
                return False
            t = index / steps
            eased = t * t * (3.0 - 2.0 * t)
            target_x = round(dx * eased)
            target_y = round(dy * eased)
            step_x, step_y = target_x - sent_x, target_y - sent_y
            if step_x or step_y:
                inp.mouse_move_relative(step_x, step_y)
                sent_x, sent_y = target_x, target_y
            remaining = started + duration * t - time.perf_counter()
            if remaining > 0 and self.stop_event.wait(remaining):
                inp.release_all()
                return False
        return self._guard()

    def _sample_fall(self):
        """Return True only after repeated fast downward F3-coordinate samples."""
        try:
            frame = capture_game_frame(self.cfg.hwnd)
            pos = read_f3_coordinates(frame)
            y = float(pos["y"])
        except Exception as exc:
            self.stop_event.set()
            self._status(f"F3 OCR lost; stopping automation: {exc}")
            return False
        now = time.perf_counter()
        if self._previous_y is not None and self._previous_t is not None:
            dt = now - self._previous_t
            velocity = estimate_vertical_velocity(self._previous_y, y, dt)
            if velocity is None:
                # OCR may skip frames or misread a digit. Never interpret an
                # invalid jump as a fall or landing; require a fresh baseline.
                self._fall_samples = 0
                self._last_velocity = None
            else:
                self._last_velocity = velocity
                if velocity <= -abs(self.cfg.fall_velocity_threshold):
                    self._fall_samples += 1
                    self._saw_descent = True
                else:
                    self._fall_samples = 0
                    if velocity < -1.0:
                        self._saw_descent = True
        self._previous_y, self._previous_t = y, now
        return self._fall_samples >= max(2, self.cfg.fall_samples)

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
                if self.stop_event.is_set():
                    return False
            self.stop_event.wait(min(0.015, max(0.0, end - time.perf_counter())))
        return self._guard()

    def _wait_for_landing(self):
        """Require descent followed by several near-stationary F3 samples.

        A quiet jump apex is not accepted as a landing: downward motion must
        have been observed first. If the window expires, the caller stops or
        attempts the one-shot clutch rather than starting another cycle.
        """
        self._set_phase("landing_check", "Checking for descent and a stable landing; next cycle is locked.")
        self._saw_descent = False
        # Do not let stale motion samples from the previous movement phase
        # count as descent or trigger a clutch in this landing-check window.
        # The gate must establish its own fresh sequence of F3 observations.
        self._previous_y = None
        self._previous_t = None
        self._last_velocity = None
        self._fall_samples = 0
        stable_samples = []
        required_stable = max(3, self.cfg.landing_stable_samples)
        deadline = time.perf_counter() + max(0.8, self.cfg.landing_timeout_ms / 1000.0)
        next_sample = 0.0
        while time.perf_counter() < deadline and self._guard():
            now = time.perf_counter()
            if now >= next_sample:
                next_sample = now + 0.13
                if self._sample_fall():
                    self._emergency_clutch()
                    return False
                if self.stop_event.is_set():
                    return False
                velocity = self._last_velocity
                if velocity is not None and velocity < -1.0:
                    self._saw_descent = True
                if (self._saw_descent and velocity is not None
                        and abs(velocity) <= abs(self.cfg.landing_velocity_limit)
                        and self._previous_y is not None):
                    stable_samples.append((now, self._previous_y))
                    if len(stable_samples) > required_stable:
                        stable_samples.pop(0)
                    stable_duration = (stable_samples[-1][0] - stable_samples[0][0]
                                       if len(stable_samples) >= required_stable else 0.0)
                    stable_positions = [sample[1] for sample in stable_samples]
                    if (len(stable_samples) >= required_stable
                            and stable_duration >= 0.45
                            and max(stable_positions) - min(stable_positions)
                            <= abs(self.cfg.landing_position_tolerance)):
                        self._set_phase("landed", "Stable descent-to-position trend detected; next cycle may begin.")
                        return True
                else:
                    stable_samples.clear()
            self.stop_event.wait(0.02)
        if not self.stop_event.is_set():
            if self._saw_descent and (self._last_velocity is None or self._last_velocity < -1.0):
                self._status("Landing not confirmed and descent continues: attempting one emergency clutch.")
                self._emergency_clutch()
            else:
                self.stop_event.set()
                self._status("Landing not confirmed: stopping without starting another cycle.")
        return False

    def _emergency_clutch(self):
        if self._clutch_used or self.stop_event.is_set():
            self.stop_event.set()
            return
        self._clutch_used = True
        self._set_phase("clutch", "FALL DETECTED: one bounded downward-aim block-clutch attempt.")
        inp.release_all()
        try:
            if not self._guard():
                return
            inp.mouse_move_relative(0, max(0, self.cfg.pitch_down_counts))
            deadline = time.perf_counter() + max(150, self.cfg.clutch_duration_ms) / 1000.0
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
            self._status("CLUTCH ATTEMPT FINISHED: automation stopped; survival is not verified.")

    def start(self):
        if self.running:
            return False
        self.stop_event.clear()
        self._previous_y = self._previous_t = None
        self._last_velocity = None
        self._fall_samples = 0
        self._saw_descent = False
        self._clutch_used = False
        self.phase = "starting"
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
            for cycle in range(max(1, min(20, cfg.cycles))):
                if not self._guard():
                    break
                self._set_phase("jump", f"Cycle {cycle + 1}/{cfg.cycles}: sprint-jump.")
                inp.key_down(inp.VK_W)
                if cfg.sprint:
                    inp.key_down(inp.VK_CTRL)
                inp.key_down(inp.VK_SPACE)
                if not self._wait(cfg.jump_ms):
                    break
                inp.key_up(inp.VK_SPACE)
                inp.key_up(inp.VK_W)
                if cfg.sprint:
                    inp.key_up(inp.VK_CTRL)

                self._set_phase("camera_turn", "Camera: calibrated 180-degree turn.")
                if not self._move_camera_smooth(cfg.turn_180_counts, 0):
                    break
                if not self._wait(100):
                    break

                self._set_phase("aim_and_place", "Camera: calibrated downward aim; placing bounded block burst.")
                inp.key_down(inp.VK_S)
                if cfg.pitch_down_counts:
                    if not self._move_camera_smooth(0, cfg.pitch_down_counts):
                        break
                for _ in range(max(1, min(12, cfg.blocks_per_burst))):
                    if not self._guard():
                        break
                    inp.right_click()
                    if not self._wait(cfg.place_interval_ms):
                        break
                inp.key_up(inp.VK_S)
                if self.stop_event.is_set():
                    break

                self._set_phase("camera_restore", "Restoring camera pitch and forward yaw.")
                if cfg.pitch_down_counts:
                    if not self._move_camera_smooth(0, -cfg.pitch_down_counts):
                        break
                if not self._move_camera_smooth(-cfg.turn_180_counts, 0):
                    break
                if not self._wait(160):
                    break

                if not self._wait_for_landing():
                    break

            if not self.stop_event.is_set():
                self._set_phase("complete", "Cycles finished with stable F3 landing checks. Verify every block in-game.")
        except Exception as exc:
            self.stop_event.set()
            self._status(f"AUTOPILOT ERROR: {exc}")
        finally:
            inp.release_all()
            self.running = False
            if self.stop_event.is_set() and not self._clutch_used and self.phase != "complete":
                self._status("AUTOPILOT STOPPED; all held inputs released.")
