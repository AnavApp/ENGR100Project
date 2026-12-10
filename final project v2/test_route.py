"""Computer checks for route selection in follow_line.py and color_calibrator.py.
No rover or camera needed.  Run from this folder:  python -m unittest test_route -v
"""

import os
import shutil
import tempfile
import unittest
from unittest import mock

import cv2
import numpy as np

import color_calibrator as cc
import follow_line as fl

W, H = 320, 240
BGR = {'white': (235, 235, 235), 'blue': (220, 0, 0)}


def floor():
    return np.full((H, W, 3), 130, np.uint8)   # plain gray floor


def hsv(img):
    return cv2.cvtColor(img, cv2.COLOR_BGR2HSV)


def bgr_in(ranges):
    """A solid BGR color inside the first of these HSV ranges (works after recalibrating)."""
    (h1, s1, v1), (h2, s2, v2) = ranges[0]
    sat = (s1 + s2) // 2 if s2 < 255 else max(s1, min(230, s2))   # white: middle of its low-S band
    pix = np.uint8([[[(h1 + h2) // 2, sat, max(v1, min(220, v2))]]])
    return tuple(int(c) for c in cv2.cvtColor(pix, cv2.COLOR_HSV2BGR)[0, 0])


def sign_img(color, center=(160, 60), size=(40, 60)):
    """Front camera picture: gray floor with a solid taped rectangle (the sign) high up."""
    img = floor()
    x, y = center
    w, h = size
    cv2.rectangle(img, (x - w // 2, y - h // 2), (x + w // 2, y + h // 2), bgr_in(fl.MARKER_COLORS[color]), -1)
    return img


class MarkerTests(unittest.TestCase):
    def test_sign_rectangle_classified(self):
        for color in ('white', 'blue'):
            with self.subTest(color=color):
                found = fl.classify_marker(hsv(sign_img(color)))
                self.assertIsNotNone(found)
                self.assertEqual(found[0], color)

    def test_floor_branch_low_in_picture_ignored(self):
        # a colored tape strip on the floor, in the bottom of the picture (outside MARKER_BAND)
        img = floor()
        y0 = int(fl.MARKER_BAND[1] * H) + 5
        cv2.rectangle(img, (100, y0), (220, H - 1), bgr_in(fl.MARKER_COLORS['white']), -1)
        self.assertIsNone(fl.classify_marker(hsv(img)))

    def test_bigger_sign_wins_over_small_patch(self):
        img = sign_img('blue')
        cv2.rectangle(img, (20, 20), (32, 32), bgr_in(fl.MARKER_COLORS['white']), -1)   # small speck
        self.assertEqual(fl.classify_marker(hsv(img))[0], 'blue')

    def test_tiny_patch_and_plain_floor_rejected(self):
        img = floor()
        cv2.rectangle(img, (150, 50), (156, 56), bgr_in(fl.MARKER_COLORS['blue']), -1)
        self.assertIsNone(fl.classify_marker(hsv(img)))
        self.assertIsNone(fl.classify_marker(hsv(floor())))


# Tape colors as the downward camera actually measured them (color_calibrator medians).
MEASURED_TAPE_HSV = {}   # camera-measured medians, when known; otherwise the middle of each range


def tape_bgr(color):
    if color in MEASURED_TAPE_HSV:
        pix = np.uint8([[MEASURED_TAPE_HSV[color]]])
        return tuple(int(c) for c in cv2.cvtColor(pix, cv2.COLOR_HSV2BGR)[0, 0])
    return bgr_in(fl.TAPE_COLORS[color])


def track_img(branch=None, branch_px=0, others=()):
    """Downward camera picture: orange trunk down the middle; optionally the chosen
    branch color covering about branch_px pixels on the right, and other colors on the left."""
    img = floor()
    cv2.rectangle(img, (148, 0), (172, H - 1), tape_bgr('orange'), -1)
    if branch:
        hgt = max(1, branch_px // 24)
        cv2.rectangle(img, (230, H - hgt), (253, H - 1), tape_bgr(branch), -1)
    for i, c in enumerate(others):
        cv2.rectangle(img, (20 + 40 * i, 60), (44 + 40 * i, 180), tape_bgr(c), -1)
    return img


class ForkTests(unittest.TestCase):
    def test_follows_orange_before_branch(self):
        mask, committed = fl.route_mask(hsv(track_img()), 'white', False)
        self.assertFalse(committed)
        self.assertGreater(cv2.countNonZero(mask[:, 148:173]), 0.9 * 25 * H)   # trunk in the mask

    def test_other_colors_ignored(self):
        for color, others in (('white', ('blue',)), ('blue', ('white',))):
            with self.subTest(color=color):
                mask, committed = fl.route_mask(hsv(track_img(others=others)), color, False)
                self.assertFalse(committed)
                self.assertEqual(cv2.countNonZero(mask[:, :120]), 0)   # other branches not followed

    def test_switches_to_branch_and_drops_orange(self):
        img = track_img('blue', branch_px=fl.FORK_SWITCH_AREA + 300)
        mask, committed = fl.route_mask(hsv(img), 'blue', False)
        self.assertTrue(committed)
        self.assertEqual(cv2.countNonZero(mask[:, 148:173]), 0)       # orange no longer followed
        self.assertGreater(cv2.countNonZero(mask[:, 230:254]), fl.FORK_SWITCH_AREA)

    def test_small_glimpse_of_branch_does_not_switch(self):
        img = track_img('blue', branch_px=fl.FORK_SWITCH_AREA // 3)
        _, committed = fl.route_mask(hsv(img), 'blue', False)
        self.assertFalse(committed)

    def test_stays_on_branch_once_switched(self):
        mask, committed = fl.route_mask(hsv(track_img()), 'blue', True)   # orange only in view
        self.assertTrue(committed)
        self.assertEqual(cv2.countNonZero(mask), 0)   # orange ignored -> tape "lost" = end of route

    def test_orange_route_is_plain_orange(self):
        mask, committed = fl.route_mask(hsv(track_img(others=('blue',))), 'orange', False)
        self.assertTrue(committed)
        self.assertGreater(cv2.countNonZero(mask[:, 148:173]), 0.9 * 25 * H)


class FakeCap:
    """Front camera that shows the same picture every frame."""
    def __init__(self, frame):
        self.frame = frame
    def isOpened(self):
        return True
    def read(self):
        return True, self.frame.copy()
    def release(self):
        pass


class SelectRouteTests(unittest.TestCase):
    def test_stable_circle_selects_route(self):
        img = sign_img('blue')
        if fl.MARKER_CAM_ROTATE_180:                 # camera mounted upside down
            img = cv2.rotate(img, cv2.ROTATE_180)
        with mock.patch.object(fl, 'open_stream', return_value=FakeCap(img)), \
             mock.patch.object(fl.cv2, 'imshow'), mock.patch.object(fl.cv2, 'destroyWindow'), \
             mock.patch.object(fl.cv2, 'waitKey', return_value=-1):
            self.assertEqual(fl.select_route(), 'blue')

    def test_key_selects_without_camera(self):
        with mock.patch.object(fl.cv2, 'imshow'), mock.patch.object(fl.cv2, 'destroyWindow'), \
             mock.patch.object(fl.cv2, 'waitKey', return_value=ord('b')):
            self.assertEqual(fl.select_route(use_camera=False), 'blue')

    def test_q_quits(self):
        with mock.patch.object(fl.cv2, 'imshow'), mock.patch.object(fl.cv2, 'destroyWindow'), \
             mock.patch.object(fl.cv2, 'waitKey', return_value=ord('q')):
            self.assertIsNone(fl.select_route(use_camera=False))


class FakeGrabber:
    """Front camera for SignWatcher: returns the next picture from a list (None = no new frame)."""
    def __init__(self, frames):
        self.frames = list(frames)
    def read(self, timeout=0):
        if not self.frames:
            return False, None
        f = self.frames.pop(0)
        return (f is not None), (None if f is None else f.copy())
    def release(self):
        pass


class LiveSignTests(unittest.TestCase):
    def watcher(self, frames):
        return fl.SignWatcher(FakeGrabber(frames))

    def test_no_sign_means_no_route(self):
        w = self.watcher([floor()] * 20)
        for _ in range(20):
            self.assertIsNone(w.poll())
        mask, committed = fl.route_mask(hsv(track_img()), None, False)
        self.assertEqual(cv2.countNonZero(mask), 0)      # nothing followed, rover stays still

    def test_stable_sign_sets_route_then_switches(self):
        n = fl.MARKER_STABLE_FRAMES
        w = self.watcher([sign_img('white')] * n + [floor()] * 5 + [sign_img('blue')] * n)
        colors = [w.poll() for _ in range(2 * n + 5)]
        self.assertIsNone(colors[n - 2])                 # not yet stable
        self.assertEqual(colors[n - 1], 'white')
        self.assertEqual(colors[n + 4], 'white')         # sign removed: keeps the route
        self.assertEqual(colors[-2], 'white')            # blue not stable yet
        self.assertEqual(colors[-1], 'blue')
        self.assertIsNotNone(w.view)

    def test_brief_glimpse_does_not_switch(self):
        n = fl.MARKER_STABLE_FRAMES
        frames = [sign_img('white')] * (n - 1) + [floor()] + [sign_img('white')] * (n - 1)
        w = self.watcher(frames)
        self.assertTrue(all(w.poll() is None for _ in frames))

    def test_missing_frames_ignored(self):
        w = self.watcher([None, None])
        self.assertIsNone(w.poll())
        self.assertIsNone(w.poll())


class SignTestModeTests(unittest.TestCase):
    def test_reports_detected_sign_without_rover(self):
        n = fl.MARKER_STABLE_FRAMES
        grabber = FakeGrabber([floor()] * 3 + [sign_img('blue')] * n)
        with mock.patch.object(fl, 'socket_setup') as connect, \
             mock.patch.object(fl.cv2, 'imshow'), mock.patch.object(fl.cv2, 'destroyAllWindows'), \
             mock.patch.object(fl.cv2, 'waitKey', return_value=-1):
            self.assertEqual(fl.sign_test(grabber, max_loops=3 + n), 'blue')
            connect.assert_not_called()                  # never connects: rover can't move


class CalibratorWriteTests(unittest.TestCase):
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
        exec(src[src.index("TAPE_COLORS = {"):src.index("# Route sign detection")], ns)
        return ns

    def test_write_tape_leaves_markers(self):
        new = [((50, 90, 60), (80, 255, 255))]
        cc.write_to_follow_line('blue', new, self.path)
        ns = self.load()
        self.assertEqual(ns['TAPE_COLORS']['blue'], new)
        self.assertEqual(ns['MARKER_COLORS']['blue'], fl.MARKER_COLORS['blue'])
        self.assertEqual(ns['TAPE_COLORS']['orange'], fl.TAPE_COLORS['orange'])

    def test_write_marker_leaves_tape(self):
        new = [((0, 0, 190), (179, 30, 255))]
        cc.write_to_follow_line('white', new, self.path, marker=True)
        ns = self.load()
        self.assertEqual(ns['MARKER_COLORS']['white'], new)
        self.assertEqual(ns['TAPE_COLORS']['white'], fl.TAPE_COLORS['white'])

    def test_orange_baseline_comment_kept(self):
        cc.write_to_follow_line('orange', [((5, 100, 120), (20, 255, 255))], self.path)
        with open(self.path) as f:
            self.assertIn("# 'orange': [((0, 0, 20), (70, 255, 255))]", f.read())
        self.assertEqual(self.load()['TAPE_COLORS']['orange'], [((5, 100, 120), (20, 255, 255))])


class ComputeRangeTests(unittest.TestCase):
    rng = np.random.default_rng(1)

    def px(self, bgr, n=6000, noise=10):
        img = np.clip(np.array(bgr, float) + self.rng.normal(0, noise, (n // 50, 50, 3)), 0, 255).astype(np.uint8)
        return cv2.cvtColor(cv2.GaussianBlur(img, (5, 5), 0), cv2.COLOR_BGR2HSV).reshape(-1, 3)

    def test_easy_case_keeps_95_percent(self):
        ranges, kept, matched = cc.compute_range(self.px((20, 120, 240)),
                                                 np.concatenate([self.px((150, 170, 190)), self.px((128, 128, 128))]))
        self.assertGreaterEqual(kept, 0.95)
        self.assertLessEqual(matched, 0.01)

    def test_dark_green_on_dark_floor_drops_floor(self):
        # like the 2026-12-06 green tape: dark, dull green; old search matched 82% of the floor
        ranges, kept, matched = cc.compute_range(self.px((43, 57, 43)),
                                                 np.concatenate([self.px((55, 58, 62)), self.px((40, 45, 48))]))
        self.assertGreaterEqual(kept, 0.70)
        self.assertLessEqual(matched, 0.01)


def hsv_bgr(h, s_, v):
    return tuple(int(c) for c in cv2.cvtColor(np.uint8([[[h, s_, v]]]), cv2.COLOR_HSV2BGR)[0, 0])


# Ranges that overlap on purpose: pale orange (S 40-60) passes as orange AND white,
# bluish white passes as white AND blue.
OVERLAPPING = {'orange': [((10, 40, 120), (30, 255, 255))],
               'white': [((0, 0, 150), (179, 60, 255))],
               'blue': [((100, 30, 60), (130, 255, 255))]}
ORANGE_STRONG, ORANGE_PALE = hsv_bgr(20, 150, 220), hsv_bgr(20, 50, 220)   # pale = both orange and white
WHITE, WHITE_TINT = hsv_bgr(0, 5, 235), hsv_bgr(20, 50, 220)               # tint = both orange and white
WHITE_BLUISH = hsv_bgr(115, 40, 230)                                       # both white and blue
BLUE = hsv_bgr(115, 200, 160)


def striped(img, x0, x1, a, b, every=3):
    """Vertical tape from x0 to x1 in color a, with every 3rd row in color b."""
    img[:, x0:x1] = a
    img[::every, x0:x1] = b
    return img


class OverlapTests(unittest.TestCase):
    def setUp(self):
        self.patch = mock.patch.object(fl, 'TAPE_COLORS', OVERLAPPING)
        self.patch.start()

    def tearDown(self):
        self.patch.stop()

    def test_pale_orange_trunk_is_orange_not_white(self):
        img = striped(floor(), 148, 172, ORANGE_PALE, ORANGE_STRONG)    # mostly pale orange
        raw_white = fl.make_mask(hsv(img), OVERLAPPING['white'])
        self.assertGreater(cv2.countNonZero(raw_white), 1000)             # without the fix: "white"
        m = fl.tape_masks(hsv(img))
        self.assertEqual(cv2.countNonZero(m['white'][:, 152:168]), 0)
        self.assertGreater(cv2.countNonZero(m['orange'][:, 152:168]), 0.95 * 16 * H)

    def test_white_with_a_little_orange_is_white(self):
        img = striped(floor(), 230, 254, WHITE, WHITE_TINT)               # every 3rd row tinted
        m = fl.tape_masks(hsv(img))
        self.assertGreater(cv2.countNonZero(m['white'][:, 234:250]), 0.95 * 16 * H)
        self.assertEqual(cv2.countNonZero(m['orange'][:, 234:250]), 0)

    def test_bluish_white_is_white_and_blue_stays_blue(self):
        img = striped(floor(), 230, 254, WHITE, WHITE_BLUISH)
        img[:, 40:64] = BLUE
        m = fl.tape_masks(hsv(img))
        self.assertEqual(cv2.countNonZero(m['blue'][:, 234:250]), 0)
        self.assertGreater(cv2.countNonZero(m['white'][:, 234:250]), 0.95 * 16 * H)
        self.assertGreater(cv2.countNonZero(m['blue'][:, 44:60]), 0.95 * 16 * H)

    def test_white_route_turns_at_junction_with_pale_orange_trunk(self):
        img = striped(floor(), 148, 172, ORANGE_PALE, ORANGE_STRONG)     # trunk
        img[H - 90:, 172:260] = WHITE                                    # white branch touching the trunk
        mask, committed = fl.route_mask(hsv(img), 'white', False)
        self.assertTrue(committed)                                       # enough white: takes the branch
        self.assertEqual(cv2.countNonZero(mask[:, 152:168]), 0)          # and drops the orange trunk
        self.assertGreater(cv2.countNonZero(mask[H - 90:, 180:260]), 0.95 * 80 * 90)


class WhiteTests(unittest.TestCase):
    rng = np.random.default_rng(2)

    def px(self, bgr, n=6000, noise=8):
        img = np.clip(np.array(bgr, float) + self.rng.normal(0, noise, (n // 50, 50, 3)), 0, 255).astype(np.uint8)
        return cv2.cvtColor(cv2.GaussianBlur(img, (5, 5), 0), cv2.COLOR_BGR2HSV).reshape(-1, 3)

    def test_white_range_excludes_gray_floor_and_colored_tape(self):
        white = self.px((225, 228, 230))
        others = np.concatenate([self.px((110, 112, 108)), self.px((60, 62, 58)),      # gray floor
                                 self.px((40, 140, 235)), self.px((60, 160, 70))])     # orange, green tape
        ranges, kept, matched = cc.compute_range(white, others, 'white')
        self.assertGreaterEqual(kept, 0.9)
        self.assertLessEqual(matched, 0.01)
        (lo, hi), = ranges
        self.assertEqual((lo[0], hi[0]), (0, 179))       # any hue
        self.assertLess(hi[1], 255)                      # saturation capped: bright orange is not "white"

    def test_white_guess_is_not_orange_or_floor(self):
        for bgr in ((40, 140, 235), (130, 130, 130)):
            pix = cv2.cvtColor(np.uint8([[bgr]]), cv2.COLOR_BGR2HSV)
            self.assertEqual(int(fl.make_mask(pix, fl.TAPE_COLORS['white'])[0, 0]), 0)


if __name__ == "__main__":
    unittest.main()
