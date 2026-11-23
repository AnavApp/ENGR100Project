# LLD: Full Delivery Runner (`follow_line.py`)

| Field | Value |
|---|---|
| Category | controllers |
| File | `final project code/follow_line.py` (`main`, `select_destination`, `follow_line`) |
| Based on | Lab 6 `line_follow/partB_line_follow/follow_line.py` |
| HLD | [supply-rover.md](../../hld/supply-rover.md) |

## Overview

The program for a full delivery:
1. Choose a route color from the front camera, or with the r/g/b keys.
2. Follow that tape with the downward camera.
3. Stop at the arrival strip.
4. Log the trial.

It is the only laptop program that sends drive commands during a delivery. It sends **one message per downward camera frame**, which also keeps the Nano's watchdog fed. The vision functions it uses are described in [tape-vision](../services/tape-vision.md) and [marker-vision](../services/marker-vision.md).

## Structure

```mermaid
classDiagram
    class follow_line_module {
        <<module>>
        +main() None
        +select_destination(sock, use_camera) str
        +follow_line(sock, color, stats) str
        +socket_setup() socket
        +send(sock, msg) None
        +drain(sock, last_reply) str
        +open_stream(url) VideoCapture
    }
    class stats {
        <<dict>>
        run_start
        drive_start
        arrived_at
        ended_at
        lost_count
        ended_by
    }
    follow_line_module ..> stats : fills
    follow_line_module ..> tape_vision : find_tape, line_error, detect_arrival
    follow_line_module ..> marker_vision : classify_marker
    follow_line_module ..> trial_logger : log_trial
```

## Functions

| Function | Signature | Behavior |
|---|---|---|
| `main` | `main()` | Parses options; waits 5 s (as in the lab); connects; loops choose route → `follow_line` → `log_trial` until quit. On `ConnectionError` it ends the run as `CONNECTION_LOST`; on any exit it sends `STOP` and closes. |
| `socket_setup` | `socket_setup() -> socket` | TCP connect to `192.168.50.227:5005`, then non-blocking (lab code). |
| `send` | `send(sock, msg)` | Sends `msg + "\n"`. |
| `drain` | `drain(sock, last_reply) -> str` | Reads and discards the ESP32's echoed `left,right,dir` lines, so the buffer cannot fill. Returns the latest one for display. Raises `ConnectionError` if the ESP32 closed the connection. |
| `open_stream` | `open_stream(url) -> VideoCapture` | OpenCV stream with 3 s open and read timeouts (`STREAM_TIMEOUT_MS`); OpenCV's default is 30 s. |
| `select_destination` | `select_destination(sock, use_camera=True) -> str or None` | Sends `STOP` every loop. Reads the front stream, rotated 180°. Returns the color once `classify_marker` reports the same color for 8 frames, or when r/g/b is pressed. `q` returns `None`. Falls back to keys if the camera fails. |
| `follow_line` | `follow_line(sock, color, stats=None) -> "again" or "quit"` | The state machine below. Fills `stats` for the trial log. |

## Options

| Option | Effect |
|---|---|
| `--color red/green/blue/orange/orange_lab` | Skip the marker for the first delivery |
| `--no-marker-cam` | Choose routes with the r/g/b keys |
| `--payload`, `--course` | Text saved in the trial log |
| `--no-log` | Practice run; nothing saved |

## State machine (`follow_line`)

```mermaid
stateDiagram-v2
    [*] --> WAITING
    WAITING --> FOLLOWING: tape in 3 frames in a row
    FOLLOWING --> FOLLOWING: tape seen, send error
    FOLLOWING --> FOLLOWING: tape missing under 1.0 s, send HOLD
    FOLLOWING --> LINE_LOST: tape missing 1.0 s, send LOST
    LINE_LOST --> FOLLOWING: tape in 3 frames in a row
    FOLLOWING --> ARRIVED: yellow strip 3 frames, send ARRIVED
    ARRIVED --> [*]: n for a new delivery, or q
```

| State | Sent each frame | Leaves when |
|---|---|---|
| `WAITING` | `STOP` | 3 good frames (`REACQUIRE_FRAMES`) |
| `FOLLOWING` | Error as `"%.2f"`; `HOLD` during a dropout; `STOP` if no error has been sent yet | Arrival, or 1.0 s without tape (`LOSS_TIMEOUT_S`) |
| `LINE_LOST` | `STOP` | 3 good frames |
| `ARRIVED` | `STOP` | `n` (returns `"again"`) or `q` |

**Any state:**
- camera read fails → `STOP`, return `"quit"`, `ended_by = CAMERA_LOST`;
- `q` → `STOP`, return `"quit"`;
- an exception while computing the error → `STOP` for that frame.

## Per-frame sequence

```mermaid
sequenceDiagram
    participant F as follow_line
    participant V as tape vision
    participant E as ESP32

    F->>F: read frame, update FPS
    F->>E: drain replies
    F->>V: find_tape(hsv, color, committed)
    V-->>F: mask, contour or None, committed
    F->>V: detect_arrival(hsv)
    alt FOLLOWING and contour
        F->>V: line_error(...)
        V-->>F: error
        F->>E: "-12.50"
    else FOLLOWING, no contour, under 1 s
        F->>E: HOLD
    else FOLLOWING, no contour, 1 s or more
        F->>E: LOST
    else other states
        F->>E: STOP or ARRIVED
    end
    F->>F: draw overlay, show windows, read key
```

## Usage

```bash
cd "final project code"
python follow_line.py                          # marker chooses the route
python follow_line.py --color green --no-log   # practice on green tape
python follow_line.py --payload "200 g gauze" --course "full course"
```

## Related

- [basic-follow](basic-follow.md): baseline runner with the same vision
- [pid-esp32](pid-esp32.md): what the ESP32 does with each message
- [trial-logger](../services/trial-logger.md)
- [protocol-messages](../models/protocol-messages.md)
