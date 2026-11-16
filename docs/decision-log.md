# Design Decision Log: Color-Guided Supply Rover

Format: Date / subsystem / observed symptom / suspected cause / change tried / observed result with units / keep or revert / commit, photo, or trial link.

**About the results:** unless an entry says "measured on rover", the result comes from a computer test (drawn test images, or the sketches compiled and simulated on a laptop) or from a calculation. None of these changes had been compiled for the real boards or run on the rover when this log was written. Each entry lists the hardware test still needed. Links point to files and tests in this repository.

---

### D1. Build on the lab code instead of a new architecture
- **Date:** 2026-11-12
- **Subsystem:** Overall software architecture
- **Observed symptom:** A new design (PID moved to the laptop, new message format `M,left,right`, new Nano firmware) would have thrown away the line-following code and PID gains already shown to work in Lab 6. Its Nano firmware also could not read the lab's `left,right,dir` messages.
- **Suspected cause:** The new design started from the requirements without first reusing the tested code.
- **Change tried:** Wrote the new design, then reverted. The lab files were copied into `final project code/` and extended there; the lab folders were left untouched.
- **Observed result:** Lab gains kept unchanged (K_P = 0.75, K_D = 0.15, angle_weight = 65). Lab message format kept. The rewrite (`project/firmware/`, `project/laptop/`, `project/config/`) is kept in the repository for reference but is not used.
- **Keep or revert:** Reverted the rewrite; kept "extend the lab code".
- **Link:** `final project code/README.md` (table of what changed against the lab)

### D2. Stop when the tape is lost
- **Date:** 2026-11-12
- **Subsystem:** Line following (laptop, `follow_line.py`)
- **Observed symptom:** In the lab code, when no tape contour was found the program only drew "Line: NOT FOUND" and sent nothing. The Nano kept its last speed, so the rover kept driving blind.
- **Suspected cause:** The no-contour `else` branch had no command in it.
- **Change tried:** After 5 frames in a row with no tape, send `LOST` (Nano stops and beeps 3 times), then send `STOP` every frame. Drive again only after the tape is seen in 3 frames in a row. Gaps shorter than 5 frames resend the last steering error, so one bad frame does not jerk the rover. Blobs under 400 px are no longer counted as tape (the lab accepted any area above 0 px).
- **Observed result:** Computer test with scripted frames: `LOST` sent on the 5th tape-less frame; `STOP` for the next 3 frames; driving resumed on the 4th. Time to stop = 5 / (frame rate) s, for example about 0.33 s at 15 fps. Hardware test still needed: lift the rover off the tape and time the stop.
- **Keep or revert:** Keep
- **Link:** `final project code/test_follow_line.py`, test `test_full_route`

### D3. Unreadable messages mean STOP, not "drive straight"
- **Date:** 2026-11-12
- **Subsystem:** ESP32 PID bridge (`pid_esp32.ino`)
- **Observed symptom:** The ESP32 turned every message into a number with `toFloat()`. Any message that was not a number became 0.0, which the PID reads as "perfectly on the line, drive straight".
- **Suspected cause:** No check that the message was a number before `toFloat()`.
- **Change tried:** Added `is_number()`. Messages that are not a plain decimal number (and not STOP/LOST/ARRIVED) are now treated as STOP. Because the check only accepts plain decimals, the laptop now always sends the error with two decimal places (`f"{error:.2f}"`).
- **Observed result:** Computer test of the ESP32 check: 6 of 6 valid numbers accepted, 10 of 10 invalid messages rejected (including `abc`, `1.2.3`, empty text, `1e-05`).
- **Keep or revert:** Keep
- **Link:** `final project code/sim/sim_esp32_parse.cpp` (run `sim/run.sh`)

### D4. Laptop reads the ESP32's replies
- **Date:** 2026-11-12
- **Subsystem:** Laptop ↔ ESP32 Wi-Fi link
- **Observed symptom:** Not observed in practice. Found by reading the code: the ESP32 echoes every PID command back to the laptop, and the lab script never read them.
- **Suspected cause:** Unread replies pile up in the laptop's receive buffer (about 20 bytes × 1 reply per frame). Once it fills, TCP flow control could block the ESP32's sends and stall steering after a long session.
- **Change tried:** `drain()` reads and discards all replies every frame, and shows the latest one on screen for debugging.
- **Observed result:** Not measured. If the lab rover ever froze after several minutes of running, this is a possible explanation.
- **Keep or revert:** Keep
- **Link:** `final project code/follow_line.py`, function `drain`

### D5. Reset the PID after every stop
- **Date:** 2026-11-12
- **Subsystem:** ESP32 PID (`pid_esp32.ino`)
- **Observed symptom:** Not observed; found by reading the code. The PID kept its last error through a stop, so the first command after restarting compares against an old error.
- **Suspected cause:** `integral` and `lastError` were `static` inside `pid_control()` and never cleared.
- **Change tried:** Moved them out of the function and added `reset_pid()`, called on STOP, LOST, ARRIVED, unreadable messages, and disconnect.
- **Observed result:** Calculation: with K_D = 0.15 and dt = 0.2 s, a 100 px change in error between the last frame before a stop and the first frame after it gave a one-frame correction of 0.15 × 100 / 0.2 = 75 PWM units (out of 255). After the reset, that first-frame kick is 0.
- **Keep or revert:** Keep
- **Link:** `final project code/pid_esp32/pid_esp32.ino`, `reset_pid()`

### D6. Nano stops by itself if messages stop arriving (watchdog)
- **Date:** 2026-11-12
- **Subsystem:** Nano motor control (`pid_receive_arduino.ino`)
- **Observed symptom:** The ESP32 only sent STOP when the laptop disconnected cleanly. If Wi-Fi dropped silently or the laptop froze, the Nano kept its last speed.
- **Suspected cause:** No timeout on the Nano.
- **Change tried:** If the wheels are turning and no message has arrived for 500 ms, stop. 500 ms was chosen instead of 300 ms because the lab sends one message per camera frame, and a slow frame could otherwise trigger a false stop. The serial read timeout was cut from 1000 ms to 50 ms so a half-received line cannot hold up the sensor checks.
- **Observed result:** Simulation: still driving 405 ms after the last message, stopped by 555 ms. Hardware test still needed: turn off the laptop's Wi-Fi while driving.
- **Keep or revert:** Keep
- **Link:** `final project code/sim/sim_nano.cpp` (run `sim/run.sh`)

### D7. Two angled ultrasonic sensors, read one at a time
- **Date:** 2026-11-12
- **Subsystem:** Obstacle detection (Nano)
- **Observed symptom:** Design choice. The team mounted two HC-SR04 sensors (forward-left on A0/A1, forward-right on A2/A3) for a wider field of view.
- **Suspected cause:** Firing both at once could let one sensor hear the other's echo, and single bad readings could cause false stops.
- **Change tried:**
  - **Timing:** the sensors take turns, one ping every 30 ms, so each sensor pings every 60 ms. The echo timeout is 12 ms (about 2 m of range), which limits how long the loop is blocked.
  - **Filtering:** each sensor uses the median of its last 3 readings.
  - **Stop distance:** stop if either sensor reads below 15 cm.
  - **Aiming:** each sensor should be turned out no more than about 15°, so their roughly 30° beams overlap straight ahead.
- **Observed result:** Simulation: a single 5 cm glitch did not stop the rover; a real object at 10 cm stopped it on either sensor. Calculated worst-case detection delay is about 120 ms, which is about 3.6 cm of travel at 0.3 m/s. That is why the stop distance starts at 15 cm instead of the design-review target of about 5 cm. Hardware test still needed: drive at a box 10 times and measure the gap left after each stop (cm).
- **Keep or revert:** Keep; lower `STOP_CM` only after the measured stop distances are consistent.
- **Link:** `final project code/pid_receive_arduino/pid_receive_arduino.ino`

### D8. When the rover may move again after an obstacle
- **Date:** 2026-11-12
- **Subsystem:** Obstacle detection (Nano)
- **Observed symptom:** Design choice. The requirement says the rover must not drive around an obstacle and must see the tape again before resuming.
- **Suspected cause:** Stopping at 15 cm and resuming at 15 cm would make the rover flicker between stop and go when an object sits near the limit.
- **Change tried:** Stop below 15 cm. The path counts as clear only above 20 cm, and only after it has stayed clear for 500 ms. After that the Nano drives only on the next steering command, and the laptop only sends those while it can see the tape.
- **Observed result:** Simulation: an object at 17 cm (between the two limits) kept the rover stopped for the full 1000 ms tested; after the object was removed, driving resumed only once 500 ms had passed.
- **Keep or revert:** Keep
- **Link:** `final project code/sim/sim_nano.cpp`

### D9. Passive buzzer driven with tone(), one pitch per alert
- **Date:** 2026-11-12
- **Subsystem:** Audible alert (Nano)
- **Observed symptom:** The team's buzzer is a passive 2-pin piezo with a marked `+` leg. A passive buzzer makes no sound if its pin is simply switched on.
- **Suspected cause:** A passive buzzer has no oscillator of its own, so the pin has to drive it with a square wave.
- **Change tried:**
  - **Wiring:** `+` leg to D12, other leg to GND.
  - **Driving it:** `tone()`, which works without pausing the rest of the code.
  - **Pitches:** obstacle 2700 Hz (continuous), tape lost 1800 Hz (3 × 200 ms), arrived 3200 Hz (2 × 100 ms), so each alert can be told apart by ear.
  - **Timer check:** on the ATmega328P, `tone()` uses Timer2, which only affects PWM on pins 3 and 11. Pin 11 is used only as a plain on/off direction pin, and the motor speed pins 5 and 6 use Timer0.
- **Observed result:** Simulation: correct pitches and timing (the 3 tape-lost beeps finish within 1.3 s). Hardware test still needed: check that motor speed stays steady while the buzzer plays.
- **Keep or revert:** Keep
- **Link:** `final project code/pid_receive_arduino/pid_receive_arduino.ino`, `beep()` and `buzzerUpdate()`

### D10. A roundness score alone accepted squares as markers
- **Date:** 2026-11-12
- **Subsystem:** Destination-marker detection (`follow_line.py`)
- **Observed symptom:** In a computer test, a green square was classified as a green destination marker.
- **Suspected cause:** The roundness score 4πA/P² is π/4 ≈ 0.785 for a square, which is above the 0.75 limit.
- **Change tried:** Added a second check: the shape must fill at least 80% of its smallest enclosing circle. A circle fills about 100%, a square only 2/π ≈ 64%.
- **Observed result:** Computer test: square rejected; long tape strip rejected; circle under 15 px radius rejected; red, green and blue circles correctly classified (3 of 3). Hardware test still needed: each circle 10 times at the real presentation distance.
- **Keep or revert:** Keep
- **Link:** `final project code/test_follow_line.py`, `MarkerTests`

### D11. Red tape needs two color ranges
- **Date:** 2026-11-12
- **Subsystem:** Tape color detection
- **Observed symptom:** Design issue. In OpenCV, hue runs from 0 to 179 and red sits at both ends.
- **Suspected cause:** A single hue range catches only part of the red tape.
- **Change tried:** Red uses two ranges, hue 0–8 and hue 170–179. All tape colors are listed in one table (`TAPE_COLORS`) at the top of `follow_line.py`. The lab's tested orange range is kept as an `orange` option.
- **Observed result:** Computer test: red tape with a hue near 170 was detected; green tape was ignored when following red. The red, green and blue ranges are starting guesses that have not been calibrated under classroom lighting.
- **Keep or revert:** Keep; calibrate the values on the course.
- **Link:** `final project code/test_follow_line.py`, `test_red_across_hue_wrap`

### D12. Choosing the branch at a fork by color
- **Date:** 2026-11-12
- **Subsystem:** Fork handling (`follow_line.py`)
- **Observed symptom:** Design choice. At a fork, the lab code would follow whichever tape blob was biggest.
- **Suspected cause:** The lab code had no notion of a route.
- **Change tried:** Only the chosen color is followed, so other route colors are invisible to the rover. If the routes share a common stretch of tape before the fork (`TRUNK_COLOR`), the rover follows that stretch plus its own color until at least 1500 px of its own color is in view. From then on it follows only its own color.
- **Observed result:** Computer test: with red tape on the left and blue on the right and blue chosen, the rover tracked the blue branch, and the steering error sign was correct (negative, i.e. steer right). Hardware test still needed on the real fork.
- **Keep or revert:** Keep
- **Link:** `final project code/test_follow_line.py`, `test_fork_takes_selected_branch`, `test_trunk_then_commit`

### D13. Arrival marker
- **Date:** 2026-11-12
- **Subsystem:** Arrival detection (`follow_line.py`)
- **Observed symptom:** Design choice. The rover must stop at the destination and wait until commanded.
- **Suspected cause:** None (new requirement).
- **Change tried:** A strip of a color no route uses (yellow) is laid across the tape. Arrival counts when the strip is at least 3000 px, wider than it is tall, and seen in 3 frames in a row. The rover then sends `ARRIVED` (stop, 2 beeps) and stays stopped until `n` is pressed.
- **Observed result:** Computer test: arrival detected on the 3rd strip frame, and only STOP was sent from then on. Hardware test still needed.
- **Keep or revert:** Keep
- **Link:** `final project code/test_follow_line.py`, `test_arrival_strip`, `test_full_route`

### D14. Power for the electronics from the Nano 5 V rail (team decision)
- **Date:** 2026-11-12
- **Subsystem:** Power
- **Observed symptom:** The parts list included a $26.95 5 V, 2.5 A regulator for the cameras and sensors.
- **Suspected cause:** Two cameras, two sensors and a buzzer might need more current than the Nano's 5 V rail provides.
- **Change tried:** The team agreed to power both ESP32-CAMs, both sensors and the buzzer from the Nano's 5 V rail, with motor power kept separate and a common ground. The regulator became a contingency item. Camera resets, video freezes or Nano restarts that happen only while the motors run are to be recorded as possible power problems.
- **Observed result:** Not yet measured.
- **Keep or revert:** Keep (revisit if power symptoms appear)
- **Link:** `CLAUDE_CODE_UPDATE_2026-11-12.md`; team parts list (kept outside the repository)

### D15. Parts list updated to match the hardware on hand
- **Date:** 2026-11-12
- **Subsystem:** Bill of materials
- **Observed symptom:** The parts list showed the second camera, sensor and buzzer as purchases; listed one sensor instead of two; and named an Arduino Nano Every, while the rover uses an ATmega328P Nano clone.
- **Suspected cause:** The list was written before the hardware was confirmed.
- **Change tried:** Marked the second ESP32-CAM, both HC-SR04 sensors and the passive buzzer as in hand; corrected the board; moved the regulator to a contingency table.
- **Observed result:** Estimated extra budget fell from $62.57 to $20.56 (or $11.31 without the optional USB-to-serial adapter).
- **Keep or revert:** Keep
- **Link:** team parts list `Color_Guided_Supply_Rover_Parts_List.docx` (kept outside the repository; previous version saved as `..._2026-11-05_backup.docx`)

### D16. Wi-Fi password moved out of the code
- **Date:** 2026-11-12
- **Subsystem:** ESP32 firmware / repository
- **Observed symptom:** The class Wi-Fi password was written directly in every ESP32 sketch committed to git.
- **Suspected cause:** The lab template put credentials in the source.
- **Change tried:** The sketches now read the network name and password from `secrets.h`, which git ignores. A `secrets.h.example` file is committed instead.
- **Observed result:** `git check-ignore` confirms both `secrets.h` files are ignored. Copies of the password remain in older commits.
- **Keep or revert:** Partly reverted on 2026-11-16 (see D17): the password stays in `secrets.h`, but `secrets.h` is now committed.
- **Link:** `.gitignore`; `final project code/pid_esp32/secrets.h`

### D17. Wi-Fi credentials committed so labmates can compile
- **Date:** 2026-11-16
- **Subsystem:** ESP32 firmware / repository
- **Observed symptom:** With `secrets.h` git-ignored, labmates who pulled the repo did not get the Wi-Fi settings, and the ESP32 sketches would not compile until each person created the file by hand.
- **Suspected cause:** D16 kept the credentials out of the repository.
- **Change tried:** Removed `secrets.h` from `.gitignore` and committed the `secrets.h` files with the lab network name and password. Removed the `secrets.h.example` files. The repository is public, so anyone can read the lab network password; it was already visible in the older lab sketches.
- **Observed result:** After pulling, the sketches have their `secrets.h` with no extra setup (not yet confirmed by a labmate's compile).
- **Keep or revert:** Keep
- **Link:** `final project code/pid_esp32/secrets.h`, `final project code/marker_cam_esp32/secrets.h`

