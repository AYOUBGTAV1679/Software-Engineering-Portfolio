import unittest
from core.world_state import parse_f3_state, distance_3d, horizontal_distance, WorldStateTracker

class WorldStateTests(unittest.TestCase):
    def test_parse_xyz_and_facing(self):
        self.assertEqual(parse_f3_state("XYZ: -1.25 / 64.0 / 9\nFacing: north"), {"x":-1.25,"y":64.0,"z":9.0,"facing":"north"})
    def test_parse_requires_xyz(self):
        with self.assertRaises(ValueError): parse_f3_state("Facing: east")
    def test_real_world_distances(self):
        a={"x":0,"y":64,"z":0}; b={"x":3,"y":68,"z":0}
        self.assertEqual(distance_3d(a,b),5)
        self.assertEqual(horizontal_distance(a,b),3)
    def test_fall_requires_sustained_downward_samples(self):
        tracker=WorldStateTracker(fall_speed_threshold=3,required_samples=2)
        tracker.update({"x":0,"y":70,"z":0},0)
        self.assertFalse(tracker.update({"x":0,"y":69,"z":0},.2)["falling"])
        self.assertTrue(tracker.update({"x":0,"y":68,"z":0},.4)["falling"])
    def test_upward_motion_clears_fall(self):
        tracker=WorldStateTracker(required_samples=2)
        tracker.update({"x":0,"y":70,"z":0},0)
        tracker.update({"x":0,"y":69,"z":0},.2)
        tracker.update({"x":0,"y":68,"z":0},.4)
        self.assertTrue(tracker.update({"x":0,"y":69,"z":0},.6)["falling"] is False)

if __name__ == "__main__": unittest.main()
