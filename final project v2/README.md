# Supply Rover: v2

Started 2026-12-03 from the Lab 6 line-following code (`line_follow/partB_line_follow/`),
which follows the tape best, plus that day's tuning and fixes. `final project code/` is the
earlier version and is unchanged.

## Upload

| Upload | To |
|---|---|
| `pid_receive_arduino/` | Nano (unplug the ESP32 → Nano wire while uploading) |
| `pid_esp32/` | Downward ESP32-CAM (.227) |

The front ESP32-CAM is not used.

## Run (laptop on ENGR100-400)

```bash
cd "final project v2"
python3 follow_line.py      # press q in a video window to stop
bash net_check.sh           # network check; results saved to net_check_log.txt
```

## Changes from Lab 6

| File | Change |
|---|---|
| `follow_line.py` | HSV range from `color_calibrator.py` (original values kept in a comment); `angle_weight` 65; newest-frame camera reader; reads the ESP32's replies; prints FPS and frame gap per frame; ignores blobs under 300 px; caps the angle and combined error; sends STOP after 0.5 s without tape |
| `pid_esp32.ino` | `K_P` 0.90, `K_D` 0.25, `BASE_SPEED` 95, `TOP_SPEED` 180; brownout reset off; Wi-Fi power 15 dBm; two camera frame buffers |
| `pid_receive_arduino.ino` | Obstacle stop: either ultrasonic sensor at 15 cm or closer stops the motors and sounds the buzzer; after both read over 20 cm for 0.5 s it waits for a new command (does not resume the old move). Straight start: drives straight for the first 0.25 s of a new run and after an obstacle clears (not after a tape-loss stop) |

Wiring: sensor 1 (forward-left) Trig A0 / Echo A1, sensor 2 (forward-right) Trig A2 / Echo A3,
buzzer `+` to D12 and the other leg to GND.

## Settings

| Where | Setting |
|---|---|
| `follow_line.py` top | `low_orange` / `high_orange`, `angle_weight`, `MIN_TAPE_AREA`, `MAX_ANGLE_ERROR`, `MAX_ERROR`, `LOST_STOP_S` |
| `pid_esp32.ino` top | `K_P`, `K_I`, `K_D`, `BASE_SPEED`, `TOP_SPEED` |
| `pid_receive_arduino.ino` top | `STOP_CM` (15), `CLEAR_CM` (20), `CLEAR_HOLD_MS` (500), `START_STRAIGHT_MS` (250), `OBSTACLE_STRAIGHT_MS` (250) |

Computer check of the Nano logic: `sim/run.sh`
