"""Find the HSV color range for a tape color, using sliders on the live camera.

  python hsv_tuner.py orange          # downward camera, start from the current orange range
  python hsv_tuner.py green
  python hsv_tuner.py red --front     # front camera (marker circles)

Goal: in the "Mask" window the tape is solid white and EVERYTHING else
(floor, shadows, other tape, the robot) is black.
Tips: raise S low until the floor turns black; then narrow H around the tape.
Check with the rover over the tape AND over bare floor.

Keys (in a video window):  p  print the range to paste into TAPE_COLORS
                           q  quit (also prints the range)
"""

import sys

import cv2
import numpy as np

import follow_line as fl

WINDOW = "Sliders"


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    color = args[0] if args else "orange"
    url = fl.marker_url if "--front" in sys.argv else fl.line_follow_url
    start = fl.TAPE_COLORS.get(color, [((0, 100, 100), (179, 255, 255))])[0]

    cap = fl.open_stream(url)
    if not cap.isOpened():
        print(f"Could not open {url}. On ENGR100-400? Browser tabs on the camera closed?")
        return 1

    cv2.namedWindow(WINDOW)
    (hl, sl, vl), (hh, sh, vh) = start
    for name, value, top in [("H low", hl, 179), ("H high", hh, 179), ("S low", sl, 255),
                             ("S high", sh, 255), ("V low", vl, 255), ("V high", vh, 255)]:
        cv2.createTrackbar(name, WINDOW, value, top, lambda _: None)

    def current():
        g = lambda n: cv2.getTrackbarPos(n, WINDOW)
        return (g("H low"), g("S low"), g("V low")), (g("H high"), g("S high"), g("V high"))

    def report():
        low, high = current()
        print(f"\n    '{color}': [(({low[0]}, {low[1]}, {low[2]}), ({high[0]}, {high[1]}, {high[2]}))],")
        print("    (copy this whole line over the matching line in TAPE_COLORS at the top of follow_line.py)")

    print(__doc__)
    while True:
        ok, frame = cap.read()
        if not ok:
            print("Lost the camera stream.")
            break
        frame = cv2.GaussianBlur(frame, (5, 5), 0)
        hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)
        low, high = current()
        mask = cv2.inRange(hsv, np.array(low, np.uint8), np.array(high, np.uint8))
        share = 100.0 * cv2.countNonZero(mask) / mask.size
        cv2.putText(frame, f"{color}: {share:.0f}% of view matches", (0, 20),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 2)
        cv2.imshow("Camera", frame)
        cv2.imshow("Mask", mask)
        key = cv2.waitKey(1) & 0xFF
        if key == ord("p"):
            report()
        elif key == ord("q"):
            break

    report()
    cap.release()
    cv2.destroyAllWindows()
    return 0


if __name__ == "__main__":
    sys.exit(main())
