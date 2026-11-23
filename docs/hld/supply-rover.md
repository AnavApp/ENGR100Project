# HLD: Color-Guided Supply Rover

| Field | Value |
|---|---|
| Team | ENGR 100 `/ff` |
| Describes | Code on `main` at commit `80dc536` (2026-11-19) |
| Code | [`final project code/`](../../final%20project%20code/) |
| Detailed design | [LLD index](../lld/index.md) |
| History | [decision log](../decision-log.md) (D1–D35), [daily log](../daily-log.md) |
| Status | Bench-tested and partly floor-tested; see [section 9](#9-verification-status) |

---

## 1. Summary

The rover carries a light supply along a taped course. A person shows the front camera a **red, green or blue circle**. The rover follows the tape of that color, takes its own branch at forks, and stops at a **yellow arrival strip** across the tape. It stops with a buzzer alert when:
- an **obstacle** is closer than **15 cm** to either front sensor;
- the **tape has been out of view for 1 s**;
- commands stop arriving: the camera, Wi-Fi or laptop failed.

The design **extends the team's working Lab 6 line follower**. It does not replace it:
- **Laptop (Python + OpenCV):** reads the camera streams, measures how far the tape is from the center (the steering error), chooses the route, and decides when to drive, hold or stop.
- **Downward ESP32-CAM:** streams the tape video, runs the **lab PID** on the error, and passes wheel speeds to the Nano. It also briefly repeats the last speeds during a short tape dropout (`HOLD`).
- **Front ESP32-CAM:** streams the marker video only.
- **Arduino Nano:** drives the motors and is the **safety authority**. It stops on its own for obstacles, for silence (a 500 ms watchdog), and for unreadable input, whatever the laptop says.

Two laptop programs share the same vision code:

| Program | Use |
|---|---|
| `follow_line.py` | Full delivery: marker → route color → fork → arrival, with a trial log |
| `basic_follow.py` | Baseline: downward camera only, one tape color, used for tuning the line following |

**Target:** at least 9 of 10 controlled deliveries succeed.
**Out of scope:** free navigation, steering around obstacles, heavy or critical payloads, unsupervised operation.

---

## 2. System architecture

```mermaid
graph TB
    subgraph Course["Course"]
        TAPE["Colored tape routes"]
        MARK["Red / green / blue marker circles"]
        ARR["Yellow arrival strip"]
        OBS["Obstacle"]
    end

    subgraph Laptop["Laptop on ENGR100-400 Wi-Fi"]
        FL["follow_line.py<br/>full delivery runner"]
        BF["basic_follow.py<br/>baseline runner"]
        VIS["Tape vision<br/>find_tape, line_error, detect_arrival"]
        MV["Marker vision<br/>classify_marker"]
        LOG["Trial log<br/>trial_logs/trials.csv"]
        TOOLS["Tools<br/>hsv_tuner.py, stream_fps.py"]
    end

    subgraph Rover["Rover"]
        DC["Downward ESP32-CAM .227<br/>pid_esp32: stream + PID + HOLD"]
        FC["Front ESP32-CAM .228<br/>marker_cam_esp32: stream"]
        NANO["Arduino Nano<br/>pid_receive_arduino: safety + motors"]
        US["2 ultrasonic sensors<br/>forward-left, forward-right"]
        BUZ["Passive buzzer D12"]
        DRV["Motor driver"]
        MOT["4 DC motors"]
    end

    TAPE -.-> DC
    ARR -.-> DC
    MARK -.-> FC
    OBS -.-> US

    DC -- "MJPEG /stream" --> VIS
    FC -- "MJPEG /stream" --> MV
    VIS --> FL
    VIS --> BF
    MV --> FL
    FL --> LOG
    TOOLS -. "calibrate / measure" .-> VIS

    FL -- "TCP 5005: error, STOP, HOLD, LOST, ARRIVED" --> DC
    BF -- "TCP 5005: error, STOP, HOLD, LOST, RETRACE" --> DC
    DC -- "echo: left,right,dir" --> FL
    DC -- "UART 115200: left,right,dir, STOP, LOST, ARRIVED" --> NANO
    US --> NANO
    NANO --> BUZ
    NANO -- "PWM D5/D6 + direction D7/D8, D9/D11" --> DRV
    DRV --> MOT
```

### 2.1 Who decides what

| Decision | Made by |
|---|---|
| Which route color | Laptop (marker or r/g/b key) |
| Where the tape is; when it is lost; arrival | Laptop |
| Wheel speeds from the error (PID) | Downward ESP32 |
| Keep last speeds through a short dropout | Laptop asks (`HOLD`); ESP32 allows it only while fresh |
| Stop for obstacle, silence, bad input | **Nano, on its own** |

---

## 3. Components

| Component | Runs on | File | Responsibilities |
|---|---|---|---|
| Full delivery runner | Laptop | `follow_line.py` (`main`, `select_destination`, `follow_line`) | Route selection; drive/hold/stop states; arrival; trial log; clean exit on camera or connection loss |
| Baseline runner | Laptop | `basic_follow.py` | Follow one color with the same vision; `HOLD` then `LOST`, or optional `RETRACE` |
| Tape vision | Laptop | `follow_line.py` (`make_mask`, `find_tape`, `line_error`, `detect_arrival`) | Color mask, tape contour, steering error with bend cue, arrival strip |
| Marker vision | Laptop | `follow_line.py` (`classify_marker`) | Round red/green/blue circle, stable for 8 frames |
| Trial logger | Laptop | `follow_line.py` (`log_trial`) | One CSV row per delivery |
| Downward camera + PID bridge | ESP32-CAM .227 | `pid_esp32/pid_esp32.ino` | Video stream; TCP server; lab PID; `HOLD` and `RETRACE` timing; stop on bad or overlong input and on disconnect |
| Front camera | ESP32-CAM .228 | `marker_cam_esp32/marker_cam_esp32.ino` | Video stream only |
| Safety + motor controller | Nano | `pid_receive_arduino/pid_receive_arduino.ino` | Motors; obstacle latch; watchdog; buzzer; stop on bad input |
| Tools | Laptop | `hsv_tuner.py`, `stream_fps.py`, `TEST_CHECKLIST.md`, tests, `sim/` | Calibration, camera checks, verification |

---

## 4. Data flows

### 4.1 Delivery (`follow_line.py`)

```mermaid
sequenceDiagram
    actor User
    participant FC as Front camera
    participant L as follow_line.py
    participant DC as Downward ESP32
    participant N as Nano

    L->>DC: STOP every frame while choosing
    User->>FC: shows green circle
    FC-->>L: frames, rotated 180 degrees
    L->>L: green seen 8 frames in a row
    loop each downward frame
        DC-->>L: frame
        L->>L: find tape, compute error
        alt fewer than 3 good frames yet
            L->>DC: STOP
        else following
            L->>DC: error, e.g. -12.50
            DC->>DC: lab PID
            DC->>N: left,right,dir
            DC-->>L: echo left,right,dir
        end
    end
    L->>L: yellow strip 3 frames in a row
    L->>DC: ARRIVED
    DC->>N: ARRIVED
    N->>N: stop, 2 beeps
    L->>L: STOP every frame until n or q, then trial log row
```

### 4.2 Short dropout and tape loss

```mermaid
sequenceDiagram
    participant L as Laptop runner
    participant DC as Downward ESP32
    participant N as Nano

    Note over L: tape missing
    loop under 1.0 s since tape was last seen
        L->>DC: HOLD
        alt last speeds under 400 ms old and tape seen under 1.4 s ago
            DC->>N: last left,right,dir again
        else stale
            DC->>N: STOP
        end
    end
    L->>DC: LOST after 1.0 s
    DC->>N: LOST
    N->>N: stop, 3 beeps
    loop until tape seen in 3 frames in a row
        L->>DC: STOP
    end
```

`basic_follow.py --allow-retrace` sends `RETRACE` instead of `LOST`. The ESP32 then beeps `LOST` and, if it was holding a forward command, drives those speeds **backwards** for the dropout time, at most 350 ms, then stops ([pid-esp32](../lld/controllers/pid-esp32.md#retrace)).

### 4.3 Obstacle (the Nano acts alone)

```mermaid
sequenceDiagram
    participant US as Ultrasonic sensors
    participant N as Nano
    participant DC as ESP32
    participant L as Laptop

    US->>N: a reading at or under 15 cm
    N->>N: stop, latch, continuous 2700 Hz tone
    L->>DC: errors keep coming
    DC->>N: left,right,dir
    N->>N: ignored while latched
    US->>N: both sensors over 20 cm for 0.5 s
    N->>N: unlatch, tone off
    DC->>N: next drive command
    N->>N: drives again
```

The laptop is not told about obstacle stops. The rover resumes only when the laptop sends a new drive command, and it only does that while it can see the tape.

### 4.4 Failures

| Failure | What stops the rover |
|---|---|
| Laptop crashes, Wi-Fi drops silently | Nano watchdog: no message for 500 ms while moving |
| Laptop closes the connection | ESP32 sends `STOP` on disconnect |
| Camera stream silent for 3 s | Laptop ends the run (`CAMERA_LOST`) and sends `STOP` |
| ESP32 resets or drops TCP | Laptop ends the run (`CONNECTION_LOST`); Nano watchdog |
| Garbled or overlong message | ESP32 or Nano treats it as `STOP` |
| `HOLD` requested too late | ESP32 sends `STOP` instead of repeating stale speeds |

---

## 5. Interfaces

| Interface | Between | Format |
|---|---|---|
| Video | Both ESP32-CAMs → laptop | MJPEG over HTTP, `http://<ip>/stream`, 320×240 JPEG; about 18–20 FPS on a good board |
| Commands | Laptop → downward ESP32 | TCP port 5005, one line each, at most 31 characters |
| Wheel commands | Downward ESP32 → Nano | UART 115200 (ESP32 U0TXD → Nano D0), one line each |
| Network | All | Router `ENGR100-400`, static IPs `192.168.50.227` / `.228`, no internet |
| Sensors and outputs | Nano | Trig/Echo A0/A1 and A2/A3; buzzer D12; PWM D5/D6; direction D7/D8, D9/D11 |

Message details: [protocol-messages](../lld/models/protocol-messages.md).

---

## 6. Power

```mermaid
graph LR
    BAT["2x18650 battery"] -- "motor power" --> DRV["Motor driver"]
    DRV --> MOT["Motors"]
    BAT -- "logic power" --> NANO["Nano + expansion board"]
    NANO -- "5 V rail" --> DC["Downward ESP32-CAM"]
    NANO -- "5 V rail" --> FC["Front ESP32-CAM"]
    NANO -- "5 V rail" --> US["Ultrasonic sensors"]
    NANO -- "5 V rail" --> BUZ["Buzzer"]
```

- **Team decision (D14):** no separate regulator. Motor power never goes through the Nano's 5 V pins, and all parts share a common ground.
- **Known issue:** the downward camera froze or restarted mid-run while the motors ran (D24). Firmware workarounds are in `pid_esp32.ino`: lower Wi-Fi transmit power, and the brownout reset turned off (D25). A separate camera supply remains a team decision.

---

## 7. Safety layers

```mermaid
graph TB
    L1["Laptop: drive only after 3 good frames; HOLD max 1 s; STOP on any exit"]
    L2["ESP32: STOP on bad or overlong input, stale HOLD, disconnect"]
    L3["Nano: obstacle latch, 500 ms watchdog, STOP on bad input, no reverse right after an obstacle"]
    L4["People: supervised tests, battery switch, low speed"]
    L1 --> L2 --> L3 --> L4
```

Each lower layer stops the motors even if every layer above it fails. Details: [nano-safety-controller](../lld/security/nano-safety-controller.md).

**Credentials:** the lab Wi-Fi name and password are committed in `secrets.h` so labmates can compile (D17). The repository is public.

---

## 8. Design decisions

| Decision | Reason | Entry |
|---|---|---|
| Extend the Lab 6 code instead of a new architecture | Keep tested code and tuning | D1 |
| Lab PID on the ESP32: K_P 0.75, K_I 0, K_D 0.10, dt 0.2 s | Proven in Lab 6 | D20, D32 |
| Base speed 105 PWM | 90 barely moved; 100 is the lab value | D34, D35 |
| Midpoint error plus a ±15 px bend cue from the 35% row | Sharp bends were averaged away by the straight-line fit | D33 |
| 1.0 s tape-loss delay with `HOLD` | Fewer false stops on brief dropouts | D26 |
| Strict orange range plus a "more than half the view" check | The lab range matched the floor, so loss was never detected | D23 |
| Obstacle stop on any single reading at or under 15 cm | Stops sooner; clearance still needs the median over 20 cm for 0.5 s | D7, D8; changed in commit `3733b8a` |
| `RIGHT_BOOST` = 0 | Back to the lab motor baseline; the right-side friction is still being watched | D21, D26 |
| Retrace optional (`--allow-retrace`), at most 350 ms | No rear sensor; only on supervised courses | D26 |
| Front-camera speed prediction kept separate | Keep `basic_follow.py` as a clean baseline | D29 |

---

## 9. Verification status

| Item | Status |
|---|---|
| Computer tests (`test_follow_line.py`, `test_basic_follow.py`) | 30 pass |
| Simulations (`sim/run.sh`: Nano; ESP32 parsing and steering) | Pass |
| Nano bench: motors, buzzer, both sensors | Pass (2026-11-18) |
| Laptop → ESP32 → Nano command path | Pass (2026-11-18) |
| Following orange tape on the floor | Works; tuning ongoing (D26–D35) |
| Obstacle stop while driving | Reported good (D26); stop gap not measured |
| Downward camera stability under motor load | Open (D24, D25) |
| Red/green/blue/yellow calibration, markers, fork, arrival | Not yet tested on the course |
| Logged 10-delivery trials | Not started |

Current to-do list: [NEXT_STEPS.md](../../NEXT_STEPS.md).
