import argparse
import cv2
import os
import socket
import numpy as np
import time
import select
import threading

LINE_FOLLOW_IP = '192.168.50.227'   # downward camera + PID (pid_esp32)
MARKER_CAM_IP = '192.168.50.228'    # front camera (marker_cam_esp32), used only to pick the route
TCP_PORT = 5005

line_follow_url='http://' + LINE_FOLLOW_IP + '/stream'
marker_url = 'http://' + MARKER_CAM_IP + '/stream'

# Turn the front camera's picture 180 degrees. True if the camera is mounted upside
# down; set False if its picture already looks the right way up (2026-12-07: it did).
MARKER_CAM_ROTATE_180 = False

HERE = os.path.dirname(os.path.abspath(__file__))

# Tape HSV ranges, one entry per route color. Each is a list of (low, high)
# pairs; a color whose hue wraps around 0/179 needs two. White is found by low saturation
# (S high limit) and high brightness, not by hue.
# Calibrate with:  python color_calibrator.py <color> --write
TAPE_COLORS = {
    # orange BASELINE (original Lab 6 values that worked); to go back, swap with the line below
    # 'orange': [((0, 0, 20), (70, 255, 255))],
    'orange': [((26, 36, 146), (65, 255, 255))],   # color_calibrator.py 2026-12-09
    'white': [((0, 0, 110), (179, 44, 255))],   # color_calibrator.py 2026-12-09
    'blue': [((110, 10, 56), (169, 255, 255))],   # color_calibrator.py 2026-12-06
}

# Colors of the route sign seen by the front camera (colored tape on a wooden block
# at the far end of the track). Calibrate from the start position with:
#   python color_calibrator.py <color> --front --write
MARKER_COLORS = {
    'white': [((0, 0, 170), (179, 40, 255))],   # guess: calibrate (replaced red 2026-12-09)
    'blue': [((91, 64, 96), (105, 255, 255))],   # color_calibrator.py 2026-12-07
}

# Route sign detection
MARKER_MIN_AREA = 150          # px; the sign's colored patch must be at least this big
MARKER_MIN_FILL = 0.7          # share of its rotated bounding box the patch fills (solid tape, not specks)
# Only look for the sign in this band of the front camera picture (0 = top, 1 = bottom).
# The colored branches on the floor show up low in the picture; the sign stands up at the
# far end of the track. The band is drawn in the Route Selection window: if the sign is
# outside it, move these.
MARKER_BAND = (0.0, 0.6)
MARKER_STABLE_FRAMES = 8       # same color this many frames in a row -> selected
START_DELAY_S = 5              # after choosing, before driving (lab waited 5 s too)

# Track layout: orange trunk first, then each route color branches off it.
# Until the chosen color is in view, the rover follows orange AND the chosen color
# (other route colors are ignored, so it drives past their branches). Once this many
# pixels of the chosen color are in view, it follows only that color: that is the turn.
TRUNK_COLOR = 'orange'
FORK_SWITCH_AREA = 1500        # px (the camera picture is 320 x 240 = 76800 px)

# Pixels that match two tape colors at once (e.g. pale orange that also passes as
# white) go to whichever color has more clear-cut pixels around them, in a square
# this many pixels wide. Orange-only stays orange; white with a little orange is white.
OVERLAP_NEIGHBORHOOD = 15
DRAW_COLORS = {'white': (255, 255, 255), 'blue': (255, 0, 0), 'orange': (0, 165, 255)}

angle_weight = 65

# 2026-12-03: guards against wild steering when the tape is lost or on sharp bends
MIN_TAPE_AREA = 300      # px; smaller blobs are floor specks, not tape (lab: any size > 0)
MAX_ANGLE_ERROR = 2.5    # cap on the slope term (about 68 deg); steep fits blew up the error
MAX_ERROR = 160          # cap on the combined error (half the 320 px frame width)
LOST_STOP_S = 0.5        # tape missing this long -> send STOP (lab: kept the last command forever)

def socket_setup():
    line_follow_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)

    print(f"Connecting to Line-Following ESP32 at {LINE_FOLLOW_IP}:{TCP_PORT}...")
    line_follow_sock.connect((LINE_FOLLOW_IP, TCP_PORT))
    print("Successfully connected to Line Folllowing ESP32.")

    # make each socket non-blocking
    line_follow_sock.setblocking(False)

    return line_follow_sock

def recv_line(sock):
    data = b""
    while True:
        chunk = sock.recv(1)
        if not chunk:
            break
        if chunk == b"\n":
            break
        data += chunk
    return data.decode().strip()

class FrameGrabber:
    """Added 2026-12-03. Reads the camera stream in the background and keeps only
    the newest frame, so the follower never steers from old, buffered frames."""

    def __init__(self, url, open_timeout_ms=None):
        # open_timeout_ms: give up connecting after this long (OpenCV default 30 s)
        self.cap = cv2.VideoCapture(url) if open_timeout_ms is None else open_stream(url, open_timeout_ms)
        self.cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
        self.cond = threading.Condition()
        self.ok, self.frame = True, None
        self.seq = 0          # frames received from the camera
        self.read_seq = 0     # newest frame handed to the follower
        self.skipped = 0      # frames replaced before the follower got to them
        self.running = True
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()

    def _run(self):
        while self.running:
            ok, frame = self.cap.read()
            with self.cond:
                self.ok, self.frame = ok, frame
                self.seq += 1
                self.cond.notify()
            if not ok:
                break

    def read(self, timeout=3.0):
        """Wait for a frame newer than the last one returned (up to timeout seconds)."""
        with self.cond:
            if not self.cond.wait_for(lambda: self.seq != self.read_seq, timeout):
                return False, None
            self.skipped += self.seq - self.read_seq - 1
            self.read_seq = self.seq
            return self.ok, self.frame

    def release(self):
        self.running = False
        self.thread.join(timeout=1.0)
        self.cap.release()

def drain_replies(sock):
    """Added 2026-12-03. Throw away the ESP32's debug replies. The lab code never
    read them, so they piled up and could stall the ESP32 during a long run."""
    try:
        while sock.recv(4096):
            pass
    except (BlockingIOError, InterruptedError):
        pass

def open_stream(url, timeout_ms=3000):
    """Open a camera stream that gives up after timeout_ms of silence (OpenCV default: 30 s)."""
    params = [cv2.CAP_PROP_OPEN_TIMEOUT_MSEC, timeout_ms, cv2.CAP_PROP_READ_TIMEOUT_MSEC, timeout_ms]
    try:
        return cv2.VideoCapture(url, cv2.CAP_FFMPEG, params)
    except (cv2.error, TypeError):
        return cv2.VideoCapture(url)

def make_mask(hsv, ranges):
    """White where the pixel is inside any of the (low, high) HSV ranges."""
    mask = None
    for low, high in ranges:
        m = cv2.inRange(hsv, np.array(low, dtype=np.uint8), np.array(high, dtype=np.uint8))
        mask = m if mask is None else cv2.bitwise_or(mask, m)
    return mask

def draw_sign(frame, color, outline):
    """Outline the detected sign: its exact contour, plus its rotated bounding rectangle."""
    bgr = DRAW_COLORS[color]
    cv2.drawContours(frame, [outline], -1, bgr, 2)
    box = np.int32(cv2.boxPoints(cv2.minAreaRect(outline)))
    cv2.drawContours(frame, [box], -1, (255, 255, 255), 1)

def classify_marker(hsv):
    """Route sign in view: (color, center, radius, outline) or None.
    outline: the sign patch's contour, for drawing.

    Largest solid white/blue patch inside MARKER_BAND. Ambiguous views
    (two colors of about the same size) give None.
    """
    h = hsv.shape[0]
    top, bottom = int(MARKER_BAND[0] * h), int(MARKER_BAND[1] * h)
    kernel = np.ones((5, 5), np.uint8)
    candidates = []
    for color, ranges in MARKER_COLORS.items():
        mask = make_mask(hsv, ranges)
        mask[:top] = 0
        mask[bottom:] = 0
        mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, kernel)
        mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, kernel)
        contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        for c in contours:
            area = cv2.contourArea(c)
            if area < MARKER_MIN_AREA:
                continue
            rect = cv2.minAreaRect(c)
            (_, _), (bw, bh), _ = rect
            fill = area / (bw * bh) if bw * bh > 0 else 0
            if fill >= MARKER_MIN_FILL:
                (x, y), radius = cv2.minEnclosingCircle(c)
                candidates.append((area, color, (int(x), int(y)), int(radius), c, rect))
    if not candidates:
        return None
    candidates.sort(key=lambda cand: cand[0], reverse=True)
    best = candidates[0]
    # Two different colors of about the same size: too ambiguous to pick
    if len(candidates) > 1 and candidates[1][1] != best[1] and candidates[1][0] > 0.8 * best[0]:
        return None
    return best[1], best[2], best[3], best[4]

def resolve_overlaps(masks):
    """Give each pixel that matches more than one tape color to just one of them.

    masks: {color: mask}. A pixel in only one mask keeps that color. A pixel in
    several goes to the color (among those it matched) with the most clear-cut
    pixels in its OVERLAP_NEIGHBORHOOD; with none nearby it stays in all of them.
    Returns new masks.
    """
    colors = list(masks)
    stack = np.stack([(masks[c] > 0) for c in colors])          # colors x H x W
    count = stack.sum(axis=0)
    shared = count >= 2
    if not shared.any():
        return masks
    k = (OVERLAP_NEIGHBORHOOD, OVERLAP_NEIGHBORHOOD)
    support = np.stack([cv2.boxFilter((stack[i] & (count == 1)).astype(np.float32), -1, k, normalize=False)
                        for i in range(len(colors))])
    support[~stack] = -1                                         # only colors the pixel matched
    winner = support.argmax(axis=0)
    no_info = support.max(axis=0) <= 0
    out = {}
    for i, c in enumerate(colors):
        keep = stack[i] & (~shared | (winner == i) | no_info)
        out[c] = keep.astype(np.uint8) * 255
    return out

def tape_masks(hsv):
    """Masks of every tape color, with overlaps resolved (see resolve_overlaps)."""
    return resolve_overlaps({c: make_mask(hsv, r) for c, r in TAPE_COLORS.items()})

def route_mask(hsv, color, committed):
    """Mask of the tape to follow, and whether the rover has taken its branch.

    Before the branch: orange trunk + chosen color. Once FORK_SWITCH_AREA pixels
    of the chosen color are in view: only the chosen color, from then on.
    No route chosen yet (color None): nothing is followed.
    """
    if color is None:
        return np.zeros(hsv.shape[:2], np.uint8), False
    masks = tape_masks(hsv)
    mask = masks[color]
    if color == TRUNK_COLOR:
        return mask, True                    # orange-only test track
    if not committed:
        if cv2.countNonZero(mask) >= FORK_SWITCH_AREA:
            committed = True
        else:
            mask = cv2.bitwise_or(mask, masks[TRUNK_COLOR])
    return mask, committed

class SignWatcher:
    """Live sign mode (--live-sign): keeps reading the front camera while the
    rover runs. A sign color seen MARKER_STABLE_FRAMES frames in a row becomes
    the route (it can change later when another sign is shown)."""

    def __init__(self, grabber):
        self.grabber = grabber          # anything with read(timeout) -> (ok, frame)
        self.last_color, self.streak = None, 0
        self.color = None               # current route from the sign
        self.view = None                # latest front camera picture with overlay

    def poll(self):
        """Check the newest front camera frame (doesn't wait). Returns the route color."""
        ok, frame = self.grabber.read(timeout=0)
        if not ok or frame is None:
            return self.color
        if MARKER_CAM_ROTATE_180:
            frame = cv2.rotate(frame, cv2.ROTATE_180)
        frame = cv2.GaussianBlur(frame, (5, 5), 0)
        found = classify_marker(cv2.cvtColor(frame, cv2.COLOR_BGR2HSV))
        fh, fw = frame.shape[:2]
        for f in MARKER_BAND:                # where the sign is looked for
            y = min(int(f * fh), fh - 1)
            cv2.line(frame, (0, y), (fw, y), (255, 255, 0), 1)
        if found is None:
            self.last_color, self.streak = None, 0
            msg = f"Sign: none in view (keeping {self.color})" if self.color else "Sign: none in view"
            cv2.putText(frame, msg, (0, 40), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 2)
        else:
            c, center, radius, outline = found
            self.streak = self.streak + 1 if c == self.last_color else 1
            self.last_color = c
            draw_sign(frame, c, outline)
            cv2.putText(frame, f"Sign: {c} {min(self.streak, MARKER_STABLE_FRAMES)}/{MARKER_STABLE_FRAMES}", (0, 40),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.6, DRAW_COLORS[c], 2)
            if self.streak >= MARKER_STABLE_FRAMES:
                self.color = c
        route = f"{self.color} (locked)" if self.color else "none yet"
        cv2.putText(frame, f"Route: {route}", (0, 15), cv2.FONT_HERSHEY_SIMPLEX, 0.5,
                    DRAW_COLORS.get(self.color, (255, 255, 255)), 2)
        self.view = frame
        return self.color

def sign_test(grabber=None, max_loops=None):
    """Stationary sign check (--sign-test): front camera only. The rover is never
    connected, so it can't move. Shows the front camera with what it detects and
    prints the sign color whenever it changes. q quits."""
    grabber = grabber or FrameGrabber(marker_url, open_timeout_ms=10000)
    if getattr(grabber, "cap", None) is not None and not grabber.cap.isOpened():
        print(f"Front camera not available at {marker_url}.")
        print("If net_check.sh shows .228 answering, its video is stuck on an old viewer (e.g. after")
        print("switching Wi-Fi mid-stream): press RST on the front ESP32, wait 15 s, and run this again.")
        grabber.release()
        return None
    signs = SignWatcher(grabber)
    print("Sign test: the rover won't move. Hold a sign in the band between the cyan lines; q quits.")
    seen, route, loops = "start", None, 0
    last_frame = time.time()
    while max_loops is None or loops < max_loops:
        loops += 1
        before = signs.view
        signs.poll()
        if signs.view is not before:
            last_frame = time.time()
        elif time.time() - last_frame > 5:
            print("No frames from the front camera for 5 s: it dropped off. Run net_check.sh.")
            break
        if signs.last_color != seen:
            seen = signs.last_color
            print(f"Sees: {seen or 'no sign'}" + (f"  (route stays {signs.color})" if signs.color and seen != signs.color else ""))
        if signs.color != route:
            route = signs.color
            print(f"DETECTED SIGN: {route} (same color {MARKER_STABLE_FRAMES} frames in a row)")
        if signs.view is not None:
            cv2.imshow("Front Camera (sign)", signs.view)
        if (cv2.waitKey(30) & 0xFF) == ord('q'):
            break
    grabber.release()
    cv2.destroyAllWindows()
    return route

def select_route(use_camera=True):
    """Pick the route color from the sign at the end of the track: the same
    color must be seen MARKER_STABLE_FRAMES frames in a row. Or press w/b
    (o = orange) in the window. Returns the color, or None to quit.
    The rover is not connected yet, so it stays still."""
    cap = open_stream(marker_url) if use_camera else None
    camera_ok = cap is not None and cap.isOpened()
    if use_camera and not camera_ok:
        print(f"Front camera not available at {marker_url}; press w, b or o in the window.")
    else:
        print("Reading the route sign with the front camera (or press w/b/o).")

    keys = {ord('w'): 'white', ord('b'): 'blue', ord('o'): 'orange'}
    last_color, streak, chosen = None, 0, None
    while chosen is None:
        if camera_ok:
            ret, frame = cap.read()
            if not ret:
                print("Lost the front camera; press w, b or o in the window.")
                camera_ok = False
            elif MARKER_CAM_ROTATE_180:
                frame = cv2.rotate(frame, cv2.ROTATE_180)
        if camera_ok:
            frame = cv2.GaussianBlur(frame, (5, 5), 0)
            found = classify_marker(cv2.cvtColor(frame, cv2.COLOR_BGR2HSV))
            fh, fw = frame.shape[:2]
            for f in MARKER_BAND:            # where the sign is looked for
                y = min(int(f * fh), fh - 1)
                cv2.line(frame, (0, y), (fw, y), (255, 255, 0), 1)
            if found is None:
                last_color, streak = None, 0
            else:
                color, center, radius, outline = found
                streak = streak + 1 if color == last_color else 1
                last_color = color
                draw_sign(frame, color, outline)
                cv2.putText(frame, f"{color} {streak}/{MARKER_STABLE_FRAMES}", (0, 40),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.6, DRAW_COLORS[color], 2)
                if streak >= MARKER_STABLE_FRAMES:
                    chosen = color
        else:
            frame = np.zeros((240, 320, 3), np.uint8)
        cv2.putText(frame, "Route sign (or press w/b/o, q quits)", (0, 15),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.4, (255, 255, 255), 1)
        cv2.imshow("Route Selection", frame)

        key = cv2.waitKey(1 if camera_ok else 50) & 0xFF
        if key in keys:
            chosen = keys[key]
        elif key == ord('q'):
            break

    if cap is not None:
        cap.release()        # front camera not needed while driving
    cv2.destroyWindow("Route Selection")
    cv2.waitKey(1)
    return chosen

def follow_line(sock, color='orange', signs=None):
    """Follow the route color's tape. With signs (a SignWatcher, --live-sign), the
    route starts as color (may be None = no route, rover stays still) and switches
    whenever the front camera sees a new sign."""
    vid = FrameGrabber(line_follow_url)

    # FPS counter: count frames and recompute the rate once per second
    fps = 0.0
    fps_frame_count = 0
    fps_start_time = time.time()
    last_frame_time = time.time()
    last_seen_time = time.time()   # when the tape was last found
    stopped_for_loss = False
    committed = False              # True once the rover has turned onto its color's branch

    while True:
        # Capture current frame from ESP32 (newest one; waits up to 3 s)
        ret, frame = vid.read()
        if not ret:
            print("Couldn't read frame. Killing program.")
            sock.sendall(b"STOP\n")
            break
        drain_replies(sock)

        # Time since the previous frame. Long gaps are dropped/late frames.
        now = time.time()
        frame_gap_ms = (now - last_frame_time) * 1000
        last_frame_time = now
        slow = "  <-- SLOW FRAME" if frame_gap_ms > 150 else ""

        # Update FPS
        fps_frame_count += 1
        elapsed = time.time() - fps_start_time
        if elapsed >= 1.0:
            fps = fps_frame_count / elapsed
            print(f"FPS: {fps:.1f}  (frames skipped because the laptop was busy: {vid.skipped})")
            fps_frame_count = 0
            fps_start_time = time.time()

        # Blur the frame to reduce noise
        frame = cv2.GaussianBlur(frame, (5, 5), 0)

        # Detect the route's tape color in HSV
        hsv_frame = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)
        if signs is not None:
            new_color = signs.poll()
            if new_color != color:
                print(f"Sign: {new_color} -> now following {new_color}.")
                color, committed = new_color, False
                stopped_for_loss = False
                last_seen_time = time.time()
            if signs.view is not None:
                cv2.imshow("Front Camera (sign)", signs.view)

        was_committed = committed
        gray_threshold, committed = route_mask(hsv_frame, color, committed)
        if committed and not was_committed and color != TRUNK_COLOR:
            print(f"Fork: {color} branch in view, following {color} only.")

        # Fill small holes in detection
        hole_kernel = np.ones((5, 5), np.uint8)
        gray_threshold = cv2.morphologyEx(gray_threshold, cv2.MORPH_CLOSE, hole_kernel)

        # Detect contours
        gray_threshold_contours, _ = cv2.findContours(gray_threshold, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)

        # Take the largest contour. Filters out some false positives
        if gray_threshold_contours:
            bestContour = max(gray_threshold_contours, key=cv2.contourArea)
            if cv2.contourArea(bestContour) < MIN_TAPE_AREA:
                bestContour = None
        else:
            bestContour = None

        # Get frame center
        center_of_frame = np.array([frame.shape[1] / 2, frame.shape[0] / 2], int)

        try:
            if bestContour is not None:
                # Fit line to contour
                mask = np.zeros_like(gray_threshold)
                cv2.drawContours(mask, [bestContour], -1, 255, -1)
                points = []
                for y in range(frame.shape[0]):
                    xs = np.where(mask[y] > 0)[0]
                    if len(xs) > 0:
                        x = (xs[0] + xs[-1]) / 2
                        points.append((x, y))

                points = np.array(points)
                slope, intercept = np.polyfit(points[:, 1], points[:, 0], 1)

                # Offset error
                y_ref = frame.shape[0] / 2
                x_ref = y_ref * slope + intercept
                offset_error = center_of_frame[0] - x_ref

                # Angle error (slope relative to vertical)
                angle_error = float(np.clip(slope, -MAX_ANGLE_ERROR, MAX_ANGLE_ERROR))

                # Combined error
                error = float(np.clip(offset_error + angle_weight * angle_error, -MAX_ERROR, MAX_ERROR))

                # Draw detected contour
                cv2.putText(frame, "Line: FOUND", (0, 20), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 255, 0), 2)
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
                print(f"Offset error: {offset_error:.1f}, Angle error: {angle_error:.3f}, Combined error: {error:.1f}, "
                      f"FPS: {fps:.1f}, gap: {frame_gap_ms:.0f} ms{slow}")

                sock.sendall((str(error) + "\n").encode("utf-8"))
                last_seen_time = time.time()
                if stopped_for_loss:
                    print("Tape found again, driving.")
                    stopped_for_loss = False
            else:
                cv2.putText(frame, "Line: NOT FOUND", (0, 20), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 0, 255), 2)
                print(f"Line NOT FOUND, FPS: {fps:.1f}, gap: {frame_gap_ms:.0f} ms{slow}")
                if not stopped_for_loss and time.time() - last_seen_time > LOST_STOP_S:
                    sock.sendall(b"STOP\n")
                    stopped_for_loss = True
                    if committed and color != TRUNK_COLOR:
                        print(f"End of the {color} route (tape ended): STOP sent.")
                    else:
                        print(f"Tape lost for {LOST_STOP_S} s: STOP sent.")
        except Exception as e:
            print(f"Exception incurred: {e}")
            sock.sendall(b"STOP\n")

        # Draw the x-axis median line and frame center
        cv2.circle(frame, (center_of_frame[0], center_of_frame[1]), 7, (255, 255, 255), -1)
        cv2.line(frame, (center_of_frame[0], 0), (center_of_frame[0], frame.shape[0]), (0, 255, 255), 2)

        # Display FPS and route in the bottom-left corner
        on = ("no route yet: show a sign" if color is None
              else color if committed else f"{TRUNK_COLOR}, looking for {color}")
        cv2.putText(frame, f"FPS: {fps:.1f}  On: {on}", (0, frame.shape[0] - 10), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 2)

        # Display the current video frame
        cv2.imshow("Current Line-Following Output", frame)
        cv2.imshow("Tape Mask", gray_threshold)
        key = cv2.waitKey(1)
        if key == ord('q'):
            sock.sendall(b"STOP\n")
            break

    vid.release()
    if signs is not None:
        signs.grabber.release()
    sock.close()
    cv2.destroyAllWindows()

def main():
    parser = argparse.ArgumentParser(description="Follow the tape of the chosen route color.")
    parser.add_argument("--color", choices=sorted(TAPE_COLORS),
                        help="skip the front camera and use this route color")
    parser.add_argument("--no-marker-cam", action="store_true",
                        help="don't use the front camera; pick with w/b/o keys")
    parser.add_argument("--sign-test", action="store_true",
                        help="rover stays still: show the front camera and print the sign color it sees")
    parser.add_argument("--live-sign", action="store_true",
                        help="drive with no route at first; the route switches to each sign "
                             "the front camera sees (wheels lifted: the rover can move)")
    args = parser.parse_args()

    if args.sign_test:
        sign_test()
        return

    if args.live_sign:
        # Front camera stays on the whole run; no route until a sign is seen
        signs = SignWatcher(FrameGrabber(marker_url))
        if not signs.grabber.cap.isOpened():
            print(f"Front camera not available at {marker_url}: no sign will be seen (check net_check.sh).")
        print("Live sign mode: show a sign to the front camera. Press q in a window to quit.")
        line_following_sock = socket_setup()
        follow_line(line_following_sock, args.color, signs)
        return

    # 1. Choose the route (rover not connected yet, so it stays still)
    color = args.color or select_route(use_camera=not args.no_marker_cam)
    if color is None:
        print("No route chosen. Quitting.")
        return
    print(f"Route: {color}. Starting in {START_DELAY_S} s...")
    time.sleep(START_DELAY_S)

    # 2. Connect to the line following ESP32
    line_following_sock = socket_setup()

    # 3. Follow that color's tape
    follow_line(line_following_sock, color)

if __name__ == "__main__":
    main()
