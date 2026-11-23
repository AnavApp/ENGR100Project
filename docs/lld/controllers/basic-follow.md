# LLD: Baseline Runner (`basic_follow.py`)

| Field | Value |
|---|---|
| Category | controllers |
| File | `final project code/basic_follow.py` |
| Added | 2026-11-18 by Soham (commit `3733b8a`); decisions D26–D35 |
| Tests | `test_basic_follow.py` (4 tests) |

## Overview

A small runner for **tuning line following** on one tape color, with the downward camera only:
- no markers, no fork, no arrival, no trial log;
- same tape vision as `follow_line.py` (`find_tape`, `line_error`, `open_stream`, `send`, `drain`);
- tape-loss handling sits in one class, `TapeRecovery`, so it can be tested without a rover.

It is kept separate on purpose (D29). Experiments such as front-camera speed prediction should go in their own runner, so this one stays a clean baseline.

## Structure

```mermaid
classDiagram
    class TapeRecovery {
        +bool allow_retrace
        +int good_frames
        +bool following
        +float missing_since
        +float reverse_until
        +__init__(allow_retrace)
        +command(error, now) str
    }
    class basic_follow {
        <<module>>
        +drive(sock, cap, color, allow_retrace) None
        +main() None
        MAX_RETRACE_S = 0.35
    }
    basic_follow --> TapeRecovery
    basic_follow ..> follow_line : imports vision and network helpers
```

## `TapeRecovery.command(error, now)`

`error` is the steering error in px, or `None` when no tape is found. It returns the message to send, or `None` to send nothing.

```mermaid
stateDiagram-v2
    [*] --> Stopped
    Stopped --> Stopped: no tape, or fewer than 3 good frames, send STOP
    Stopped --> Following: 3 good frames
    Following --> Following: tape, send error
    Following --> Holding: tape missing
    Holding --> Following: tape back, send error
    Holding --> Holding: under 1.0 s, send HOLD
    Holding --> Stopped: 1.0 s, send LOST
    Holding --> Reversing: 1.0 s and allow_retrace, send RETRACE
    Reversing --> Reversing: no tape and under 0.35 s, send nothing
    Reversing --> Stopped: tape seen or 0.35 s passed, send STOP
```

| Situation | Returns |
|---|---|
| Not yet following, or fewer than 3 good frames | `"STOP"` |
| Following and tape seen | `f"{error:.2f}"` |
| Following, tape missing for under 1.0 s (`LOSS_TIMEOUT_S`) | `"HOLD"` |
| Tape missing for 1.0 s | `"LOST"`, or `"RETRACE"` if `allow_retrace` |
| During the 0.35 s retrace window with no tape | `None`; the ESP32 times the reverse |
| Retrace window over, or tape seen during it | `"STOP"`; counts 1 good frame if tape is visible |

## `drive()` loop

Each frame:
1. read the frame;
2. drain the ESP32's replies;
3. `find_tape(..., committed=True)` (there is no trunk logic here);
4. `line_error` (a non-finite result counts as no tape);
5. `TapeRecovery.command`;
6. draw the status on the mask window;
7. send the command if it is not `None`.

It returns on a camera read failure or `q`. `main()` sends `STOP` before and after driving, and catches Ctrl-C and network errors.

## Usage

```bash
cd "final project code"
python basic_follow.py --color orange
python basic_follow.py --color orange --allow-retrace   # supervised, clear space behind
```

## Related

- [pid-esp32](pid-esp32.md): `HOLD` and `RETRACE` on the ESP32
- [tape-vision](../services/tape-vision.md)
- [follow-line](follow-line.md)
