# Final Project Build Plan

This folder holds the integrated rover code for the final demonstration. How to upload, run, and test it: [README.md](README.md). Start from the lab implementations linked below. As components are integrated here, record how to run them and which firmware belongs on each board. Keep [the project log](../PROJECT_LOG.md) updated with design changes, problems, and measured results.

## Integration order

1. **Stop and drive.** Adapt the [Lab 6 ESP32 and Nano firmware](../line_follow/partB_line_follow/). Send an explicit stop when tracking fails and add a command timeout on the Nano. Verify both stops on the bench before driving.
2. **Select and follow a route.** Reuse [Lab 7 color detection](../object_detection/partA/ball_detect.py) for the upper camera and [the tape tracker](../line_follow/partB_line_follow/follow_line.py) for the lower front camera. Calibrate red, green, and blue, hold the selected color for the trip, and implement a distinct arrival cue.
3. **Stop for obstacles and alert.** Confirm the two sensor models, mounting, and prior ranging code. Test left, center, right, and wide obstacles. Stop for a close reading on either side and play the alert. Resume only after clearance and valid tape tracking.
4. **Add lookahead and recovery.** Use near tape for steering and farther tape to identify turns. Test low-speed, bounded retracing only with confirmed rear clearance. Stop if the tape cannot be reacquired.
5. **Run loaded delivery trials.** Record the commit, route, payload, course conditions, and results for each trial.

## Acceptance checks

| Target | Evidence to capture |
| --- | --- |
| Select red, green, or blue | Marker presented, route chosen, branch taken, and response to an ambiguous marker |
| Stop at the correct station | Arrival cue and final stop for each route |
| Stop 5 cm from an obstacle and alert | Final bumper-to-obstacle gap, approach speed, sensor readings, and alert outcome |
| Slow for curves and speed up on straights | Video or timestamped log showing the speed change relative to the bend |
| Recover after tape loss | Stop behavior, recovery outcome, time or distance to reacquire, and result when recovery fails |
| Complete at least 9 of 10 deliveries | Per-trial pass/fail records and a pre-agreed definition of success |

These checks are planned. Record hardware results in the project log as the build progresses.
