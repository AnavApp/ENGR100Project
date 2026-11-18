"""Measure how fast a camera stream delivers frames, with no processing.

Use it to find out whether slow line following is caused by the camera,
Wi-Fi or power (raw FPS is low) or by the laptop (raw FPS is fine).

  python stream_fps.py            # downward camera (.227)
  python stream_fps.py front      # front camera (.228)
  python stream_fps.py 192.168.50.227 20   # any address, 20 seconds

Close any browser tabs showing the camera first: the camera serves one viewer at a time.
"""

import sys
import time

import cv2

CAMERAS = {"down": "192.168.50.227", "front": "192.168.50.228"}


def main():
    arg = sys.argv[1] if len(sys.argv) > 1 else "down"
    ip = CAMERAS.get(arg, arg)
    seconds = float(sys.argv[2]) if len(sys.argv) > 2 else 10.0
    url = f"http://{ip}/stream"

    print(f"Opening {url} ...")
    t_open = time.time()
    cap = cv2.VideoCapture(url, cv2.CAP_FFMPEG,
                           [cv2.CAP_PROP_OPEN_TIMEOUT_MSEC, 5000, cv2.CAP_PROP_READ_TIMEOUT_MSEC, 5000])
    if not cap.isOpened():
        print("Could not open the stream. Check the Wi-Fi network and that no browser tab is using it.")
        return 1
    ok, frame = cap.read()
    if not ok:
        print("Stream opened but no frame arrived.")
        return 1
    print(f"First frame after {time.time() - t_open:.1f} s, size {frame.shape[1]}x{frame.shape[0]}")

    frames, gaps, start, last = 0, [], time.time(), time.time()
    while time.time() - start < seconds:
        ok, frame = cap.read()
        now = time.time()
        if not ok:
            print(f"Stream stopped after {now - start:.1f} s (camera reset or Wi-Fi drop?)")
            break
        frames += 1
        gaps.append(now - last)
        last = now
    cap.release()

    elapsed = time.time() - start
    if frames:
        print(f"Raw stream: {frames} frames in {elapsed:.1f} s = {frames / elapsed:.1f} FPS")
        print(f"Longest gap between frames: {max(gaps):.2f} s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
