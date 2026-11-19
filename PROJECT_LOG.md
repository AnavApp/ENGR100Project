# Project Log

Team /ff · ENGR 100-400 · Color-Guided Supply Delivery Rover

Use this root-level file to record meaningful implementation changes, troubleshooting, and test results for the final report. The integrated build lives in [final project code](final%20project%20code/).

## How to update this log

Team members and coding assistants should add a dated entry when they change a design decision, resolve a problem, or run a test. Link to the affected files, commit, and evidence where available. Record the test conditions and actual outcome, including failures. Label planned work and tests that still need a hardware run. Distinguish code inspection, bench checks, and rover trials.

## Baseline and open work

- **Existing lab baseline.** [Lab 6](line_follow/partB_line_follow/) streams the ESP32 camera to Python/OpenCV, calculates tape error, and sends it to the ESP32 for steering. The Nano applies the motor outputs. [Lab 7](object_detection/partA/ball_detect.py) provides an orange-ball color detection example.
- **Observed in code.** On a frame with no tape, [follow_line.py](line_follow/partB_line_follow/follow_line.py) displays “Line: NOT FOUND” without sending a stop command in that branch. Proposed follow-up is an explicit stop on tape loss and a Nano command watchdog. Verify both on the rover.
- **Planned.** Three-color route selection, arrival detection, camera lookahead for speed changes, bounded tape reacquisition, and dual front proximity sensing with an audible alert. See the [build plan](final%20project%20code/BUILD_PLAN.md) for the acceptance checks.

## Entries

**Current status (2026-11-19):** [daily log](docs/daily-log.md#2026-11-19) and [testing handoff](next%20steps%20without%20anav.md).

Day-by-day work is in the [daily log](docs/daily-log.md), and design changes with their test results are in the [decision log](docs/decision-log.md) (entries D1, D2, ...).

Copy this template for each substantive update.

### YYYY-MM-DD — Subsystem and short description

- **Status:** Observed / proposed / implemented / verified / failed
- **Problem or decision:** What happened, what was expected, and why the change matters.
- **Change:** What was tried and why. Include affected files or the commit.
- **Test setup:** Build, hardware, payload, course or obstacle setup, and steps to reproduce.
- **Result:** What happened, with measurements and units if available. Link to raw data, photos, or video.
- **Next step:** What remains and who owns it, if assigned.

### 2026-11-19 — Orange course testing, obstacle stop, and turn control

- **Status:** The tape-loss change and obstacle stop worked in operator-reported rover testing. The latest steering build passed computer checks and is pending a floor test.
- **Problem or decision:** Short tape gaps stopped the rover mid-course. Small orange floor patches sometimes counted as tape. Steering also overcorrected on approach to a bend and failed to make the turn.
- **Change:** Added a **1.0 s** continuous-loss timer and restored the lab's motor PWM baseline. Reverted an orange contour threshold trial from **1,000 to 400 px²** after poor floor behavior. Reducing `K_P` to **0.65** alone did not solve the turn. The current controller uses downward-camera lookahead and smoothly varies the forward wheel speeds. Integral, derivative, and angle weight are adjustable with zero defaults. [Laptop follower](final%20project%20code/follow_line.py), [ESP32 sketch](final%20project%20code/pid_esp32/pid_esp32.ino), [Nano sketch](final%20project%20code/pid_receive_arduino/pid_receive_arduino.ino)
- **Test setup:** Assembled rover on the orange tape course. Computer verification used drawn tape images, scripted route frames, and firmware simulation. Course dimensions, run counts, and stop distances were not recorded.
- **Result:** The operator reported the delay helped and obstacle detection worked well. The higher orange threshold and gain-only tune both had poor steering on the rover. The current build passed **29 Python tests**, the Nano simulation, and ESP32 parser and steering simulation checks. [Daily log](docs/daily-log.md#2026-11-19), [decisions D26–D29](docs/decision-log.md#d26-use-a-one-second-tape-loss-delay-and-recheck-lab-motor-speeds)
- **Next step:** Repeat the problem turn with the latest downward ESP32 sketch and record turn completion, oscillation, camera dropouts, and obstacle stop gap. Check front-camera tape coverage before implementing speed prediction in a separate runner. Keep steering on the downward camera.

### 2026-11-19 — Curve follow-up and measured tape lookahead

- **Status:** The preceding steering build tracked straights on the rover but missed curves. The new estimator passed computer tests and is pending a rover test.
- **Problem or decision:** A straight fit through a bent contour can understate how far the tape curves away. A missing contour can also leave the rover briefly holding its last straight command.
- **Change:** Use the measured tape center near the lookahead row and show the tape error and current command in the basic follower's mask window. [Decision D30](docs/decision-log.md#d30-steer-toward-measured-tape-on-curves)
- **Test setup and result:** The operator reported the missed curves on the orange course. Synthetic left and right curves gave steering errors above **60 px** with the new estimator and below **30 px** with the old fit. All **30 Python tests** and firmware simulation checks passed.
- **Next step:** Restart the basic follower and record the overlay at the curve if it still leaves the tape. The overlay will show whether the rover is sending a steering command or holding after loss.

### 2026-11-19 — First sharp bend and inside-wheel speed

- **Status:** The D30 floor run showed a turn attempt followed by drift and a stop. The latest firmware change passed computer checks.
- **Problem or decision:** The rover needs a tighter arc at large steering errors. The mask command at the stop was not recorded.
- **Change and result:** D31 progressively reduces inside-wheel PWM above **20 PWM** of steering correction. All **30 Python tests** and both firmware simulation checks passed. [Decision D31](docs/decision-log.md#d31-tighten-the-forward-steering-arc-on-sharp-bends)
- **Next step:** Reflash the downward ESP32, repeat the first bend, and record the displayed command if the rover stops again.

### 2026-11-19 — Return to Part B steering settings

- **Status:** The tighter turn experiment still struggled on the rover. The restored Part B settings passed computer checks and are pending a floor run.
- **Problem or decision:** The rover appeared to slow or stop in turns. The experimental forward-only mix had removed the lab's inside-wheel reversal.
- **Change and result:** Restored the lab's midpoint error, angle weight, PID gains and turn threshold in the project build. Kept the project tape and obstacle stop logic. All 29 Python tests and both firmware simulation checks passed. [Decision D32](docs/decision-log.md#d32-restore-part-b-lab-steering-and-error-settings)
- **Next step:** Reflash the downward ESP32 and repeat the same turn with the basic follower.

### 2026-11-19 — Bounded downward-camera bend cue

- **Status:** The restored Part B settings followed most of the track on the rover. Abrupt bends still need work.
- **Change:** Added a cue capped at **±15 px** based on where the visible tape shifts ahead of the image midpoint. Kept the one-second continuous-loss timer and displayed elapsed time during `HOLD`.
- **Result:** All 30 Python tests and both firmware simulations passed. Hardware verification is pending. [Decision D33](docs/decision-log.md#d33-add-a-bounded-bend-cue-to-the-part-b-midpoint-error)

### 2026-11-19 — Lower-speed curve comparison

- **Status:** The rover still left the tape at the start of some curves. The lower-speed build passed computer checks.
- **Change:** Lowered base PWM from **100 to 90** with the steering and detection settings held constant. [Decision D34](docs/decision-log.md#d34-compare-the-same-curve-at-lower-base-pwm)
- **Next step:** Reflash the downward ESP32, confirm both sides start, and repeat the same curve. Record whether tape loss precedes the stop.

### 2026-11-19 — Low-speed stall and HOLD timing

- **Status:** The 90 PWM trial barely moved on the rover. The revised build passed computer checks.
- **Change:** Raised base PWM to **105** and widened the ESP32 hold update window from **200 to 400 ms**. Kept the one-second continuous tape-loss timer and the Nano watchdog. [Decision D35](docs/decision-log.md#d35-restore-drive-power-and-tolerate-slower-hold-updates)
- **Next step:** Reflash the downward ESP32, check that both sides start, and record the mask command at the problem curve.
