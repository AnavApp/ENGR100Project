"""Automatically find the HSV color range for a tape color.

Hold the camera over the tape, box the tape, then (recommended) show it bare
floor. The program samples both over many frames and picks the range that
keeps almost all of the tape while matching as little floor as possible.

  python color_calibrator.py orange            # downward camera
  python color_calibrator.py orange --write    # also update TAPE_COLORS in follow_line.py
  python color_calibrator.py yellow --write    # yellow arrival strip -> ARRIVAL_COLOR
  python color_calibrator.py red --front       # front camera (marker circles); prints only

Steps in the windows:
  1. Tape:  drag a box INSIDE the tape, then press Enter/Space (c cancels -> center box).
  2. Floor: point the camera at bare floor (no tape), press f.  Or press s to skip.
  3. Check: the live mask should show the tape white and the floor black.
            w = write to follow_line.py (needs --write)   r = redo   q = quit
"""

import argparse
import os
import re
import sys

import cv2
import numpy as np

import follow_line as fl

SAMPLE_FRAMES = 20          # frames averaged for each sample
TAPE_KEEP_MIN = 0.95        # the range must keep at least this share of tape pixels
FLOOR_MATCH_MAX = 0.01      # aim to match at most this share of floor pixels
HUE_PAD, SAT_PAD, VAL_PAD = 4, 15, 25   # safety margins around the measured tape colors
MAX_PIXELS = 20000          # pixels kept per sample, for speed


# ------------------------------------------------------------------ the math

def _subsample(pixels, rng=np.random.default_rng(0)):
    if len(pixels) > MAX_PIXELS:
        pixels = pixels[rng.choice(len(pixels), MAX_PIXELS, replace=False)]
    return pixels


def hue_window(hues):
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
    lo, hi = np.percentile(shifted, [2, 98])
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


def compute_range(tape, floor=None):
    """Pick an HSV range from tape pixels (and optional floor pixels), both N x 3 HSV.

    Returns (ranges, tape_kept, floor_matched).
    """
    tape = _subsample(np.asarray(tape))
    h_lo, h_hi = hue_window(tape[:, 0])
    s_base = max(0, int(np.percentile(tape[:, 1], 2)) - SAT_PAD)
    v_base = max(0, int(np.percentile(tape[:, 2], 2)) - VAL_PAD)
    best = to_ranges(h_lo, h_hi, s_base, v_base)
    if floor is None or len(floor) == 0:
        return best, share_matched(tape, best), None

    floor = _subsample(np.asarray(floor))
    # Raise the saturation and brightness floors until the floor drops out,
    # as long as nearly all of the tape is still kept.
    best_score = None
    for s_lo in range(s_base, 256, 5):
        for v_lo in range(v_base, 256, 10):
            ranges = to_ranges(h_lo, h_hi, s_lo, v_lo)
            kept = share_matched(tape, ranges)
            if kept < TAPE_KEEP_MIN:
                break  # raising V further only loses more tape
            matched = share_matched(floor, ranges)
            # Prefer: floor under the limit, then the most tape kept (widest margin).
            score = (matched <= FLOOR_MATCH_MAX, -matched if matched > FLOOR_MATCH_MAX else kept)
            if best_score is None or score > best_score:
                best_score, best = score, ranges
    return best, share_matched(tape, best), share_matched(floor, best)


def format_ranges(ranges):
    return "[" + ", ".join(f"(({a[0]}, {a[1]}, {a[2]}), ({b[0]}, {b[1]}, {b[2]}))"
                           for a, b in ranges) + "]"


def write_to_follow_line(color, ranges, path=os.path.join(fl.HERE, "follow_line.py")):
    """Replace this color's line in TAPE_COLORS (or ARRIVAL_COLOR for yellow)."""
    with open(path) as f:
        text = f.read()
    value = format_ranges(ranges)
    if color == "yellow":
        pattern = re.compile(r"^ARRIVAL_COLOR = \[.*\][ \t]*(#.*)?$", re.M)
        new = f"ARRIVAL_COLOR = {value}   # color_calibrator.py"
    else:
        pattern = re.compile(rf"^([ \t]*)'{re.escape(color)}':[ \t]*\[.*\],.*$", re.M)
        new = None
    match = pattern.search(text)
    if not match:
        raise ValueError(f"could not find the {color} line in {path}")
    if new is None:
        new = f"{match.group(1)}'{color}': {value},   # color_calibrator.py"
    with open(path, "w") as f:
        f.write(text[:match.start()] + new + text[match.end():])


# ------------------------------------------------------------------ camera UI

def read_hsv(cap, rotate):
    ok, frame = cap.read()
    if not ok:
        raise RuntimeError("lost the camera stream")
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


def wait_key(cap, rotate, title, text, keys):
    """Show the live camera with a hint until one of keys is pressed."""
    while True:
        frame, _ = read_hsv(cap, rotate)
        cv2.putText(frame, text, (5, 18), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (255, 255, 255), 2)
        cv2.imshow(title, frame)
        k = cv2.waitKey(1) & 0xFF
        if k in keys:
            return k


def main():
    parser = argparse.ArgumentParser(description="Find the HSV range for a tape color.")
    parser.add_argument("color", help="color name, e.g. orange, red, green, blue, yellow")
    parser.add_argument("--front", action="store_true", help="use the front (marker) camera")
    parser.add_argument("--write", action="store_true",
                        help="update follow_line.py with the result (downward camera only)")
    args = parser.parse_args()
    if args.write and args.front:
        print("--write only updates the tape colors; for markers, copy the printed line into MARKER_COLORS.")
        return 1

    url = fl.marker_url if args.front else fl.line_follow_url
    rotate = args.front and fl.MARKER_CAM_ROTATE_180
    cap = fl.open_stream(url)
    if not cap.isOpened():
        print(f"Could not open {url}. On ENGR100-400? Browser tabs on the camera closed?")
        return 1

    title = "Color calibrator"
    try:
        while True:
            # 1. tape
            wait_key(cap, rotate, title, "Hold camera still over the tape, press t", (ord("t"),))
            frame, _ = read_hsv(cap, rotate)
            box = cv2.selectROI(title, frame, showCrosshair=True, fromCenter=False)
            if box[2] < 5 or box[3] < 5:
                h, w = frame.shape[:2]
                box = (w // 2 - 20, h // 2 - 20, 40, 40)
                print("No box drawn; using a 40x40 box in the center.")
            print(f"Sampling the tape over {SAMPLE_FRAMES} frames...")
            tape = sample(cap, rotate, box)

            # 2. floor
            k = wait_key(cap, rotate, title,
                         "Now point at BARE FLOOR (no tape): f = sample, s = skip",
                         (ord("f"), ord("s")))
            floor = sample(cap, rotate) if k == ord("f") else None
            if floor is None:
                print("Floor skipped: the range may also match the floor. Sampling it is recommended.")

            # 3. compute and report
            ranges, kept, matched = compute_range(tape, floor)
            mean_bgr = cv2.cvtColor(np.median(tape, axis=0).astype(np.uint8).reshape(1, 1, 3),
                                    cv2.COLOR_HSV2BGR)[0, 0]
            print(f"\nTape median color: HSV {tuple(int(v) for v in np.median(tape, axis=0))}, "
                  f"RGB {tuple(int(v) for v in mean_bgr[::-1])}")
            print(f"Range keeps {kept:.1%} of the tape pixels", end="")
            print(f" and matches {matched:.1%} of the floor pixels." if matched is not None else ".")
            if matched is not None and matched > FLOOR_MATCH_MAX:
                print("  The floor is too close in color to separate fully; check the mask.")
            print(f"\n    '{args.color}': {format_ranges(ranges)},\n")

            # 4. live check
            while True:
                frame, hsv = read_hsv(cap, rotate)
                mask = fl.make_mask(hsv, ranges)
                share = 100.0 * cv2.countNonZero(mask) / mask.size
                cv2.putText(frame, f"{share:.0f}% of view matches | w write  r redo  q quit",
                            (5, 18), cv2.FONT_HERSHEY_SIMPLEX, 0.42, (255, 255, 255), 2)
                cv2.imshow(title, frame)
                cv2.imshow("Mask (tape should be white, floor black)", mask)
                k = cv2.waitKey(1) & 0xFF
                if k == ord("w"):
                    if args.write:
                        write_to_follow_line(args.color, ranges)
                        print(f"Updated '{args.color}' in follow_line.py.")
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
