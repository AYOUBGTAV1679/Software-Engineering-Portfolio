import math

import pytest

from core.camera_motion import relative_steps, smoothstep5


def test_smoothstep5_is_clamped_and_has_exact_endpoints():
    assert smoothstep5(-1.0) == 0.0
    assert smoothstep5(0.0) == 0.0
    assert smoothstep5(1.0) == 1.0
    assert smoothstep5(2.0) == 1.0


def test_smoothstep5_is_monotonic_and_finite():
    values = [smoothstep5(i / 100) for i in range(101)]
    assert all(math.isfinite(value) for value in values)
    assert values == sorted(values)


def test_smoothstep5_rejects_non_finite_values():
    with pytest.raises(ValueError):
        smoothstep5(float("nan"))
    with pytest.raises(ValueError):
        smoothstep5(float("inf"))


@pytest.mark.parametrize("dx,dy,steps", [(800, 110, 16), (-800, -110, 16), (0, 50, 7)])
def test_relative_steps_sum_exactly_to_requested_motion(dx, dy, steps):
    result = list(relative_steps(dx, dy, steps))
    assert len(result) == steps
    assert sum(x for x, _ in result) == dx
    assert sum(y for _, y in result) == dy


def test_relative_steps_rejects_invalid_step_count():
    with pytest.raises(ValueError):
        list(relative_steps(100, 0, 0))
    with pytest.raises(ValueError):
        list(relative_steps(100, 0, 241))


from core.camera_motion import comfort_profile


def test_camera_comfort_profiles_are_deterministic_and_ordered():
    assert comfort_profile("responsive") == (12, 160)
    assert comfort_profile("balanced") == (16, 240)
    assert comfort_profile("gentle") == (24, 420)
    assert (12, 160)[0] < (16, 240)[0] < (24, 420)[0]
    assert (12, 160)[1] < (16, 240)[1] < (24, 420)[1]


def test_camera_comfort_profile_rejects_unknown_names():
    with pytest.raises(ValueError):
        comfort_profile("stealth")


from core.camera_motion import camera_progress


@pytest.mark.parametrize("curve", ["smooth", "turn", "pitch"])
def test_camera_curves_are_monotonic_with_exact_endpoints(curve):
    values = [camera_progress(i / 100, curve=curve, bias=0.08) for i in range(101)]
    assert values[0] == 0.0
    assert values[-1] == 1.0
    assert values == sorted(values)


def test_turn_and_pitch_curves_are_deterministic_and_distinct():
    turn = [camera_progress(i / 20, "turn", -0.06) for i in range(21)]
    pitch = [camera_progress(i / 20, "pitch", 0.04) for i in range(21)]
    assert turn != pitch
    assert turn == [camera_progress(i / 20, "turn", -0.06) for i in range(21)]


def test_camera_progress_rejects_invalid_bias_and_curve():
    with pytest.raises(ValueError):
        camera_progress(0.5, "turn", 0.2)
    with pytest.raises(ValueError):
        camera_progress(0.5, "unknown", 0.0)


def test_relative_steps_preserve_total_for_turn_and_pitch_curves():
    for curve, bias in [("turn", -0.06), ("pitch", 0.04)]:
        result = list(relative_steps(800, 110, 24, curve, bias))
        assert sum(x for x, _ in result) == 800
        assert sum(y for _, y in result) == 110
