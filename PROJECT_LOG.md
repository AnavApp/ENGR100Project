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

**Current status and to-do list (2026-11-18):** [next steps without anav.md](next%20steps%20without%20anav.md).

Day-by-day work is in the [daily log](docs/daily-log.md), and design changes with their test results are in the [decision log](docs/decision-log.md) (entries D1, D2, ...).

Copy this template for each substantive update.

### YYYY-MM-DD — Subsystem and short description

- **Status:** Observed / proposed / implemented / verified / failed
- **Problem or decision:** What happened, what was expected, and why the change matters.
- **Change:** What was tried and why. Include affected files or the commit.
- **Test setup:** Build, hardware, payload, course or obstacle setup, and steps to reproduce.
- **Result:** What happened, with measurements and units if available. Link to raw data, photos, or video.
- **Next step:** What remains and who owns it, if assigned.
