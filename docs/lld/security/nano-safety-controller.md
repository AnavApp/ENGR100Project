# LLD: Nano Safety + Motor Controller (`pid_receive_arduino.ino`)

| Field | Value |
|---|---|
| Category | security (safety) |
| File | `final project code/pid_receive_arduino/pid_receive_arduino.ino` |
| Board | Classic Arduino Nano clone (ATmega328P) on an expansion board |
| Based on | Lab 6 `pid_receive_arduino.ino` (motor functions and message format kept) |
| Checks | `sim/sim_nano.cpp` via `sim/run.sh` |

## Overview

The Nano drives the motors and has the **final say on safety**. It stops the motors **on its own**, whatever the laptop or ESP32 send:

| Condition | Response |
|---|---|
| Either ultrasonic sensor reads **≤ 15 cm** (`STOP_CM`) | Stop immediately, latch, continuous 2700 Hz tone |
| Latched | Ignore drive commands until both sensors read **> 20 cm** (`CLEAR_CM`) for **0.5 s** |
| No valid message for **500 ms** while moving | Stop (watchdog) |
| `STOP`, `LOST`, `ARRIVED`, unreadable text, unknown direction, overlong line | Stop (plus a beep for `LOST` / `ARRIVED`) |
| Reverse (`s`) right after an obstacle stop | Refused until the next forward drive command |

The main loop never waits on serial input. It reads a limited number of bytes per pass, so the sensors, watchdog and buzzer keep running.

## Pins

| Pin | Use |
|---|---|
| D5 / D6 | Left / right PWM |
| D7, D8 | Left direction (forward: D7 HIGH, D8 LOW) |
| D9, D11 | Right direction (forward: D9 LOW, D11 HIGH) |
| A0 / A1 | Sensor 1 (forward-left) Trig / Echo |
| A2 / A3 | Sensor 2 (forward-right) Trig / Echo |
| D12 | Passive buzzer `+` leg (other leg to GND) |
| D0 | Serial from the ESP32 (unplug while uploading or using the Serial Monitor) |

## Structure

```mermaid
classDiagram
    class pid_receive_arduino {
        <<sketch>>
        +setup() void
        +loop() void
        -processCommand(String cmd) void
        -process_direction(char d) void
        -Set_Speed(int left, int right) void
        -forward() void
        -back() void
        -stopcar() void
        -sonarUpdate() void
        -pingCm(uint8_t trig, uint8_t echo) int
        -median3(int a, int b, int c) int
        -nearestCm() int
        -obstacleUpdate() void
        -watchdogUpdate() void
        -beep(uint hz, uint onMs, uint offMs, uint8_t n) void
        -buzzerUpdate() void
        -setTone(uint hz) void
    }
    class flags {
        <<globals>>
        carMoving
        obstacleLatched
        reverseInhibited
        clearSinceMs
        lastCommandMs
    }
    pid_receive_arduino --> flags
```

## Behavior

| Function | Behavior |
|---|---|
| `loop` | `sonarUpdate` → `obstacleUpdate` → `watchdogUpdate` → read up to 48 bytes and run `processCommand` for each complete line → `buzzerUpdate` |
| `sonarUpdate` | Every 30 ms, ping the next sensor (they alternate, so each pings every 60 ms; 12 ms echo timeout, about 2 m). **Any single reading ≤ 15 cm** → `stopcar`, latch, inhibit reverse, tone on. Stores readings for the clearance check. |
| `obstacleUpdate` | While latched: if the nearer of the two sensors' median-of-3 readings is > 20 cm for 500 ms, clear the latch. |
| `processCommand` | `STOP` / `LOST` / `ARRIVED` → stop (+ beep). `left,right,dir` → stop if latched, if `s` is inhibited, or if `dir` is unknown. Otherwise set direction and speeds, and a forward command with a nonzero speed clears the reverse inhibit. Anything else → stop. Every valid message updates `lastCommandMs`. |
| `Set_Speed` | Adds `RIGHT_BOOST` (now **0**) to a nonzero right speed, caps at 255, writes PWM. |
| `watchdogUpdate` | If moving and `millis() − lastCommandMs > 500` → stop. |
| `buzzerUpdate` | Obstacle tone (2700 Hz) beats beeps; otherwise plays the active pattern (`LOST` 3×200 ms at 1800 Hz, `ARRIVED` 2×100 ms at 3200 Hz). Uses `tone()` on Timer2, which does not affect the motor PWM on D5/D6. |

## Obstacle sequence

```mermaid
sequenceDiagram
    participant S as Sonar
    participant N as Nano logic
    participant M as Motors
    participant B as Buzzer

    S->>N: reading at or under 15 cm
    N->>M: stop
    N->>N: latch, inhibit reverse
    N->>B: 2700 Hz
    loop while latched
        N->>N: drive commands ignored
        S->>N: readings
        N->>N: both medians over 20 cm for 500 ms? clear latch
    end
    N->>B: tone off
    Note over N: next forward command drives again
```

## Notes

- **Right-side friction:** the right wheels have mechanical friction (D19). `RIGHT_BOOST` was 60 (D21) and is back to 0 for the lab baseline (D26). Watch for right-side stalls.
- **Stop distance:** `STOP_CM` starts at 15 cm. Lower it toward the ~5 cm goal only after measured stop distances are consistent.

## Related

- [protocol-messages](../models/protocol-messages.md), [pid-esp32](../controllers/pid-esp32.md)
