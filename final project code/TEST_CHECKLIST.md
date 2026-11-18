# Offline Test Checklist (on ENGR100-400 Wi-Fi)

Fill in the blanks as you go. When finished, switch back to MWireless and report the results.

**Before starting:**
- [ ] ESP32 → Nano D0 wire plugged back in.
- [ ] Battery on.
- [ ] Both ESP32-CAMs have their red power LED on.
- [ ] Laptop joined to **ENGR100-400**.
- [ ] Wheels lifted until step 4.

## 1. Obstacle sensors (skip if already done)
Serial Monitor test with the D0 wire unplugged. Plug it back in afterwards.

| Test | Expected | Result |
|---|---|---|
| Hand slowly toward sensor 1 (forward-left) | Steady tone starts at about 15 cm | Tone started at ___ cm |
| Same for sensor 2 (forward-right) | Same | Tone started at ___ cm |
| Box straight ahead, centered, 10 cm | Tone | ___ |
| Hand in front, type `200,200,w` | Wheels do not move | ___ |
| Hand away, wait 1 s, `200,200,w` | Wheels spin | ___ |

## 2. Camera streams (browser, type the `http://`)
| Address | Expected | Result |
|---|---|---|
| `http://192.168.50.227/stream` | Downward camera video | ___ |
| `http://192.168.50.228/stream` | Front camera video | ___ |

If one does not load: check its LED. If the LED flickers or the board keeps restarting, note it as a possible power problem.

## 3. Laptop → ESP32 → Nano (Terminal)
```bash
nc 192.168.50.227 5005
```
| Type | Expected | Result |
|---|---|---|
| `20.00` (several times quickly) | Wheels turn; replies like `85.00,115.00,w` appear | ___ |
| `LOST` | 3 beeps | ___ |
| `ARRIVED` | 2 beeps | ___ |
| `abc` | Nothing moves | ___ |
| `20.00` several times, then Ctrl-C | Wheels stop immediately | ___ |

## 4. Old orange lab course (rover on the floor)
```bash
cd "final project code"
source ../ENGR100/bin/activate
python follow_line.py --color orange --no-log
```
Wait about 5 s for it to connect. Press `q` in the video window to quit.

| Test | Expected | Result |
|---|---|---|
| Follows the orange tape | Drives like in the lab | ___ |
| Drifts on straight tape? | Should not | Drifts left / right / no: ___ |
| Lift it off the tape | Stops, 3 beeps, waits | ___ |
| Put it back on the tape | Drives again | ___ |
| Box in its path | Stops with tone before hitting it; gap = ___ cm | ___ |
| Remove the box | Continues | ___ |

## 5. Color check (only if the tape is laid)
```bash
python follow_line.py --color green --no-log
```
In the **Tape Mask** window the tape should be white and everything else black.

| Color | Tape white, floor black? | Result |
|---|---|---|
| green | | ___ |
| red (`--color red`) | | ___ |
| blue (`--color blue`) | | ___ |

## 6. Markers (only if the circles are made)
```bash
python follow_line.py --no-log
```
| Show | Expected | Result |
|---|---|---|
| Red circle | Window says red, counts to 8 | ___ |
| Green circle | green | ___ |
| Blue circle | blue | ___ |
| No circle, people moving in view | No color chosen | ___ |

## Anything unexpected
Write what happened, any error text from the Terminal, and which step it was:

___

---

# Downward camera frame rate (FPS) troubleshooting

The downward camera (.227) streams at about 0.6 FPS while the front camera (.228) gets about 18 FPS. Goal: find out why. Do the tests in order and **stop at the first one that fixes it**.

**Every test uses the same measurement.** In Terminal, on ENGR100-400, with all browser tabs showing a camera closed:
```bash
cd "final project code"
source ../ENGR100/bin/activate
python stream_fps.py
```
Write down the FPS number. "Fixed" means about 10 FPS or more.

## Test A: take the camera off the rover and power it from USB
This checks power and position at the same time.

1. Turn the rover's battery **off**.
2. Unplug the downward ESP32-CAM's wires from the rover (5 V, GND, and the wire to the Nano D0). Take a photo first so you can put them back exactly.
3. Take the ESP32-CAM off its mount and plug it onto its USB programmer board, the same one you used to upload it.
4. Plug the programmer board into your laptop's USB port. Wait about 10 s for it to join the Wi-Fi.
5. Hold it at desk height, away from metal, and run `python stream_fps.py`.

| Result | What it means | Next |
|---|---|---|
| About 10 FPS or more | The board is fine; the problem is its **power** or **position** on the rover | Test B |
| Still about 1 FPS | The board itself is the problem | Test C |

FPS on USB, off the rover: ___

## Test B: power or position? (only if Test A fixed it)
1. Put the camera back in its mount on the rover, and reconnect **GND** and the **D0** wire. **Leave the Nano 5 V wire unplugged.**
2. Power the camera from USB instead: programmer board on a long USB cable to the laptop, or a USB power bank.
3. Battery on. Run `python stream_fps.py`.

| Result | What it means |
|---|---|
| Still fast | **Power:** the Nano's 5 V pin can't supply the camera. Tell the team; options are the contingency 5 V regulator or a USB power bank for the camera. |
| Slow again | **Position:** the mount blocks the Wi-Fi signal (battery, motors, chassis). Try mounting the board with its antenna end sticking out past the chassis edge, or facing up. |

FPS on USB, mounted on the rover: ___

## Test C: antenna setting (only if Test A did not fix it)
1. Look at both ESP32-CAM boards near the zig-zag antenna printed on the board. Find the tiny round gold connector and the tiny resistor next to it.
2. Compare where that resistor sits on the **slow** board and the **good** (front) board.

| Result | What it means |
|---|---|
| Different position | The slow board is set to use an external antenna it does not have. Fixing it needs soldering, so do Test D instead. |
| Same position | The slow board may simply be faulty. Do Test D. |

Resistor in the same position on both boards? ___

## Test D: swap the boards
Put the good board in the downward job, which needs a fast stream all the time. Give the slow board the front job, which only needs a few frames while you pick a route.

1. **Upload `pid_esp32/pid_esp32.ino` to the good board** (the current front camera). It now uses address .227.
2. **Upload `marker_cam_esp32/marker_cam_esp32.ino` to the slow board** (the current downward camera). It now uses .228. Do both uploads before powering both boards at once, so two boards never share .227.
3. Swap their positions on the rover: good board in the downward mount, wired to the Nano D0, 5 V and GND; slow board in the front mount, 5 V and GND only.
4. Run `python stream_fps.py` (downward) and `python stream_fps.py front`.

| Result | What it means |
|---|---|
| Downward now fast | The old board was the problem. Keep this setup. If marker detection is too slow on the old board, pick routes with r/g/b keys: `python follow_line.py --no-marker-cam`. |
| Downward still slow | The problem is the downward mount position or its wiring, not the board. Go back to Test B's position fixes. |

Downward FPS after swap: ___   Front FPS after swap: ___
