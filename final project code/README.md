# Supply Rover: Main Code

Integration order and acceptance checks: [BUILD_PLAN.md](BUILD_PLAN.md). Logs: [PROJECT_LOG.md](../PROJECT_LOG.md), [daily log](../docs/daily-log.md), [decision log](../docs/decision-log.md).

This folder is the team's working line-following lab code (`line_follow/partB_line_follow/`), copied and extended for the project. The lab folders are unchanged, so the original lab still runs.

## What changed compared with the lab

| File | Kept from the lab | Added or fixed |
|---|---|---|
| `follow_line.py` | Tape detection, line fit, error formula, `angle_weight = 65`, display | Red/green/blue route choice; stops and beeps when the tape is lost; follows only the chosen color at a fork; stops at the arrival strip; reads the ESP32's replies (the lab never did, so the connection could stall after several minutes) |
| `pid_esp32/` | PID and gains (`K_P 0.75`, `K_D 0.15`), speeds, message format | Passes `LOST` / `ARRIVED` to the Nano; treats unreadable messages as STOP (they used to mean "drive straight"); clears the PID memory after every stop; Wi-Fi password moved to `secrets.h` |
| `pid_receive_arduino/` | Motor pins, motor functions, message parsing | Two obstacle sensors (A0/A1, A2/A3) stop the rover with a tone; buzzer on D12; stops if messages stop arriving for 0.5 s; stops on unreadable messages |
| `marker_cam_esp32/` | The lab `esp32_video` sketch | IP changed to `.228` for the front camera; Wi-Fi password moved to `secrets.h` |

## Before uploading

The lab Wi-Fi name and password are in `secrets.h` in each ESP32 folder, so the sketches compile straight after pulling. Edit those files if you use a different network.

| Upload | To |
|---|---|
| `pid_receive_arduino/` | Nano (unplug the ESP32 → Nano wire while uploading) |
| `pid_esp32/` | Downward ESP32-CAM (.227) |
| `marker_cam_esp32/` | Front ESP32-CAM (.228) |

Wiring: sensor 1 (forward-left) Trig A0 / Echo A1, sensor 2 (forward-right) Trig A2 / Echo A3, buzzer `+` leg to D12 and the other leg to GND. Power and common ground as agreed in the 2026-11-12 update.

## Run

```bash
cd "final project code"
python follow_line.py                  # show a red/green/blue circle to the front camera
python follow_line.py --color green    # or pick the route directly
python follow_line.py --color orange   # the lab's original tape settings
python follow_line.py --no-marker-cam  # pick with r/g/b keys in the window
```

Keys in the video windows: `r`/`g`/`b` choose a route, `n` starts a new delivery after arriving, `q` stops and quits.

## Tune these first (top of `follow_line.py`)

- `TAPE_COLORS`: HSV ranges for your red, green and blue tape under classroom lighting. The red, green and blue values are starting guesses; `orange` is the lab's tested range.
- `ARRIVAL_COLOR`: the color of the strip that marks the destination (yellow by default).
- `TRUNK_COLOR`: only if the routes share a stretch of tape before the fork.
- In `pid_receive_arduino.ino`: `STOP_CM` (15 cm to start).

## Checks you can run on a computer

```bash
cd "final project code"
python -m unittest test_follow_line -v   # tape, fork, arrival, marker, stop/resume logic
sim/run.sh                               # Nano sketch + ESP32 message check, simulated
```

## Tests on the rover (wheels lifted first)

1. **Nano alone.** Serial monitor at 115200, "Newline": send `100,100,w` → wheels turn, then stop by themselves after 0.5 s. Send `LOST` → three beeps. Hand in front of either sensor while sending `100,100,w` repeatedly → wheels stay still and a tone plays; remove the hand → after 0.5 s the wheels turn again.
2. **Lab behavior still works.** `python follow_line.py --color orange` on the old orange course should drive as before.
3. **Tape lost.** While following, lift the rover off the tape → it stops, beeps three times, and waits; put it back → it drives again after a few frames.
4. **Obstacle.** Put a box on the course → the rover stops before it with a tone; remove it → the rover continues.
5. **Route choice.** Show each circle to the front camera → the window shows the color and the rover follows that color's tape, taking that branch at the fork.
6. **Arrival.** The rover stops on the arrival strip with two short beeps and waits until you press `n`.
