import unittest

import numpy as np

from core.vision import analyze_frame


class VisionFrameTests(unittest.TestCase):
    def test_blank_frame_has_no_edge_candidate(self):
        frame = np.zeros((720, 1280, 3), dtype=np.uint8)
        result = analyze_frame(frame)
        self.assertFalse(result["detected"])
        self.assertIsNone(result["line"])
        self.assertEqual(result["score"], 0.0)

    def test_long_horizontal_edge_is_reported_as_candidate(self):
        frame = np.zeros((720, 1280, 3), dtype=np.uint8)
        frame[560:564, 300:1000] = 255
        result = analyze_frame(frame)
        self.assertTrue(result["detected"])
        self.assertIsNotNone(result["line"])
        self.assertIsNotNone(result["center"])
        self.assertGreaterEqual(result["score"], 0.20)

    def test_rejects_invalid_frame(self):
        with self.assertRaises(ValueError):
            analyze_frame(None)

    def test_rejects_tiny_frame(self):
        with self.assertRaises(ValueError):
            analyze_frame(np.zeros((20, 20, 3), dtype=np.uint8))


if __name__ == "__main__":
    unittest.main()
