# LLD: Tools and Checks

| Field | Value |
|---|---|
| Category | config |
| Files | `hsv_tuner.py`, `stream_fps.py`, `TEST_CHECKLIST.md`, `test_follow_line.py`, `test_basic_follow.py`, `sim/` (all in `final project code/`) |

## Overview

| Tool | Purpose | Run |
|---|---|---|
| `hsv_tuner.py` | Calibrate a color with sliders on the live camera | `python hsv_tuner.py orange` (`--front` for the marker camera) |
| `stream_fps.py` | Measure a camera's raw frame rate | `python stream_fps.py` / `python stream_fps.py front` |
| `TEST_CHECKLIST.md` | Step-by-step rover tests with blanks; usable offline on `ENGR100-400` | Open in an editor |
| `test_follow_line.py`, `test_basic_follow.py` | Computer tests with drawn images and fake sockets (30) | `python -m unittest discover -p 'test_*.py'` |
| `sim/run.sh` | Compiles both sketches' logic on the computer against a fake Arduino library | `sim/run.sh` |

```mermaid
classDiagram
    class hsv_tuner {
        <<script>>
        +main() int
        sliders H S V low high
        q prints a TAPE_COLORS line
    }
    class stream_fps {
        <<script>>
        +main() int
        prints FPS and longest gap
    }
    class sim {
        <<folder>>
        Arduino.h fake API
        sim_nano.cpp
        sim_esp32_parse.cpp
        run.sh
    }
    hsv_tuner ..> follow_line : open_stream, TAPE_COLORS
```

## `hsv_tuner.py`

1. Opens the stream with `open_stream`, starting the sliders from the current range in `TAPE_COLORS`.
2. Shows the camera, the mask, and the share of the view that matches.
3. **Goal:** tape white, everything else black. Raise **S low** until the floor goes black.
4. `p` or `q` prints a ready-to-paste line, for example `'orange': [((0, 10, 100), (49, 255, 255))],`.
5. For the yellow strip, paste the values into `ARRIVAL_COLOR` instead.

## `stream_fps.py`

- Reads the stream for 10 s with no processing. Prints the time to the first frame, FPS, and the longest gap between frames.
- **Normal:** about 18–20 FPS.
- It found two faulty downward boards: 0.6 and 3.8 FPS (D22).

## Computer checks

| Suite | Covers |
|---|---|
| `test_follow_line.py` (26) | Each color found and others ignored; red hue wrap; plain floors not orange; fork branch; trunk commit; error sign and bend cue; arrival strip; markers (circle yes, square/strip/small no); runner states (wait, drive, `HOLD`, `LOST`, arrival, quit); trial log rows |
| `test_basic_follow.py` (4) | `TapeRecovery`: short gaps do not add up; a sustained gap retraces once, then stops; seeing tape cancels the reverse; retrace only with `--allow-retrace` |
| `sim/sim_nano.cpp` | Lab message format; watchdog; unreadable text; beeps; obstacle latch on either sensor; clearance; reverse inhibit; `RIGHT_BOOST` |
| `sim/sim_esp32_parse.cpp` | `is_number()` (6 valid, 10 invalid); PID speeds and direction letter at 0, ±29 and ±30 px, with and without PID history; `HOLD` freshness limits |

These checks do not replace rover tests: see `TEST_CHECKLIST.md` and `NEXT_STEPS.md`.

## Related

- [settings](settings.md)
