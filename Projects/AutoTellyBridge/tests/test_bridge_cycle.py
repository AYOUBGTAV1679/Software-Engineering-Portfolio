from core.bridge_cycle import BridgeCycle, Stage


def test_runup_takeoff_and_bridge_takeoff_follow_source_tick_transitions():
    cycle = BridgeCycle()
    assert cycle.tick(grounded=True, vertical_velocity=0).stage is Stage.RUN_UP
    out = cycle.tick(grounded=True, vertical_velocity=0)
    assert out.stage is Stage.RUN_UP_TAKEOFF and out.jump
    out = cycle.tick(grounded=False, vertical_velocity=0.12)
    assert out.stage is Stage.RUN_UP_FLIGHT and not out.jump
    out = cycle.tick(grounded=True, vertical_velocity=0)
    assert out.stage is Stage.BRIDGE_TAKEOFF and out.jump
    out = cycle.tick(grounded=False, vertical_velocity=0.2)
    assert out.stage is Stage.BRIDGE_FLIGHT


def test_invalid_takeoff_transition_stops_cycle():
    cycle = BridgeCycle()
    cycle.tick(grounded=True, vertical_velocity=0)
    cycle.tick(grounded=True, vertical_velocity=0)
    out = cycle.tick(grounded=True, vertical_velocity=0)
    assert out.stage is Stage.STOPPED
    assert not out.jump and not out.moving


def test_placement_landing_and_rebound():
    cycle = BridgeCycle()
    cycle.approach_ledge()
    cycle.tick(grounded=True, vertical_velocity=0)
    cycle.tick(grounded=False, vertical_velocity=0.2)
    assert cycle.stage is Stage.BRIDGE_FLIGHT
    cycle.begin_placement()
    assert cycle.output().backward
    cycle.tick(grounded=False, vertical_velocity=-0.1, placed_below=True)
    assert cycle.stage is Stage.LANDING
    out = cycle.tick(
        grounded=True, vertical_velocity=0, standing_on_placement=True
    )
    assert out.stage is Stage.BRIDGE_TAKEOFF
    assert out.jump and out.rebound


def test_below_bridge_stops_placement_or_flight():
    cycle = BridgeCycle()
    cycle.approach_ledge()
    cycle.tick(grounded=True, vertical_velocity=0)
    cycle.tick(grounded=False, vertical_velocity=0.2)
    cycle.begin_placement()
    out = cycle.tick(
        grounded=False, vertical_velocity=-0.2, below_bridge=True
    )
    assert out.stage is Stage.STOPPED


def test_release_eligibility_matches_source_stages():
    cycle = BridgeCycle()
    assert not cycle.can_finish_on_release()
    cycle.approach_ledge()
    cycle.tick(grounded=True, vertical_velocity=0)
    cycle.tick(grounded=False, vertical_velocity=0.2)
    assert cycle.can_finish_on_release()
    cycle.begin_placement()
    assert cycle.can_finish_on_release()
    cycle.stop()
    assert not cycle.can_finish_on_release()


def test_reset_clears_jump_and_rebound_flags():
    cycle = BridgeCycle()
    cycle.approach_ledge()
    cycle.tick(grounded=True, vertical_velocity=0)
    assert cycle.output().jump
    out = cycle.reset()
    assert out.stage is Stage.IDLE
    assert not out.jump and not out.rebound
