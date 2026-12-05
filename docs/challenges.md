# Challenges in Building the Supply Rover

A summary of the main problems the team hit, how each was found, what was tried, and where it stands. It draws on the [daily log](daily-log.md) and [decision log](decision-log.md) (entry numbers in brackets, e.g. D22) up to 2026-11-22. Numbers are measured values unless marked "reported" (seen by the team but not measured) or "calculated".

---

## Best candidates for slides

| # | Challenge | One-line story | Strongest number |
|---|---|---|---|
| 1 | [Camera frame rate](#3-camera-frame-rate-was-far-too-low) | Line following was impossible until we found and replaced two faulty camera boards | **0.6 → 20 FPS** |
| 2 | [Rover never noticed it left the tape](#1-the-rover-did-not-notice-it-had-left-the-tape) | The lab's orange color filter also matched the floor | **100%** of a gray floor counted as "tape" |
| 3 | [Sharp turns](#5-sharp-and-squiggly-turns) | Eight tuning versions in one day; the lab's own settings plus a small bend cue worked best | **8 iterations** (D28–D35) |
| 4 | [Stiff right wheels](#4-right-wheels-stiffer-than-the-left) | The right side stalled at the same speed the left side drove at | Right needed **200/255** PWM to start vs **100/255** on the left |
| 5 | [Camera dropping out under motor load](#6-downward-camera-froze-while-the-motors-ran) | Video froze mid-run only while the motors ran: a shared-power problem | Stream stalled for **30 s**; the timeout was cut to **3 s** |

---

## 1. The rover did not notice it had left the tape

**Status:** partly solved; still open.

**What we saw:**
- In the original lab code, when the camera found no tape, the rover kept driving at its last speed (found by reading the code, D2).
- After adding a stop-when-lost feature, the rover **still kept driving off the tape** on the floor (2026-11-18).

**Why:**
- The lab code had no command for "no tape".
- The lab's orange color range starts at saturation 0, so it accepts dull colors. A test showed it counts **100%** of a plain gray, dark, beige or white floor as orange tape (D23). The rover always "saw tape".

**What we did:**
- Stop and beep after tape loss.
- A stricter orange range, calibrated with a slider tool we wrote (`hsv_tuner.py`).
- Ignore any "tape" blob that covers more than half the camera view.

**Result:**
- Plain floors are no longer counted as tape in the computer tests.
- On 2026-11-19, small flickering orange specks still appeared off the course and kept the rover moving (reported).
- A larger minimum blob size (1000 px instead of 400) made steering jumpy, so it was reverted (D27).

**Takeaway:** a filter tuned to *find* the tape is not the same as one that *ignores everything else*. Both have to be checked.

---

## 2. When to give up on the tape

**Status:** solved (reported).

**What we saw:** counting 5 missed frames before stopping meant the stop time depended on the frame rate. At low frame rates, brief dropouts on turns also caused stops.

**What we did (D26):**
- Use a **1.0 s** time limit instead of a frame count.
- During that second the laptop sends `HOLD`, and the ESP32 repeats the last wheel speeds, but only while they are fresh: **400 ms** for the command and **1.4 s** for the tape sighting.
- After 1.0 s: stop and 3 beeps.

**Result:** the team reported that the one-second delay helped on the rover. The stop time was not measured.

---

## 3. Camera frame rate was far too low

**Status:** solved.

**What we saw:** the rover's line following ran at **0.8–1.4 FPS**, too slow to follow the orange line (2026-11-18).

**How we found the cause:**
1. Timed the laptop's own processing: **0.9 ms per frame** (about 1000 FPS possible). So the laptop was not the problem.
2. Wrote `stream_fps.py` to measure each camera's raw stream:
   - **downward camera: 0.6 FPS**, first frame after 10.4 s;
   - **front camera: 18.4 FPS**.
3. Same network, same laptop, and identical camera code, so the board itself was suspect.

**What we did (D22):**
| Attempt | Result |
|---|---|
| Replacement board 1 | 3.8 FPS |
| Turned off Wi-Fi power saving | 2.9 FPS, no help, reverted |
| Board 1 then failed to re-upload | "Unable to verify flash chip connection" |
| Replacement board 2 | **20 FPS** |

**Takeaway:** measure each part on its own before changing code. Two of the ESP32-CAM boards were faulty.

---

## 4. Right wheels stiffer than the left

**Status:** worked around; mechanical cause not fixed.

**What we saw:**
- Bench test (2026-11-18), wheels lifted: at PWM **100/255** only the left wheels spun; at **200/255** both did.
- On the floor the right side ran in fast bursts, and the rover inched forward.
- By hand, the right wheels were considerably harder to turn. A different battery did not help (D19).

**What we did:**
- No time for a mechanical fix, so the Nano added **+60 PWM** to the right side whenever it moved (`RIGHT_BOOST`, D21). The rover then drove at a better speed.
- Later set back to **0** to compare against the lab's motor baseline (D26). Right-side stalling is still being watched.

**Takeaway:** software can mask a mechanical problem, but it adds wear and has to be tuned around.

---

## 5. Sharp and squiggly turns

**Status:** improved; still open on abrupt turns.

**What we saw:** straight sections were fine, but the rover drifted off or stopped on curves (2026-11-19).

**What we tried (all on 2026-11-19):**
| Version | Change | Floor result (reported) |
|---|---|---|
| D28 | Lower `K_P` 0.75 → 0.65 | Overcorrected before the turn, then missed it |
| D28 | Continuous steering, aim farther ahead | Followed straights; drifted off curves |
| D30 | Steer toward the measured tape at the look-ahead row | Tried to turn at the first bend, drifted, stopped |
| D31 | Tighter arc on big corrections | Still struggled; seemed to slow or stop |
| D32 | **Back to the lab's own settings** (`K_P` 0.75, `K_D` 0.10, base 100) | **Followed most of the track**; abrupt turns still failed |
| D33 | Lab settings + small bend cue (at most ±15 px) | Still left the tape at the start of some curves |
| D34 | Slower base speed, 90 PWM | Barely moved |
| D35 | Base speed 105 PWM, more tolerant `HOLD` timing | Not yet tested (camera problem) |

**Takeaway:** many clever changes did worse than the lab's tested settings. Change one thing at a time, and keep a known-good baseline (`basic_follow.py`).

---

## 6. Downward camera froze while the motors ran

**Status:** open.

**What we saw (2026-11-18):**
- During some runs the video stopped and OpenCV waited **30 s** for a frame.
- Then the command connection failed with `Connection reset by peer`, and the program crashed.

**Why (suspected):** the cameras, sensors and buzzer all draw power from the Nano's 5 V pin. Motor current probably caused voltage dips that froze or restarted the ESP32 (D24). This was the risk named in the team's power decision (D14).

**What we did:**
- **Software:** the camera timeout dropped from 30 s to **3 s**, and a lost connection now ends the run cleanly instead of crashing. The Nano's 0.5 s watchdog already stopped the motors.
- **Firmware, because no power bank or spare wire was available (D25):** lower Wi-Fi transmit power (15 dBm instead of 19.5), and turned off the ESP32's automatic restart on low voltage.

**Result:**
- Not yet confirmed on the floor.
- On 2026-11-19 a camera was unavailable again and its web page returned a server error (cause not confirmed).
- A separate camera power supply remains a team decision.

---

## 7. Obstacle stop: bench vs floor

**Status:** working (reported); stop distance not measured.

**What we saw:**
- On the bench, both sensors and a box placed between them triggered the stop and tone.
- On the first floor test (2026-11-18), a box in the path did **not** stop the rover.

**What we did:**
- **Distance limit:** the 15 cm limit was calculated from the sensors' reaction time, about **120 ms**, or about **3.6 cm** of travel at 0.3 m/s (D7). The goal is about 5 cm.
- **Faster trigger:** the stop was changed to fire on a single close reading. Clearing still requires both sensors to read over 20 cm for 0.5 s.

**Result:** on 2026-11-19 the team reported that obstacle detection worked well while driving. The gap left between rover and box has not been measured yet.

---

## 8. Hidden safety gaps in the lab code

**Status:** fixed (by code review and computer tests).

Found by reading the lab code before driving with it:
- **Unreadable message = drive straight:** the ESP32 turned any non-number into 0, which means "perfectly on the line" (D3). Now treated as STOP.
- **No stop if Wi-Fi dropped:** only a clean disconnect sent STOP. The Nano now stops by itself after **500 ms** of silence (D6).
- **Unread replies:** the laptop never read the ESP32's replies, which could fill the buffer and stall it over a long run (D4).
- **Steering jerk after a stop:** the PID kept its old error through a stop. Calculated kick: **50 PWM** with `K_D` 0.10 (D5).

Found by our own computer tests:
- **A square counted as a marker:** its roundness score, 0.785, passed the 0.75 limit. We added a fill check: a square fills only 64% of its enclosing circle (D10).

---

## 9. Testing workflow

**Status:** worked around.

| Problem | Effect | Workaround |
|---|---|---|
| The rover's Wi-Fi (`ENGR100-400`) has no internet | Could not use online tools or AI help while testing | Offline checklist (`TEST_CHECKLIST.md`), switching networks to report results |
| Opera GX could not open the camera pages | Looked like a camera failure | Possibly its built-in VPN; the rover code doesn't use a browser |
| ESP32 upload failures | "Unable to verify flash chip connection" | Upload speed 115200, 5 V power, another board |
| One wire shared between the ESP32 and the USB Serial Monitor (Nano D0) | Bench commands ignored | Unplug that wire while uploading or testing |
| Battery switch off | Wheels didn't move although the buzzer worked | USB powers the Nano but not the motors |
| Tuning tool printed the wrong format | The program would not start after pasting colors | Fixed the tool's output |
| Uncommitted lab edits | Unclear which PID gains had actually worked | Went back to the committed lab version (D20) |

---

## 10. Process

- **Rewrite vs reuse (D1):** an early plan replaced the working lab code with a new design. It was dropped in favor of extending the lab code, which kept its tested tuning.
- **Computer tests vs the floor:** every change passed 20–30 computer tests and the firmware simulations, but many failed on the rover. Tests caught logic bugs; only floor runs showed tuning, hardware and power problems.
- **Missing measurements:** several floor results are only "reported" (stop time, bumper gap, frame captured at a missed turn). Recording these would have made tuning decisions faster.

---

## Lessons learned (slide-ready)

1. **Measure each part separately.** The slow-camera problem was two faulty boards, not code.
2. **Keep a known-good baseline.** The lab's settings beat most of the new tuning ideas.
3. **Test what the filter rejects, not just what it finds.** The orange filter matched the floor.
4. **Safety must not depend on the network.** The Nano stops on its own for obstacles, silence and bad input.
5. **Shared power is fragile.** Cameras on the same 5 V rail as the controller dropped out under motor load.
6. **Record numbers at the moment of failure.** "Reported" results are hard to compare.
