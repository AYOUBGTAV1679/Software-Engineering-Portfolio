"""Tests for external autopilot phase and landing guards."""
from core.autopilot import ExternalTellyPilot, PilotConfig


def test_f3_descent_requires_multiple_fast_downward_samples(monkeypatch):
    pilot = ExternalTellyPilot(PilotConfig(hwnd=1, fall_velocity_threshold=5, fall_samples=2))
    readings = iter([{"y": 70.0}, {"y": 69.0}, {"y": 68.0}])
    ticks = iter([1.0, 1.1, 1.2])
    monkeypatch.setattr("core.autopilot.capture_game_frame", lambda hwnd: object())
    monkeypatch.setattr("core.autopilot.read_f3_coordinates", lambda frame: next(readings))
    monkeypatch.setattr("core.autopilot.time.perf_counter", lambda: next(ticks))
    assert pilot._sample_fall() is False
    assert pilot._sample_fall() is False
    assert pilot._sample_fall() is True


def test_f3_monitor_loss_stops_instead_of_continuing(monkeypatch):
    pilot = ExternalTellyPilot(PilotConfig(hwnd=1))
    monkeypatch.setattr("core.autopilot.capture_game_frame", lambda hwnd: object())
    def fail(_frame):
        raise RuntimeError("OCR unavailable")
    monkeypatch.setattr("core.autopilot.read_f3_coordinates", fail)
    assert pilot._sample_fall() is False
    assert pilot.stop_event.is_set()


def test_landing_guard_requires_descent_then_stable_samples(monkeypatch):
    pilot = ExternalTellyPilot(PilotConfig(hwnd=1, landing_stable_samples=4))
    velocities = iter([-2.0, -1.4, -0.2, 0.1, -0.1, 0.0])
    monkeypatch.setattr(pilot, "_guard", lambda: True)
    def sample():
        pilot._last_velocity = next(velocities)
        return False
    monkeypatch.setattr(pilot, "_sample_fall", sample)
    monkeypatch.setattr("core.autopilot.time.sleep", lambda _seconds: None)
    monkeypatch.setattr(pilot.stop_event, "wait", lambda _seconds: None)
    assert pilot._wait_for_landing() is True
    assert pilot.phase == "landed"


def test_landing_guard_does_not_accept_stationary_apex(monkeypatch):
    pilot = ExternalTellyPilot(PilotConfig(hwnd=1, landing_timeout_ms=800))
    monkeypatch.setattr(pilot, "_guard", lambda: True)
    def sample():
        pilot._last_velocity = 0.0
        return False
    monkeypatch.setattr(pilot, "_sample_fall", sample)
    monkeypatch.setattr("core.autopilot.time.sleep", lambda _seconds: None)
    monkeypatch.setattr(pilot.stop_event, "wait", lambda _seconds: None)
    # Force the timeout deterministically.
    ticks = iter([0.0, 0.0, 0.0, 0.0, 2.0])
    monkeypatch.setattr("core.autopilot.time.perf_counter", lambda: next(ticks))
    assert pilot._wait_for_landing() is False
    assert pilot.stop_event.is_set()
