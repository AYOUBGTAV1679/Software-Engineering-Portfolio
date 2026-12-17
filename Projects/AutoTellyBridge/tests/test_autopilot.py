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
    pilot = ExternalTellyPilot(PilotConfig(hwnd=1, landing_stable_samples=5))
    samples = iter([
        (-2.0, 70.0), (-1.4, 69.7), (-0.2, 69.5),
        (0.1, 69.5), (-0.1, 69.5), (0.0, 69.5), (0.05, 69.5),
    ])
    monkeypatch.setattr(pilot, "_guard", lambda: True)
    def sample():
        pilot._last_velocity, pilot._previous_y = next(samples)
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
    clock = [0.0]
    def advance_clock():
        clock[0] += 0.14
        return clock[0]
    monkeypatch.setattr("core.autopilot.time.perf_counter", advance_clock)
    assert pilot._wait_for_landing() is False
    assert pilot.stop_event.is_set()



def test_emergency_clutch_is_bounded_and_releases_all_inputs(monkeypatch):
    from core import autopilot

    pilot = ExternalTellyPilot(PilotConfig(hwnd=1, clutch_duration_ms=200))
    monkeypatch.setattr(pilot, "_guard", lambda: True)
    clicks = []
    releases = []
    monkeypatch.setattr(autopilot.inp, "release_all", lambda: releases.append(True))
    monkeypatch.setattr(autopilot.inp, "mouse_move_relative", lambda *_args: None)
    monkeypatch.setattr(autopilot.inp, "right_click", lambda: clicks.append(True))
    monkeypatch.setattr(pilot.stop_event, "wait", lambda _seconds: None)
    clock = [0.0]

    def advance_clock():
        clock[0] += 0.05
        return clock[0]

    monkeypatch.setattr("core.autopilot.time.perf_counter", advance_clock)
    pilot._emergency_clutch()

    assert 1 <= len(clicks) <= 12
    assert pilot._clutch_used is True
    assert pilot.stop_event.is_set()
    assert len(releases) == 2


def test_emergency_clutch_cannot_be_repeated(monkeypatch):
    from core import autopilot

    pilot = ExternalTellyPilot(PilotConfig(hwnd=1))
    pilot._clutch_used = True
    clicks = []
    monkeypatch.setattr(autopilot.inp, "right_click", lambda: clicks.append(True))

    pilot._emergency_clutch()

    assert clicks == []
    assert pilot.stop_event.is_set()



def test_landing_guard_rejects_slow_vertical_drift(monkeypatch):
    pilot = ExternalTellyPilot(PilotConfig(
        hwnd=1, landing_stable_samples=4, landing_timeout_ms=800,
        landing_position_tolerance=0.08))
    count = [0]
    y = [70.0]
    monkeypatch.setattr(pilot, "_guard", lambda: True)

    def sample():
        count[0] += 1
        pilot._last_velocity = -2.0 if count[0] == 1 else (-1.4 if count[0] == 2 else -0.3)
        y[0] -= 0.04
        pilot._previous_y = y[0]
        return False

    monkeypatch.setattr(pilot, "_sample_fall", sample)
    monkeypatch.setattr(pilot.stop_event, "wait", lambda _seconds: None)
    clock = [0.0]
    def advance_clock():
        clock[0] += 0.01
        return clock[0]
    monkeypatch.setattr("core.autopilot.time.perf_counter", advance_clock)
    assert pilot._wait_for_landing() is False
    assert pilot.stop_event.is_set()


def test_landing_guard_uses_fresh_local_monitor_state(monkeypatch):
    pilot = ExternalTellyPilot(PilotConfig(hwnd=1, landing_timeout_ms=800))
    pilot._previous_y = 64.0
    pilot._previous_t = 12.0
    pilot._last_velocity = -9.0
    pilot._fall_samples = 3
    monkeypatch.setattr(pilot, "_guard", lambda: not pilot.stop_event.is_set())
    observed = []

    def read(_frame):
        observed.append((pilot._previous_y, pilot._previous_t,
                         pilot._last_velocity, pilot._fall_samples))
        pilot.stop_event.set()
        return {"y": 64.0}

    monkeypatch.setattr("core.autopilot.capture_game_frame", lambda hwnd: object())
    monkeypatch.setattr("core.autopilot.read_f3_coordinates", read)
    clock = [0.0]
    def advance_clock():
        clock[0] += 0.13
        return clock[0]
    monkeypatch.setattr("core.autopilot.time.perf_counter", advance_clock)

    assert pilot._wait_for_landing() is False
    assert observed == [(64.0, 12.0, -9.0, 3)]


def test_emergency_clutch_is_one_bounded_interaction_and_releases_inputs(monkeypatch):
    from core import autopilot

    pilot = ExternalTellyPilot(PilotConfig(hwnd=1, clutch_duration_ms=200))
    monkeypatch.setattr(pilot, "_guard", lambda: True)
    clicks = []
    releases = []
    monkeypatch.setattr(autopilot.inp, "release_all", lambda: releases.append(True))
    monkeypatch.setattr(autopilot.inp, "mouse_move_relative", lambda *_args: None)
    monkeypatch.setattr(autopilot.inp, "right_click", lambda: clicks.append(True))
    monkeypatch.setattr(pilot.stop_event, "wait", lambda _seconds: None)

    pilot._emergency_clutch()

    assert len(clicks) == 1
    assert pilot._clutch_used is True
    assert pilot.stop_event.is_set()
    assert len(releases) == 2


def test_emergency_clutch_cannot_be_repeated(monkeypatch):
    from core import autopilot

    pilot = ExternalTellyPilot(PilotConfig(hwnd=1))
    pilot._clutch_used = True
    clicks = []
    monkeypatch.setattr(autopilot.inp, "right_click", lambda: clicks.append(True))

    pilot._emergency_clutch()

    assert clicks == []
    assert pilot.stop_event.is_set()


def test_pilot_config_rejects_out_of_range_input_values():
    import pytest

    with pytest.raises(ValueError, match="jump_ms"):
        PilotConfig(hwnd=1, jump_ms=5000)
    with pytest.raises(ValueError, match="blocks_per_burst"):
        PilotConfig(hwnd=1, blocks_per_burst=0)
    with pytest.raises(ValueError, match="turn_180_counts"):
        PilotConfig(hwnd=1, turn_180_counts=-1)


def test_pilot_config_rejects_non_finite_landing_thresholds():
    import math
    import pytest

    with pytest.raises(ValueError, match="landing_position_tolerance"):
        PilotConfig(hwnd=1, landing_position_tolerance=math.nan)
    with pytest.raises(ValueError, match="landing_velocity_limit"):
        PilotConfig(hwnd=1, landing_velocity_limit=math.inf)


def test_pilot_config_rejects_boolean_integer_values():
    import pytest

    with pytest.raises(ValueError, match="cycles"):
        PilotConfig(hwnd=1, cycles=True)

def test_guard_releases_held_inputs_immediately_when_focus_is_lost(monkeypatch):
    from core import autopilot

    pilot = ExternalTellyPilot(PilotConfig(hwnd=123))
    released = []
    monkeypatch.setattr(autopilot.inp.user32, "IsWindow", lambda _hwnd: True)
    monkeypatch.setattr(autopilot.inp.user32, "IsWindowVisible", lambda _hwnd: True)
    monkeypatch.setattr(autopilot.inp.user32, "GetForegroundWindow", lambda: 456)
    monkeypatch.setattr(autopilot.inp, "release_all", lambda: released.append(True))

    assert pilot._guard() is False
    assert pilot.stop_event.is_set()
    assert released == [True]


def test_guard_releases_held_inputs_when_game_window_disappears(monkeypatch):
    from core import autopilot

    pilot = ExternalTellyPilot(PilotConfig(hwnd=123))
    released = []
    monkeypatch.setattr(autopilot.inp.user32, "IsWindow", lambda _hwnd: False)
    monkeypatch.setattr(autopilot.inp, "release_all", lambda: released.append(True))

    assert pilot._guard() is False
    assert pilot.stop_event.is_set()
    assert released == [True]
