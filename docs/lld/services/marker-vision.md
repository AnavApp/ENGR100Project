# LLD: Marker Vision

| Field | Value |
|---|---|
| Category | services |
| File | `final project code/follow_line.py` (`classify_marker`, used by `select_destination`) |
| Based on | Lab 7 `object_detection/partA/ball_detect.py` (HSV mask, open/close, enclosing circle) |
| Tests | `test_follow_line.py` (`MarkerTests`) |

## Overview

Finds a red, green or blue **circle** in a front-camera frame. `select_destination` picks the route once the same color is seen in **8 frames in a row**, so a passing shirt or a brief glare can't choose it.

```mermaid
classDiagram
    class classify_marker {
        <<function>>
        +classify_marker(hsv) tuple
    }
    class settings {
        <<constants>>
        MARKER_COLORS
        MARKER_MIN_RADIUS = 15
        MARKER_MIN_CIRCULARITY = 0.75
        MARKER_MIN_FILL = 0.8
        MARKER_STABLE_FRAMES = 8
        MARKER_CAM_ROTATE_180 = True
    }
    classify_marker --> settings
```

## `classify_marker(hsv) -> (color, center, radius) or None`

For each color in `MARKER_COLORS` (by default the same ranges as `TAPE_COLORS`):
1. mask, then open and close (5×5);
2. for each contour:
   - roundness = 4π·area / perimeter²;
   - the smallest enclosing circle, and how much of it the shape fills (`area / (π·r²)`);
3. keep the contour if:
   - radius ≥ 15 px;
   - roundness ≥ 0.75;
   - fill ≥ 0.8.

**Result:** the largest kept shape. Returns `None` if nothing qualifies, or if the two largest are **different colors within 20% in area**, which is too ambiguous to pick.

Two roundness checks are needed because a square scores 0.785 on roundness. It only fills 64% of its circle, so the fill check rejects it (D10).

## Selection loop (`select_destination`)

```mermaid
sequenceDiagram
    participant S as select_destination
    participant C as Front camera
    participant E as ESP32

    loop until chosen or q
        S->>E: STOP
        S->>C: read frame
        S->>S: rotate 180 degrees, blur, HSV
        S->>S: classify_marker
        alt same color as last frame
            S->>S: streak + 1
        else different or none
            S->>S: streak restarts
        end
        S->>S: streak 8, or r/g/b key, chooses the route
    end
```

## Related

- [follow-line](../controllers/follow-line.md)
- [marker-cam-esp32](../controllers/marker-cam-esp32.md)
- Calibrate: `python hsv_tuner.py red --front` ([tools](../config/tools.md))
