# Rover Next Steps

Updated November 19, 2026. See the [project log](PROJECT_LOG.md), [daily log](docs/daily-log.md#2026-11-19), and [decision log](docs/decision-log.md) for the test history.

## 1. Make the downward line follower reliable

- **Restore the camera feed first.** The latest run was blocked by `Downward camera unavailable` and a browser server error. The camera pin map and initialization match the Part B sketch. Boot the downward ESP32-CAM on its USB programmer, capture the Serial Monitor output at **115200 baud**, and verify live video at `http://192.168.50.227/stream` on `ENGR100-400`.
- **Retest at 105 PWM.** Confirm both sides start on straight tape, then repeat the same abrupt and squiggly turns. The **90 PWM** trial barely moved. The **105 PWM** build and its updated HOLD timing still need a floor test.
- **Check where it leaves the tape.** Record whether the mask still shows a numeric steering error, briefly shows `HOLD`, or reaches `LOST` after about one second. Note whether orange detections on the floor pull the rover away from the real tape. Repeat the problem turns and verify that the rover stops after deliberately losing the tape.
- **Keep the obstacle stop in the baseline test.** It worked in the team's last reported driving test. Record the bumper gap when repeating it.

Run from the repository root once the camera is streaming and the current downward firmware is loaded.

```bash
source ENGR100/bin/activate
cd "final project code"
python basic_follow.py --color orange
```

## 2. Choose the next experiment once the baseline is repeatable

- **Front-camera speed control.** First check that the front camera can see the tape far enough ahead to distinguish a straight from a bend. Put speed prediction in a separate runner. Use the front camera to slow before a bend and return to normal speed on straights. Keep steering on the downward camera and keep `basic_follow.py` as the baseline. Automatic speed prediction is planned.
- **Colored path decisions.** The colored route tape is already laid out. Calibrate the red, green, and blue masks under the course lighting. Test each chosen color through its fork using the existing `follow_line.py` route selection, then check marker selection and arrival. The laid-out course makes this a practical next experiment if the basic follower is steady.
- **Retrace after tape loss.** Defer floor tests of recovery until the rover reliably recognizes when it has actually left the line. An orange patch off the real route can still look like tape, delay the `LOST` event, and contaminate the recent wheel commands that retrace depends on. The optional reverse pulse is already in the code. Once detection is reliable, test it separately on a supervised course with clear space behind the rover.
