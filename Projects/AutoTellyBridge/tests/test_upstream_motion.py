import math
import unittest

from core.upstream_motion import FlatLine, SpeedPitch, TurnPath


class TurnPathTests(unittest.TestCase):
    def test_reference_sweep_is_bounded_and_reaches_endpoints(self):
        path = TurnPath()
        path.begin(100, 1200, 10, 20, 150, 70)
        path.use_reference_stroke(to_blocks=True, mix=0.5)
        values = [path.progress(100 + i * 1200 / 100) for i in range(101)]
        self.assertAlmostEqual(values[0], 0.0)
        self.assertAlmostEqual(values[-1], 1.0)
        self.assertTrue(all(-1e-9 <= a <= b + 1e-9 <= 1.0000001 for a, b in zip(values, values[1:])))

    def test_rebound_keeps_jump_heading_and_finishes(self):
        path = TurnPath()
        path.begin(0, 1000, 0, 0, 90, 40)
        path.use_rebound_stroke(.42, .12, .04, .8, True)
        self.assertAlmostEqual(path.progress(500), .42, places=6)
        self.assertAlmostEqual(path.progress(1000), 1.0, places=6)

    def test_bounded_heading(self):
        self.assertEqual(TurnPath.bounded_heading(0, 220), 178)
        self.assertEqual(TurnPath.bounded_heading(0, -220), -178)


class SpeedPitchTests(unittest.TestCase):
    def test_lift_and_settle(self):
        path = SpeedPitch()
        path.lift(0, 400, 10, 70)
        self.assertAlmostEqual(path.at(0), 10)
        self.assertAlmostEqual(path.at(400), 70)
        path.settle(500, 800, 35)
        self.assertAlmostEqual(path.at(800), 35)
        self.assertTrue(path.finished(800))


class FlatLineTests(unittest.TestCase):
    def test_pitch_stroke_endpoints(self):
        arc = FlatLine.Arc(0, 20, 90, 4)
        line = FlatLine(0, 1000, arc, 20, 86, .1)
        self.assertAlmostEqual(line.pitch(0), 20)
        self.assertAlmostEqual(line.pitch(1000), 86)
        self.assertTrue(math.isfinite(line.yaw(line.pitch(500))))

    def test_scheduled_contacts_and_entry(self):
        arc = FlatLine.Arc(0, 20, 90, 4)
        line = FlatLine.scheduled(arc, [100, 500, 900], [100, 500, 900], [30, 55, 80])
        self.assertTrue(line.contact_due(0, 500))
        self.assertAlmostEqual(line.pitch(100), 30)
        self.assertAlmostEqual(line.pitch(900), 80)
        entry = line.entry(0, 20, .01, 500, False)
        self.assertIsNotNone(entry)
        self.assertAlmostEqual(entry.pitch(entry.end), entry.to)


if __name__ == "__main__":
    unittest.main()
