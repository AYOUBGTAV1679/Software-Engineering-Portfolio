"""Tests for the external autopilot's F3 descent monitor."""
from core.autopilot import ExternalTellyPilot, PilotConfig


def test_f3_descent_requires_multiple_fast_downward_samples(monkeypatch):
    pilot = ExternalTellyPilot(PilotConfig(hwnd=1, fall_velocity_threshold=5, fall_samples=2))
    readings = iter([
        {"y": 70.0}, {"y": 69.0}, {"y": 68.0},
    ])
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
