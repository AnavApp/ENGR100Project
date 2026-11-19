"""Checks for follow_line.py using drawn test images - no rover or camera needed.

Run from this folder:  python -m unittest test_follow_line -v
"""

import csv
import os
import tempfile
import unittest
from unittest import mock

import cv2
import numpy as np

import follow_line as fl

W, H = 320, 240
BGR = {'red': (0, 0, 220), 'green': (0, 200, 0), 'blue': (220, 0, 0), 'yellow': (0, 220, 220)}


def floor():
    return np.full((H, W, 3), 130, np.uint8)   # plain gray floor


def tape(img, color, x=W // 2, width=24):
    cv2.rectangle(img, (x - width // 2, 0), (x + width // 2, H - 1), BGR[color], -1)
    return img


def hsv(img):
    return cv2.cvtColor(img, cv2.COLOR_BGR2HSV)


class TapeTests(unittest.TestCase):
    def test_each_color_found(self):
        for color in ('red', 'green', 'blue'):
            with self.subTest(color=color):
                _, c, _ = fl.find_tape(hsv(tape(floor(), color)), color, False)
                self.assertIsNotNone(c)

    def test_other_colors_ignored(self):
        _, c, _ = fl.find_tape(hsv(tape(floor(), 'green')), 'red', False)
        self.assertIsNone(c)

    def test_red_across_hue_wrap(self):
        img = floor()
        cv2.rectangle(img, (150, 0), (170, H - 1), (60, 0, 220), -1)   # pinkish red, hue ~170+
        _, c, _ = fl.find_tape(hsv(img), 'red', False)
        self.assertIsNotNone(c)

    def test_plain_floors_are_not_orange(self):
        for bgr in [(130, 130, 130), (60, 60, 60), (150, 170, 190), (235, 235, 235)]:
            with self.subTest(floor=bgr):
                img = np.full((H, W, 3), bgr, np.uint8)
                _, c, _ = fl.find_tape(hsv(img), 'orange', False)
                self.assertIsNone(c)

    def test_orange_tape_found(self):
        img = floor()
        cv2.rectangle(img, (150, 0), (174, H - 1), (0, 140, 255), -1)
        _, c, _ = fl.find_tape(hsv(img), 'orange', False)
        self.assertIsNotNone(c)

    def test_blob_filling_view_is_not_tape(self):
        # Even with the lab's loose range, a "tape" covering the whole view is rejected
        _, c, _ = fl.find_tape(hsv(floor()), 'orange_lab', False)
        self.assertIsNone(c)

    def test_bare_floor_is_no_tape(self):
        _, c, _ = fl.find_tape(hsv(floor()), 'blue', False)
        self.assertIsNone(c)

    def test_fork_takes_selected_branch(self):
        img = tape(tape(floor(), 'red', x=80), 'blue', x=240)
        mask, c, _ = fl.find_tape(hsv(img), 'blue', False)
        x, _, w, _ = cv2.boundingRect(c)
        self.assertGreater(x, W // 2)               # the blue (right) branch
        err = fl.line_error((H, W, 3), mask, c)[0]
        self.assertLess(err, 0)                      # line right of center -> negative (lab sign)

    def test_error_sign_matches_lab(self):
        img = tape(floor(), 'green', x=100)          # tape left of center
        mask, c, _ = fl.find_tape(hsv(img), 'green', False)
        self.assertGreater(fl.line_error((H, W, 3), mask, c)[0], 0)

    def test_arrival_strip(self):
        img = tape(floor(), 'green')
        self.assertFalse(fl.detect_arrival(hsv(img)))
        cv2.rectangle(img, (40, 100), (280, 140), BGR['yellow'], -1)
        self.assertTrue(fl.detect_arrival(hsv(img)))

    def test_lab_error_at_image_midpoint_with_optional_slope_weight(self):
        img = floor()
        cv2.line(img, (60, 0), (180, H - 1), BGR['green'], 20)
        mask, contour, _ = fl.find_tape(hsv(img), 'green', False)
        for weight in (0, 65):
            with mock.patch.object(fl, 'angle_weight', weight), \
                 mock.patch.object(fl, 'CURVE_LOOKAHEAD_WEIGHT', 0):
                error, offset, slope, _, _ = fl.line_error(img.shape, mask, contour)
                self.assertAlmostEqual(offset, 40, delta=2)
                self.assertAlmostEqual(error, offset + weight * slope)

    def test_curve_cue_steers_toward_bend_with_bounded_correction(self):
        for direction in (-1, 1):
            img = floor()
            path = np.array([(160 + direction * 70, 60), (160 + direction * 70, 84),
                             (160, 120), (160, 239)], dtype=np.int32)
            cv2.polylines(img, [path], False, BGR['green'], 16)
            mask, contour, _ = fl.find_tape(hsv(img), 'green', False)
            error, offset, *_ = fl.line_error(img.shape, mask, contour)
            self.assertAlmostEqual(error - offset, -direction * fl.MAX_CURVE_CORRECTION_PX)

    def test_trunk_then_commit(self):
        black = [((0, 0, 0), (179, 255, 60))]
        with mock.patch.object(fl, 'TRUNK_COLOR', black):
            img = floor()
            cv2.rectangle(img, (150, 0), (170, H - 1), (20, 20, 20), -1)   # black trunk
            _, c, committed = fl.find_tape(hsv(img), 'green', False)
            self.assertIsNotNone(c)
            self.assertFalse(committed)
            _, _, committed = fl.find_tape(hsv(tape(img, 'green', x=250)), 'green', False)
            self.assertTrue(committed)


class MarkerTests(unittest.TestCase):
    def test_circle_classified(self):
        for color in ('red', 'green', 'blue'):
            with self.subTest(color=color):
                img = floor()
                cv2.circle(img, (160, 120), 40, BGR[color], -1)
                found = fl.classify_marker(hsv(img))
                self.assertIsNotNone(found)
                self.assertEqual(found[0], color)

    def test_square_and_strip_rejected(self):
        img = floor()
        cv2.rectangle(img, (100, 60), (220, 180), BGR['green'], -1)
        self.assertIsNone(fl.classify_marker(hsv(img)))
        self.assertIsNone(fl.classify_marker(hsv(tape(floor(), 'blue'))))

    def test_small_circle_rejected(self):
        img = floor()
        cv2.circle(img, (160, 120), 8, BGR['red'], -1)
        self.assertIsNone(fl.classify_marker(hsv(img)))


class FakeVideo:
    def __init__(self, frames):
        self.frames = list(frames)

    def read(self):
        return (True, self.frames.pop(0)) if self.frames else (False, None)

    def release(self):
        pass


class RouteStateTests(unittest.TestCase):
    """Runs follow_line() on a scripted sequence of frames and checks what is sent."""

    def run_route(self, frames, keys=None, stats=None):
        keys = list(keys or [])
        sent = []
        frame_times = (i / 4 for i in range(len(frames)))
        with mock.patch.object(cv2, 'VideoCapture', return_value=FakeVideo(frames)), \
             mock.patch.object(cv2, 'imshow'), mock.patch.object(cv2, 'destroyAllWindows'), \
             mock.patch.object(cv2, 'waitKey', side_effect=lambda *_: keys.pop(0) if keys else -1), \
             mock.patch.object(fl.time, 'monotonic', side_effect=frame_times), \
             mock.patch.object(fl, 'drain', return_value=None), \
             mock.patch.object(fl, 'send', side_effect=lambda _, msg: sent.append(msg)), \
             mock.patch('builtins.print'):
            result = fl.follow_line(mock.Mock(), 'green', stats)
        return result, sent

    def test_full_route(self):
        on = tape(floor(), 'green')
        off = floor()
        arrive = on.copy()
        cv2.rectangle(arrive, (40, 100), (280, 140), BGR['yellow'], -1)
        frames = [on] * 4 + [off] * 5 + [on] * 4 + [arrive] * 3 + [on] * 2
        result, msgs = self.run_route(frames)
        self.assertEqual(result, 'quit')                       # video ended
        self.assertEqual(msgs[:3], ['STOP'] * 3)               # waits for 3 good frames
        self.assertRegex(msgs[3], r'^-?\d+\.\d\d$')            # then drives
        lost_at = msgs.index('LOST')
        self.assertEqual(msgs[4:lost_at], ['HOLD'] * 4)
        self.assertEqual(lost_at, 4 + 4)                       # one second after the first missing frame
        after_lost = msgs[lost_at + 1:]
        self.assertEqual(after_lost[:3], ['STOP'] * 3)         # stopped until tape seen 3 frames
        self.assertIn('ARRIVED', msgs)
        arrived_at = msgs.index('ARRIVED')
        self.assertTrue(all(m == 'STOP' for m in msgs[arrived_at + 1:]))  # stays stopped
        self.assertEqual(msgs[-1], 'STOP')

    def test_short_tape_gap_keeps_steering(self):
        on = tape(floor(), 'green')
        _, msgs = self.run_route([on] * 4 + [floor()] * 4 + [on])
        self.assertEqual(msgs[4:8], ['HOLD'] * 4)
        self.assertRegex(msgs[8], r'^-?\d+\.\d\d$')
        self.assertNotIn('LOST', msgs)

    def test_no_tape_never_drives(self):
        _, msgs = self.run_route([floor()] * 10)
        self.assertTrue(all(m == 'STOP' for m in msgs))

    def test_quit_key_stops(self):
        result, msgs = self.run_route([tape(floor(), 'green')] * 10, keys=[-1] * 5 + [ord('q')])
        self.assertEqual(result, 'quit')
        self.assertEqual(msgs[-1], 'STOP')


    def test_stats_for_trial_log(self):
        on = tape(floor(), 'green')
        arrive = on.copy()
        cv2.rectangle(arrive, (40, 100), (280, 140), BGR['yellow'], -1)
        stats = {}
        self.run_route([on] * 4 + [floor()] * 5 + [on] * 4 + [arrive] * 3, stats=stats)
        self.assertEqual(stats['lost_count'], 1)
        self.assertEqual(stats['ended_by'], 'ARRIVED')
        self.assertIsNotNone(stats['drive_start'])
        self.assertGreaterEqual(stats['arrived_at'], stats['drive_start'])

    def test_stats_when_quit_early(self):
        stats = {}
        self.run_route([tape(floor(), 'green')] * 10, keys=[-1] * 5 + [ord('q')], stats=stats)
        self.assertEqual(stats['ended_by'], 'QUIT')
        self.assertIsNone(stats['arrived_at'])


class TrialLogTests(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.dir.name, 'trial_logs', 'trials.csv')

    def tearDown(self):
        self.dir.cleanup()

    def stats(self, arrived=True):
        s = {'run_start': 1000.0, 'drive_start': 1002.0, 'ended_at': 1020.0,
             'lost_count': 2, 'ended_by': 'ARRIVED' if arrived else 'QUIT',
             'arrived_at': 1015.5 if arrived else None}
        return s

    def log(self, stats, answers):
        answers = list(answers)
        with mock.patch('builtins.input', side_effect=lambda *_: answers.pop(0)), \
             mock.patch('builtins.print'), \
             mock.patch.object(fl, 'current_commit', return_value='abc1234'):
            return fl.log_trial(stats, 'blue', '200 g', 'full course', path=self.path)

    def rows(self):
        with open(self.path, newline='') as f:
            return list(csv.DictReader(f))

    def test_row_written_with_times(self):
        self.log(self.stats(), ['', 'one obstacle stop'])
        r = self.rows()[0]
        self.assertEqual(r['trial'], '1')
        self.assertEqual(r['route'], 'blue')
        self.assertEqual(r['success'], 'yes')            # Enter = default yes after arrival
        self.assertEqual(r['time_to_arrival_s'], '13.5')
        self.assertEqual(r['run_time_s'], '20.0')
        self.assertEqual(r['tape_lost_count'], '2')
        self.assertEqual(r['commit'], 'abc1234')
        self.assertEqual((r['payload'], r['course']), ('200 g', 'full course'))
        self.assertEqual(r['notes'], 'one obstacle stop')

    def test_operator_can_mark_failure(self):
        self.log(self.stats(), ['n', 'took the red branch'])
        self.assertEqual(self.rows()[0]['success'], 'no')

    def test_no_arrival_defaults_to_failure(self):
        self.log(self.stats(arrived=False), ['', ''])
        r = self.rows()[0]
        self.assertEqual(r['success'], 'no')
        self.assertEqual(r['time_to_arrival_s'], '')

    def test_trials_numbered_and_appended(self):
        for _ in range(3):
            self.log(self.stats(), ['', ''])
        self.assertEqual([r['trial'] for r in self.rows()], ['1', '2', '3'])


if __name__ == '__main__':
    unittest.main()
