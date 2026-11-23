# LLD: Downward Camera + PID Bridge (`pid_esp32.ino`)

| Field | Value |
|---|---|
| Category | controllers |
| File | `final project code/pid_esp32/pid_esp32.ino` (+ `apphttpd.cpp`, `camera_pins.h`, `secrets.h`) |
| Board | AI Thinker ESP32-CAM, static IP `192.168.50.227` |
| Based on | Lab 6 `pid_esp32.ino` |
| Checks | `sim/run.sh` (ESP32 parsing and steering) |

## Overview

The downward ESP32-CAM does three jobs:
1. **Video:** streams the tape camera at `http://192.168.50.227/stream` (QVGA 320×240, JPEG quality 12), using the lab's `apphttpd.cpp`, unchanged.
2. **Steering:** accepts one laptop at a time on TCP port 5005, turns each steering error into wheel speeds with the **lab PID**, and sends them to the Nano over serial.
3. **Short dropouts:** repeats the last wheel speeds when the laptop sends `HOLD`, but only while they are fresh. If allowed, it reverses briefly on `RETRACE`.

Anything unexpected becomes `STOP`.

## Structure

```mermaid
classDiagram
    class pid_esp32 {
        <<sketch>>
        +setup() void
        +loop() void
        -cameraServerSetup() void
        -WiFiSetup() void
        -is_number(String s) bool
        -steering_speeds(float error, bool continuing, int left, int right) char
        -hold_is_fresh(ulong commandAge, ulong tapeAge) bool
        -stop_motion(String command) void
    }
    class state {
        <<globals>>
        lastTapeMs
        lastMotionMs
        reverseStartedMs
        reverseDurationMs
        canHold
        holding
        heldLeft
        heldRight
        heldDirection
    }
    pid_esp32 --> state
    pid_esp32 ..> apphttpd : startCameraServer()
    pid_esp32 ..> secrets_h : WIFI_SSID, WIFI_PASSWORD
```

## Constants

| Name | Value | Meaning |
|---|---|---|
| `K_P`, `K_I`, `K_D` | 0.75, 0.00, 0.10 | Lab Part B gains (D32) |
| `PID_DT` | 0.2 s | Fixed step, as in the lab |
| `INTEGRAL_LIMIT` | 200 | Integral clamp |
| `BASE_SPEED` / `TOP_SPEED` | 105 / 255 PWM | Forward speed and cap (D35) |
| `INFLECTION_POINT` | 30 px | Direction letter: `a` if error ≥ 30, `d` if ≤ −30, else `w` |
| `PID_FRESH_MS` | 200 ms | PID history kept only if the previous error is this recent |
| `HOLD_FRESH_MS` | 400 ms | `HOLD` repeats speeds only if the last motion command is this recent |
| `MAX_HOLD_MS` | 1400 ms | ...and the tape was seen this recently |
| `MAX_RETRACE_MS` | 350 ms | Longest reverse |
| `DISABLE_BROWNOUT_RESET` | 1 | Ride through short voltage dips (D25) |
| `LOWER_WIFI_TX_POWER` | 1 | Wi-Fi transmit power 15 dBm instead of 19.5 (D25) |

## Functions

| Function | Behavior |
|---|---|
| `is_number(s)` | True only for plain decimals such as `12.50` or `-3.1`. Rejects text, exponents and empty input (D3). |
| `steering_speeds(error, continuing, left, right)` | Lab PID. If `continuing` is false, clears the integral and sets the previous error to this error, so there is no derivative kick after a stop or gap. `correction = Kp·e + Ki·I + Kd·(e − e_prev)/0.2`; `left = clamp(105 − correction, 0, 255)`, `right = clamp(105 + correction, 0, 255)`. Returns the direction letter. |
| `hold_is_fresh(commandAge, tapeAge)` | `commandAge ≤ 400 ms` and `tapeAge < 1400 ms`. |
| `stop_motion(cmd)` | Sends `cmd` (`STOP` or `LOST`/`ARRIVED`) to the Nano and clears hold and reverse state. |

## Message handling (`loop`, while a laptop is connected)

Bytes are collected up to `\n` in a 32-byte buffer. A longer line causes `STOP`.

| Received | Action |
|---|---|
| `STOP`, `LOST`, `ARRIVED` | Pass to the Nano; clear hold and reverse state |
| `HOLD`, and `canHold` and fresh | Send the held `left,right,dir` again; mark as holding |
| `HOLD`, but stale or nothing to hold | Not a number, so `STOP` |
| `RETRACE` | Send `LOST` (beep). Then, if holding a fresh forward command, send `left,right,s` (reverse) and stop after `min(dropout time, 350 ms)` |
| A number, while reversing | `STOP` |
| A number | PID (continuing if the last error was under 200 ms ago and not holding) → send `left,right,dir` to the Nano and echo it to the laptop |
| Anything else | `STOP` |

**Every pass**, the loop also sends `STOP` when:
- a reverse has run its time;
- a hold has gone stale.

**On disconnect:** `STOP`, then the text `Client Disconnected.` The Nano treats that text as unreadable and stops again.

<a id="retrace"></a>

```mermaid
sequenceDiagram
    participant L as basic_follow.py
    participant E as ESP32
    participant N as Nano

    L->>E: HOLD
    E->>N: 120,90,w
    L->>E: RETRACE after 1.0 s without tape
    E->>N: LOST
    alt holding a fresh forward command
        E->>N: 120,90,s
        Note over E: reverse for min of dropout time and 350 ms
        E->>N: STOP
    end
```

## Related

- [nano-safety-controller](../security/nano-safety-controller.md): the receiver
- [protocol-messages](../models/protocol-messages.md)
- [marker-cam-esp32](marker-cam-esp32.md)
- [settings](../config/settings.md)
