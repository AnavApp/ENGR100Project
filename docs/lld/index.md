# Low-Level Design Index

Describes the code on `main` at commit `80dc536` (2026-11-19). System overview: [HLD](../hld/supply-rover.md). Module map: [packages.md](packages.md).

## controllers/

Programs and sketches that run the rover.

| Component | Document | Runs on |
|---|---|---|
| Full delivery runner (`follow_line.py`) | [controllers/follow-line.md](controllers/follow-line.md) | Laptop |
| Baseline runner (`basic_follow.py`) | [controllers/basic-follow.md](controllers/basic-follow.md) | Laptop |
| Downward camera + PID bridge (`pid_esp32.ino`) | [controllers/pid-esp32.md](controllers/pid-esp32.md) | ESP32-CAM .227 |
| Front camera (`marker_cam_esp32.ino`) | [controllers/marker-cam-esp32.md](controllers/marker-cam-esp32.md) | ESP32-CAM .228 |

## services/

| Component | Document |
|---|---|
| Tape vision (mask, contour, steering error, arrival) | [services/tape-vision.md](services/tape-vision.md) |
| Marker vision (circle color) | [services/marker-vision.md](services/marker-vision.md) |
| Trial logger | [services/trial-logger.md](services/trial-logger.md) |

## models/

| Component | Document |
|---|---|
| Messages between laptop, ESP32 and Nano | [models/protocol-messages.md](models/protocol-messages.md) |

## security/

For this rover, security mainly means safety: what stops the motors.

| Component | Document | Runs on |
|---|---|---|
| Nano safety + motor controller (`pid_receive_arduino.ino`) | [security/nano-safety-controller.md](security/nano-safety-controller.md) | Arduino Nano |
| Wi-Fi credentials | [security/credentials.md](security/credentials.md) | - |

## config/

| Component | Document |
|---|---|
| Every tunable setting and where it lives | [config/settings.md](config/settings.md) |
| Tools and checks (`hsv_tuner.py`, `stream_fps.py`, tests, simulations) | [config/tools.md](config/tools.md) |
