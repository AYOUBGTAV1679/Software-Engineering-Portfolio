import unittest
from core.speed_telly import build_plan, SpeedTellyPlacementSequence

class SpeedTellyGeometryTests(unittest.TestCase):
    def test_flat4_east(self):
        plan = build_plan((10, 64, 20), "east", "flat4")
        self.assertEqual([p.anchor for p in plan], [(10,64,20),(11,64,20),(12,64,20),(13,64,20)])
        self.assertEqual([p.destination for p in plan], [(11,64,20),(12,64,20),(13,64,20),(14,64,20)])

    def test_speed5_north_matches_upstream_face_order(self):
        plan = build_plan((0, 64, 0), "north", "speed5")
        self.assertEqual([(p.anchor,p.face,p.destination) for p in plan], [
            ((0,64,0),"north",(0,64,-1)),
            ((0,64,-1),"up",(0,65,-1)),
            ((0,65,-1),"north",(0,65,-2)),
            ((0,65,-2),"north",(0,65,-3)),
            ((0,65,-2),"up",(0,66,-2)),
        ])

    def test_flat_speed5(self):
        plan = build_plan((2, 70, 3), "south", "flat_speed5")
        self.assertEqual([p.destination for p in plan],
                         [(2,70,4),(2,71,4),(2,70,5),(2,71,5),(2,71,6)])

    def test_recovery4(self):
        plan = build_plan((0, 64, 0), "west", "recovery4", rise=1)
        self.assertEqual([p.destination for p in plan],
                         [(-1,64,0),(-1,65,0),(-2,65,0),(-3,65,0)])

    def test_bad_direction_rejected(self):
        with self.assertRaises(ValueError): build_plan((0,0,0), "diagonal")

    def test_sequence_stability_count_must_be_bounded_integer(self):
        for value in (0, 21, 1.5, True, "2"):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    SpeedTellyPlacementSequence(stable_samples=value)

    def test_expected_block_id_must_be_namespaced_identifier(self):
        for value in ("", "stone", 123, True):
            with self.subTest(value=value):
                sequence = SpeedTellyPlacementSequence()
                with self.assertRaises(ValueError):
                    sequence.arm((0, 64, 0), "east", expected_block_id=value)

    def test_arm_rejects_invalid_configuration_without_arming(self):
        sequence = SpeedTellyPlacementSequence()
        with self.assertRaises(ValueError):
            sequence.arm((0, 64, 0), "east", expected_block_id="stone")
        self.assertEqual(sequence.state, "idle")
        self.assertIsNone(sequence.current)

    def test_fractional_rise_is_rejected_instead_of_truncated(self):
        with self.assertRaises(ValueError):
            build_plan((0, 64, 0), "east", "recovery4", rise=1.5)

    def test_non_integer_ledge_coordinates_are_rejected(self):
        for ledge in ((0, 64.5, 0), (0, True, 0), (0, 64)):
            with self.subTest(ledge=ledge):
                with self.assertRaises(ValueError):
                    build_plan(ledge, "east")

    def test_string_rise_is_rejected(self):
        with self.assertRaises(ValueError):
            build_plan((0, 64, 0), "east", "recovery4", rise="2")

    def test_state_machine_requires_correct_support_face(self):
        seq = SpeedTellyPlacementSequence(stable_samples=2)
        seq.arm((0,64,0), "east", "flat4", "minecraft:stone")
        wrong = seq.observe_support({"x":0,"y":64,"z":0,"face":"up","block_id":"minecraft:stone"})
        self.assertFalse(wrong["ready_to_place"])
        first = seq.observe_support({"x":0,"y":64,"z":0,"face":"east","block_id":"minecraft:stone"})
        self.assertFalse(first["ready_to_place"])
        good = seq.observe_support({"x":0,"y":64,"z":0,"face":"east","block_id":"minecraft:stone"})
        self.assertTrue(good["ready_to_place"])
        seq.use_sent()
        with self.assertRaises(RuntimeError): seq.use_sent()

    def test_support_signature_change_restarts_stability_window(self):
        seq = SpeedTellyPlacementSequence(stable_samples=2)
        seq.arm((0, 64, 0), "east", "flat4")
        stone = {"x":0,"y":64,"z":0,"face":"east","block_id":"minecraft:stone"}
        dirt = {"x":0,"y":64,"z":0,"face":"east","block_id":"minecraft:dirt"}
        wrong_face = {"x":0,"y":64,"z":0,"face":"up","block_id":"minecraft:dirt"}
        self.assertFalse(seq.observe_support(stone)["ready_to_place"])
        changed = seq.observe_support(dirt)
        self.assertFalse(changed["ready_to_place"])
        self.assertEqual(changed["support_samples"], 1)
        self.assertFalse(seq.observe_support(wrong_face)["ready_to_place"])
        self.assertEqual(seq.state, "awaiting_support_aim")
        self.assertFalse(seq.observe_support(dirt)["ready_to_place"])
        self.assertTrue(seq.observe_support(dirt)["ready_to_place"])

    def test_rearming_sequence_clears_previous_progress_and_samples(self):
        seq = SpeedTellyPlacementSequence(stable_samples=1)
        seq.arm((0, 64, 0), "east", "flat4")
        support = {"x":0,"y":64,"z":0,"face":"east","block_id":"minecraft:stone"}
        seq.observe_support(support)
        seq.use_sent()
        destination = {"x":1,"y":64,"z":0,"block_id":"minecraft:stone"}
        self.assertTrue(seq.observe_placed_block(destination)["confirmed"])
        seq.arm((10, 70, 10), "north", "speed5")
        snap = seq.snapshot()
        self.assertEqual(snap["confirmed_blocks"], 0)
        self.assertEqual(snap["expected_anchor"], (10, 70, 10))
        self.assertEqual(seq.state, "awaiting_support_aim")

    def test_air_or_unreadable_support_never_authorizes_placement(self):
        seq = SpeedTellyPlacementSequence(stable_samples=1)
        seq.arm((0,64,0), "east", "flat4")
        observation = {"x":0,"y":64,"z":0,"face":"east","block_id":"minecraft:air"}
        result = seq.observe_support(observation)
        self.assertFalse(result["ready_to_place"])
        self.assertEqual(seq.state, "awaiting_support_aim")

    def test_missing_hit_face_requires_explicit_manual_confirmation(self):
        seq = SpeedTellyPlacementSequence(stable_samples=2)
        seq.arm((5, 70, 9), "north", "flat4")
        target = {"x":5,"y":70,"z":9,"face":None,"block_id":"minecraft:stone"}
        first = seq.observe_support(target)
        self.assertFalse(first["ready_to_place"])
        second = seq.observe_support(target, manual_face_confirmed=True)
        self.assertFalse(second["ready_to_place"])
        third = seq.observe_support(target, manual_face_confirmed=True)
        self.assertTrue(third["ready_to_place"])
        self.assertTrue(third["manual_face_confirmation_used"])

    def test_block_requires_correct_coordinate_type_and_stability(self):
        seq = SpeedTellyPlacementSequence(stable_samples=2)
        seq.arm((0,64,0), "east", "flat4", "minecraft:stone")
        observation = {"x":0,"y":64,"z":0,"face":"east","block_id":"minecraft:stone"}
        seq.observe_support(observation)
        seq.observe_support(observation)
        seq.use_sent()
        wrong = seq.observe_placed_block({"x":1,"y":64,"z":0,"block_id":"minecraft:dirt"})
        self.assertFalse(wrong["confirmed"])
        first = seq.observe_placed_block({"x":1,"y":64,"z":0,"block_id":"minecraft:stone"})
        self.assertFalse(first["confirmed"])
        second = seq.observe_placed_block({"x":1,"y":64,"z":0,"block_id":"minecraft:stone"})
        self.assertTrue(second["confirmed"])
        self.assertEqual(second["confirmed_blocks"],1)
        self.assertEqual(second["state"],"awaiting_support_aim")

    def test_sequence_finishes_only_after_every_block_confirmed(self):
        seq = SpeedTellyPlacementSequence(stable_samples=1)
        seq.arm((0,64,0), "south", "flat4")
        for _ in range(4):
            face = seq.current
            observation = {"x":face.anchor[0],"y":face.anchor[1],"z":face.anchor[2],"face":face.face,"block_id":"minecraft:stone"}
            seq.observe_support(observation)
            seq.observe_support(observation)
            seq.use_sent()
            dest = face.destination
            result = seq.observe_placed_block({"x":dest[0],"y":dest[1],"z":dest[2],"block_id":"minecraft:stone"})
        self.assertEqual(result["state"],"complete")
        self.assertEqual(result["confirmed_blocks"],4)

    def test_unreadable_or_air_target_resets_placement_stability(self):
        seq = SpeedTellyPlacementSequence(stable_samples=2)
        seq.arm((0,64,0), "east", "flat4", "minecraft:stone")
        support = {"x":0,"y":64,"z":0,"face":"east","block_id":"minecraft:stone"}
        seq.observe_support(support); seq.observe_support(support); seq.use_sent()
        placed = {"x":1,"y":64,"z":0,"block_id":"minecraft:stone"}
        first = seq.observe_placed_block(placed)
        self.assertFalse(first["confirmed"])
        missing = seq.observe_placed_block({"x":1,"y":64,"z":0,"block_id":"minecraft:air"})
        self.assertFalse(missing["confirmed"])
        self.assertEqual(missing["stable_samples"], 0)
        again = seq.observe_placed_block(placed)
        self.assertFalse(again["confirmed"])
        final = seq.observe_placed_block(placed)
        self.assertTrue(final["confirmed"])

    def test_wrong_block_id_never_confirms_expected_material(self):
        seq = SpeedTellyPlacementSequence(stable_samples=1)
        seq.arm((0,64,0), "east", "flat4", "minecraft:stone")
        support = {"x":0,"y":64,"z":0,"face":"east","block_id":"minecraft:stone"}
        seq.observe_support(support); seq.use_sent()
        result = seq.observe_placed_block({"x":1,"y":64,"z":0,"block_id":"minecraft:dirt"})
        self.assertFalse(result["confirmed"])
        self.assertEqual(result["status"], "placement_not_confirmed")
        self.assertEqual(seq.confirmed_blocks if hasattr(seq, "confirmed_blocks") else seq.index, 0)

    def test_changed_target_signature_restarts_consecutive_sample_count(self):
        seq = SpeedTellyPlacementSequence(stable_samples=2)
        seq.arm((0,64,0), "east", "flat4")
        support = {"x":0,"y":64,"z":0,"face":"east","block_id":"minecraft:stone"}
        seq.observe_support(support); seq.observe_support(support); seq.use_sent()
        first = seq.observe_placed_block({"x":1,"y":64,"z":0,"block_id":"minecraft:stone"})
        changed = seq.observe_placed_block({"x":1,"y":64,"z":0,"block_id":"minecraft:oak_planks"})
        self.assertFalse(first["confirmed"])
        self.assertFalse(changed["confirmed"])
        self.assertEqual(changed["stable_samples"], 1)

    def test_malformed_support_observations_fail_closed(self):
        seq = SpeedTellyPlacementSequence(stable_samples=1)
        seq.arm((0,64,0), "east", "flat4")
        for observation in (None, {}, {"x":0.5,"y":64,"z":0,"face":"east","block_id":"minecraft:stone"}):
            result = seq.observe_support(observation)
            self.assertFalse(result["ready_to_place"])
            self.assertEqual(seq.state, "awaiting_support_aim")

    def test_malformed_placement_observations_do_not_advance(self):
        seq = SpeedTellyPlacementSequence(stable_samples=1)
        seq.arm((0,64,0), "east", "flat4")
        support = {"x":0,"y":64,"z":0,"face":"east","block_id":"minecraft:stone"}
        seq.observe_support(support)
        seq.use_sent()
        for observation in (None, {}, {"x":1.5,"y":64,"z":0,"block_id":"minecraft:stone"}):
            result = seq.observe_placed_block(observation)
            self.assertFalse(result["confirmed"])
            self.assertEqual(seq.index, 0)
            self.assertEqual(seq.state, "awaiting_placement_confirmation")


if __name__ == "__main__":
    unittest.main()
