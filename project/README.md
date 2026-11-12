# Supply Rover: Integration Code

> **Superseded (2026-11-12):** the team decided to build on the working lab code instead. The main code is now in [`final project code/`](../final%20project%20code/README.md). The `firmware/`, `laptop/` and `config/` folders described below are an earlier rewrite that is not used.

New code for the color-guided supply rover. The lab folders (`line_follow/`, `wireless_comms/`, `object_detection/`) are left unchanged as a working baseline.

## What is here so far

| Part | Path | Status |
|---|---|---|
| Nano safety firmware | `firmware/nano_controller/` | Written; simulated on a computer; **not yet compiled for or run on the Nano** |
| Downward camera + command bridge | `firmware/bridge_cam_esp32/` | Written; **not yet compiled** |
| Front marker camera | `firmware/marker_cam_esp32/` | Written; **not yet compiled** |
| Settings | `config/rover.toml` | Ready (colors and thresholds still to calibrate) |
| Laptop: types, protocol, config, link | `laptop/*.py` | Written; unit tests pass |
| Laptop: teleop (keyboard driving) | `laptop/teleop.py` | Written; needs the rover to test |
| Line vision, marker vision, PID, state machine, logger | - | Not started (next step) |

## One-time setup

1. **Wi-Fi credentials.** Each ESP32 sketch folder needs a `secrets.h`. Copy `secrets.h.example` to `secrets.h` and fill it in. `secrets.h` is git-ignored.
2. **Arduino IDE boards.** Nano: *Arduino Nano*, processor *ATmega328P* (or *ATmega328P (Old Bootloader)* if uploads fail with "not in sync"; clones may also need the CH340 USB driver). ESP32-CAM: *AI Thinker ESP32-CAM*.
3. **Wiring** (power per the 2026-11-12 update: logic from the Nano 5 V rail, common ground):

| Connection | From | To |
|---|---|---|
| Sensor 1 (forward-left) | Trig A0, Echo A1 | HC-SR04 #1 |
| Sensor 2 (forward-right) | Trig A2, Echo A3 | HC-SR04 #2 |
| Buzzer | D12 | marked `+` leg; other leg to GND |
| Commands | ESP32 U0TXD (GPIO1) | Nano RX (D0) |
| Events | Nano TX (D1) | voltage divider (1 kΩ series, 2 kΩ to GND) → ESP32 U0RXD (GPIO3) |
| Power | Nano 5V, GND | both ESP32-CAMs, both sensors |

**Flashing:** unplug the ESP32 → Nano RX wire while uploading to the Nano, and the Nano TX → ESP32 wire while uploading to the ESP32.

## Tests, in order

Do every step with the **wheels off the ground** until step 5.

### 0. Laptop software (no hardware)

```bash
cd project/laptop
python -m unittest discover -s tests -v     # expect: all tests OK
python config.py                            # expect: "OK" and the two stream URLs
../firmware/tests/nano_sim/run.sh           # expect: "all simulation checks passed"
```

### 1. Nano alone (USB serial monitor, 115200 baud, "Newline" line ending)

Upload `firmware/nano_controller/nano_controller.ino`. Then:

| Send / do | Expected |
|---|---|
| (power on) | `EV,BOOT`, then `D,<cm1>,<cm2>` lines about 10 per second |
| `M,80,80` | Both sides forward, then they stop by themselves after ~0.3 s; `EV,WATCHDOG` |
| `M,-80,80` | Left backward, right forward (then watchdog stop) |
| `hello` | `EV,BADCMD`, wheels stopped |
| Hand 10 cm in front of sensor 1 | `EV,OBSTACLE,1,<cm>`, continuous tone |
| `M,80,80` with hand still there | Wheels stay still |
| Remove hand | `EV,CLEAR`, tone stops |
| `RESUME` then `M,80,80` | `EV,CLEAR`, wheels turn briefly |
| Repeat the hand test on sensor 2, and with a box straight ahead between the sensors | `EV,OBSTACLE,2,...`; the centered box is detected by at least one sensor |
| `BEEP,2`, `BEEP,3`, `BEEP,4` | Three different beep patterns and pitches |

If a wheel turns the wrong way, **stop and check the wiring**; do not change pin numbers in code without agreeing on it first.

### 2. Bridge pass-through

Upload `firmware/bridge_cam_esp32/` to the downward camera (Nano TX wire unplugged while flashing), then reconnect the serial wires.

```bash
open http://192.168.50.227/            # camera page loads; /stream shows video
nc 192.168.50.227 5005                 # then type: M,80,80 (Enter), repeatedly
```

Expected: wheels turn while you keep sending, `D,...` lines appear in `nc`. Close `nc` (Ctrl-C) → wheels stop at once. Open a second `nc` while the first is connected → the second is closed immediately.

### 3. Teleop over Wi-Fi

```bash
cd project/laptop
python teleop.py --speed 80
```

| Key | Expected |
|---|---|
| `w` / `s` | All wheels forward / backward |
| `a` / `d` | Spin left / right |
| `x` | Stop |
| Hand in front of a sensor while driving | Wheels stop, tone, status shows OBSTACLE; `u` after removing the hand resumes |
| Turn off the laptop's Wi-Fi while driving | Wheels stop within about 0.3 s |
| Ctrl-C | Wheels stop, terminal returns to normal |

### 4. Front camera

Upload `firmware/marker_cam_esp32/` to the second ESP32-CAM. `http://192.168.50.228/stream` should show its video at the same time as the downward stream.

### 5. Floor test: obstacle stop distance

On the floor at `--speed 80`, drive toward a box 10 times. Measure the gap after each stop and record it. Only lower `STOP_CM` in the firmware once this is consistent.

## Power-integrity watch

If a camera resets, video freezes, Wi-Fi drops, or the Nano prints `EV,BOOT` **only while the motors run**, note it and tell the team. The fix (for example the contingency regulator) is a team decision. Note that the bridge turns Wi-Fi power saving off (`WiFi.setSleep(false)`) for steadier command timing, which draws a little more current.
