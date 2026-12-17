import math
import unittest
from core.turn_path import TurnPath, SAMPLES_PER_TICK, MAX_SAMPLED_SWEEP
from core.flat_line import Arc, FlatLine


class TurnPathTests(unittest.TestCase):
    def test_default_path_starts_and_ends_at_exact_pose(self):
        p=TurnPath(); p.begin(100,800,10,20,130,70)
        self.assertAlmostEqual(p.yaw_at(100),10)
        self.assertAlmostEqual(p.yaw_at(900),130)
        self.assertAlmostEqual(p.pitch_at(100),20)
        self.assertAlmostEqual(p.pitch_at(900),70)
        self.assertTrue(p.finished(900))

    def test_progress_is_bounded_and_monotonic_for_standard_turn(self):
        p=TurnPath(); p.begin(0,1200,-30,10,120,75)
        values=[p.progress(i) for i in range(0,1201,10)]
        self.assertAlmostEqual(values[0],0)
        self.assertAlmostEqual(values[-1],1)
        self.assertTrue(all(a<=b+1e-9 for a,b in zip(values,values[1:])))

    def test_reference_stroke_reaches_endpoints(self):
        p=TurnPath(); p.begin(0,1000,0,20,150,70)
        p.use_reference_stroke(True,1.25)
        self.assertAlmostEqual(p.progress(0),0)
        self.assertAlmostEqual(p.progress(1000),1)
        self.assertAlmostEqual(p.yaw_at(1000),150)

    def test_rebound_preserves_jump_heading(self):
        p=TurnPath(); p.begin(0,1000,0,20,100,70)
        p.use_rebound_stroke(.42,.02,.001,1.1,True)
        self.assertAlmostEqual(p.progress(500),.42,places=6)
        self.assertAlmostEqual(p.progress(1000),1,places=6)

    def test_bounded_heading_limits_signed_sweep(self):
        self.assertEqual(TurnPath.bounded_heading(0,300),MAX_SAMPLED_SWEEP)
        self.assertEqual(TurnPath.bounded_heading(0,-300),-MAX_SAMPLED_SWEEP)

    def test_even_and_sweep_modes_have_exact_endpoints(self):
        for mode in ("even","sweep"):
            p=TurnPath(); p.begin(0,900,0,0,90,50)
            if mode=="even": p.use_even_speed(.22)
            else: p.use_sweep_speed(.63)
            self.assertAlmostEqual(p.progress(0),0)
            self.assertAlmostEqual(p.progress(900),1)


class FlatLineTests(unittest.TestCase):
    def test_linear_flatline_endpoints_and_arc(self):
        arc=Arc(0,20,90,5)
        line=FlatLine(0,800,arc,20,80,.1)
        self.assertAlmostEqual(line.pitch(0),20)
        self.assertAlmostEqual(line.pitch(800),80)
        self.assertTrue(math.isfinite(line.yaw(50)))

    def test_contact_schedule_interpolates_exact_endpoints(self):
        arc=Arc(0,20,90,5)
        line=FlatLine(arc,[100,200,300],[20,45,80])
        self.assertEqual(line.pitch(100),20)
        self.assertEqual(line.pitch(300),80)
        self.assertTrue(line.contact_due(0,200))

    def test_queued_contacts_are_aligned_to_tick_boundary(self):
        arc=Arc(0,20,90,5)
        line=FlatLine.queued_opening(arc,[410,420,790],[400,500,800],[20,40,80])
        self.assertEqual(line.last_sample(True),800)
        self.assertEqual(line.queued_sample(800,420),420)

    def test_pitch_curve_remains_finite_between_contacts(self):
        arc=Arc(0,20,90,5)
        line=FlatLine(arc,[100,200,300,400],[20,40,60,80],True)
        values=[line.pitch(t) for t in range(100,401,10)]
        self.assertTrue(all(math.isfinite(v) for v in values))
        self.assertEqual(values[0],20)
        self.assertEqual(values[-1],80)


if __name__=="__main__": unittest.main()
