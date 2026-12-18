import unittest
import numpy as np
from core.vision import (analyze_frame, EdgeMotionTracker, parse_f3_coordinates,
                         estimate_vertical_velocity)

class VisionFrameTests(unittest.TestCase):
    def test_blank_frame_has_no_candidate(self):
        result=analyze_frame(np.zeros((720,1280,3),dtype=np.uint8))
        self.assertFalse(result["detected"]); self.assertIsNone(result["line"])
        self.assertEqual(result["score"],0.); self.assertEqual(result["candidates"],[])
    def test_horizontal_edge_is_candidate(self):
        frame=np.zeros((720,1280,3),dtype=np.uint8); frame[560:564,300:1000]=255
        result=analyze_frame(frame)
        self.assertTrue(result["detected"]); self.assertIsNotNone(result["center"])
        self.assertGreaterEqual(result["score"],.35)
    def test_candidates_include_continuity_measurement(self):
        frame=np.zeros((720,1280,3),dtype=np.uint8)
        frame[560:564,300:1000]=255
        result=analyze_frame(frame)
        self.assertTrue(result["candidates"])
        for candidate in result["candidates"]:
            self.assertGreaterEqual(candidate["continuity"],0.0)
            self.assertLessEqual(candidate["continuity"],1.0)
            self.assertIn("continuity",candidate)

    def test_near_vertical_line_is_not_a_platform_edge(self):
        frame=np.zeros((720,1280,3),dtype=np.uint8)
        frame[300:680,620:624]=255
        result=analyze_frame(frame)
        self.assertFalse(result["detected"])

    def test_candidates_sorted(self):
        frame=np.zeros((720,1280,3),dtype=np.uint8)
        frame[500:504,150:1100]=255; frame[610:614,350:900]=180
        scores=[x["score"] for x in analyze_frame(frame)["candidates"]]
        self.assertEqual(scores,sorted(scores,reverse=True))
    def test_temporal_tracker_returns_screen_metrics(self):
        tracker=EdgeMotionTracker()
        frame=np.zeros((720,1280,3),dtype=np.uint8); frame[560:564,300:1000]=255
        result=tracker.update(frame)
        self.assertIn("edge_offset_from_screen_center",result)
        self.assertIn("possible_fall_or_camera_motion",result)
        self.assertIn("warning",result)

    def test_tracker_resets_stability_when_candidate_jumps_to_another_edge(self):
        tracker=EdgeMotionTracker(max_track_jump_px=100)
        first=np.zeros((720,1280,3),dtype=np.uint8)
        first[560:564,300:1000]=255
        second=np.zeros((720,1280,3),dtype=np.uint8)
        second[340:344,300:1000]=255
        tracker.update(first)
        tracker.update(first)
        result=tracker.update(second)
        self.assertTrue(result["edge_tracking_reacquired"])
        self.assertFalse(result["stable"])
        self.assertEqual(result["history_count"],1)
        self.assertGreater(result["edge_track_jump_pixels"],100)

    def test_tracker_stability_requires_three_continuous_frames(self):
        tracker=EdgeMotionTracker(max_track_jump_px=100)
        frame=np.zeros((720,1280,3),dtype=np.uint8)
        frame[560:564,300:1000]=255
        self.assertFalse(tracker.update(frame)["stable"])
        self.assertFalse(tracker.update(frame)["stable"])
        self.assertTrue(tracker.update(frame)["stable"])

    def test_vertical_velocity_accepts_plausible_sample(self):
        self.assertAlmostEqual(estimate_vertical_velocity(64.0, 63.5, 0.1), -5.0)

    def test_vertical_velocity_rejects_stale_or_too_fast_sample(self):
        self.assertIsNone(estimate_vertical_velocity(64.0, 63.0, 1.2))
        self.assertIsNone(estimate_vertical_velocity(64.0, 50.0, 0.1))

    def test_vertical_velocity_rejects_invalid_numeric_values(self):
        self.assertIsNone(estimate_vertical_velocity(64.0, float("nan"), 0.1))
        self.assertIsNone(estimate_vertical_velocity(64.0, 63.0, 0.0))

    def test_f3_xyz_parser_reads_negative_and_decimal_coordinates(self):
        coords=parse_f3_coordinates("XYZ: -12.375 / 64.000 / 105.5")
        self.assertEqual(coords,{"x":-12.375,"y":64.0,"z":105.5})
    def test_f3_xyz_parser_rejects_missing_line(self):
        self.assertIsNone(parse_f3_coordinates("Facing: north"))
    def test_invalid_and_tiny_frames_rejected(self):
        with self.assertRaises(ValueError): analyze_frame(None)
        with self.assertRaises(ValueError): analyze_frame(np.zeros((20,20,3),dtype=np.uint8))

if __name__=="__main__": unittest.main()
