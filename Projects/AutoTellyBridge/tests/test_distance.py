import unittest
from core.distance import EdgeDistanceCalibrator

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

if __name__ == '__main__': unittest.main()
