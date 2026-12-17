"""Tests for deterministic smooth camera interpolation."""
from core.autopilot import ExternalTellyPilot, PilotConfig


def test_smooth_camera_motion_reaches_exact_delta_with_eased_steps(monkeypatch):
    from core import autopilot

    pilot = ExternalTellyPilot(PilotConfig(
        hwnd=1, camera_smooth_steps=8, camera_move_duration_ms=80))
    monkeypatch.setattr(pilot, "_guard", lambda: True)
    moves = []
    monkeypatch.setattr(autopilot.inp, "mouse_move_relative",
                        lambda dx, dy=0: moves.append((dx, dy)))
    clock = [0.0]
    def tick():
        clock[0] += 0.02
        return clock[0]
    monkeypatch.setattr(autopilot.time, "perf_counter", tick)
    monkeypatch.setattr(pilot.stop_event, "wait", lambda _seconds: False)

    assert pilot._move_camera_smooth(800, -120) is True
    assert sum(dx for dx, _ in moves) == 800
    assert sum(dy for _, dy in moves) == -120
    assert len(moves) == 8
    cumulative_x = 0
    positions = []
    for dx, _ in moves:
        cumulative_x += dx
        positions.append(cumulative_x)
    assert positions == sorted(positions)
    assert positions[-1] == 800


def test_smooth_camera_motion_stops_when_guard_fails(monkeypatch):
    from core import autopilot

    pilot = ExternalTellyPilot(PilotConfig(hwnd=1, camera_smooth_steps=8))
    checks = [True, True, False]
    monkeypatch.setattr(pilot, "_guard", lambda: checks.pop(0))
    moves = []
    monkeypatch.setattr(autopilot.inp, "mouse_move_relative",
                        lambda dx, dy=0: moves.append((dx, dy)))
    monkeypatch.setattr(autopilot.time, "perf_counter", lambda: 1.0)
    assert pilot._move_camera_smooth(800, 0) is False
    assert len(moves) == 2
