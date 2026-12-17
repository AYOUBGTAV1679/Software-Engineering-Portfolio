import unittest
from unittest.mock import patch
import numpy as np
from core.vision import analyze_frame, EdgeMotionTracker, parse_f3_coordinates, select_temporal_candidate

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
    def test_temporal_association_prefers_nearby_edge_over_stronger_distant_edge(self):
        nearby = {"center": (310, 500), "score": .55}
        distant = {"center": (900, 500), "score": .99}
        chosen, distance, selection = select_temporal_candidate(
            [distant, nearby], (300, 505), max_jump_pixels=180)
        self.assertIs(chosen, nearby)
        self.assertEqual(distance, 11.2)
        self.assertEqual(selection, "nearest_previous_candidate")

    def test_temporal_association_marks_reacquisition_after_large_jump(self):
        candidate = {"center": (900, 500), "score": .8}
        chosen, distance, selection = select_temporal_candidate(
            [candidate], (100, 100), max_jump_pixels=180)
        self.assertIs(chosen, candidate)
        self.assertIsNone(distance)
        self.assertEqual(selection, "reacquired_best_candidate")

    def test_temporal_association_handles_empty_candidates(self):
        chosen, distance, selection = select_temporal_candidate([], None)
        self.assertIsNone(chosen)
        self.assertIsNone(distance)
        self.assertEqual(selection, "no_candidate")


    def test_reacquired_edge_is_not_marked_safe_or_near(self):
        tracker = EdgeMotionTracker(max_jump_pixels=100)
        frame = np.zeros((720, 1280, 3), dtype=np.uint8)
        def result_at(center):
            candidate = {"center": center, "score": .9,
                         "line": (center[0]-100, center[1], center[0]+100, center[1]),
                         "screen_offset": (center[0]-640, center[1]-360)}
            return {"detected": True, "score": .9, "line": candidate["line"],
                    "center": center, "screen_offset": candidate["screen_offset"],
                    "candidates": [candidate], "frame_size": (1280, 720)}
        with patch("core.vision.analyze_frame", side_effect=[
            result_at((400, 400)), result_at((400, 680))
        ]):
            tracker.update(frame)
            reacquired = tracker.update(frame)
        self.assertEqual(reacquired["tracking_selection"], "reacquired_best_candidate")
        self.assertTrue(reacquired["tracking_reacquired"])
        self.assertFalse(reacquired["stable"])
        self.assertFalse(reacquired["edge_action_safe"])
        self.assertFalse(reacquired["edge_near_screen_bottom"])
        self.assertEqual(reacquired["state"], "EDGE_REACQUIRED_UNTRUSTED")

    def test_f3_xyz_parser_reads_negative_and_decimal_coordinates(self):
        coords=parse_f3_coordinates("XYZ: -12.375 / 64.000 / 105.5")
        self.assertEqual(coords,{"x":-12.375,"y":64.0,"z":105.5})
    def test_f3_xyz_parser_rejects_missing_line(self):
        self.assertIsNone(parse_f3_coordinates("Facing: north"))
    def test_invalid_and_tiny_frames_rejected(self):
        with self.assertRaises(ValueError): analyze_frame(None)
        with self.assertRaises(ValueError): analyze_frame(np.zeros((20,20,3),dtype=np.uint8))

if __name__=="__main__": unittest.main()
