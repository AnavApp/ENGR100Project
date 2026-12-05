# Supply Rover: Main Code

Integration order and acceptance checks: [BUILD_PLAN.md](BUILD_PLAN.md). Logs: [PROJECT_LOG.md](../PROJECT_LOG.md), [daily log](../docs/daily-log.md), [decision log](../docs/decision-log.md).

This folder is the team's working line-following lab code (`line_follow/partB_line_follow/`), copied and extended for the project. The lab folders are unchanged, so the original lab still runs.

## What changed compared with the lab

| File | Kept from the lab | Added or fixed |
|---|---|---|
| `follow_line.py` | Tape detection, line fit, display | red/green/blue route choice; stops and beeps when the tape is lost; follows only the chosen color at a fork; stops at the arrival strip; reads the ESP32's replies (the lab never did, so the connection could stall after several minutes) |
| `pid_esp32/` | Base speed and message format | Passes `LOST` / `ARRIVED` to the Nano; treats unreadable messages as STOP (they used to mean "drive straight"); uses the Part B PID gains and turn threshold; Wi-Fi password moved to `secrets.h` |
| `pid_receive_arduino/` | Motor pins, motor functions, message parsing | Two obstacle sensors (A0/A1, A2/A3) stop the rover with a tone; buzzer on D12; stops if messages stop arriving for 0.5 s; stops on unreadable messages |
| `marker_cam_esp32/` | The lab `esp32_video` sketch | IP changed to `.228` for the front camera; Wi-Fi password moved to `secrets.h` |

## Before uploading

The lab Wi-Fi name and password are in `secrets.h` in each ESP32 folder, so the sketches compile straight after pulling. Edit those files if you use a different network.

| Upload | To |
|---|---|
| `pid_receive_arduino/` | Nano (unplug the ESP32 → Nano wire while uploading) |
| `pid_esp32/` | Downward ESP32-CAM (.227) |
| `marker_cam_esp32/` | Front ESP32-CAM (.228) |

Wiring: sensor 1 (forward-left) Trig A0 / Echo A1, sensor 2 (forward-right) Trig A2 / Echo A3, buzzer `+` leg to D12 and the other leg to GND. Power and common ground as agreed in the 2026-11-12 update.

## Run

```bash
cd "final project code"
python follow_line.py                  # show a red/green/blue circle to the front camera
python follow_line.py --color green    # or pick the route directly
python follow_line.py --color orange   # orange tape (range calibrated 2026-11-18)
python follow_line.py --color orange_lab  # the lab's original orange range (also matches the floor, so lost-tape stops never trigger)
python follow_line.py --no-marker-cam  # pick with r/g/b keys in the window
```

Keys in the video windows: `r`/`g`/`b` choose a route, `n` starts a new delivery after arriving, `q` stops and quits.

### Downward camera and obstacle stop only

Upload the current `pid_esp32` and `pid_receive_arduino` sketches before running this
standalone follower. On ENGR100-400, from this folder:

```bash
python basic_follow.py --color orange
python basic_follow.py --color orange --allow-retrace
```

Test with the wheels lifted first. Use `--allow-retrace` only on a supervised course
with known rear clearance. The two ultrasonic sensors face forward. Press `q` in
the tape-mask window to stop and quit.

The follower holds its last steering command through up to one second of missing tape.
With retracing enabled, the ESP32 then reverses the two last commanded wheel speeds
for the time driven since the last sighting, up to 350 ms. The ESP32 ends the pulse
on its own and the laptop cancels it early on a new tape sighting. Without the flag,
tape loss stops and beeps. Three consecutive detections are needed to drive again.
Retracing is approximate because the rover has no wheel position feedback.

Either sonar reading at 15 cm or closer cuts motor PWM and starts the continuous
tone on that reading. The sensors alternate, so each is sampled about every 60 ms.
The latch clears after both filtered distances are above 20 cm for 500 ms.
Test with a box at sensor height from the left, center, and right, then measure the
final bumper gap on a slow floor run. Verify that a brief tape gap does not trigger
reversal and that a sustained loss gives at most one reverse pulse per loss.

### Trial log

After each delivery the terminal asks whether it counts as a success (Enter accepts the suggestion: yes if the rover reached the arrival strip, no otherwise) and asks for notes, such as obstacle stops or a wrong branch. Each delivery adds one row to `trial_logs/trials.csv`:

| Column | Meaning |
|---|---|
| `trial`, `date`, `start_time` | Trial number and when it started |
| `commit` | Code version (`-modified` means uncommitted edits in this folder) |
| `route`, `payload`, `course` | Route color, plus what you passed with `--payload` / `--course` |
| `ended_by` | `ARRIVED`, `QUIT` (q pressed), `CAMERA_LOST`, `CONNECTION_LOST` (ESP32 dropped the connection), `CTRL_C` or `ERROR` |
| `time_to_arrival_s` | Seconds from first driving to the arrival stop |
| `run_time_s` | Seconds from route start to the end of the run |
| `tape_lost_count` | How many times the rover stopped because it lost the tape |
| `success`, `notes` | Your answers |

```bash
python follow_line.py --payload "200 g gauze" --course "full course, room 1500"
python follow_line.py --no-log     # practice runs, nothing saved
```

Obstacle stops happen on the Nano, which does not report them to the laptop, so note them by hand.

## Tune these first (top of `follow_line.py`)

- `TAPE_COLORS`: HSV ranges for your red, green and blue tape under classroom lighting. The red, green and blue values are starting guesses; `orange` is the lab's tested range.
- `ARRIVAL_COLOR`: the color of the strip that marks the destination (yellow by default).
- `TRUNK_COLOR`: only if the routes share a stretch of tape before the fork.
- In `pid_receive_arduino.ino`: `STOP_CM` (15 cm to start).

## Tools

| File | Use |
|---|---|
| `TEST_CHECKLIST.md` | Step-by-step rover tests with blanks to fill in; works offline on ENGR100-400 |
| `color_calibrator.py` | **Automatic** color range: hold the camera over the tape, box it, then show bare floor; it picks the range and can write it into `follow_line.py`: `python color_calibrator.py orange --write` (`yellow` updates `ARRIVAL_COLOR`; `--front` for marker circles) |
| `hsv_tuner.py` | Sliders on the live camera for calibrating a tape color: `python hsv_tuner.py green` (`--front` for marker circles). Press `q`, then copy the printed line over that color's line in `TAPE_COLORS` |
| `stream_fps.py` | Measures a camera's raw frame rate: `python stream_fps.py` (downward) or `python stream_fps.py front`. Normal is about 18–20 FPS |

## Hardware workarounds in the code (2026-11-18)

- `RIGHT_BOOST` = 60 in `pid_receive_arduino.ino`: the right wheels have mechanical friction, so the right side gets extra power whenever it moves. Lower it if the rover veers left; set it to 0 once the friction is fixed. (decision D21)
- `DISABLE_BROWNOUT_RESET` and `LOWER_WIFI_TX_POWER` in `pid_esp32.ino`: the downward camera froze or restarted while the motors ran, probably from voltage dips on the Nano 5 V rail. (decisions D24, D25)

## Checks you can run on a computer

```bash
cd "final project code"
python -m unittest test_follow_line -v   # tape, fork, arrival, marker, stop/resume logic
sim/run.sh                               # Nano sketch + ESP32 message check, simulated
```

## Tests on the rover (wheels lifted first)

1. **Nano alone.** Serial monitor at 115200, "Newline": send `100,100,w` → wheels turn, then stop by themselves after 0.5 s. Send `LOST` → three beeps. Hand in front of either sensor while sending `100,100,w` repeatedly → wheels stay still and a tone plays; remove the hand → after 0.5 s the wheels turn again.
2. **Lab course.** `python follow_line.py --color orange` on the old orange course should follow the tape, and stop and beep when lifted off it.
3. **Tape lost.** While following, lift the rover off the tape → it stops, beeps three times, and waits; put it back → it drives again after a few frames.
4. **Obstacle.** Put a box on the course → the rover stops before it with a tone; remove it → the rover continues.
5. **Route choice.** Show each circle to the front camera → the window shows the color and the rover follows that color's tape, taking that branch at the fork.
6. **Arrival.** The rover stops on the arrival strip with two short beeps and waits until you press `n`.
