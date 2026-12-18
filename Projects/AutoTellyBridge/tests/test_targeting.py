import unittest
from core.targeting import (
    parse_targeted_block, distance_to_target, PlacementEvidenceTracker,
    TargetPlacementVerifier,
)

class TargetingTests(unittest.TestCase):
    def test_parse_targeted_block(self):
        got = parse_targeted_block("Targeted Block: 12, 64, -9 minecraft:stone Face: up")
        self.assertEqual((got["x"],got["y"],got["z"]),(12,64,-9))
        self.assertEqual(got["block_id"],"minecraft:stone")
        self.assertEqual(got["face"],"up")

    def test_missing_target_is_none(self):
        self.assertIsNone(parse_targeted_block("XYZ: 0 / 64 / 0"))

    def test_distance_uses_block_center(self):
        got=distance_to_target({"x":0,"y":64,"z":0},{"x":0,"y":63,"z":0})
        self.assertAlmostEqual(got["horizontal_blocks"],(0.5**2+0.5**2)**0.5)
        self.assertAlmostEqual(got["distance_3d_blocks"],(0.5**2+0.5**2+0.5**2)**0.5)

    def test_stack_decrease_is_only_item_consumption_evidence(self):
        tracker=PlacementEvidenceTracker()
        tracker.arm(12)
        got=tracker.verify(11)
        self.assertTrue(got["item_consumed"])
        self.assertFalse(got["verified_placement"])

    def test_no_count_change_not_verified(self):
        tracker=PlacementEvidenceTracker(); tracker.arm(12)
        self.assertFalse(tracker.verify(12)["item_consumed"])

    def test_inventory_evidence_rejects_fractional_and_boolean_counts(self):
        tracker = PlacementEvidenceTracker()
        for invalid in (1.5, True, -1, "2.5", None):
            with self.subTest(invalid=invalid):
                with self.assertRaises(ValueError):
                    tracker.arm(invalid)
        tracker.arm(3)
        for invalid in (1.5, True, -1, "1.5", None):
            with self.subTest(verify_invalid=invalid):
                with self.assertRaises(ValueError):
                    tracker.verify(invalid)

    def test_inventory_evidence_accepts_integer_text(self):
        tracker = PlacementEvidenceTracker()
        tracker.arm("3")
        result = tracker.verify("2")
        self.assertTrue(result["item_consumed"])
        self.assertFalse(result["verified_placement"])

    def test_requires_arming(self):
        with self.assertRaises(RuntimeError): PlacementEvidenceTracker().verify(1)

    def test_target_placement_requires_adjacent_target_and_stability(self):
        verifier=TargetPlacementVerifier(required_samples=2)
        verifier.arm({"x":4,"y":64,"z":-2,"face":"up"})
        placed={"x":4,"y":65,"z":-2,"block_id":"minecraft:stone","face":"up"}
        first=verifier.observe(placed)
        self.assertFalse(first["verified"])
        second=verifier.observe(placed)
        self.assertTrue(second["verified"])
        self.assertEqual(second["status"],"target_block_confirmed")

    def test_wrong_coordinate_does_not_verify(self):
        verifier=TargetPlacementVerifier(required_samples=1)
        verifier.arm({"x":4,"y":64,"z":-2,"face":"east"})
        got=verifier.observe({"x":4,"y":65,"z":-2,"block_id":"minecraft:stone"})
        self.assertFalse(got["verified"])

    def test_expected_block_id_must_match(self):
        verifier=TargetPlacementVerifier(required_samples=1)
        verifier.arm({"x":4,"y":64,"z":-2,"face":"up"}, "minecraft:oak_planks")
        got=verifier.observe({"x":4,"y":65,"z":-2,"block_id":"minecraft:stone"})
        self.assertFalse(got["verified"])

    def test_verifier_rejects_malformed_target_payloads_and_resets_samples(self):
        verifier = TargetPlacementVerifier(required_samples=2)
        verifier.arm({"x":4,"y":64,"z":-2,"face":"up"})
        placed = {"x":4,"y":65,"z":-2,"block_id":"minecraft:stone"}
        self.assertFalse(verifier.observe(placed)["verified"])
        for malformed in (None, {}, {"x":4.5,"y":65,"z":-2,"block_id":"minecraft:stone"}):
            result = verifier.observe(malformed)
            self.assertFalse(result["verified"])
            self.assertEqual(result["status"], "target_unreadable")
        self.assertFalse(verifier.observe(placed)["verified"])
        self.assertTrue(verifier.observe(placed)["verified"])

    def test_verifier_arm_rejects_missing_or_fractional_coordinates(self):
        verifier = TargetPlacementVerifier()
        for support in (None, {"x":1,"y":2,"z":3},
                        {"x":1.5,"y":2,"z":3,"face":"up"}):
            with self.assertRaises(ValueError):
                verifier.arm(support)


if __name__=="__main__": unittest.main()
