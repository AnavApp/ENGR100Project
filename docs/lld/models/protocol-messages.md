# LLD: Protocol Messages

| Field | Value |
|---|---|
| Category | models |
| Defined in | `follow_line.py` / `basic_follow.py` (send), `pid_esp32.ino` (handle and forward), `pid_receive_arduino.ino` (handle) |
| Checks | `sim/sim_esp32_parse.cpp`, `sim/sim_nano.cpp`, `test_*.py` |

## Overview

Plain text, one message per line ending in `\n`. There are two links:
- **laptop → downward ESP32:** TCP port 5005;
- **downward ESP32 → Nano:** serial at 115200 baud.

It extends the lab format: the laptop still sends the steering error as a number, and the ESP32 still sends `left,right,dir`. On both links, **anything not listed below means STOP**.

```mermaid
classDiagram
    class LaptopToEsp32 {
        <<messages>>
        error  e.g. -12.50
        STOP
        HOLD
        LOST
        ARRIVED
        RETRACE
    }
    class Esp32ToNano {
        <<messages>>
        left,right,dir
        STOP
        LOST
        ARRIVED
    }
    class Esp32ToLaptop {
        <<messages>>
        left,right,dir echo
    }
    LaptopToEsp32 ..> Esp32ToNano : PID / forwarding
```

## Laptop → ESP32

| Message | Sent when | ESP32 action |
|---|---|---|
| `-12.50` (plain decimal, 2 places) | Tape seen while following | Lab PID → `left,right,dir` to the Nano, echoed back |
| `STOP` | Waiting, lost, arrived, quitting, choosing a route | `STOP` to the Nano |
| `HOLD` | Tape missing for under 1.0 s | Repeat the last speeds if fresh (last command ≤ 400 ms old, tape seen < 1.4 s ago), otherwise `STOP` |
| `LOST` | Tape missing for 1.0 s | `LOST` to the Nano (stop, 3 beeps) |
| `ARRIVED` | Yellow strip seen 3 frames in a row (`follow_line.py`) | `ARRIVED` to the Nano (stop, 2 beeps) |
| `RETRACE` | Tape missing for 1.0 s with `basic_follow.py --allow-retrace` | `LOST`; then, if holding a fresh forward command, `left,right,s` for up to 350 ms, then `STOP` |

Rules:
- the error is always formatted `"%.2f"`, because the ESP32's `is_number()` rejects exponents such as `1e-05`;
- lines longer than 31 characters mean `STOP`.

## ESP32 → Nano

| Message | Nano action |
|---|---|
| `left,right,dir`: speeds 0–255, `dir` one of `w`, `a`, `d`, `s` | Unless the obstacle latch is set: `w`/`a`/`d` drive forward (steering comes from the two speeds), `s` drives backward. `s` is refused right after an obstacle stop. |
| `STOP` | Stop |
| `LOST` | Stop, 3 beeps at 1800 Hz |
| `ARRIVED` | Stop, 2 beeps at 3200 Hz |
| Any other text, e.g. ESP32 boot text or `Client Disconnected.` | Stop |
| Line over 47 characters | Stop |
| Blank line | Ignored |

Every valid message feeds the Nano's 500 ms watchdog.

## ESP32 → laptop

After each numeric error, the ESP32 echoes the `left,right,dir` it sent. `drain()` reads these every frame, which stops the connection's buffer from filling up (D4). They are shown on screen for debugging.

## Example exchange

```mermaid
sequenceDiagram
    participant L as Laptop
    participant E as ESP32
    participant N as Nano

    L->>E: STOP
    E->>N: STOP
    L->>E: 20.00
    E->>N: 90,120,w
    E-->>L: 90,120,w
    L->>E: HOLD
    E->>N: 90,120,w
    L->>E: LOST
    E->>N: LOST
```

## Related

- [pid-esp32](../controllers/pid-esp32.md), [nano-safety-controller](../security/nano-safety-controller.md)
