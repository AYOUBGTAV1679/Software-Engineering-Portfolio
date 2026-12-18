import unittest
from core.recovery_stroke import (
    RecoveryStroke, placement_acceleration, placement_progress, placement_slope,
)


class RecoveryStrokeTests(unittest.TestCase):
    def test_interpolates_exact_contacts(self):
        stroke = RecoveryStroke([0, 10, 20], [20, 50, 80])
        self.assertAlmostEqual(stroke.pitch_at(0), 20)
        self.assertAlmostEqual(stroke.pitch_at(10), 50)
        self.assertAlmostEqual(stroke.pitch_at(20), 80)
        self.assertAlmostEqual(stroke.pitch_at(30), 80)

    def test_monotone_cubic_has_no_overshoot(self):
        stroke = RecoveryStroke([0, 8, 20], [15, 35, 55])
        values = [stroke.pitch_at(i / 2) for i in range(41)]
        self.assertTrue(all(15 <= x <= 55 for x in values))
        self.assertTrue(all(a <= b for a, b in zip(values, values[1:])))

    def test_contact_index_and_landing_pitch(self):
        stroke = RecoveryStroke([0, 5, 10, 15, 20, 25], [10, 20, 30, 40, 50, 60],
                                cap_last=False, skip_cap=True)
        self.assertEqual(stroke.contact_tick(3), 20)  # upstream skips the cap sample at index 3
        stroke.set_landing_pitch(72)
        self.assertEqual(stroke.pitch[4:], [72.0, 72.0])

    def test_rejects_invalid_tick_schedule(self):
        with self.assertRaises(ValueError):
            RecoveryStroke([0, 5, 5], [1, 2, 3])

    def test_placement_curve_endpoints_and_derivatives(self):
        self.assertAlmostEqual(placement_progress(0, .5), 0)
        self.assertAlmostEqual(placement_progress(1, .5), 1)
        self.assertAlmostEqual(placement_slope(0, .5), 0)
        self.assertAlmostEqual(placement_acceleration(0, .5), 0)


if __name__ == "__main__":
    unittest.main()
