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
