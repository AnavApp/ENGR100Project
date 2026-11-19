"""Downward-camera line following with the Nano's obstacle stop."""
import argparse
import math
import time

import cv2

from follow_line import (
    LOSS_TIMEOUT_S,
    REACQUIRE_FRAMES,
    TAPE_COLORS,
    drain,
    find_tape,
    line_error,
    line_follow_url,
    open_stream,
    send,
    socket_setup,
)

MAX_RETRACE_S = 0.35


class TapeRecovery:
    def __init__(self, allow_retrace):
        self.allow_retrace = allow_retrace
        self.good_frames = 0
        self.following = False
        self.missing_since = None
        self.reverse_until = None

    def command(self, error, now):
        if self.reverse_until is not None:
            if error is None and now < self.reverse_until:
                return None  # The ESP32 times this one-shot motion.
            self.reverse_until = None
            self.good_frames = 1 if error is not None else 0
            return "STOP"

        if error is not None:
            self.missing_since = None
            self.good_frames += 1
            if self.good_frames >= REACQUIRE_FRAMES:
                self.following = True
            return f"{error:.2f}" if self.following else "STOP"

        self.good_frames = 0
        if not self.following:
            return "STOP"
        if self.missing_since is None:
            self.missing_since = now
        if now - self.missing_since < LOSS_TIMEOUT_S:
            return "HOLD"

        self.following = False
        self.missing_since = None
        if self.allow_retrace:
            self.reverse_until = now + MAX_RETRACE_S
            return "RETRACE"
        return "LOST"


def drive(sock, cap, color, allow_retrace):
    recovery = TapeRecovery(allow_retrace)
    while True:
        ok, frame = cap.read()
        if not ok:
            print("Downward camera unavailable. Stopping.")
            return
        now = time.monotonic()
        drain(sock, None)
        hsv = cv2.cvtColor(cv2.GaussianBlur(frame, (5, 5), 0), cv2.COLOR_BGR2HSV)
        mask, contour, _ = find_tape(hsv, color, committed=True)
        error = None
        if contour is not None:
            estimate = line_error(frame.shape, mask, contour)[0]
            if math.isfinite(estimate):
                error = estimate
        command = recovery.command(error, now)
        tape_status = "Tape lost" if error is None else f"Tape error: {error:+.0f} px"
        if command == "HOLD":
            tape_status += f" {now - recovery.missing_since:.2f}s"
        cv2.putText(mask, f"{tape_status} | {command or 'RETRACE'}", (8, 20),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.45, 160, 1)
        cv2.imshow("Tape Mask", mask)
        if cv2.waitKey(1) & 0xFF == ord("q"):
            return
        if command is not None:
            send(sock, command)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--color", choices=sorted(TAPE_COLORS), default="orange")
    parser.add_argument(
        "--allow-retrace",
        action="store_true",
        help="enable bounded reverse on a supervised course with a clear rear path",
    )
    args = parser.parse_args()

    cap = open_stream(line_follow_url)
    try:
        if not cap.isOpened():
            print("Could not open the downward camera.")
            return
        with socket_setup() as sock:
            try:
                send(sock, "STOP")
                drive(sock, cap, args.color, args.allow_retrace)
            except (KeyboardInterrupt, OSError) as exc:
                if isinstance(exc, OSError):
                    print(f"Rover connection failed: {exc}")
            finally:
                try:
                    send(sock, "STOP")
                except OSError:
                    pass  # ESP32 disconnect / Nano watchdog stops motion.
    finally:
        cap.release()
        cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
