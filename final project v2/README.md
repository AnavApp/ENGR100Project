# Supply Rover: v2

Started 2026-12-03 from the Lab 6 line-following code (`line_follow/partB_line_follow/`),
which follows the tape best, plus that day's tuning and fixes. `final project code/` is the
earlier version and is unchanged.

## Upload

| Upload | To |
|---|---|
| `pid_receive_arduino/` | Nano (unplug the ESP32 → Nano wire while uploading) |
| `pid_esp32/` | Downward ESP32-CAM (.227) |
| `marker_cam_esp32/` | Front ESP32-CAM (.228), used only to choose the route |

## Run (laptop on ENGR100-400)

```bash
cd "final project v2"
python3 follow_line.py                  # reads the route sign with the front camera
python3 follow_line.py --no-marker-cam  # pick the route with w/b (o = orange) keys instead
python3 follow_line.py --color orange   # skip choosing (orange = the oval test track)
python3 follow_line.py --sign-test      # rover stays still: front camera preview + prints the sign color
bash net_check.sh                       # network check; results saved to net_check_log.txt
```

Track: an orange trunk with two branches, white and blue. On 2026-12-09 the team dropped red, green and pink: this camera saw red and pink as orange and green as the floor; the route sign (colored tape on a
wooden block) stands at the far end. At the start the front camera reads the sign (same color
8 frames in a row, only inside the band drawn in the window). After 5 s the rover follows orange
plus its route color, ignoring the other branches. When enough of its color is in view it follows
only that color (the turn), and stops where that tape ends. Press q in a video window to stop.

## Calibrate colors (automatic, laptop on ENGR100-400)

```bash
python3 color_calibrator.py blue --write           # route tape, downward camera -> TAPE_COLORS
python3 color_calibrator.py blue --front --write   # route sign, front camera -> MARKER_COLORS
```

Box the tape or sign, press Enter. For the floor step show the floor AND the other tape colors
(no tape of the color being calibrated), or for the sign the background, and press f. Check the mask, press w to save. White is calibrated by low saturation and brightness (any hue), so it isn't confused with bright colored tape.

## Changes from Lab 6

| File | Change |
|---|---|
| `follow_line.py` | Route choice with the front camera (route card detection from `final project code`); follows only the chosen color's tape. HSV range from `color_calibrator.py` (original values kept in a comment); `angle_weight` 65; newest-frame camera reader; reads the ESP32's replies; prints FPS and frame gap per frame; ignores blobs under 300 px; caps the angle and combined error; sends STOP after 0.5 s without tape |
| `pid_esp32.ino` | `K_P` 0.90, `K_D` 0.25, `BASE_SPEED` 95, `TOP_SPEED` 180; brownout reset off; Wi-Fi power 15 dBm; two camera frame buffers |
| `marker_cam_esp32.ino` | Front camera stream (from `final project code`), plus the same brownout and Wi-Fi power fixes |
| `pid_receive_arduino.ino` | Obstacle stop: either ultrasonic sensor at 5 cm or closer stops the motors and sounds the buzzer; after both read over 10 cm for 0.5 s it waits for a new command (does not resume the old move). Straight start: drives straight for the first 0.25 s of a new run and after an obstacle clears (not after a tape-loss stop). Wi-Fi safety stop: stops if no message arrives for 0.5 s while moving |

Wiring: sensor 1 (forward-left) Trig A0 / Echo A1, sensor 2 (forward-right) Trig A2 / Echo A3,
buzzer `+` to D12 and the other leg to GND.

## Settings

| Where | Setting |
|---|---|
| `follow_line.py` top | `TAPE_COLORS`, `MARKER_COLORS`, `MARKER_BAND`, `MARKER_STABLE_FRAMES`, `FORK_SWITCH_AREA`, `START_DELAY_S`, `angle_weight`, `MIN_TAPE_AREA`, `MAX_ANGLE_ERROR`, `MAX_ERROR`, `LOST_STOP_S` |
| `pid_esp32.ino` top | `K_P`, `K_I`, `K_D`, `BASE_SPEED`, `TOP_SPEED` |
| `pid_receive_arduino.ino` top | `STOP_CM` (5), `CLEAR_CM` (10), `CLEAR_HOLD_MS` (500), `START_STRAIGHT_MS` (250), `OBSTACLE_STRAIGHT_MS` (250), `WATCHDOG_MS` (500) |

Computer checks: `sim/run.sh` (Nano logic), `python3 -m unittest test_route` (route choice, calibrator)
