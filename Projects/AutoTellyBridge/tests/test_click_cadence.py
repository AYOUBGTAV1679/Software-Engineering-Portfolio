import unittest
from core.click_cadence import ClickCadence


class ClickCadenceTests(unittest.TestCase):
    def test_default_is_fixed_thirty_cps(self):
        cadence = ClickCadence()
        cadence.start(100)
        self.assertEqual([cadence.contact(i) for i in range(4)], [100, 367, 634, 900])

    def test_fixed_29_and_32_cps_are_supported(self):
        slow = ClickCadence(29)
        fast = ClickCadence(32)
        slow.start(0)
        fast.start(0)
        self.assertEqual(slow.contact(1), 276)
        self.assertEqual(fast.contact(1), 250)

    def test_user_selected_cps_is_fixed_and_fractional_samples_round_up(self):
        cadence = ClickCadence(30)
        cadence.start(7)
        self.assertEqual([cadence.contact(i) for i in range(4)], [7, 274, 541, 807])

    def test_consume_and_shift(self):
        cadence = ClickCadence(32)
        cadence.start(0)
        self.assertEqual(cadence.consume(), 0)
        cadence.shift(25)
        self.assertEqual(cadence.next_contact(), 275)

    def test_rejects_values_outside_range(self):
        for cps in (0, 28.99, 32.01, float("nan"), float("inf"), True):
            with self.assertRaises((ValueError, TypeError)):
                ClickCadence(cps)


if __name__ == "__main__":
    unittest.main()
