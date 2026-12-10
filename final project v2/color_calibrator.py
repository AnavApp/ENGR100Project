"""Automatically find the HSV color range for a tape color.

Hold the camera over the tape, box the tape, then (recommended) show it bare
floor. The program samples both over many frames and picks the range that
keeps almost all of the tape while matching as little floor as possible.

  python color_calibrator.py orange            # downward camera
  python color_calibrator.py orange --write    # also update TAPE_COLORS in follow_line.py
  python color_calibrator.py yellow --write    # yellow arrival strip -> ARRIVAL_COLOR
  python color_calibrator.py white --front --write # front camera: route sign color -> MARKER_COLORS

Steps in the windows:
  1. Tape:  drag a box INSIDE the tape, then press Enter/Space (c cancels -> center box).
  2. Floor: show what the range must NOT match (floor, other tape colors) and press f.
            Up to 4 samples, each from a different spot: f = add another, c = done.
            Or press s to skip.
  3. Check: the live mask should show the tape white and the floor black.
            w = write to follow_line.py (needs --write)   r = redo   q = quit
"""

import argparse
import os
import re
import sys
from datetime import date

import cv2
import numpy as np

import follow_line as fl

SAMPLE_FRAMES = 20          # frames averaged for each sample
TAPE_KEEP_MIN = 0.95        # the range must keep at least this share of tape pixels
FLOOR_MATCH_MAX = 0.01      # aim to match at most this share of floor pixels
HUE_PAD, SAT_PAD, VAL_PAD = 4, 15, 25   # safety margins around the measured tape colors
MAX_PIXELS = 20000          # pixels kept per sample, for speed
KEEP_TIERS = (0.95, 0.90, 0.80, 0.70)   # if the floor can't be dropped at 95%, accept keeping less tape
HUE_PERCENTILES = ((2, 98), (5, 95), (10, 90))   # also try narrower hue windows
MAX_EXCLUDE_SAMPLES = 4     # floor/other-color samples ("f") per calibration: floor + 3 other tape colors
READ_RETRIES = 10           # failed frame reads in a row before giving up (front camera is slow)
OPEN_TIMEOUT_MS = 10000


# ------------------------------------------------------------------ the math

def _subsample(pixels, rng=np.random.default_rng(0)):
    if len(pixels) > MAX_PIXELS:
        pixels = pixels[rng.choice(len(pixels), MAX_PIXELS, replace=False)]
    return pixels


def hue_window(hues, pct=(2, 98)):
    """Smallest hue interval (circular, 0-179) holding 2nd-98th percentile of the tape.

    Returns (low, high). low > high means the interval wraps past 179 to 0 (red).
    """
    counts = np.bincount(hues.astype(int) % 180, minlength=180)
    # Put the cut at the middle of the widest run of empty hues, so the tape's
    # hues are not split in two by the 0/179 boundary.
    empty = counts == 0
    best_len, best_mid, i = -1, 0, 0
    doubled = np.concatenate([empty, empty])
    while i < 180:
        if doubled[i]:
            j = i
            while j < i + 180 and doubled[j]:
                j += 1
            if j - i > best_len:
                best_len, best_mid = j - i, (i + j) // 2
            i = j
        else:
            i += 1
    shift = best_mid % 180 if best_len > 0 else 0
    shifted = (hues.astype(int) - shift) % 180
    lo, hi = np.percentile(shifted, list(pct))
    lo = int(np.floor(lo)) - HUE_PAD
    hi = int(np.ceil(hi)) + HUE_PAD
    if hi - lo >= 179:
        return 0, 179
    return (lo + shift) % 180, (hi + shift) % 180


def to_ranges(h_lo, h_hi, s_lo, v_lo):
    """HSV range list in follow_line format; split in two if the hue wraps."""
    if h_lo <= h_hi:
        return [((h_lo, s_lo, v_lo), (h_hi, 255, 255))]
    return [((0, s_lo, v_lo), (h_hi, 255, 255)), ((h_lo, s_lo, v_lo), (179, 255, 255))]


def share_matched(pixels, ranges):
    """Share of HSV pixels (N x 3) inside any of the ranges."""
    if pixels is None or len(pixels) == 0:
        return 0.0
    img = pixels.reshape(-1, 1, 3).astype(np.uint8)
    return cv2.countNonZero(fl.make_mask(img, ranges)) / len(pixels)


LOW_SAT_COLORS = ("white",)  # found by low saturation + brightness instead of hue


def pick_best(results):
    """From (kept, matched, ranges) tries: floor under the limit while keeping as much
    tape as possible (prefer 95% kept); otherwise the least floor among ranges keeping 80%."""
    for keep_min in KEEP_TIERS:
        ok = [r for r in results if r[0] >= keep_min and r[1] <= FLOOR_MATCH_MAX]
        if ok:
            return max(ok, key=lambda r: (r[0], -r[1]))
    usable = [r for r in results if r[0] >= 0.80] or results
    return min(usable, key=lambda r: (r[1], -r[0]))


def compute_range_white(tape, floor=None):
    """White: any hue, saturation BELOW a limit, brightness above a limit.

    Returns (ranges, tape_kept, floor_matched).
    """
    tape = _subsample(np.asarray(tape))
    s_hi_base = min(255, int(np.percentile(tape[:, 1], 98)) + SAT_PAD)
    v_base = max(0, int(np.percentile(tape[:, 2], 2)) - VAL_PAD)
    widest = [((0, 0, v_base), (179, s_hi_base, 255))]
    if floor is None or len(floor) == 0:
        return widest, share_matched(tape, widest), None
    floor = _subsample(np.asarray(floor))
    # Lower the saturation limit and raise the brightness limit until the floor
    # and the colored tapes drop out, keeping as much white tape as possible.
    results = []
    for s_hi in range(s_hi_base, -1, -5):
        for v_lo in range(v_base, 256, 10):
            ranges = [((0, 0, v_lo), (179, s_hi, 255))]
            kept = share_matched(tape, ranges)
            if kept < KEEP_TIERS[-1]:
                break
            results.append((kept, share_matched(floor, ranges), ranges))
    if not results:
        return widest, share_matched(tape, widest), share_matched(floor, widest)
    kept, matched, ranges = pick_best(results)
    return ranges, kept, matched


def compute_range(tape, floor=None, color=None):
    """Pick an HSV range from tape pixels (and optional floor pixels), both N x 3 HSV.

    Returns (ranges, tape_kept, floor_matched).
    """
    if color in LOW_SAT_COLORS:
        return compute_range_white(tape, floor)
    tape = _subsample(np.asarray(tape))
    s_base = max(0, int(np.percentile(tape[:, 1], 2)) - SAT_PAD)
    v_base = max(0, int(np.percentile(tape[:, 2], 2)) - VAL_PAD)
    h_lo, h_hi = hue_window(tape[:, 0])
    widest = to_ranges(h_lo, h_hi, s_base, v_base)
    if floor is None or len(floor) == 0:
        return widest, share_matched(tape, widest), None

    floor = _subsample(np.asarray(floor))
    # Try narrower hue windows and higher saturation/brightness floors, and
    # keep every combination's (tape kept, floor matched).
    results = []
    for pct in HUE_PERCENTILES:
        h_lo, h_hi = hue_window(tape[:, 0], pct)
        for s_lo in range(s_base, 256, 5):
            for v_lo in range(v_base, 256, 10):
                ranges = to_ranges(h_lo, h_hi, s_lo, v_lo)
                kept = share_matched(tape, ranges)
                if kept < KEEP_TIERS[-1]:
                    break  # raising V further only loses more tape
                results.append((kept, share_matched(floor, ranges), ranges))
    if not results:
        return widest, share_matched(tape, widest), share_matched(floor, widest)

    kept, matched, ranges = pick_best(results)
    return ranges, kept, matched


def format_ranges(ranges):
    return "[" + ", ".join(f"(({a[0]}, {a[1]}, {a[2]}), ({b[0]}, {b[1]}, {b[2]}))"
                           for a, b in ranges) + "]"


def write_to_follow_line(color, ranges, path=os.path.join(fl.HERE, "follow_line.py"), marker=False):
    """Replace this color's line in TAPE_COLORS, or in MARKER_COLORS if marker
    is True (or ARRIVAL_COLOR for yellow)."""
    with open(path) as f:
        text = f.read()
    value = format_ranges(ranges)
    section = "MARKER_COLORS = {" if marker else "TAPE_COLORS = {"
    start = text.find(section)
    if start < 0:
        raise ValueError(f"no {section[:-4]} in {path}")
    if color == "yellow" and not marker:
        pattern = re.compile(r"^ARRIVAL_COLOR = \[.*\][ \t]*(#.*)?$", re.M)
        new = f"ARRIVAL_COLOR = {value}   # color_calibrator.py"
    else:
        pattern = re.compile(rf"^([ \t]*)'{re.escape(color)}':[ \t]*\[.*\],.*$", re.M)
        new = None
    match = pattern.search(text, 0 if color == "yellow" and not marker else start)
    if not match:
        raise ValueError(f"could not find the {color} line in {path}")
    if new is None:
        new = f"{match.group(1)}'{color}': {value},   # color_calibrator.py {date.today()}"
    with open(path, "w") as f:
        f.write(text[:match.start()] + new + text[match.end():])


# ------------------------------------------------------------------ camera UI

def read_hsv(cap, rotate):
    for _ in range(READ_RETRIES):
        ok, frame = cap.read()
        if ok and frame is not None:
            break
    else:
        raise RuntimeError("No frames from the camera. Check it with net_check.sh, "
                           "close any browser tabs showing it, and try again.")
    if rotate:
        frame = cv2.rotate(frame, cv2.ROTATE_180)
    frame = cv2.GaussianBlur(frame, (5, 5), 0)          # same as follow_line.py
    return frame, cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)


def sample(cap, rotate, box=None):
    """HSV pixels from SAMPLE_FRAMES frames (inside box if given)."""
    pixels = []
    for _ in range(SAMPLE_FRAMES):
        _, hsv = read_hsv(cap, rotate)
        if box is not None:
            x, y, w, h = box
            hsv = hsv[y:y + h, x:x + w]
        pixels.append(hsv.reshape(-1, 3))
    return np.concatenate(pixels)


def draw_lines(frame, lines):
    """Short lines of text, top-left, white with a black outline (fits a 320 px frame)."""
    for i, line in enumerate(lines):
        y = 16 + 16 * i
        cv2.putText(frame, line, (4, y), cv2.FONT_HERSHEY_SIMPLEX, 0.42, (0, 0, 0), 3)
        cv2.putText(frame, line, (4, y), cv2.FONT_HERSHEY_SIMPLEX, 0.42, (255, 255, 255), 1)


def wait_key(cap, rotate, title, lines, keys):
    """Show the live camera with hint lines until one of keys is pressed."""
    while True:
        frame, _ = read_hsv(cap, rotate)
        draw_lines(frame, lines)
        cv2.imshow(title, frame)
        k = cv2.waitKey(1) & 0xFF
        if k in keys:
            return k


def main():
    parser = argparse.ArgumentParser(description="Find the HSV range for a tape color.")
    parser.add_argument("color", help="color name: orange, white, blue")
    parser.add_argument("--front", action="store_true", help="use the front (marker) camera")
    parser.add_argument("--write", action="store_true",
                        help="update follow_line.py with the result (TAPE_COLORS, or MARKER_COLORS with --front)")
    args = parser.parse_args()

    url = fl.marker_url if args.front else fl.line_follow_url
    rotate = args.front and fl.MARKER_CAM_ROTATE_180
    cap = fl.open_stream(url, OPEN_TIMEOUT_MS)
    if not cap.isOpened():
        print(f"Could not open {url}. On ENGR100-400? Browser tabs on the camera closed?")
        return 1

    title = "Color calibrator"
    try:
        while True:
            # 1. tape
            what = "card" if args.front else "tape"
            wait_key(cap, rotate, title, [f"Hold still on the {what}", "t = start"], (ord("t"),))
            frame, _ = read_hsv(cap, rotate)
            box = cv2.selectROI(title, frame, showCrosshair=True, fromCenter=False)
            if box[2] < 5 or box[3] < 5:
                h, w = frame.shape[:2]
                box = (w // 2 - 20, h // 2 - 20, 40, 40)
                print("No box drawn; using a 40x40 box in the center.")
            print(f"Sampling the tape over {SAMPLE_FRAMES} frames...")
            tape = sample(cap, rotate, box)

            # 2. floor / other colors: up to MAX_EXCLUDE_SAMPLES samples, combined
            what_not = ("the background" if args.front
                        else "FLOOR / OTHER TAPE" if args.color in ("orange", "white", "pink", "blue", "green", "red")
                        else "BARE FLOOR")
            samples = []
            while len(samples) < MAX_EXCLUDE_SAMPLES:
                n = len(samples)
                if n == 0:
                    lines = [f"Show {what_not}", f"(no {args.color} in view)", "f = sample   s = skip"]
                    keys = (ord("f"), ord("s"))
                else:
                    lines = [f"Sample {n}/{MAX_EXCLUDE_SAMPLES} taken. Move to",
                             f"more {what_not} (no {args.color})", "f = add sample   c = done"]
                    keys = (ord("f"), ord("c"))
                k = wait_key(cap, rotate, title, lines, keys)
                if k != ord("f"):
                    break
                samples.append(sample(cap, rotate))
                print(f"Sample {len(samples)}/{MAX_EXCLUDE_SAMPLES} of {what_not.lower()} taken.")
            floor = np.concatenate(samples) if samples else None
            if floor is None:
                print("Floor skipped: the range may also match the floor. Sampling it is recommended.")

            # 3. compute and report
            ranges, kept, matched = compute_range(tape, floor, args.color)
            mean_bgr = cv2.cvtColor(np.median(tape, axis=0).astype(np.uint8).reshape(1, 1, 3),
                                    cv2.COLOR_HSV2BGR)[0, 0]
            print(f"\nTape median color: HSV {tuple(int(v) for v in np.median(tape, axis=0))}, "
                  f"RGB {tuple(int(v) for v in mean_bgr[::-1])}")
            print(f"Range keeps {kept:.1%} of the tape pixels", end="")
            print(f" and matches {matched:.1%} of the floor pixels." if matched is not None else ".")
            if matched is not None and matched > FLOOR_MATCH_MAX:
                print("  WARNING: the floor is too close in color to separate. Don't save this range.")
                print("  Try a brighter spot, box only the middle of the tape, and sample the floor right next to it.")
            elif kept < KEEP_TIERS[0]:
                print(f"  Kept only {kept:.0%} of the tape to drop the floor: check the tape stays solid white in the mask.")
            print(f"\n    '{args.color}': {format_ranges(ranges)},\n")

            # 4. live check
            while True:
                frame, hsv = read_hsv(cap, rotate)
                mask = fl.make_mask(hsv, ranges)
                share = 100.0 * cv2.countNonZero(mask) / mask.size
                draw_lines(frame, [f"{share:.0f}% of view matches", "w = save  r = redo  q = quit"])
                cv2.imshow(title, frame)
                cv2.imshow("Mask (tape should be white, floor black)", mask)
                k = cv2.waitKey(1) & 0xFF
                if k == ord("w"):
                    if args.write:
                        try:
                            write_to_follow_line(args.color, ranges, marker=args.front)
                            where = "MARKER_COLORS" if args.front else "TAPE_COLORS"
                            print(f"Updated '{args.color}' in {where} in follow_line.py.")
                        except ValueError as e:
                            print(f"Not written: {e}")
                    else:
                        print("Run with --write to update follow_line.py, or copy the line above.")
                elif k in (ord("r"), ord("q")):
                    break
            if k == ord("q"):
                break
            cv2.destroyWindow("Mask (tape should be white, floor black)")
    except RuntimeError as e:
        print(e)
        return 1
    finally:
        cap.release()
        cv2.destroyAllWindows()
    return 0


if __name__ == "__main__":
    sys.exit(main())
