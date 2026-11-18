# Daily Log: Color-Guided Supply Rover

One entry per work day. Detailed design decisions are in [decision-log.md](decision-log.md); entries here refer to them by number (D1, D2, ...).

Fill in the `[ ]` placeholders. They are details only the team knows.

---

## Template

```markdown
## YYYY-MM-DD

**Team members present:** [ ]
**Time spent:** [ ] h

### Hardware
- What was built, wired, or mounted.

### Software
- What was written or changed (files).

### Tests and results
| Test | Result (with units) | Pass / fail |
|---|---|---|

### Problems / open questions
-

### Next steps
-

**Photos / videos / commits:** [ ]
```

---

## 2026-11-12

**Team members present:** Anav, Fionn, Soham
**Time spent:** 2:30–4:30 PM (2 h)

### Hardware
- **Ultrasonic sensors:** wired in and mounted two HC-SR04 sensors on the front of the rover, one angled forward-left and one angled forward-right for a wider field of view.

  | Sensor | Aim | Trig | Echo | Power |
  |---|---|---|---|---|
  | 1 | Forward-left | A0 | A1 | Nano 5 V, GND |
  | 2 | Forward-right | A2 | A3 | Nano 5 V, GND |

  - Mounting method/location: [ ]
  - Angle each sensor is turned out from straight ahead: [ ]°. Recommended: no more than about 15°, so the two beams overlap straight ahead.
- **Buzzer:** wired in and mounted a passive 2-pin piezo buzzer. Its marked `+` leg goes to Nano pin D12, the other leg to GND.
  - Mounting location: [ ] (must not touch the wheels or block a camera)
- **Power:** following the team's power decision (decision D14), the sensors and buzzer take 5 V from the Nano's rail. All parts share a common ground with the motor controller and battery.
- **Hardware confirmed in hand:** second ESP32-CAM (front/marker camera), both ultrasonic sensors, passive buzzer. The board is an ATmega328P Arduino Nano clone on an expansion board.

### Software
- **Reviewed all existing code** in the repository. The Lab 6 line follower (`follow_line.py`, `pid_esp32.ino`, `pid_receive_arduino.ino`) is the base for the project, keeping its tuned values (K_P = 0.75, K_D = 0.15, angle_weight = 65). (D1)
- **Put the project code in `final project code/`** (the folder from the team build plan) as an extended copy of the lab code; the lab folders are unchanged.
- **Fixed problems found in the lab code:**
  - the rover now stops when the tape is lost (D2);
  - unreadable messages now mean STOP instead of "drive straight" (D3);
  - the laptop now reads the ESP32's replies (D4);
  - the PID memory resets after every stop (D5);
  - the Nano stops if messages stop arriving for 0.5 s (D6).
- **Added features:**
  - red/green/blue route selection from the front camera or the keyboard, using two hue ranges for red (D10, D11);
  - stop-and-beep when the tape is lost;
  - obstacle stop using both sensors (D7, D8);
  - buzzer alerts with a different pitch for each event (D9);
  - choosing the branch at a fork by color (D12);
  - stopping at the arrival marker (D13).
- **Front camera sketch:** a copy of the lab video sketch, set to IP address .228.
- **Wi-Fi password:** moved out of the sketches into git-ignored `secrets.h` files (D16).
- **Tests on the computer:**
  - 14 checks for `follow_line.py` using drawn test images;
  - simulated runs of the Nano sketch and of the ESP32's message check.
- **Documentation:**
  - team parts list (kept outside the repository) updated to the hardware in hand, with the estimated extra budget down from $62.57 to $20.56 (D15);
  - decision log started.

### Tests and results
| Test | Result (with units) | Pass / fail |
|---|---|---|
| `follow_line.py` checks (computer, drawn images) | 14 of 14 passed | Pass |
| Nano sketch simulation (computer) | All checks passed | Pass |
| ESP32 message check (computer) | 6/6 valid messages accepted, 10/10 invalid rejected | Pass |
| Marker detection: square shape (computer) | Accepted as a marker at first; rejected after the fix in D10 | Fixed |
| Sketches compiled in Arduino IDE | [ ] | [ ] |
| Sensors read correctly in serial monitor | [ ] cm (sensor 1), [ ] cm (sensor 2) | [ ] |
| Buzzer sounds | [ ] | [ ] |

### Problems / open questions
- The new sketches have not yet been compiled for the real boards or run on the rover.
- Red/green/blue/yellow color ranges are starting guesses; they need calibrating under classroom lighting.
- The course layout has not been decided yet: does a shared stretch of tape come before the fork?
- The obstacle stop distance starts at 15 cm. It will be lowered toward the ~5 cm target only after measured stop tests.

### Next steps
- Upload `pid_receive_arduino`, `pid_esp32`, and `marker_cam_esp32` and run the tests in `final project code/README.md`, wheels lifted first.
- Check that both sensors detect a box placed straight ahead (no blind spot between them).
- Measure the obstacle stop distance: 10 runs at slow speed, gap in cm.
- Calibrate the tape and marker colors.

**Photos / videos / commits:** [ ]

---

## 2026-11-18

**Team members present:** Anav, Soham, Carson, Fionn
**Time spent:** 2.5 h

### Hardware
- Uploaded all three sketches from `final project code/`. All three compiled without errors in the Arduino IDE:
  - `pid_receive_arduino` → Nano;
  - `pid_esp32` → downward ESP32-CAM;
  - `marker_cam_esp32` → front ESP32-CAM.
- **Bench test of the Nano alone, wheels lifted.** The ESP32 → Nano RX (D0) wire was unplugged so the laptop could send commands through the Arduino IDE Serial Monitor (115200 baud, Newline):
  - **No motion at first:** `100,100,w` did not move the wheels. Cause: the battery switch was off. USB powers the Nano and buzzer, but not the motors.
  - **Battery on:** `100,100,w` (PWM 100/255) spun the left wheels but not the right ones. `200,200,w` (PWM 200/255) spun both sides. (D19)
  - **Buzzer:** `LOST` and `ARRIVED` both played their beep patterns.

### Software
- **Trial logging added to `follow_line.py`.** After each delivery the operator answers "successful delivery?" and adds notes. One row per trial is saved to `final project code/trial_logs/trials.csv`, recording:
  - trial number, date and time, code version;
  - route, payload, course;
  - how the run ended;
  - time to arrival and run time in seconds;
  - number of tape-lost stops;
  - success and notes.

  New options: `--payload`, `--course`, `--no-log`. 6 new tests; 20 of 20 pass. (D18)
- `final project code/README.md`: added a section explaining the trial log columns.
- **Downward camera:** the original ESP32-CAM was damaged and was replaced with a new board flashed with `pid_esp32` (0.6 → 3.8 FPS, measured on laptop USB power). Then tried turning off Wi-Fi power saving (`WiFi.setSleep(false)`): 2.9 FPS, no improvement, so it was reverted. Swapped to a different ESP32-CAM, which streams at 20 FPS. (D22)
- **Orange range fix:** the lab orange range also matched gray, beige and white floor, so lost-tape detection could never trigger. Set a stricter starting range for `orange` (lab range kept as `orange_lab`), made `follow_line.py` ignore any "tape" blob covering more than half the view, and added `hsv_tuner.py` (sliders on the live camera) for calibrating colors. (D23)
- **Right-side boost:** the Nano now adds `RIGHT_BOOST` = 60 to the right side's speed whenever it moves, to make up for the stiff right wheels (no time for a mechanical fix). Re-upload `pid_receive_arduino`. (D21)
- **PID gains:** switched to the committed Lab 6 values, K_D 0.15 → 0.10 and angle_weight 65 → 0, matching commit `89b5aab`. Re-upload `pid_esp32` for the K_D change. (D20)

### Tests and results
| Test | Result (with units) | Pass / fail |
|---|---|---|
| Three sketches compile and upload | Compiled and uploaded | Pass |
| `100,100,w`, battery off | No wheel motion | Expected: battery was off |
| `100,100,w`, battery on (PWM 100/255, one command ≈ 0.5 s before watchdog stop) | Left wheels spun, right wheels did not | Fail (right side) |
| `200,200,w`, battery on (PWM 200/255) | Both sides spun | Pass |
| `LOST` | 3 beeps | Pass |
| `ARRIVED` | 2 beeps | Pass |
| Obstacle tone, sensor 1 / sensor 2 / box straight ahead | Tone sounded for each; trigger distance not measured | Pass |
| Camera streams in a browser, laptop on ENGR100 Wi-Fi | Opera GX: `ERR_ADDRESS_UNREACHABLE` at first. Both cameras then streamed (slow frame rate). Downward camera page `http://192.168.50.227/` works. Front camera picture is upside down | Pass |
| `nc 192.168.50.227 5005` → ESP32 → Nano: `20.00` drives with PID replies, `LOST` 3 beeps, `ARRIVED` 2 beeps, `abc` no motion, Ctrl-C stops the wheels | All behaved as expected | Pass |
| Floor test, orange lab course (`follow_line.py --color orange`, 20 FPS board) | Followed the orange tape; turns a little too sharp | Pass (tuning needed) |
| Lift / drive off the tape | Kept driving instead of stopping | Fail: the lab orange range also matches the floor (D23) |
| Box in the path while driving | Did not stop, no tone | Fail (cause being checked) |
| Orange calibrated with `hsv_tuner.py` → H 0–49, S 10–255, V 100–255 | Program would not start at first (brackets misplaced; the tuner printed the wrong format, now fixed) | Fixed |
| Floor test with calibrated orange | Drove slower and choppier; during some runs the downward camera stream stopped for 30 s (FPS 0.4), then `ConnectionResetError` | Fail: downward ESP32 froze or restarted while the motors ran (D24) |
| `follow_line.py` computer tests | 23 of 23 passed (after D23 changes) | Pass |
| `stream_fps.py`: downward camera (.227), raw stream | 0.6 FPS (7 frames in 12.3 s); first frame after 10.4 s; longest gap 4.14 s | Fail |
| `stream_fps.py`: front camera (.228), raw stream | 18.4 FPS (184 frames in 10.0 s); first frame after 0.2 s; longest gap 0.12 s | Pass |
| Downward ESP32-CAM found damaged; replaced with a new board flashed with `pid_esp32` | `stream_fps.py`: 3.8 FPS (38 frames in 10.1 s); first frame after 0.8 s; longest gap 0.82 s | Improved, still below the front camera |
| Second replacement: a different ESP32-CAM flashed with `pid_esp32` (the first replacement then failed to re-upload: "Unable to verify flash chip connection") | `stream_fps.py`: 20 FPS | Pass |

### Problems / open questions
- **Floor test with the lab script (`line_follow/partB_line_follow/follow_line.py`):** the left motors ran slow and steady; the right motors ran only in bursts, faster than the left when they did run. The rover inched forward instead of driving steadily. By hand (battery off), the right wheels were considerably harder to spin than the left. Swapping in a different battery did not help, so the cause looks mechanical. (D19)
- **Very low frame rate (resolved):** with the right-side boost, the rover drove at a better speed, but `follow_line.py` ran at only 0.8–1.4 FPS, too slow to follow the orange line. The code's own processing time, measured on the laptop, is about 0.9 ms per frame (around 1000 FPS possible), so the delay is in the camera stream, Wi-Fi, or power. Added `stream_fps.py` to measure the raw camera frame rate.
- **Downward ESP32 restarts while driving (possible power problem):** the stream stalls and the connection resets mid-run, only while the motors run. Per the team power update this is flagged as a power-integrity issue; test by powering the downward camera from a USB power bank. `follow_line.py` now gives up on a silent camera after 3 s (was 30 s) and ends the run cleanly instead of crashing. (D24)
- **No power bank or spare wire** for the power test, so two firmware workarounds were added to `pid_esp32.ino`: lower Wi-Fi transmit power (15 dBm) and brownout reset turned off. Re-upload `pid_esp32` and retest. (D25)
- **Weak right motors:** at PWM 100 the right motors do not start from standstill. Handled for now in software with `RIGHT_BOOST` (D21); the mechanical friction is still there. (`right_factor` would not help: it only scales the steering correction.) (D19)
- **Serial Monitor testing:** the ESP32 → Nano RX wire must be unplugged during Serial Monitor tests and plugged back in afterwards.
- **Front camera upside down:** the front camera is mounted upside down. `follow_line.py` now turns its picture the right way up for the marker window (`MARKER_CAM_ROTATE_180`). The downward camera is left as is, because the lab steering was tuned on its raw picture.
- **Opera GX:** could not open the camera address at first. Possibly its built-in VPN blocks local addresses; the rover code does not use the browser.

### Next steps
See [`next steps without anav.md`](../next%20steps%20without%20anav.md) at the top of the repository. In short:
- re-upload `pid_esp32` with the power workarounds and check for camera dropouts (D25);
- fix the obstacle stop while driving;
- soften the turns;
- check the lost-tape stop with the calibrated orange;
- calibrate the other colors once the tape arrives;
- run markers, fork, arrival, and the logged trials.

**Photos / videos / commits:** [ ]

