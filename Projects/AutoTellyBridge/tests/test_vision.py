import unittest
import numpy as np
from core.vision import analyze_frame, EdgeMotionTracker, parse_f3_coordinates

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
    def test_f3_xyz_parser_reads_negative_and_decimal_coordinates(self):
        coords=parse_f3_coordinates("XYZ: -12.375 / 64.000 / 105.5")
        self.assertEqual(coords,{"x":-12.375,"y":64.0,"z":105.5})
    def test_f3_xyz_parser_rejects_missing_line(self):
        self.assertIsNone(parse_f3_coordinates("Facing: north"))
    def test_invalid_and_tiny_frames_rejected(self):
        with self.assertRaises(ValueError): analyze_frame(None)
        with self.assertRaises(ValueError): analyze_frame(np.zeros((20,20,3),dtype=np.uint8))

if __name__=="__main__": unittest.main()
