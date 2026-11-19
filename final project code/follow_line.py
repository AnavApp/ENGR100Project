"""Supply-rover line follower.

Built on the working lab file line_follow/partB_line_follow/follow_line.py.
The tape detection, line fit and error formula are the lab's, unchanged.
The PID still runs on the ESP32 (pid_esp32) with the lab's tuned gains.

Added for the project:
  1. Red / green / blue route selection - from the front marker camera, or by
     pressing r/g/b, or with --color.
  2. Stop when the tape is lost - sends LOST (Nano stops and beeps), then keeps
     sending STOP until the tape has been seen again for a few frames.
  3. (Obstacle sensors and buzzer are handled on the Nano: pid_receive_arduino.)
  4. Fork and arrival - only the selected color is followed, so at a fork the
     rover takes the branch of its color. A strip of ARRIVAL_COLOR across the
     tape stops the rover (ARRIVED) until you press n for a new delivery.

Messages sent to the ESP32 (one per line):
  "<error>"  e.g. "-12.50"  -> PID -> "left,right,dir" to the Nano
  STOP / LOST / ARRIVED     -> passed to the Nano, which stops

Run:  python follow_line.py                  (pick the route with the marker camera)
      python follow_line.py --color green    (skip the marker)
      python follow_line.py --color orange   (orange tape; calibrate with hsv_tuner.py)
Keys (in a video window): r/g/b pick a route, n new delivery after arriving, q quit.

Trial log: after each delivery the terminal asks whether it counts as a
success and for notes, then adds one row to trial_logs/trials.csv.
      python follow_line.py --payload "200 g gauze" --course "full course, room 1500"
      python follow_line.py --no-log      (practice runs, nothing saved)
"""

import argparse
import csv
import cv2
import os
import subprocess
import socket
import numpy as np
import time
from datetime import datetime

LINE_FOLLOW_IP = '192.168.50.227'   # downward camera + PID ESP32 (pid_esp32)
MARKER_CAM_IP = '192.168.50.228'    # front camera (marker_cam_esp32)
TCP_PORT = 5005

line_follow_url = 'http://' + LINE_FOLLOW_IP + '/stream'
marker_url = 'http://' + MARKER_CAM_IP + '/stream'

# The front camera is mounted upside down; turn its picture the right way up.
# (Do not do this for the downward camera: the lab steering was tuned on its raw picture.)
MARKER_CAM_ROTATE_180 = True

angle_weight = 0.0    # Part B lab weight on the fitted tape slope
CURVE_LOOKAHEAD_ROW = 0.35
CURVE_LOOKAHEAD_WEIGHT = 0.35
MAX_CURVE_CORRECTION_PX = 15.0

# ---------------------------------------------------------------- colors (HSV)
# OpenCV hue runs 0-179. Red sits at both ends, so it needs two ranges.
# These are starting values: calibrate them under the classroom lighting.
TAPE_COLORS = {
    'red':   [((0, 120, 70), (8, 255, 255)), ((170, 120, 70), (179, 255, 255))],
    'green': [((40, 80, 50), (85, 255, 255))],
    'blue':  [((95, 120, 50), (130, 255, 255))],
    # Orange: starting guess - calibrate with hsv_tuner.py. The lab's range
    # (orange_lab) has S low = 0, so it also matches gray, beige and white floor;
    # then the rover never notices it has left the tape.
    'orange': [((0, 10, 100), (49, 255, 255))],   # calibrated with hsv_tuner.py, 2026-11-18
    'orange_lab': [((0, 0, 20), (70, 255, 255))],   # the lab's low_orange / high_orange
}

# Destination circles shown to the front camera. Same ranges as the tape by
# default; change these if the front camera sees the colors differently.
MARKER_COLORS = {c: TAPE_COLORS[c] for c in ('red', 'green', 'blue')}

# If the routes share a common stretch of tape before the fork, set its color
# here, e.g. TRUNK_COLOR = [((0, 0, 0), (179, 255, 60))] for black tape.
# None means each route is its own color from the start.
TRUNK_COLOR = None

# Arrival marker: a strip of this color laid across the tape (yellow by default).
ARRIVAL_COLOR = [((20, 100, 100), (35, 255, 255))]

# ------------------------------------------------------------------ thresholds
MIN_LINE_AREA = 400          # px; smaller blobs are noise, not tape
MAX_LINE_FRACTION = 0.5      # a 'tape' blob covering more than this share of the view is floor, not tape
LOSS_TIMEOUT_S = 1.0         # continuous time without tape before stopping
REACQUIRE_FRAMES = 3         # this many frames with tape -> drive again
FORK_SWITCH_AREA = 1500      # px of selected color needed to leave the trunk
ARRIVAL_MIN_AREA = 3000      # px; the arrival strip must be at least this big
ARRIVAL_FRAMES = 3           # ...and seen this many frames in a row
MARKER_MIN_RADIUS = 15       # px; the circle must be at least this big
MARKER_MIN_CIRCULARITY = 0.75  # 1.0 is a perfect circle
MARKER_MIN_FILL = 0.8        # share of its enclosing circle the shape fills (square: 0.64)
MARKER_STABLE_FRAMES = 8     # same color this many frames in a row -> selected

DRAW_COLORS = {'red': (0, 0, 255), 'green': (0, 255, 0), 'blue': (255, 0, 0),
               'orange': (0, 165, 255), 'orange_lab': (0, 165, 255)}

HERE = os.path.dirname(os.path.abspath(__file__))
TRIAL_LOG = os.path.join(HERE, 'trial_logs', 'trials.csv')
TRIAL_FIELDS = ['trial', 'date', 'start_time', 'commit', 'route', 'payload', 'course',
                'ended_by', 'time_to_arrival_s', 'run_time_s', 'tape_lost_count',
                'success', 'notes']


# ===================================================================== network

STREAM_TIMEOUT_MS = 3000     # give up on a camera that sends nothing for this long


def open_stream(url):
    """Open an ESP32-CAM stream that gives up after STREAM_TIMEOUT_MS of silence.

    OpenCV's default waits 30 s when a camera freezes or resets.
    """
    params = [cv2.CAP_PROP_OPEN_TIMEOUT_MSEC, STREAM_TIMEOUT_MS,
              cv2.CAP_PROP_READ_TIMEOUT_MSEC, STREAM_TIMEOUT_MS]
    try:
        return cv2.VideoCapture(url, cv2.CAP_FFMPEG, params)
    except (cv2.error, TypeError):
        return cv2.VideoCapture(url)


def socket_setup():
    line_follow_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)

    print(f"Connecting to Line-Following ESP32 at {LINE_FOLLOW_IP}:{TCP_PORT}...")
    line_follow_sock.connect((LINE_FOLLOW_IP, TCP_PORT))
    print("Successfully connected to Line Folllowing ESP32.")

    # make each socket non-blocking
    line_follow_sock.setblocking(False)

    return line_follow_sock


def send(sock, msg):
    sock.sendall((msg + "\n").encode("utf-8"))


def drain(sock, last_reply):
    """Read and discard the PID values the ESP32 echoes back.

    The lab code never read them, so after several minutes the laptop's
    receive buffer would fill up and the ESP32 could stall. Returns the most
    recent complete reply (for display).
    """
    data = b""
    while True:
        try:
            chunk = sock.recv(4096)
        except BlockingIOError:
            break
        if not chunk:
            raise ConnectionError("ESP32 closed the connection")
        data += chunk
    lines = [l.strip() for l in data.decode("utf-8", "replace").split("\n") if l.strip()]
    return lines[-1] if lines else last_reply


# ===================================================================== vision

def make_mask(hsv, ranges):
    mask = None
    for low, high in ranges:
        m = cv2.inRange(hsv, np.array(low, dtype=np.uint8), np.array(high, dtype=np.uint8))
        mask = m if mask is None else cv2.bitwise_or(mask, m)
    return mask


def find_tape(hsv, color, committed):
    """Mask of the tape to follow and its largest contour (or None).

    With a trunk color set, the trunk and the selected color are both followed
    until enough of the selected color is in view (the fork), then only the
    selected color. Other route colors are never followed.
    """
    mask = make_mask(hsv, TAPE_COLORS[color])
    if TRUNK_COLOR is not None and not committed:
        if cv2.countNonZero(mask) >= FORK_SWITCH_AREA:
            committed = True
        else:
            mask = cv2.bitwise_or(mask, make_mask(hsv, TRUNK_COLOR))

    # Fill small holes in detection (lab)
    hole_kernel = np.ones((5, 5), np.uint8)
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, hole_kernel)

    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    best = None
    if contours:
        best = max(contours, key=cv2.contourArea)
        area = cv2.contourArea(best)
        if area < MIN_LINE_AREA or area > MAX_LINE_FRACTION * mask.shape[0] * mask.shape[1]:
            best = None
    return mask, best, committed


def line_error(shape, mask, bestContour):
    """Use the Part B midpoint error with a bounded cue from visible tape ahead."""
    center_of_frame = np.array([shape[1] / 2, shape[0] / 2], int)

    # Fit line to contour
    fill = np.zeros_like(mask)
    cv2.drawContours(fill, [bestContour], -1, 255, -1)
    points = []
    for y in range(shape[0]):
        xs = np.where(fill[y] > 0)[0]
        if len(xs) > 0:
            x = (xs[0] + xs[-1]) / 2
            points.append((x, y))

    points = np.array(points)
    slope, intercept = np.polyfit(points[:, 1], points[:, 0], 1)

    # Offset error
    y_ref = shape[0] / 2
    x_ref = y_ref * slope + intercept
    offset_error = center_of_frame[0] - x_ref

    # Angle error (slope relative to vertical)
    angle_error = slope

    error = offset_error + angle_weight * angle_error
    # Compare observed row centers so a bend can add steering even when the
    # straight fit averages it away. Skip this cue when either row is missing.
    ahead_y = int(shape[0] * CURVE_LOOKAHEAD_ROW)
    mid_y = int(y_ref)
    ahead_x = points[np.abs(points[:, 1] - ahead_y) <= 2, 0]
    mid_x = points[np.abs(points[:, 1] - mid_y) <= 2, 0]
    if len(ahead_x) and len(mid_x):
        ahead_shift = np.median(mid_x) - np.median(ahead_x)
        error += np.clip(CURVE_LOOKAHEAD_WEIGHT * ahead_shift,
                         -MAX_CURVE_CORRECTION_PX, MAX_CURVE_CORRECTION_PX)
    return error, offset_error, angle_error, slope, intercept


def detect_arrival(hsv):
    """True if a large strip of ARRIVAL_COLOR lies across the view."""
    mask = make_mask(hsv, ARRIVAL_COLOR)
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8))
    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    if not contours:
        return False
    c = max(contours, key=cv2.contourArea)
    _, _, w, h = cv2.boundingRect(c)
    return cv2.contourArea(c) >= ARRIVAL_MIN_AREA and w >= h


def classify_marker(hsv):
    """Best red/green/blue circle in view: (color, center, radius) or None.

    Same approach as the lab's ball_detect.py (HSV mask, open/close,
    minEnclosingCircle), plus two roundness checks so tape strips, squares
    and other shapes are ignored.
    """
    kernel = np.ones((5, 5), np.uint8)
    candidates = []
    for color, ranges in MARKER_COLORS.items():
        mask = make_mask(hsv, ranges)
        mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, kernel)
        mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, kernel)
        contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        for c in contours:
            area = cv2.contourArea(c)
            perimeter = cv2.arcLength(c, True)
            if area <= 0 or perimeter <= 0:
                continue
            circularity = 4 * np.pi * area / (perimeter ** 2)
            (x, y), radius = cv2.minEnclosingCircle(c)
            fill = area / (np.pi * radius ** 2) if radius > 0 else 0
            if (radius >= MARKER_MIN_RADIUS and circularity >= MARKER_MIN_CIRCULARITY
                    and fill >= MARKER_MIN_FILL):
                candidates.append((area, color, (int(x), int(y)), int(radius)))
    if not candidates:
        return None
    candidates.sort(reverse=True)
    best = candidates[0]
    # Two different colors of about the same size: too ambiguous to pick
    if len(candidates) > 1 and candidates[1][1] != best[1] and candidates[1][0] > 0.8 * best[0]:
        return None
    return best[1], best[2], best[3]


# ============================================================ choose a route

def select_destination(sock, use_camera=True):
    """Wait for a destination: a stable marker circle, or r/g/b in the window.

    Keeps sending STOP so the rover stays still. Returns the color, or None to quit.
    """
    cap = open_stream(marker_url) if use_camera else None
    camera_ok = cap is not None and cap.isOpened()
    if use_camera and not camera_ok:
        print(f"Marker camera not available at {marker_url}; press r, g or b in the window.")
    else:
        print("Show a red, green or blue circle to the front camera (or press r/g/b).")

    last_color, streak, reply, chosen = None, 0, None, None
    keys = {ord('r'): 'red', ord('g'): 'green', ord('b'): 'blue'}
    while chosen is None:
        send(sock, "STOP")
        reply = drain(sock, reply)

        if camera_ok:
            ret, frame = cap.read()
            if not ret:
                print("Couldn't read marker camera frame; press r, g or b in the window.")
                camera_ok = False
            elif MARKER_CAM_ROTATE_180:
                frame = cv2.rotate(frame, cv2.ROTATE_180)
        if camera_ok:
            frame = cv2.GaussianBlur(frame, (5, 5), 0)
            found = classify_marker(cv2.cvtColor(frame, cv2.COLOR_BGR2HSV))
            if found is None:
                last_color, streak = None, 0
            else:
                color, center, radius = found
                streak = streak + 1 if color == last_color else 1
                last_color = color
                cv2.circle(frame, center, radius, DRAW_COLORS[color], 2)
                cv2.putText(frame, f"{color} {streak}/{MARKER_STABLE_FRAMES}", (0, 40),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.6, DRAW_COLORS[color], 2)
                if streak >= MARKER_STABLE_FRAMES:
                    chosen = color
        else:
            frame = np.zeros((240, 320, 3), np.uint8)
        cv2.putText(frame, "Destination: show marker or press r/g/b (q quits)", (0, 15),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.4, (255, 255, 255), 1)
        cv2.imshow("Destination Marker", frame)

        key = cv2.waitKey(1 if camera_ok else 50) & 0xFF
        if key in keys:
            chosen = keys[key]
        elif key == ord('q'):
            break

    if cap is not None:
        cap.release()
    cv2.destroyWindow("Destination Marker")
    cv2.waitKey(1)
    return chosen


# ============================================================ follow the route

def follow_line(sock, color, stats=None):
    """Follow the selected tape color until arrival. Returns 'again' or 'quit'.

    If a dict is passed as stats, it is filled in for the trial log.
    """
    if stats is None:
        stats = {}
    stats.update(run_start=time.time(), drive_start=None, arrived_at=None,
                 ended_at=None, lost_count=0, ended_by="QUIT")
    vid = open_stream(line_follow_url)

    state = "WAITING"          # WAITING -> FOLLOWING -> LINE_LOST / ARRIVED
    committed = False          # passed the fork onto the selected color
    good = arrival_streak = 0
    missing_since = None
    last_error_msg = None
    reply = None

    # FPS counter: count frames and recompute the rate once per second
    fps = 0.0
    fps_frame_count = 0
    fps_start_time = time.time()

    try:
        while True:
            # Capture current frame from ESP32
            ret, frame = vid.read()
            if not ret:
                print("Lost the downward camera stream (camera froze or restarted?). Stopping.")
                send(sock, "STOP")
                if stats["arrived_at"] is None:
                    stats["ended_by"] = "CAMERA_LOST"
                return "quit"

            # Update FPS
            fps_frame_count += 1
            elapsed = time.time() - fps_start_time
            if elapsed >= 1.0:
                fps = fps_frame_count / elapsed
                print(f"FPS: {fps:.1f}")
                fps_frame_count = 0
                fps_start_time = time.time()

            reply = drain(sock, reply)

            # Blur the frame to reduce noise
            frame = cv2.GaussianBlur(frame, (5, 5), 0)
            hsv_frame = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)

            gray_threshold, bestContour, committed = find_tape(hsv_frame, color, committed)
            now = time.monotonic()
            if bestContour is not None:
                good += 1
                missing_since = None
            else:
                good = 0
                if missing_since is None:
                    missing_since = now
            arrival_streak = arrival_streak + 1 if detect_arrival(hsv_frame) else 0

            # Get frame center
            center_of_frame = np.array([frame.shape[1] / 2, frame.shape[0] / 2], int)

            if state == "ARRIVED":
                send(sock, "STOP")

            elif state == "FOLLOWING" and arrival_streak >= ARRIVAL_FRAMES:
                send(sock, "ARRIVED")
                state = "ARRIVED"
                stats["arrived_at"] = time.time()
                stats["ended_by"] = "ARRIVED"
                print(f"Arrived at the {color} destination. Press n for a new delivery, q to quit.")

            elif state == "FOLLOWING":
                if bestContour is not None:
                    try:
                        error, offset_error, angle_error, slope, intercept = line_error(
                            frame.shape, gray_threshold, bestContour)

                        # Draw detected contour
                        cv2.drawContours(frame, [bestContour], -1, (0, 255, 0), 2)

                        # Draw fitted line across image
                        y1 = 0
                        x1 = int(y1 * slope + intercept)
                        y2 = frame.shape[0] - 1
                        x2 = int(y2 * slope + intercept)
                        cv2.line(frame, (x1, y1), (x2, y2), (255, 0, 255), 2)

                        # Display errors
                        cv2.putText(frame, f"Offset error: {offset_error:.1f}  Angle error: {angle_error:.2f}", (0, 45), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255))
                        cv2.putText(frame, f"Combined error: {error:.1f}", (0, 65), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255))
                        print(f"Offset error: {offset_error:.1f}, Angle error: {angle_error:.3f}, Combined error: {error:.1f}")

                        # Fixed-point format: str(error) can produce "1e-05",
                        # which the ESP32 cannot read
                        last_error_msg = f"{error:.2f}"
                        send(sock, last_error_msg)
                    except Exception as e:
                        print(f"Exception incurred: {e}")
                        send(sock, "STOP")
                elif now - missing_since >= LOSS_TIMEOUT_S:
                    send(sock, "LOST")
                    state = "LINE_LOST"
                    stats["lost_count"] += 1
                    print("Tape lost: stopped. Waiting to see the tape again.")
                elif last_error_msg is not None:
                    # Keep the last wheel speeds during a brief tape dropout.
                    send(sock, "HOLD")
                else:
                    send(sock, "STOP")

            else:  # WAITING or LINE_LOST: stay stopped until the tape is seen steadily
                send(sock, "STOP")
                if good >= REACQUIRE_FRAMES:
                    state = "FOLLOWING"
                    last_error_msg = None
                    if stats["drive_start"] is None:
                        stats["drive_start"] = time.time()
                    print(f"Following {color} tape.")

            # Status text
            state_color = (0, 255, 0) if state == "FOLLOWING" else (0, 0, 255)
            route = color + (" (past fork)" if TRUNK_COLOR is not None and committed else "")
            cv2.putText(frame, f"{state}  route: {route}", (0, 20), cv2.FONT_HERSHEY_SIMPLEX, 0.5, state_color, 2)
            if reply:
                cv2.putText(frame, f"ESP32: {reply}", (0, 85), cv2.FONT_HERSHEY_SIMPLEX, 0.4, (200, 200, 200))
            if state == "ARRIVED":
                cv2.putText(frame, "n: new delivery  q: quit", (0, 105), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 255, 255), 2)

            # Draw the x-axis median line and frame center
            cv2.circle(frame, (center_of_frame[0], center_of_frame[1]), 7, (255, 255, 255), -1)
            cv2.line(frame, (center_of_frame[0], 0), (center_of_frame[0], frame.shape[0]), (0, 255, 255), 2)

            # Display FPS in the bottom-left corner
            cv2.putText(frame, f"FPS: {fps:.1f}", (0, frame.shape[0] - 10), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 2)

            # Display the current video frame
            cv2.imshow("Current Line-Following Output", frame)
            cv2.imshow("Tape Mask", gray_threshold)
            key = cv2.waitKey(1) & 0xFF
            if key == ord('q'):
                send(sock, "STOP")
                return "quit"
            if key == ord('n') and state == "ARRIVED":
                return "again"
    finally:
        stats["ended_at"] = time.time()
        vid.release()
        cv2.destroyAllWindows()
        cv2.waitKey(1)


# ================================================================ trial log

def current_commit():
    """Short git commit of this code, with '-modified' if this folder has uncommitted edits."""
    try:
        commit = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=HERE,
                                capture_output=True, text=True, timeout=5).stdout.strip()
        dirty = subprocess.run(["git", "status", "--porcelain", "--", "."], cwd=HERE,
                               capture_output=True, text=True, timeout=5).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return "unknown"
    if not commit:
        return "unknown"
    return commit + ("-modified" if dirty else "")


def read_trials(path=TRIAL_LOG):
    if not os.path.exists(path):
        return []
    with open(path, newline="") as f:
        return list(csv.DictReader(f))


def ask(prompt, default=""):
    try:
        return input(prompt).strip()
    except EOFError:
        return default


def log_trial(stats, color, payload="", course="", interactive=True, path=TRIAL_LOG):
    """Ask the operator for the result and append one row to the trial log."""
    trials = read_trials(path)
    number = len(trials) + 1
    arrived = stats.get("arrived_at") is not None

    success, notes = ("yes" if arrived else "no"), ""
    if interactive:
        print(f"\n--- Trial {number}: {color} route, ended by {stats['ended_by']} ---")
        hint = "Y/n" if arrived else "y/N"
        answer = ask(f"Count as a successful delivery (right branch, stopped at the right station)? [{hint}] ").lower()
        if answer in ("y", "yes"):
            success = "yes"
        elif answer in ("n", "no"):
            success = "no"
        notes = ask("Notes (obstacle stops, wrong branch, payload, anything odd; Enter to skip): ")

    start = stats.get("run_start") or time.time()
    end = stats.get("ended_at") or time.time()
    to_arrival = ""
    if arrived and stats.get("drive_start"):
        to_arrival = f"{stats['arrived_at'] - stats['drive_start']:.1f}"
    row = {
        "trial": number,
        "date": datetime.fromtimestamp(start).strftime("%Y-%m-%d"),
        "start_time": datetime.fromtimestamp(start).strftime("%H:%M:%S"),
        "commit": current_commit(),
        "route": color,
        "payload": payload,
        "course": course,
        "ended_by": stats.get("ended_by", ""),
        "time_to_arrival_s": to_arrival,
        "run_time_s": f"{end - start:.1f}",
        "tape_lost_count": stats.get("lost_count", 0),
        "success": success,
        "notes": notes,
    }
    os.makedirs(os.path.dirname(path), exist_ok=True)
    new_file = not os.path.exists(path)
    with open(path, "a", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=TRIAL_FIELDS)
        if new_file:
            writer.writeheader()
        writer.writerow(row)

    total = trials + [row]
    wins = sum(1 for r in total if r["success"] == "yes")
    print(f"Saved trial {number} to {os.path.relpath(path)}. Successful deliveries so far: {wins} of {len(total)}.")
    return row


def main():
    parser = argparse.ArgumentParser(description="Supply rover line follower")
    parser.add_argument("--color", choices=sorted(TAPE_COLORS),
                        help="route color; skips the destination marker for the first delivery")
    parser.add_argument("--no-marker-cam", action="store_true",
                        help="choose the route with r/g/b keys instead of the front camera")
    parser.add_argument("--payload", default="", help="payload for the trial log, e.g. \"200 g gauze\"")
    parser.add_argument("--course", default="", help="course/conditions for the trial log")
    parser.add_argument("--no-log", action="store_true", help="practice run: do not write the trial log")
    args = parser.parse_args()

    time.sleep(5)
    # Connect to the line following ESP32
    line_following_sock = socket_setup()

    color = args.color
    try:
        while True:
            if color is None:
                color = select_destination(line_following_sock, use_camera=not args.no_marker_cam)
                if color is None:
                    break
            print(f"Destination: {color}")
            stats = {}
            try:
                result = follow_line(line_following_sock, color, stats)
            except KeyboardInterrupt:
                stats["ended_by"] = "CTRL_C"
                if not args.no_log:
                    log_trial(stats, color, args.payload, args.course, interactive=False)
                raise
            except ConnectionError:
                # The ESP32 dropped the connection, usually because it restarted.
                # The Nano's watchdog has already stopped the motors.
                stats["ended_by"] = "CONNECTION_LOST"
                print("\nLost the connection to the downward ESP32 (it probably restarted).\n"
                      "The rover stops by itself. If this happens while the motors run,\n"
                      "suspect power (see the power update) and note it in the log.")
                if not args.no_log:
                    log_trial(stats, color, args.payload, args.course, interactive=False)
                break
            except Exception:
                stats["ended_by"] = "ERROR"
                if not args.no_log:
                    log_trial(stats, color, args.payload, args.course, interactive=False)
                raise
            if not args.no_log:
                send(line_following_sock, "STOP")
                log_trial(stats, color, args.payload, args.course)
            if result == "quit":
                break
            color = None
    finally:
        # Always try to leave the rover stopped (also on Ctrl-C or an error)
        try:
            line_following_sock.setblocking(True)
            line_following_sock.settimeout(0.5)
            send(line_following_sock, "STOP")
        except OSError:
            pass
        line_following_sock.close()
        cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
