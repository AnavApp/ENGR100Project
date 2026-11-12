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
