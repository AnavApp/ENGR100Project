# LLD: Settings Reference

| Field | Value |
|---|---|
| Category | config |
| Where | Constants at the top of each code file (lab style; there is no separate config file) |

Every tunable value, where it lives, and what it is now. Firmware changes need a **re-upload**; Python changes apply on the next run. Record every change in the [decision log](../../decision-log.md).

```mermaid
graph LR
    FL["follow_line.py<br/>network, colors, vision, timing, markers"] --> BF["basic_follow.py<br/>imports from follow_line"]
    ESP["pid_esp32.ino<br/>PID, speed, HOLD/RETRACE, power"]
    NANO["pid_receive_arduino.ino<br/>obstacle, watchdog, buzzer, RIGHT_BOOST"]
    MC["marker_cam_esp32.ino<br/>IP .228"]
```

## `follow_line.py`

| Constant | Value | Effect |
|---|---|---|
| `LINE_FOLLOW_IP` / `MARKER_CAM_IP` / `TCP_PORT` | `.227` / `.228` / 5005 | Must match the sketches |
| `MARKER_CAM_ROTATE_180` | `True` | Front camera mounted upside down |
| `angle_weight` | 0.0 | Lab weight on the fitted slope |
| `CURVE_LOOKAHEAD_ROW` / `_WEIGHT` / `MAX_CURVE_CORRECTION_PX` | 0.35 / 0.35 / 15 px | Bend cue (D33) |
| `TAPE_COLORS` | see [tape-vision](../services/tape-vision.md#color-ranges-tape_colors-hsv-opencv-hue-0179) | Calibrate with `hsv_tuner.py` |
| `MARKER_COLORS` | = `TAPE_COLORS` red/green/blue | Give it its own ranges if the front camera sees colors differently |
| `TRUNK_COLOR` | `None` | Set if routes share tape before the fork |
| `ARRIVAL_COLOR` | yellow H 20–35 | Arrival strip |
| `MIN_LINE_AREA` / `MAX_LINE_FRACTION` | 400 px / 0.5 | Tape size limits |
| `LOSS_TIMEOUT_S` | 1.0 s | Tape missing this long → `LOST` (D26) |
| `REACQUIRE_FRAMES` | 3 | Good frames before driving |
| `FORK_SWITCH_AREA` | 1500 px | Leave the trunk |
| `ARRIVAL_MIN_AREA` / `ARRIVAL_FRAMES` | 3000 px / 3 | Arrival detection |
| `MARKER_MIN_RADIUS` / `_CIRCULARITY` / `_FILL` / `_STABLE_FRAMES` | 15 px / 0.75 / 0.8 / 8 | Marker detection |
| `STREAM_TIMEOUT_MS` | 3000 | Give up on a silent camera |

## `basic_follow.py`

| Constant / option | Value | Effect |
|---|---|---|
| `MAX_RETRACE_S` | 0.35 s | Laptop-side retrace window |
| `--color` | `orange` | Tape color |
| `--allow-retrace` | off | Enable the brief reverse after tape loss |

## `pid_esp32.ino`

| Constant | Value | Effect |
|---|---|---|
| `K_P` / `K_I` / `K_D` | 0.75 / 0.00 / 0.10 | Lab gains. Turns too sharp → lower `K_P` |
| `PID_DT` / `INTEGRAL_LIMIT` | 0.2 s / 200 | Lab step; integral clamp |
| `BASE_SPEED` / `TOP_SPEED` | 105 / 255 | Forward PWM / cap |
| `INFLECTION_POINT` | 30 px | Direction letter threshold |
| `PID_FRESH_MS` / `HOLD_FRESH_MS` / `MAX_HOLD_MS` | 200 / 400 / 1400 ms | PID continuity; `HOLD` freshness |
| `MAX_RETRACE_MS` | 350 ms | Longest reverse |
| `DISABLE_BROWNOUT_RESET` / `LOWER_WIFI_TX_POWER` | 1 / 1 | Power workarounds (D25). Set to 0 to undo |
| `local_IP` | 192.168.50.227 | Downward camera address |

## `pid_receive_arduino.ino`

| Constant | Value | Effect |
|---|---|---|
| `STOP_CM` / `CLEAR_CM` / `CLEAR_HOLD_MS` | 15 / 20 cm / 500 ms | Obstacle stop and clearance |
| `WATCHDOG_MS` | 500 ms | Stop if messages stop while moving |
| `SONAR_PERIOD_MS` / `ECHO_TIMEOUT_US` | 30 ms / 12000 µs | Sensor timing (about 2 m range) |
| `OBSTACLE_HZ` / `LOST_HZ` / `ARRIVED_HZ` | 2700 / 1800 / 3200 Hz | Alert pitches |
| `RIGHT_BOOST` | 0 | Extra right-side PWM (was 60; D21, D26) |

## Related

- [tools](tools.md): `hsv_tuner.py` writes color lines for `TAPE_COLORS`
