import cv2
import socket
import numpy as np
import time
import select
import threading

LINE_FOLLOW_IP = '192.168.50.227'
TCP_PORT = 5005

line_follow_url='http://' + LINE_FOLLOW_IP + '/stream'

# Orange tape HSV range.
# BASELINE (original Lab 6 values that worked). To go back, uncomment these two
# lines and comment out the CALIBRATED lines below.
# low_orange = np.array([0, 0, 20], dtype=np.uint8)
# high_orange = np.array([70, 255, 255], dtype=np.uint8)

# CALIBRATED with final project code/color_calibrator.py (2026-12-03)
low_orange = np.array([25, 0, 91], dtype=np.uint8)
high_orange = np.array([75, 255, 255], dtype=np.uint8)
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

    def __init__(self, url):
        self.cap = cv2.VideoCapture(url)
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

def follow_line(sock):
    vid = FrameGrabber(line_follow_url)

    # FPS counter: count frames and recompute the rate once per second
    fps = 0.0
    fps_frame_count = 0
    fps_start_time = time.time()
    last_frame_time = time.time()
    last_seen_time = time.time()   # when the tape was last found
    stopped_for_loss = False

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

        # Detect orange tape in HSV
        hsv_frame = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)
        gray_threshold = cv2.inRange(
            hsv_frame,
            low_orange,
            high_orange
        )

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
                    print(f"Tape lost for {LOST_STOP_S} s: STOP sent.")
        except Exception as e:
            print(f"Exception incurred: {e}")
            sock.sendall(b"STOP\n")

        # Draw the x-axis median line and frame center
        cv2.circle(frame, (center_of_frame[0], center_of_frame[1]), 7, (255, 255, 255), -1)
        cv2.line(frame, (center_of_frame[0], 0), (center_of_frame[0], frame.shape[0]), (0, 255, 255), 2)

        # Display FPS in the bottom-left corner
        cv2.putText(frame, f"FPS: {fps:.1f}", (0, frame.shape[0] - 10), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 2)

        # Display the current video frame
        cv2.imshow("Current Line-Following Output", frame)
        cv2.imshow("Tape Mask", gray_threshold)
        key = cv2.waitKey(1)
        if key == ord('q'):
            sock.sendall(b"STOP\n")
            break

    vid.release()
    sock.close()
    cv2.destroyAllWindows()

def main():
    time.sleep(5)
    # Connect to both the line following and object detection ESP32s
    line_following_sock = socket_setup()

    # start following the line
    follow_line(line_following_sock)

if __name__ == "__main__":
    main()
