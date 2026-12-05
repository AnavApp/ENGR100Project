"""Checks for color_calibrator.py using synthetic pixel samples (no camera needed).

Run from this folder:  python -m unittest test_color_calibrator -v
"""

import os
import shutil
import tempfile
import unittest

import cv2
import numpy as np

import color_calibrator as cc
import follow_line as fl

RNG = np.random.default_rng(1)


def hsv_pixels(bgr, n=5000, noise=12):
    """HSV pixels of a noisy patch of one BGR color, blurred like the real code."""
    img = np.clip(np.array(bgr, float) + RNG.normal(0, noise, (n // 50, 50, 3)), 0, 255).astype(np.uint8)
    img = cv2.GaussianBlur(img, (5, 5), 0)
    return cv2.cvtColor(img, cv2.COLOR_BGR2HSV).reshape(-1, 3)


ORANGE = (20, 120, 240)    # BGR
BEIGE = (150, 170, 190)
GRAY = (128, 128, 128)
RED = (40, 20, 210)


class ComputeRangeTests(unittest.TestCase):
    def test_orange_without_floor_keeps_tape(self):
        ranges, kept, matched = cc.compute_range(hsv_pixels(ORANGE))
        self.assertGreaterEqual(kept, 0.95)
        self.assertIsNone(matched)
        self.assertEqual(len(ranges), 1)

    def test_floor_sample_excludes_floor(self):
        tape = hsv_pixels(ORANGE)
        floor = np.concatenate([hsv_pixels(BEIGE), hsv_pixels(GRAY)])
        ranges, kept, matched = cc.compute_range(tape, floor)
        self.assertGreaterEqual(kept, 0.95)
        self.assertLessEqual(matched, 0.01)
        # and the result really works on fresh samples
        self.assertGreaterEqual(cc.share_matched(hsv_pixels(ORANGE), ranges), 0.9)
        self.assertLessEqual(cc.share_matched(hsv_pixels(BEIGE), ranges), 0.02)

    def test_red_wrapping_hue_gives_two_ranges(self):
        tape = hsv_pixels(RED, noise=20)
        hues = tape[:, 0]
        self.assertTrue((hues < 10).any() and (hues > 170).any(), "test data should wrap")
        ranges, kept, _ = cc.compute_range(tape)
        self.assertEqual(len(ranges), 2)
        self.assertGreaterEqual(kept, 0.95)

    def test_ranges_are_valid_hsv(self):
        for color in (ORANGE, RED, (200, 60, 30), (40, 200, 40)):
            ranges, _, _ = cc.compute_range(hsv_pixels(color))
            for low, high in ranges:
                self.assertTrue(0 <= low[0] <= high[0] <= 179, ranges)
                self.assertTrue(0 <= low[1] <= 255 and 0 <= low[2] <= 255, ranges)

    def test_format_matches_follow_line(self):
        text = cc.format_ranges([((0, 10, 100), (49, 255, 255))])
        self.assertEqual(text, "[((0, 10, 100), (49, 255, 255))]")
        self.assertEqual(eval(text), [((0, 10, 100), (49, 255, 255))])


class WriteTests(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.path = os.path.join(self.dir, "follow_line.py")
        shutil.copy(os.path.join(fl.HERE, "follow_line.py"), self.path)

    def tearDown(self):
        shutil.rmtree(self.dir)

    def load(self):
        ns = {}
        with open(self.path) as f:
            src = f.read()
        start = src.index("TAPE_COLORS = {")
        end = src.index("# ------------------------------------------------------------------ thresholds")
        exec(src[start:end], ns)
        return ns

    def test_write_orange(self):
        new = [((5, 90, 110), (22, 255, 255))]
        cc.write_to_follow_line("orange", new, self.path)
        ns = self.load()
        self.assertEqual(ns["TAPE_COLORS"]["orange"], new)
        self.assertIn("orange_lab", ns["TAPE_COLORS"])      # neighbours untouched

    def test_write_red_two_ranges(self):
        new = [((0, 120, 70), (6, 255, 255)), ((172, 120, 70), (179, 255, 255))]
        cc.write_to_follow_line("red", new, self.path)
        self.assertEqual(self.load()["TAPE_COLORS"]["red"], new)

    def test_write_yellow_goes_to_arrival(self):
        new = [((22, 110, 120), (33, 255, 255))]
        cc.write_to_follow_line("yellow", new, self.path)
        self.assertEqual(self.load()["ARRIVAL_COLOR"], new)

    def test_unknown_color_errors(self):
        with self.assertRaises(ValueError):
            cc.write_to_follow_line("purple", [((0, 0, 0), (1, 1, 1))], self.path)


if __name__ == "__main__":
    unittest.main()
