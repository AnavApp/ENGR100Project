# LLD: Front Camera (`marker_cam_esp32.ino`)

| Field | Value |
|---|---|
| Category | controllers |
| File | `final project code/marker_cam_esp32/marker_cam_esp32.ino` (+ `app_httpd.cpp`, `camera_pins.h`, `secrets.h`) |
| Board | AI Thinker ESP32-CAM, static IP `192.168.50.228` |
| Based on | Lab `esp32_video.ino` |

## Overview

Streams the front camera at `http://192.168.50.228/stream`, for marker detection. It is the lab video sketch with two changes:
- the IP address `.228`, so it does not clash with the downward camera;
- the Wi-Fi name and password read from `secrets.h`.

It is **not wired to the Nano** and cannot move the rover. The lab's leftover TCP echo loop is still present but unused.

The camera is mounted **upside down**. The laptop rotates its picture (`MARKER_CAM_ROTATE_180` in `follow_line.py`); the firmware does not.

```mermaid
classDiagram
    class marker_cam_esp32 {
        <<sketch>>
        +setup() void
        +loop() void
        -cameraServerSetup() void
        -WiFiSetup() void
    }
    marker_cam_esp32 ..> app_httpd : startCameraServer()
    marker_cam_esp32 ..> secrets_h
```

## Check

```bash
python stream_fps.py front     # about 18 FPS measured on 2026-11-18
```

## Related

- [marker-vision](../services/marker-vision.md)
- [pid-esp32](pid-esp32.md): same camera setup
