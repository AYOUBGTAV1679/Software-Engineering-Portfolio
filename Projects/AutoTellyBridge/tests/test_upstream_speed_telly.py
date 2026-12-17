import random
import unittest

from core.upstream_speed_telly import (
    BridgeCycle, BridgeStage, ClickCadence, SpeedPitch, TurnKeys,
    SAMPLES_PER_TICK,
)


class BridgeCyclePortTests(unittest.TestCase):
    def test_runup_and_takeoff_sequence(self):
        c = BridgeCycle()
        c.tick(True, 0, False, False, False)
        self.assertEqual(c.stage, BridgeStage.RUN_UP)
        c.tick(True, 0, False, False, False)
        self.assertTrue(c.jump)
        self.assertEqual(c.stage, BridgeStage.RUN_UP_TAKEOFF)
        c.tick(False, 0.3, False, False, False)
        self.assertEqual(c.stage, BridgeStage.RUN_UP_FLIGHT)
        c.tick(True, 0, False, False, False)
        self.assertTrue(c.jump)
        self.assertEqual(c.stage, BridgeStage.BRIDGE_TAKEOFF)

    def test_placement_support_and_rebound(self):
        c = BridgeCycle()
        c.approach_ledge()
        c.stage = BridgeStage.BRIDGE_FLIGHT
        c.begin_placement()
        self.assertTrue(c.backward)
        c.tick(False, -0.1, True, False, False)
        self.assertEqual(c.stage, BridgeStage.LANDING)
        c.tick(True, 0, False, True, False)
        self.assertTrue(c.jump)
        self.assertEqual(c.stage, BridgeStage.BRIDGE_TAKEOFF)
        self.assertFalse(c.can_finish_on_release())

    def test_failed_landing_stops(self):
        c = BridgeCycle()
        c.stage = BridgeStage.LANDING
        c.tick(True, 0, False, False, False)
        self.assertEqual(c.stage, BridgeStage.STOPPED)
        self.assertFalse(c.moving)

    def test_below_bridge_stops_during_landing(self):
        c = BridgeCycle()
        c.stage = BridgeStage.PLACING
        c.tick(False, -1, False, False, True)
        self.assertEqual(c.stage, BridgeStage.STOPPED)


class SpeedPitchPortTests(unittest.TestCase):
    def test_lift_is_monotonic_and_reaches_target(self):
        p = SpeedPitch()
        p.lift(0, 100, 20, 80)
        values = [p.at(x) for x in (0, 25, 50, 75, 100)]
        self.assertEqual(values[0], 20)
        self.assertEqual(values[-1], 80)
        self.assertEqual(values, sorted(values))

    def test_approach_holds_exact_target_after_contact(self):
        p = SpeedPitch()
        p.approach(0, 100, 10, 70, .1)
        self.assertEqual(p.at(100), 70)
        self.assertEqual(p.at(120), 70)
        self.assertTrue(p.finished(100))


class TurnKeysPortTests(unittest.TestCase):
    def test_turn_sector_mapping(self):
        k = TurnKeys(random.Random(1))
        k.begin(0, True, 0)
        k.update(10000, 30)
        self.assertEqual(k.sector, 1)
        self.assertTrue(k.forward)
        self.assertFalse(k.back)
        k.update(20000, 80)
        self.assertEqual(k.sector, 2)
        self.assertTrue(k.right)

    def test_reverse_turn_moves_sector_back(self):
        k = TurnKeys(random.Random(1))
        k.begin(0, True, 135)
        self.assertEqual(k.sector, 3)
        k.begin(100, False, 135)
        k.update(10000, 90)
        self.assertEqual(k.sector, 2)


class ClickCadencePortTests(unittest.TestCase):
    def test_fixed_contacts_per_tick(self):
        c = ClickCadence(random.Random(0))
        c.start(100, contacts_per_tick=4)
        self.assertEqual(SAMPLES_PER_TICK, 400)
        self.assertEqual([c.contact(i) for i in range(4)], [100, 200, 300, 400])

    def test_shift_preserves_intervals(self):
        c = ClickCadence(random.Random(0))
        c.start(100, contacts_per_tick=4)
        before = [c.contact(i) for i in range(5)]
        c.shift(50)
        after = [c.contact(i) for i in range(5)]
        self.assertEqual([b - a for a, b in zip(before, after)], [50] * 5)

    def test_contacts_through_consumes_due_contacts(self):
        c = ClickCadence(random.Random(0))
        c.start(100, contacts_per_tick=4)
        self.assertEqual(c.contacts_through(300), 3)
        self.assertEqual(c.next_contact, 400)


if __name__ == "__main__":
    unittest.main()
