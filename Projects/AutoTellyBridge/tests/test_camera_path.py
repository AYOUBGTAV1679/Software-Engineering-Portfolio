import pytest

from core.camera_path import CameraPath


def test_camera_path_emits_exact_requested_yaw_and_pitch():
    path = CameraPath(800, -110, ticks=24, phase="turn")
    steps = path.drain()
    assert len(steps) == 24
    assert sum(step.dx for step in steps) == 800
    assert sum(step.dy for step in steps) == -110
    assert [step.tick for step in steps] == list(range(1, 25))
    assert all(step.phase == "turn" for step in steps)


def test_camera_path_is_deterministic_and_exhausts_once():
    first = CameraPath(-800, 0, ticks=20, phase="restore").drain()
    second = CameraPath(-800, 0, ticks=20, phase="restore").drain()
    assert first == second
    path = CameraPath(100, 20, ticks=2)
    assert len(path.drain()) == 2
    assert path.next_tick() is None


@pytest.mark.parametrize("args", [
    (True, 0, 20, "turn"), (3001, 0, 20, "turn"),
    (0, 601, 20, "pitch"), (0, 0, 1, "turn"),
    (0, 0, 20, "unknown"), (0, 0, 241, "turn"),
])
def test_camera_path_rejects_invalid_configuration(args):
    with pytest.raises(ValueError):
        CameraPath(*args)
