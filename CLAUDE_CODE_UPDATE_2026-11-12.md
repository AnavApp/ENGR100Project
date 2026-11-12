# Claude Code Update: Power Architecture Decision

This file is an update to [`CLAUDE_CODE_HANDOFF.md`](CLAUDE_CODE_HANDOFF.md). Read the original handoff first; this update supersedes only the power-supply assumption below.

## Agreed assumption for the current prototype

**Assume the Arduino Nano's existing regulated 5 V rail has enough current capacity for the low-power electronics in this class prototype.**

Use that 5 V rail to supply:

- both ESP32-CAM modules;
- the ultrasonic proximity sensor;
- the piezo buzzer/speaker module; and
- any other low-current logic/sensor connections.

## Motor power is separate

The DC motors are powered through the existing motor controller, not from the Nano's 5 V pins. Keep the motor power path separate from the logic 5 V rail.

```text
Battery pack -> motor controller -> left/right DC motors
                 
Nano 5 V rail -> ESP32-CAMs + proximity sensor + buzzer
```

All controllers and the motor controller must share a common ground.

## What Claude Code should do

- Do **not** add a separate 5 V regulator to the current parts list, wiring plan, or code scope.
- Do **not** route motor power through the Nano's 5 V pins.
- Preserve a common ground between the Nano, ESP32 devices, sensor, buzzer, motor controller, and battery system.
- Keep the software fail-safe behavior: an obstacle, lost tape, camera failure, or connection loss must stop the motors.
- If later testing shows camera resets, unstable Wi-Fi/video, or low-voltage symptoms while motors run, flag it as a power-integrity issue and revisit the separate-regulator option. Do not silently redesign the power wiring.

## Documentation note

The earlier parts list labels the 5 V, 2.5 A regulator as a possible component. For the current build, treat that item as **not required / contingency only**.

