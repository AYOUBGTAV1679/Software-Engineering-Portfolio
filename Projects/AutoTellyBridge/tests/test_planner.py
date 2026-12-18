import unittest

from core.planner import GuidedBridgeSession, Phase


class GuidedBridgeSessionTests(unittest.TestCase):
    def test_requires_safe_world_and_direction_calibration(self):
        session = GuidedBridgeSession(3)
        with self.assertRaises(ValueError):
            session.calibrate(forward_key_confirmed=True, safe_world_confirmed=False)
        session.calibrate(forward_key_confirmed=True, safe_world_confirmed=True)
        self.assertEqual(session.phase, Phase.READY)

    def test_requires_edge_confirmation_before_block_confirmation(self):
        session = GuidedBridgeSession(2)
        session.calibrate(forward_key_confirmed=True, safe_world_confirmed=True)
        with self.assertRaises(RuntimeError):
            session.confirm_block_placed(visually_confirmed=True)
        session.begin_edge_check()
        session.confirm_edge(visually_confirmed=True)
        snapshot = session.confirm_block_placed(visually_confirmed=True)
        self.assertEqual(snapshot.confirmed_blocks, 1)
        self.assertEqual(snapshot.remaining_blocks, 1)
        self.assertEqual(snapshot.phase, Phase.READY)

    def test_reaches_complete_only_after_target_count(self):
        session = GuidedBridgeSession(1)
        session.calibrate(forward_key_confirmed=True, safe_world_confirmed=True)
        session.begin_edge_check()
        session.confirm_edge(visually_confirmed=True)
        result = session.confirm_block_placed(visually_confirmed=True)
        self.assertEqual(result.phase, Phase.COMPLETE)
        self.assertEqual(result.remaining_blocks, 0)
        with self.assertRaises(RuntimeError):
            session.begin_edge_check()

    def test_unconfirmed_edge_aborts_session(self):
        session = GuidedBridgeSession(4)
        session.calibrate(forward_key_confirmed=True, safe_world_confirmed=True)
        session.begin_edge_check()
        result = session.confirm_edge(visually_confirmed=False)
        self.assertEqual(result.phase, Phase.ABORTED)
        self.assertEqual(result.confirmed_blocks, 0)

    def test_rejects_invalid_target_length(self):
        for value in (0, 257, True, 2.5):
            with self.subTest(value=value), self.assertRaises(ValueError):
                GuidedBridgeSession(value)

    def test_estimate_telly_plan_uses_user_configurable_segment_and_blocks(self):
        from core.planner import estimate_telly_plan
        result = estimate_telly_plan(12, segment_length=6, blocks_per_turn=3)
        self.assertEqual(result["cycles"], 2)
        self.assertEqual(result["blocks"], 6)

    def test_estimate_rounds_up_partial_final_segment(self):
        from core.planner import estimate_telly_plan
        result = estimate_telly_plan(13, segment_length=6, blocks_per_turn=2)
        self.assertEqual(result["cycles"], 3)
        self.assertEqual(result["blocks"], 6)

    def test_estimate_rejects_invalid_inputs(self):
        from core.planner import estimate_telly_plan
        with self.assertRaises(ValueError):
            estimate_telly_plan(0)


class EdgeAwarePlanningTests(unittest.TestCase):
    def test_missing_stable_edge_estimate_requires_manual_check(self):
        from core.planner import estimate_edge_aware_telly_plan
        result = estimate_edge_aware_telly_plan(20, 6, 3, 5.0, edge_samples=1)
        self.assertEqual(result["recommendation"], "MANUAL_CHECK")
        self.assertIsNone(result["edge_distance_blocks"])

    def test_near_edge_recommends_stop_and_manual_check(self):
        from core.planner import estimate_edge_aware_telly_plan
        result = estimate_edge_aware_telly_plan(20, 6, 3, 1.5, edge_samples=3)
        self.assertEqual(result["recommendation"], "STOP_AND_CHECK")
        self.assertEqual(result["cycles"], 4)

    def test_approaching_edge_recommends_caution(self):
        from core.planner import estimate_edge_aware_telly_plan
        result = estimate_edge_aware_telly_plan(20, 6, 3, 3.5, edge_samples=3)
        self.assertEqual(result["recommendation"], "CAUTION")

    def test_clearance_is_plan_only_not_execution_authorization(self):
        from core.planner import estimate_edge_aware_telly_plan
        result = estimate_edge_aware_telly_plan(20, 6, 3, 8.0, edge_samples=3)
        self.assertEqual(result["recommendation"], "PLAN_ONLY")
        self.assertIn("not permission", result["note"])

    def test_invalid_edge_distance_fails_closed(self):
        from core.planner import estimate_edge_aware_telly_plan
        result = estimate_edge_aware_telly_plan(20, 6, 3, float("nan"), edge_samples=3)
        self.assertEqual(result["recommendation"], "MANUAL_CHECK")


if __name__ == "__main__":
    unittest.main()
