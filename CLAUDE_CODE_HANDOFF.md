# Claude Code Handoff: Color-Guided Supply Rover

## 1. Mission and project boundary

Team `/ff` is building a small autonomous rover for an ENGR 100 demonstration. In the intended hospital-inspired use case, it carries a lightweight, preloaded supply from a central station to a local pickup station so nurses make fewer repeated supply-retrieval trips.

The **actual class prototype** operates on a controlled tabletop/floor course. It is not a hospital-ready robot and it does not need to navigate open indoor spaces. Its route is defined with colored tape and markers.

### Required behavior

1. A user presents a **red, green, or blue circular marker** to the rover's marker-facing camera.
2. The rover stores that color as its selected destination/path.
3. A downward-facing camera follows the matching colored tape line.
4. At a fork, it continues on the tape color selected by the destination marker.
5. If the front proximity sensor detects an obstacle, the rover immediately stops and plays an audible alert.
6. If the tape is lost, damaged, or uncertain, the rover stops, alerts, and waits until it can safely reacquire the line.
7. The rover stops at its destination/arrival marker and does not resume until explicitly commanded or reset.

**Target criterion:** complete the selected route successfully in at least 9 of 10 controlled runs. The earlier design-review target for obstacle stopping was approximately 5 cm before an obstacle; treat this as a starting test target, not a validated safety rating.

### Explicitly out of scope

- Free-roaming hospital navigation
- Rerouting around obstacles
- Carrying medication or heavy/critical supplies
- Operating near people without a supervised stop-test plan

The obstacle feature is **stop-and-alert**, not obstacle avoidance.

---

## 2. Current physical rover

The current platform is a clear acrylic, four-wheel-drive rover with yellow wheels, four DC gear motors, a two-cell 18650 battery holder, an Arduino Nano on a red motor-control board/shield, and a black front camera mount.

### Hardware inventory and status

| Item | Status | Role |
|---|---|---|
| 4WD acrylic chassis, four DC motors, wheels | Installed | Mobile platform |
| Arduino Nano | Installed | Low-level motor controller |
| Existing motor driver/shield | Installed | Drives the left and right motor groups; confirm current rating before full-speed testing |
| Downward ESP32-CAM | Installed | Streams video for line/tape detection |
| Front black camera mount | Installed | Intended for the marker-facing ESP32-CAM |
| Second/front ESP32-CAM | Planned / verify before coding | Detects red, green, and blue destination circles |
| HC-SR04 or comparable ultrasonic proximity sensor | Planned / verify before coding | Detects an obstacle in front of the rover |
| Piezo buzzer or speaker | Planned / verify before coding | Audible warning for obstacle or lost-line stop |
| Supply tray | Planned / verify before coding | Carries a lightweight class-demo payload |
| 2 x 18650 battery holder and cells | Installed | Main power source |

The detailed bill of materials and example purchase links are in [`outputs/parts_list/Color_Guided_Supply_Rover_Parts_List.docx`](outputs/parts_list/Color_Guided_Supply_Rover_Parts_List.docx).

### Sensor placement

- **Lower camera:** aim down at the floor/tape. This is the line-following vision source.
- **Marker-facing camera:** mount on the black front bracket and aim toward the colored destination circles. The exact tilt and distance must be calibrated on the real course.
- **Proximity sensor:** mount above the marker-facing camera so the sensor has an unobstructed forward view.
- **Buzzer:** mount on the chassis where it can be heard but cannot touch wheels or obstruct the cameras.

---

## 3. Intended software and control architecture

The current concept is a laptop/computer-assisted prototype, not a fully onboard vision system:

```text
Downward ESP32-CAM stream ----> Python + OpenCV on computer ----> line error / state
Marker-facing ESP32-CAM -----> Python + OpenCV on computer ----> selected path color
Proximity sensor -----------> controller ----------------------> STOP / alert event

Computer ---- TCP/Wi-Fi ----> ESP32 bridge ---- serial --------> Arduino Nano ----> motor driver ----> motors
```

### Important architecture decisions to confirm before implementation

1. **Two cameras need unique identities.** The current code assumes one ESP32 at one IP address. The two-camera system needs separate static IP addresses and/or ports, then one configuration file instead of hard-coded values.
2. **Decide which controller reads the ultrasonic sensor.** The Nano is 5 V logic and can read a 5 V HC-SR04 Echo pin directly. If Echo connects to an ESP32, add a voltage divider or logic-level converter.
3. **Use a stable regulated 5 V rail.** Camera brownouts will look like random vision/network failures. Do not power multiple cameras from an undersized regulator.
4. **Keep a physical/manual stop path.** A serial command, a manual `x` command, or power-off must always stop the motors even when vision or Wi-Fi fails.
5. **Do not commit Wi-Fi passwords.** Existing sketches contain course-network credentials. Move them into a local ignored header or `secrets.h` before sharing code.

---

## 4. State machine to implement

Use an explicit state machine rather than allowing each script to drive motors independently.

```text
BOOT
  -> IDLE (motors stopped; waiting for a destination marker)
  -> DESTINATION_SELECTED (red / green / blue stored)
  -> FOLLOWING_LINE
       -> OBSTACLE_STOPPED (sensor threshold met; buzzer on; motors stopped)
       -> LINE_LOST_STOPPED (tape confidence too low; buzzer on; motors stopped)
       -> ARRIVED (destination/end marker recognized; motors stopped)
  -> IDLE or RESET
```

### Priority rules

1. `STOP` wins over every other command.
2. An obstacle, lost line, camera failure, socket disconnect, or unparseable command must issue `STOP`.
3. Only the state-machine owner may issue movement commands.
4. During `OBSTACLE_STOPPED`, do not automatically drive around the obstacle. Require it to clear and then reacquire a valid tape line before resuming.
5. Do not start movement until a path color is selected and line confidence passes a defined threshold.

---

## 5. Existing code and what it currently does

### Working building blocks

| File / folder | Current role | Notes for Claude Code |
|---|---|---|
| `wireless_comms/partC/command.py` | Manual laptop keyboard sender | Sends `w`, `a`, `s`, `d`, or `x` over TCP. Useful for wheel-direction and emergency-stop checks. |
| `wireless_comms/partC/esp32_receive/esp32_receive.ino` | ESP32 TCP-to-serial bridge | Receives manual commands on TCP port 5005 and forwards them to Nano serial. |
| `wireless_comms/partC/arduino_motor_control/arduino_motor_control.ino` | Nano motor commands | Known manual motor-control baseline. Uses PWM pins 5/6 and direction pins 7/8/9/11. Confirm against the actual board before changing pins. |
| `line_follow/partA_video/esp32_video/` | ESP32-CAM streaming starter | Video-stream baseline. |
| `line_follow/partB_line_follow/follow_line.py` | Python OpenCV tape detector | Streams `http://192.168.50.227/stream`, finds a large HSV contour, fits a line, and sends a cross-track error by TCP. It is currently tuned/named for **orange**, not red/green/blue routes. |
| `line_follow/partB_line_follow/pid_esp32/pid_esp32.ino` | ESP32 PID bridge | Receives line error, computes left/right speed values, and prints a `left,right,direction` command to the Nano. |
| `line_follow/partB_line_follow/pid_receive_arduino/pid_receive_arduino.ino` | Nano PID command parser | Parses `leftSpeed,rightSpeed,direction` and drives the motor pins. |
| `object_detection/partA/ball_detect.py` | HSV ball prototype | Detects an **orange** ball and estimates position. Reuse the camera/OpenCV structure, but rewrite it to classify red/green/blue destination circles. |
| `object_detection/partB/person_detect.py` | YOLO display prototype | Runs YOLO on a camera stream and displays detections; it does **not** currently command a stop. For this project, an ultrasonic sensor is the primary obstacle trigger. |

### Current hard-coded network assumptions

Several files use TCP port `5005` and static address `192.168.50.227`. Treat these as lab-specific development values. Centralize them in a config file before integrating both cameras.

### Current integration gaps / known risks

- The current tape follower expects orange tape, while the project needs red/green/blue tape selection.
- The marker detector only handles orange and does not output a destination choice.
- The current person-detection script is display-only and should not be treated as safety logic.
- The PID ESP32 sketch prints `STOP` to serial when it receives a stop command, but verify that the Nano actually stops in this path. Do a wheels-off-the-ground test first.
- A socket disconnect or missing contour must stop the Nano, not just close a Python window.
- There is no confirmed shared configuration, integrated state machine, proximity-sensor code, buzzer code, arrival detector, or dual-camera routing code yet.
- Never assume the motor-direction pin mapping is correct without a brief manual verification after any wiring change.

---

## 6. Recommended implementation plan

### Phase 0 - protect the current baseline

1. Do not overwrite working lab files without making a copy or committing first.
2. Add a `.gitignore` entry for credentials, camera recordings, model files, and build artifacts.
3. Create one configuration module for IPs, TCP ports, HSV ranges, sensor thresholds, and motor constants.
4. Validate manual `w/a/s/d/x` control with wheels lifted off the table.

### Phase 1 - fail-safe motor and sensor path

1. Add ultrasonic sensor reading and filtered distance measurement.
2. Add a buzzer function.
3. Implement `safe_stop(reason)` that sets PWM to zero, sends/prints a stop command, and logs the reason.
4. Test obstacle stop distance repeatedly at slow speed before attempting line following.

### Phase 2 - robust single-color line following

1. Choose one course tape color first.
2. Calibrate HSV ranges using real lighting and record them in configuration.
3. Replace "largest contour exists" with a confidence threshold based on contour area, geometry, and recent-frame stability.
4. Tune steering and speed with wheels on the course, beginning at low PWM.
5. Test intentional line loss; the rover must stop, not search unpredictably.

### Phase 3 - destination-marker recognition

1. Add a second stream with a distinct camera IP/port.
2. Detect a circular red/green/blue target; require the color result to be stable for several frames.
3. Store the selected color in the state machine.
4. Add a manual override to select red, green, or blue for debugging.

### Phase 4 - colored forks and arrival

1. Maintain the selected tape color while following.
2. At a fork, score candidate tape contours by color and direction; choose the contour matching the stored destination color.
3. Define and test an arrival/end marker before writing complex fork logic.
4. Run the complete route at least ten times; log selected destination, obstacle events, line-loss events, completion, and failure reason.

---

## 7. Test/acceptance checklist

- [ ] Manual forward, reverse, left, right, and stop commands are correct.
- [ ] `STOP` works when a TCP client disconnects, a Python exception occurs, and a camera frame cannot be read.
- [ ] Proximity sensor consistently stops the rover before contact at the chosen slow test speed.
- [ ] Buzzer sounds for both obstacle and lost-line events.
- [ ] Lower camera identifies each route tape color under the class lighting.
- [ ] Marker camera distinguishes red, green, and blue circles at the actual presentation distance.
- [ ] Rover follows the selected color through a fork without changing route color.
- [ ] Rover stops at the defined arrival marker.
- [ ] At least 9 of 10 complete controlled deliveries succeed.
- [ ] All tests are supervised; no testing around feet, bags, or people until stop behavior is verified.

---

## 8. Guidance for Claude Code

- Start by reading this file and the exact files listed above. Ask before changing pin assignments, battery wiring, or motor-driver assumptions.
- Prefer a new integration folder/module over heavily rewriting the lab exercises in place.
- Make small, testable changes. After every hardware-facing change, include a short test command and an expected result.
- Keep motor commands simple and text-based during integration (`STOP`, or `leftSpeed,rightSpeed,direction`) so they can be logged and replayed.
- Keep camera, network, and HSV settings out of source code constants whenever possible.
- Call out uncertainty rather than silently assuming a component is installed. In particular, confirm the second camera, ultrasonic sensor, buzzer, regulator, and their actual pins before coding against them.

## 9. Useful project artifacts

- Design-review deck: `/Users/anav/Downloads/Team ff_DesignReview_F26.pptx`
- Design-review recording: `/Users/anav/Downloads/trimmed presentation.mp4`
- Parts list / current price examples: `outputs/parts_list/Color_Guided_Supply_Rover_Parts_List.docx`
- Earlier design-slide assets: `output/design-review-part4/`

