# Design Decision Log: Color-Guided Supply Rover

Format: Date / subsystem / observed symptom / suspected cause / change tried / observed result with units / keep or revert / commit, photo, or trial link.

**About the results:** unless an entry says "measured on rover", the result comes from a computer test (drawn test images, or the sketches compiled and simulated on a laptop) or from a calculation. D1–D17 were written before any of the new code had run on the rover; the three sketches were first compiled and uploaded on 2026-11-18. Each entry lists the hardware test still needed. Results measured on the rover are marked as such. Links point to files and tests in this repository.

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
- **Observed result:** Calculation: with K_D = 0.10 (the gain in use from D20 on) and dt = 0.2 s, a 100 px change in error between the last frame before a stop and the first frame after it gave a one-frame correction of 0.10 × 100 / 0.2 = 50 PWM units (out of 255); with the earlier K_D = 0.15 it was 75. After the reset, that first-frame kick is 0.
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

### D18. Logging each delivery trial
- **Date:** 2026-11-18
- **Subsystem:** Testing / laptop (`follow_line.py`)
- **Observed symptom:** The program recorded nothing about each run, so there was no evidence for the "9 of 10 successful deliveries" target or the per-trial records the build plan asks for.
- **Suspected cause:** The lab code had no logging.
- **Change tried:** After each delivery the terminal asks whether it was a success (Enter accepts yes if the rover reached the arrival strip, no otherwise) and asks for notes. Then it appends one row to `trial_logs/trials.csv`, recording:
  - trial number, date and time;
  - git commit, marked `-modified` if the folder has uncommitted edits;
  - route, payload, course;
  - how the run ended (`ARRIVED`, `QUIT`, `CAMERA_LOST`, `CTRL_C`, `ERROR`);
  - time to arrival and run time in seconds;
  - number of tape-lost stops;
  - success and notes.

  `--no-log` skips logging for practice runs. Obstacle stops are handled on the Nano and are not reported to the laptop, so they must be written in the notes.
- **Observed result:** Computer tests: 6 new tests, 20 of 20 pass. They cover the success default, marking a failure, trial numbering, and times (for example, 13.5 s to arrival in a scripted run). Not yet used on the rover.
- **Keep or revert:** Keep
- **Link:** `final project code/follow_line.py` (`log_trial`), `final project code/test_follow_line.py` (`TrialLogTests`)

### D19. Right motors need more power to start than the left
- **Date:** 2026-11-18
- **Subsystem:** Drive motors (Nano bench test)
- **Observed symptom:** Measured on rover, wheels lifted. With one `100,100,w` command (PWM 100/255 on both sides, lasting about 0.5 s before the watchdog stop), the left wheels spun and the right wheels did not. With `200,200,w` (PWM 200/255) both sides spun.
- **Suspected cause:** The right motors or gearboxes need more torque to start from rest (more friction, or a weaker motor or driver channel). The code drives the right side with the same pins and commands as the lab code.
- **Change tried:** Battery swapped (no change). Next: find and remove the mechanical friction on the right side; if that is not possible, add a start-up boost for the right side in the Nano code.
- **Observed result:** Floor test (measured on rover, lab script): left side steady, right side only in fast bursts, so the rover inched forward. By hand, the right wheels were considerably harder to spin than the left; a different battery did not help. This points to mechanical friction on the right side rather than power or code.
- **Correction:** raising `right_factor` would not help, because it only scales the steering correction, not the base speed.
- **Keep or revert:** Pending
- **Link:** daily log 2026-11-18

### D20. Back to the committed Lab 6 PID gains
- **Date:** 2026-11-18
- **Subsystem:** Line following / PID (`pid_esp32.ino`, `follow_line.py`)
- **Observed symptom:** The project code had been copied from the lab files on disk, which included two later edits that were never committed: K_D = 0.15 and angle_weight = 65. Nobody had confirmed these performed better than the version committed as "line following successfully implemented".
- **Suspected cause:** Uncommitted tuning experiments were carried over with the copy.
- **Change tried:** Set K_D = 0.10 and angle_weight = 0, matching commit `89b5aab`. K_P = 0.75, K_I = 0, BASE_SPEED = 100 and dt = 0.2 s were already the same.
- **Observed result:** Computer tests still 20 of 20. Floor result pending. `pid_esp32.ino` must be re-uploaded for K_D to take effect.
- **Keep or revert:** Keep
- **Link:** commit `89b5aab` (lab baseline); `final project code/pid_esp32/pid_esp32.ino`, `final project code/follow_line.py`

### D21. Extra power for the right side (software workaround for friction)
- **Date:** 2026-11-18
- **Subsystem:** Drive motors (`pid_receive_arduino.ino`)
- **Observed symptom:** See D19. The right wheels are considerably harder to turn than the left, so at the same speed number the right side stalls, then runs in fast bursts, and the rover inches forward.
- **Suspected cause:** Mechanical friction on the right side (D19). There was not enough time for a mechanical fix.
- **Change tried:** In `Set_Speed()`, whenever the right side is told to move, its PWM is raised by `RIGHT_BOOST` = 60 (out of 255), capped at 255. A speed of 0 still means stopped. Set `RIGHT_BOOST` to 0 once the friction is fixed.
- **Observed result:** Simulation: right command 80 → PWM 140; right 0 → 0; right 250 → capped at 255; all other checks still pass. Rover result pending. Tune on the floor: raise the boost if the right side still lags; lower it if the rover veers left on straight tape.
- **Keep or revert:** Keep for now (a workaround, not a fix; it also works the right motors harder)
- **Link:** `final project code/pid_receive_arduino/pid_receive_arduino.ino` (`RIGHT_BOOST`)

### D22. Downward camera: slow stream fixed by replacing the board
- **Date:** 2026-11-18
- **Subsystem:** Downward ESP32-CAM (`pid_esp32.ino`)
- **Observed symptom:** Measured with `stream_fps.py`. The downward camera streamed at 0.6 FPS (first frame after 10.4 s, gaps up to 4.14 s), while the front camera on the same Wi-Fi streamed at 18.4 FPS. Line following ran at 0.8–1.4 FPS and could not follow the tape. The laptop's own processing time was about 0.9 ms per frame, so the laptop was not the cause.
- **Suspected cause:** First, a damaged downward ESP32-CAM board. With a new board, 3.8 FPS remained, measured with the board on the laptop's USB power, so neither Nano power nor the mount position was to blame. The suspected remaining cause is ESP32 Wi-Fi power saving (modem sleep), which slows streaming.
- **Change tried:**
  1. Replaced the damaged board with a new ESP32-CAM flashed with `pid_esp32`: 0.6 → 3.8 FPS.
  2. Added `WiFi.setSleep(false)` to `pid_esp32.ino` to turn power saving off. This draws more current, so watch for resets when the camera is powered from the Nano 5 V.
- **Observed result:** Board replacement: 3.8 FPS (first frame 0.8 s, longest gap 0.82 s). Power saving off: 2.9 FPS, no improvement. The camera and video code was then found to be identical in the downward and front sketches. The front camera reaches 18.4 FPS mounted on the rover on Nano 5 V power, while the new board was tested on laptop USB through its programmer board, which may not supply enough current.
- **Final fix:** the first replacement board then failed to re-upload ("Unable to verify flash chip connection"). The team swapped to a different ESP32-CAM flashed with `pid_esp32`: **20 FPS** (measured with `stream_fps.py`). Conclusion: the slow streams came from faulty or weak ESP32-CAM boards, not the code or the Nano power.
- **Keep or revert:** Keep the 20 FPS board as the downward camera. **Reverted** `WiFi.setSleep(false)`: no benefit, and it draws more current.
- **Link:** `final project code/stream_fps.py`; `final project code/pid_esp32/pid_esp32.ino` (`WiFi.setSleep(false)`)

### D23. Orange color range also matched the floor
- **Date:** 2026-11-18
- **Subsystem:** Line following (`follow_line.py`)
- **Observed symptom:** Measured on rover. On the orange lab course the rover followed the tape, but when it was moved off the tape it kept driving instead of stopping and beeping.
- **Suspected cause:** The lab's orange range is H 0–70, S 0–255, V 20–255. Because S (color strength) starts at 0, dull colors pass too. A computer test showed it counts 100% of a plain gray, dark, beige or white floor as orange tape, so the rover always "sees tape".
- **Change tried:**
  - `orange` now uses a stricter starting range, H 5–25, S 100–255, V 100–255, to be calibrated on the real tape. The lab range is kept as `orange_lab`.
  - Any detected "tape" blob covering more than half the view is ignored (`MAX_LINE_FRACTION` = 0.5).
  - Added `hsv_tuner.py`, which has sliders on the live camera so each color can be calibrated until only the tape shows white in the mask.
- **Observed result:** Computer tests: plain floors (gray, dark, beige, white) are no longer counted as orange; orange tape is still found; a blob filling the whole view is rejected even with the lab range. 23 of 23 tests pass. Rover result pending calibration.
- **Keep or revert:** Keep
- **Link:** `final project code/follow_line.py` (`TAPE_COLORS`, `MAX_LINE_FRACTION`), `final project code/hsv_tuner.py`

### D24. Downward camera drops out while the motors run
- **Date:** 2026-11-18
- **Subsystem:** Downward ESP32-CAM, power / `follow_line.py`
- **Observed symptom:** Measured on rover. During some orange-course runs, driving became slow and choppy. Then OpenCV reported "Stream timeout triggered after 30011 ms" (FPS 0.4), and the command connection failed with `ConnectionResetError: [Errno 54] Connection reset by peer`. The program then crashed with a traceback.
- **Suspected cause:** The video stream and the command connection broke together, which means the ESP32 froze or restarted. Because it happens while the motors run, the suspected cause is a voltage dip on the Nano 5 V rail that powers the camera. This is the power-integrity issue named in the 2026-11-12 power update. HSV tuning cannot cause it.
- **Change tried:**
  - In `follow_line.py`, camera streams now give up after 3 s of silence instead of OpenCV's default 30 s (`STREAM_TIMEOUT_MS`, `open_stream()`).
  - A dropped ESP32 connection now ends the run cleanly with a message, and is logged as `CONNECTION_LOST`.
  - The Nano's watchdog already stops the motors within 0.5 s.
  - Power test proposed: power the downward ESP32-CAM from a USB power bank, with its 5 V wire from the Nano unplugged and GND kept connected, and repeat the floor runs.
- **Observed result:** Computer test: opening an unreachable camera now returns after 3.0 s, and 23 of 23 tests pass. Power test pending.
- **Keep or revert:** Keep the timeout and the clean exit. Any power change is a team decision.
- **Link:** `final project code/follow_line.py` (`open_stream`, `CONNECTION_LOST`); `CLAUDE_CODE_UPDATE_2026-11-12.md`

### D25. Firmware workarounds for camera dropouts (no spare power hardware)
- **Date:** 2026-11-18
- **Subsystem:** Downward ESP32-CAM (`pid_esp32.ino`)
- **Observed symptom:** See D24. The downward camera froze or restarted mid-run while the motors ran.
- **Suspected cause:** Voltage dips on the shared Nano 5 V rail (D24). The power-bank test could not be done: no power bank or spare wire was available.
- **Change tried:** Two firmware changes, each with an on/off switch at the top of the sketch:
  - `WiFi.setTxPower(WIFI_POWER_15dBm)` (default 19.5 dBm) reduces the current spikes when the radio transmits.
  - Turned off the ESP32's brownout reset (`RTC_CNTL_BROWN_OUT_REG` = 0), so the board rides through short voltage dips instead of restarting. Trade-off: a deep, sustained dip could make the board misbehave instead of restarting cleanly. The Nano watchdog still stops the motors if commands stop.
- **Observed result:** Nano/ESP32 simulations still pass. Rover result pending: [number of dropouts in ___ runs].
- **Keep or revert:** Pending rover test. The permanent power fix (regulator or separate camera supply) remains a team decision.
- **Link:** `final project code/pid_esp32/pid_esp32.ino` (`DISABLE_BROWNOUT_RESET`, `LOWER_WIFI_TX_POWER`)


### D26. Use a one-second tape-loss delay and recheck lab motor speeds
- **Date:** 2026-11-19
- **Subsystem:** Downward follower, ESP32 command bridge, Nano motor output
- **Observed symptom:** The rover stopped during brief tape detections dropping out, including while it was still following the course.
- **Suspected cause:** The standalone follower's **200 ms** timeout and the route follower's **5-frame** rule gave little time to recover.
- **Change tried:** Both followers use **1.0 s** of continuous loss and send `HOLD` during the gap. The ESP32 keeps the last wheel speeds while hold messages remain fresh. The optional reverse pulse stays capped at **350 ms**. Set `RIGHT_BOOST` from **60 to 0 PWM** to restore the Lab 6 motor baseline.
- **Observed result:** The operator reported that the revised delay helped on the rover. Exact floor timing was not recorded. The operator also reported good obstacle detection while driving, improving on the 2026-11-18 result. Bumper gap is still unmeasured.
- **Keep or revert:** Keep the delay and the current Nano setting. Check for the right-side stalling described in D19 during further floor tests.
- **Link:** [Follower](../final%20project%20code/basic_follow.py), [ESP32](../final%20project%20code/pid_esp32/pid_esp32.ino), [Nano](../final%20project%20code/pid_receive_arduino/pid_receive_arduino.ino)

### D27. Revert the larger orange contour threshold
- **Date:** 2026-11-19
- **Subsystem:** Tape detection
- **Observed symptom:** The on-tape line looked smooth in the mask. Off tape, small orange detections flickered and the rover kept moving.
- **Suspected cause:** An isolated blob above **400 px²** could clear the tape-loss timer.
- **Change tried:** Raised the orange-only minimum to **1,000 px²** and added a detection status to the mask. Computer tests accepted a synthetic partial strip and rejected separated small patches.
- **Observed result:** The operator reported that the rover overreacted on corrections with this change. Actual contour areas and the connection between rejected frames and the steering behavior were not measured.
- **Keep or revert:** Reverted the area threshold and mask overlay. The minimum is back to **400 px²**. Consecutive-frame confirmation for recovery remains a proposal.
- **Link:** [Tape detection](../final%20project%20code/follow_line.py), [daily log](daily-log.md#2026-11-19)

### D28. Use continuous forward steering and a visible lookahead target
- **Date:** 2026-11-19
- **Subsystem:** Downward-camera steering and ESP32 wheel commands
- **Observed symptom:** Reducing `K_P` from **0.75 to 0.65** still left the rover overcorrecting before a bend and missing the turn.
- **Suspected cause:** The old controller abruptly switched from forward to reversing one side at **±30 px** of error. The reference at mid-frame could also pick up the bend late.
- **Change tried:** Aim at **35%** of the way down the downward image, clamped to the tape's visible rows. Vary the forward wheel speeds around base PWM **100** with a per-wheel cap of **140**. Keep `K_P = 0.65`, with adjustable `K_I = 0.00`, `K_D = 0.00`, and `angle_weight = 0.0`. Integral and derivative state starts fresh after a stop, tape gap, or stale measurement.
- **Observed result:** Computer tests cover lookahead in both directions on drawn tape and smooth, symmetric PWM changes. The final build passed **29 Python tests** and the Nano and ESP32 simulation checks. The latest code has no reported floor result.
- **Keep or revert:** Keep for the next same-course comparison. Use the downward camera for steering.
- **Link:** [Line fit](../final%20project%20code/follow_line.py), [ESP32 controller](../final%20project%20code/pid_esp32/pid_esp32.ino), [simulation](../final%20project%20code/sim/sim_esp32_parse.cpp)

### D29. Keep front-camera speed prediction separate
- **Date:** 2026-11-19
- **Subsystem:** Camera roles and speed planning
- **Observed symptom:** The team discussed slowing before a bend after the rover missed the turn. The current downward lookahead changes steering at a fixed base PWM.
- **Change proposed:** Keep the downward camera responsible for steering. Use the front camera in a separate runner to request lower speed for bends and normal speed for straights. A slow default when the front view is uncertain was discussed.
- **Observed result:** Design agreement only. The front camera currently serves route-marker detection in the full follower. Bend prediction, speed commands, and front-camera coverage on the problem turn remain unverified.
- **Keep or revert:** Preserve the standalone downward-only `basic_follow.py` and test any speed experiment separately.
- **Link:** [Build plan](../final%20project%20code/BUILD_PLAN.md), [basic follower](../final%20project%20code/basic_follow.py)

### D30. Steer toward measured tape on curves
- **Date:** 2026-11-19
- **Subsystem:** Downward-camera steering
- **Observed symptom:** In the follow-up floor test, the rover tracked straights fairly well but went off on curves, sometimes appearing to continue straight. Apparent speed changes were reported. The exact command and camera frame at the missed curve were not captured.
- **Suspected cause:** The straight fit through the entire contour can cut across a bend and produce a small steering error despite a large local displacement. A separate possibility is tape loss at the curve. During a short loss the rover holds its previous wheel speeds, which can be a straight command. The basic follower only opens the downward camera.
- **Change tried:** Aim at the measured center of the tape near the existing lookahead row, taking the median of up to five neighboring row centers. Retain the fitted slope for the optional angle weight. Show the measured error or tape loss alongside the current command in the basic follower's mask window.
- **Observed result:** Synthetic mirrored curves produced errors greater than **60 px** toward the visible tape, where the old straight fit gave errors below **30 px**. All **30 Python tests** and the Nano and ESP32 simulation checks passed. The revised estimator still needs a floor run.
- **Keep or revert:** Retest the same curve with the current flashed firmware. Use the mask overlay to distinguish a weak steering estimate from `HOLD` after tape loss.
- **Link:** [Line estimate](../final%20project%20code/follow_line.py), [basic follower](../final%20project%20code/basic_follow.py), [curve regression](../final%20project%20code/test_follow_line.py)

### D31. Tighten the forward steering arc on sharp bends
- **Date:** 2026-11-19
- **Subsystem:** ESP32 wheel speed mixing
- **Observed symptom:** With D30, the rover tried to follow the first abrupt bend, drifted off the tape a little, then stopped. The mask command at the stop was not recorded.
- **Suspected cause:** Steering may have started correctly but left too much speed on the inside wheels to follow the bend. Tape loss is consistent with the subsequent stop and has not been confirmed.
- **Change tried:** Above **20 PWM** of steering correction, progressively reduce the inside wheel PWM while keeping the same outside wheel command. At **+60 px** of error with the current gains, the left/right command changes from **61/139** to **42/139 PWM**. The opposite error mirrors the command.
- **Observed result:** All **30 Python tests**, Nano simulation, and ESP32 parser and steering checks passed. The tighter arc still needs a rover test.
- **Keep or revert:** Keep for the next test. Reflash the downward ESP32 and retest the first bend. Record the command in the mask if the rover stops.
- **Link:** [ESP32 steering](../final%20project%20code/pid_esp32/pid_esp32.ino), [steering simulation](../final%20project%20code/sim/sim_esp32_parse.cpp)

### D32. Restore Part B lab steering and error settings
- **Date:** 2026-11-19
- **Subsystem:** Downward-camera error calculation and ESP32 PID
- **Observed symptom:** With the tighter inside-wheel tuning from D31, the rover appeared to slow or stop and still had trouble following turns. The mask command at the failure was not recorded.
- **Suspected cause:** The experiments changed both the target used for steering and the wheel behavior in a bend. The Part B lab can reverse the inside wheels once the error reaches **±30 px**. The experimental controller only slowed them.
- **Change tried:** Matched the Part B files on disk. Restored mid-image offset plus `angle_weight × slope`, with `angle_weight = 0`. Restored `K_P/K_I/K_D = 0.75/0.00/0.10`, fixed PID step **0.2 s**, base PWM **100**, cap **255**, and left/right turn commands at **±30 px**. Retained the project color filters and one-second tape-loss timeout. The PID starts without a derivative kick after a stop or tape gap. Optional retrace only applies after forward commands.
- **Observed result:** All **29 Python tests** and both firmware simulation suites passed. Tests check the midpoint error, optional slope weight, turn thresholds, and PID response. Floor result pending.
- **Keep or revert:** Use the lab settings for the next comparison. Reflash the downward ESP32 and restart the basic follower on the same course.
- **Link:** [Part B sources](../line_follow/partB_line_follow/), [project ESP32](../final%20project%20code/pid_esp32/pid_esp32.ino), [project follower](../final%20project%20code/follow_line.py)

### D33. Add a bounded bend cue to the Part B midpoint error
- **Date:** 2026-11-19
- **Subsystem:** Downward-camera steering
- **Observed symptom:** With D32, the rover followed most of the track. Abrupt and squiggly turns still took it off the tape, and it stopped even when it was physically close to the tape. The ground distance and loss duration were not measured.
- **Suspected cause:** The global straight fit can smooth out a turn. Tape may also leave the camera view before the rover has turned enough.
- **Change tried:** Retain the Part B midpoint error and add 35% of the measured shift from the middle row to the 35%-height row, capped at **±15 px**. Apply the cue only when tape is visible near both rows. Show elapsed loss time during `HOLD`. Continuous tape loss still triggers `LOST` after **1.0 s** with live frames.
- **Observed result:** **30 Python tests** and both firmware simulations passed, including the mirrored sharp-bend regression. Floor result pending.
- **Keep or revert:** Retest sharp and squiggly turns with the same flashed firmware. Record the mask and command at a miss.
- **Link:** [Tape error](../final%20project%20code/follow_line.py), [basic follower](../final%20project%20code/basic_follow.py)

### D34. Compare the same curve at lower base PWM
- **Date:** 2026-11-19
- **Subsystem:** ESP32 base speed
- **Observed symptom:** The rover still went off track and stopped where some curves began. The tape mask and command at the stop were not recorded.
- **Change tried:** Lowered base PWM from **100 to 90** for a one-variable comparison. Retained the Part B PID settings, the D33 bend cue, and the one-second tape-loss timer.
- **Observed result:** All **30 Python tests** and both firmware simulation suites passed. Floor comparison pending.
- **Keep or revert:** Check that both sides start at PWM 90, then repeat the same curve. Record whether it makes the bend and whether the mask shows a numeric error or `Tape lost | HOLD`. Use that result to decide whether front-camera speed prediction is worth testing.
- **Link:** [ESP32 sketch](../final%20project%20code/pid_esp32/pid_esp32.ino)

### D35. Restore drive power and tolerate slower HOLD updates
- **Date:** 2026-11-19
- **Subsystem:** ESP32 base PWM and tape-loss command handling
- **Observed symptom:** At **90 PWM**, the operator reported the rover barely moved and still appeared to stop immediately off tape.
- **Suspected cause:** 90 PWM may be below the loaded motor startup threshold. Code inspection also found that a gap over **200 ms** before or between `HOLD` messages could stop the rover independently of the laptop's one-second tape-loss timer. No frame timing was captured on the rover.
- **Change tried:** Set base PWM to **105**, slightly above the Part B lab's **100**. Allow **400 ms** between hold updates. Keep the laptop tape-loss timer at **1.0 s**, the ESP32 hold cap at **1.4 s**, and the Nano watchdog at **500 ms**. Retain the lab PID gains and the D33 bend cue for comparison.
- **Observed result:** All **30 Python tests** and both firmware simulations passed. The ESP32 timing checks cover delayed updates and stale commands. Floor result pending.
- **Link:** [ESP32 sketch](../final%20project%20code/pid_esp32/pid_esp32.ino), [Part B lab sketch](../line_follow/partB_line_follow/pid_esp32/pid_esp32.ino)
