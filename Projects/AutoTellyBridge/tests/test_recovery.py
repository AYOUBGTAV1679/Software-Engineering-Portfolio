import pytest

from core.recovery import RecoveryMonitor


def test_recovery_requires_descent_before_landing():
    monitor = RecoveryMonitor(stable_samples=3, stable_duration=0.1)
    observations = [monitor.observe(64.0, 0.0),
                    monitor.observe(64.0, 0.1),
                    monitor.observe(64.0, 0.2),
                    monitor.observe(64.0, 0.3)]
    assert not any(item.landed_trend for item in observations)


def test_recovery_detects_repeated_fast_descent():
    monitor = RecoveryMonitor(fall_threshold=5.0)
    monitor.observe(70.0, 0.0)
    first = monitor.observe(69.0, 0.1)
    second = monitor.observe(68.0, 0.2)
    assert not first.fall_detected
    assert second.fall_detected
    assert second.state == "fall_detected"


def test_recovery_confirms_only_stable_post_descent_trend():
    monitor = RecoveryMonitor(stable_samples=3, stable_duration=0.1,
                              landing_velocity_limit=0.65, position_tolerance=0.08)
    monitor.observe(70.0, 0.0)
    monitor.observe(69.0, 0.1)
    monitor.observe(68.0, 0.2)
    monitor.observe(67.0, 0.3)
    monitor.observe(67.0, 0.4)
    monitor.observe(67.0, 0.5)
    result = monitor.observe(67.0, 0.6)
    assert result.landed_trend
    assert result.state == "landed_trend"


def test_recovery_resets_on_bad_timestamp_gap_or_ocr_value():
    monitor = RecoveryMonitor()
    monitor.observe(70.0, 0.0)
    monitor.observe(69.0, 0.1)
    result = monitor.observe(float("nan"), 0.2)
    assert result.state == "unknown"
    assert not result.fall_detected
    monitor.observe(68.0, 1.0)
    result = monitor.observe(67.0, 2.0)
    assert result.state == "sampling"


def test_recovery_rejects_invalid_configuration():
    with pytest.raises(ValueError):
        RecoveryMonitor(stable_samples=2)



def test_invalid_ocr_breaks_previous_descent_evidence():
    monitor = RecoveryMonitor(stable_samples=3, stable_duration=0.1)
    monitor.observe(70.0, 0.0)
    monitor.observe(69.0, 0.1)
    monitor.observe(68.0, 0.2)
    monitor.observe(float("nan"), 0.3)
    # Stationary samples after the OCR failure cannot inherit old descent.
    results = [monitor.observe(68.0, 0.4),
               monitor.observe(68.0, 0.5),
               monitor.observe(68.0, 0.6),
               monitor.observe(68.0, 0.7)]
    assert not any(item.landed_trend for item in results)


def test_stale_sample_gap_breaks_previous_descent_evidence():
    monitor = RecoveryMonitor(stable_samples=3, stable_duration=0.1)
    monitor.observe(70.0, 0.0)
    monitor.observe(69.0, 0.1)
    monitor.observe(68.0, 0.2)
    monitor.observe(68.0, 1.1)  # gap exceeds the accepted sampling window
    results = [monitor.observe(68.0, 1.2),
               monitor.observe(68.0, 1.3),
               monitor.observe(68.0, 1.4)]
    assert not any(item.landed_trend for item in results)


def test_landing_monitor_can_use_descent_seen_in_previous_phase():
    monitor = RecoveryMonitor(stable_samples=3, stable_duration=0.1)
    monitor.note_descent()
    monitor.observe(67.0, 1.0)  # fresh baseline after phase transition
    monitor.observe(67.0, 1.1)
    monitor.observe(67.0, 1.2)
    result = monitor.observe(67.0, 1.3)
    assert result.landed_trend


def test_stale_sample_clears_inherited_descent_evidence():
    monitor = RecoveryMonitor(stable_samples=3, stable_duration=0.1)
    monitor.note_descent()
    monitor.observe(67.0, 1.0)
    monitor.observe(67.0, 2.0)  # stale gap resets descent evidence
    results = [monitor.observe(67.0, 2.1),
               monitor.observe(67.0, 2.2),
               monitor.observe(67.0, 2.3)]
    assert not any(item.landed_trend for item in results)
