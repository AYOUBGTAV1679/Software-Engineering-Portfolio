import unittest
from core.distance import EdgeDistanceCalibrator, EdgeDistanceTracker

class EdgeDistanceTests(unittest.TestCase):
    def test_two_point_calibration_interpolates(self):
        c=EdgeDistanceCalibrator()
        c.set_point("a", 500, 2, 1280, 720)
        c.set_point("b", 600, 6, 1280, 720)
        self.assertAlmostEqual(c.estimate(550,1280,720),4.0)

    def test_rejects_same_screen_y(self):
        c=EdgeDistanceCalibrator()
        c.set_point("a",500,2,1280,720)
        with self.assertRaises(ValueError): c.set_point("b",505,6,1280,720)

    def test_rejects_resolution_change(self):
        c=EdgeDistanceCalibrator()
        c.set_point("a",500,2,1280,720); c.set_point("b",600,6,1280,720)
        with self.assertRaises(ValueError): c.estimate(550,1920,1080)

    def test_rejects_extrapolation_outside_calibrated_range(self):
        c=EdgeDistanceCalibrator()
        c.set_point("a",500,2,1280,720); c.set_point("b",600,6,1280,720)
        with self.assertRaises(ValueError): c.estimate(650,1280,720)

    def test_persists_points(self):
        c=EdgeDistanceCalibrator()
        c.set_point("a",500,2,1280,720); c.set_point("b",600,6,1280,720)
        restored=EdgeDistanceCalibrator.from_dict(c.to_dict())
        self.assertAlmostEqual(restored.estimate(550,1280,720),4.0)

class EdgeDistanceTrackerTests(unittest.TestCase):
    def test_requires_three_stable_samples(self):
        tracker = EdgeDistanceTracker(required_samples=3)
        self.assertFalse(tracker.update(4.0, stable=True, timestamp=1.0)["ready"])
        self.assertFalse(tracker.update(4.2, stable=True, timestamp=1.12)["ready"])
        result = tracker.update(4.1, stable=True, timestamp=1.24)
        self.assertTrue(result["ready"])
        self.assertAlmostEqual(result["distance_blocks"], 4.1)

    def test_unstable_edge_resets_samples(self):
        tracker = EdgeDistanceTracker(required_samples=2)
        tracker.update(3.0, stable=True, timestamp=1.0)
        result = tracker.update(3.1, stable=False, timestamp=1.1)
        self.assertFalse(result["ready"])
        self.assertEqual(result["samples"], 0)

    def test_large_distance_jump_restarts_tracking(self):
        tracker = EdgeDistanceTracker(required_samples=2, max_jump_blocks=1.0)
        tracker.update(2.0, stable=True, timestamp=1.0)
        result = tracker.update(5.0, stable=True, timestamp=1.1)
        self.assertFalse(result["ready"])
        self.assertEqual(result["samples"], 1)

    def test_stale_sample_gap_restarts_tracking(self):
        tracker = EdgeDistanceTracker(required_samples=2)
        tracker.update(2.0, stable=True, timestamp=1.0)
        result = tracker.update(2.1, stable=True, timestamp=2.0)
        self.assertFalse(result["ready"])
        self.assertEqual(result["samples"], 1)

    def test_nonfinite_distance_is_rejected(self):
        tracker = EdgeDistanceTracker()
        result = tracker.update(float("nan"), stable=True, timestamp=1.0)
        self.assertFalse(result["ready"])
        self.assertEqual(result["samples"], 0)


if __name__ == '__main__': unittest.main()
