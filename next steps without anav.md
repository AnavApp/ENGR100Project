# Next Steps (without Anav)

For Soham, Carson, Fionn and the AI assistants you work with. Written at the end of the 2026-11-18 meeting. It covers where the rover stands, what to do next in order, and what tends to go wrong.

**Read first:**
- [`final project code/README.md`](final%20project%20code/README.md): how to upload, run and test.
- [`final project code/TEST_CHECKLIST.md`](final%20project%20code/TEST_CHECKLIST.md): step-by-step tests that work offline.
- [`docs/daily-log.md`](docs/daily-log.md), 2026-11-18 entry: what happened at this meeting.
- [`docs/decision-log.md`](docs/decision-log.md), D18–D25: today's problems and fixes.

---

## 2026-11-19 update

- The one-second tape-loss delay helped on the rover. The team reported good obstacle stops while driving. Measure the bumper gap on the next run.
- The larger orange contour threshold was reverted after poor steering. The current minimum is **400 px²**. Flickering floor detections are still an open issue.
- The D30 and D31 floor runs still missed curves. D32 restores the Part B midpoint error and PID settings, including inside-wheel reversal at ±30 px. Flash the current downward ESP32, then run `python basic_follow.py --color orange` on the same straight and turn. Flash the Nano only if it still has the previous motor baseline.
- Record turn completion, overshoot, camera dropouts, and the command shown in the mask if it stops. Check front-camera tape visibility before implementing separate speed prediction.
- D32 followed most of the track. D33 adds a bounded downward-camera bend cue for the abrupt turns that still failed. Restart the Python follower with D32 firmware already loaded.
- D34 barely moved at 90 PWM. D35 raises base PWM to 105 and allows 400 ms between HOLD updates. Reflash the downward ESP32 and confirm both sides start before repeating the curve.
- The current Python check is `python -m unittest test_basic_follow test_follow_line` from `final project code` (30 tests). Run `bash sim/run.sh` there for the Nano and ESP32 simulations.

See the [November 19 daily entry](docs/daily-log.md#2026-11-19) and [D26–D35](docs/decision-log.md#d26-use-a-one-second-tape-loss-delay-and-recheck-lab-motor-speeds). The sections below record the November 18 handoff.

## 1. Where things stand

| Part | Status |
|---|---|
| Nano: motors, watchdog, buzzer (`LOST` 3 beeps, `ARRIVED` 2 beeps) | Working on the rover |
| Ultrasonic sensors, bench test (hand at 10 cm, each sensor, box centered) | Working on the bench |
| Laptop → ESP32 → Nano commands (`nc` test) | Working |
| Both camera streams | Working. The downward board was replaced twice; the current one gives about 20 FPS (D22) |
| Following the orange lab tape | Working, but turns are a little too sharp |
| Right wheels | Mechanically stiff. Handled in software with `RIGHT_BOOST` = 60 (D21) |
| Downward camera dropping out mid-run while the motors run | **Open.** Firmware workaround written but **not yet uploaded or compiled** (D24, D25) |
| Obstacle stop **while driving** | **Failed** once on the floor (bench test passed). Cause unknown |
| Stop when the rover leaves the tape | Fixed in code (D23); **not yet re-tested** with the calibrated orange |
| Red / green / blue tape, yellow arrival strip | Not calibrated: no tape yet |
| Marker circles, fork, arrival | Not tested yet |
| Logged delivery trials (the 9 of 10 target) | Not started |

---

## 2. Setup on your laptop (once)

1. `git pull`.
2. **Python environment.** Anav's `ENGR100/` environment is not in the repo. From the repository folder:
   ```bash
   python3 -m venv ENGR100
   source ENGR100/bin/activate
   pip install opencv-python numpy
   ```
3. **Arduino IDE boards:**
   - Nano: *Arduino Nano*, processor *ATmega328P (Old Bootloader)* if uploads fail.
   - ESP32-CAMs: *AI Thinker ESP32-CAM*.
   - The Wi-Fi name and password are already in each `secrets.h`.
4. **Running the rover code:**
   ```bash
   cd "final project code"
   source ../ENGR100/bin/activate
   python -m unittest test_follow_line     # expect OK (23 tests)
   ```

---

## 3. To-do list, in order

### Step 1: Upload the camera power workaround and check for dropouts
1. Upload `final project code/pid_esp32/pid_esp32.ino` to the **downward** ESP32-CAM.
2. **If it does not compile:** set `#define DISABLE_BROWNOUT_RESET 0` near the top and upload again. This part could not be compiled before the meeting ended.
3. Run `python follow_line.py --color orange --no-log` **5 times**. Count how many runs end with "Lost the connection…" or "Lost the downward camera stream…".
4. **Still dropping out?** Try these in order:
   - Lower the motor load: `RIGHT_BOOST` 60 → 45 in `pid_receive_arduino.ino`, and/or `BASE_SPEED` 100 → 85 in `pid_esp32.ino`.
   - Put a 100–470 µF capacitor across the camera's 5V/GND pins, with the stripe (−) to GND.
   - Last resort: a separate 5 V supply for the camera. The contingency regulator is on the parts list; this is a team decision.
5. Record the number of dropouts in decision log D25.

### Step 2: Check the lost-tape stop
On the orange course, lift the rover off the tape. Expected: it stops, beeps 3 times, and drives again when put back.
- **If it keeps driving:** run `python hsv_tuner.py orange` with the camera over **bare floor**, and raise **S low** until the floor is black. Then copy the printed line over the `'orange'` line in `TAPE_COLORS` (top of `follow_line.py`).

### Step 3: Fix the obstacle stop while driving
It worked on the bench but not on the floor. Check:
1. **Rover still:** hand in front of each sensor → steady tone? If not, a sensor wire came loose.
2. **Box height:** the sensors are mounted high. Use a box at least as tall as the sensors.
3. **While driving:** put a hand in front of a sensor. If it stops for a hand but not the box, it is the box height or the sensor angle.
4. **Still nothing:** have your AI look at `obstacleUpdate()` and the serial loop in `pid_receive_arduino.ino`. The simulation in `sim/run.sh` passes, so compare what differs on the real rover.

### Step 4: Soften the turns
- **Only left turns too sharp:** lower `RIGHT_BOOST` (Nano sketch).
- **Both directions:** lower `K_P` from 0.75 to about 0.65 in `pid_esp32.ino`.

Change one thing at a time, re-upload, and log it.

### Step 5: Calibrate colors (when the tape arrives)
For each color, put the downward camera over the tape and run:
```bash
python hsv_tuner.py red        # then green, blue
```
Goal: tape white, everything else black. Press `q` and copy the printed line over that color's line in `TAPE_COLORS`.

- **Yellow arrival strip:** run `python hsv_tuner.py yellow`, then paste the values into `ARRIVAL_COLOR` instead, keeping its format: `[((H, S, V), (H, S, V))]`.
- **Marker circles** (front camera): `python hsv_tuner.py red --front`. If the front camera needs different values from the tape, give `MARKER_COLORS` its own ranges instead of copying `TAPE_COLORS`.
- **Course layout:** if the routes share a stretch of tape before the fork, set `TRUNK_COLOR` to that tape's range.

### Step 6: Full route tests
Run `python follow_line.py --no-log`:
- **Markers:** show each circle. The window names the color and counts to 8.
- **Fork:** the rover takes its color's branch.
- **Arrival:** it stops on the yellow strip with 2 beeps and waits for `n`.

### Step 7: Obstacle stop distance
Do 10 runs at a box and measure the gap in cm. If the stops are consistent, lower `STOP_CM` (15) toward the 5 cm target, keeping `CLEAR_CM` about 5 above it. These are in `pid_receive_arduino.ino`.

### Step 8: Official trials
```bash
python follow_line.py --payload "describe payload" --course "describe course"
```
- Run at least 10 deliveries and answer the questions after each one.
- Results go to `final project code/trial_logs/trials.csv`. Commit that file; it is the evidence for the report.
- Obstacle stops are not detected by the laptop, so write them in the notes.

### Step 9 (optional, from BUILD_PLAN.md): decide on the remaining features
- **Slow on curves, faster on straights:** not implemented. `BASE_SPEED` is fixed at 100.
- **Reverse to find lost tape:** not implemented. It needs a rear clearance check, and the rover has no rear sensor. Simplest choice: skip it and keep "stop, beep, wait", and record the decision in the decision log.

---

## 4. Things that trip people up

- **ENGR100-400 has no internet.** Use `TEST_CHECKLIST.md` offline and switch Wi-Fi back to report. Or use two laptops: one on ENGR100-400 for the rover, one online for the AI.
- **Battery switch.** USB powers the Nano and buzzer but **not the motors**.
- **The ESP32 → Nano D0 wire** must be unplugged when uploading to the Nano or ESP32, and during Serial Monitor tests. Plug it back in afterwards.
- **ESP32 uploads failing** ("Unable to verify flash chip connection"): set Tools → Upload Speed → 115200, power the board from **5V** (not 3.3V), and try another cable or port.
- **One viewer per camera.** Close browser tabs showing a camera before running Python. Opera GX's built-in VPN can block the camera addresses.
- **Check a camera with `python stream_fps.py`** (or `front`). About 18–20 FPS is normal. We found two bad ESP32-CAM boards this way.
- **Camera orientation.** The front camera is mounted upside down, and the code flips its picture. Do **not** flip the downward camera: the steering was tuned on its raw picture.
- **Ignore the `project/` folder.** It is an older, unused rewrite. The real code is in `final project code/`.

---

## 5. Instructions for AI assistants

- **Read first:**
  - `final project code/README.md`;
  - `docs/decision-log.md` (D1–D25 explain why the code looks the way it does);
  - the latest entry in `docs/daily-log.md`.
- **Build on the existing code.** `final project code/` is the team's working Lab 6 line follower, extended for the project. Do not rewrite the architecture or the message format:
  - laptop `follow_line.py` → ESP32 `pid_esp32` sends the steering error as `-12.50`, or `STOP` / `LOST` / `ARRIVED`;
  - the ESP32 runs the PID and sends `left,right,dir` to the Nano `pid_receive_arduino`.
- **Safety rules:** STOP wins over everything; any failure (lost tape, lost camera, lost connection, unreadable message, obstacle) must stop the motors. Ask the team before changing pin assignments or power wiring.
- **Tests:**
  - `python -m unittest test_follow_line` (23 tests);
  - `sim/run.sh`, which compiles the Nano sketch on the computer against a fake Arduino library.
- **Logging:**
  - add a dated entry to `docs/daily-log.md` for each meeting;
  - add a decision entry (D26, D27, …) to `docs/decision-log.md` for each change that affects the design or the reading of a result, with real measurements and units;
  - mark untested work as pending.
- **Hardware already confirmed:**
  - classic ATmega328P Nano clone on an expansion board;
  - motors: PWM D5/D6, direction D7/D8 and D9/D11;
  - ultrasonic sensors: forward-left Trig A0 / Echo A1, forward-right Trig A2 / Echo A3;
  - passive buzzer on D12;
  - downward ESP32-CAM at 192.168.50.227 (port 5005), front ESP32-CAM at .228;
  - all logic powered from the Nano's 5 V rail.
