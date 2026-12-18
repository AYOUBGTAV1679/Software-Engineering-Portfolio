import unittest
from core.click_cadence import ClickCadence


class ClickCadenceTests(unittest.TestCase):
    def test_default_is_fixed_eight_cps(self):
        cadence = ClickCadence()
        cadence.start(100)
        self.assertEqual([cadence.contact(i) for i in range(4)], [100, 1100, 2100, 3100])

    def test_user_selected_cps_is_fixed_and_fractional_samples_round_up(self):
        cadence = ClickCadence(10)
        cadence.start(7)
        self.assertEqual([cadence.contact(i) for i in range(4)], [7, 807, 1607, 2407])

    def test_consume_and_shift(self):
        cadence = ClickCadence(8)
        cadence.start(0)
        self.assertEqual(cadence.consume(), 0)
        cadence.shift(25)
        self.assertEqual(cadence.next_contact(), 1025)

    def test_rejects_invalid_cps(self):
        for cps in (0, 20.1, float("nan"), float("inf"), True):
            with self.assertRaises((ValueError, TypeError)):
                ClickCadence(cps)


if __name__ == "__main__":
    unittest.main()
