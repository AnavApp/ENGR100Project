# LLD: Tape Vision

| Field | Value |
|---|---|
| Category | services |
| File | `final project code/follow_line.py` (`make_mask`, `find_tape`, `line_error`, `detect_arrival`) |
| Used by | `follow_line.py`, `basic_follow.py` |
| Tests | `test_follow_line.py` (`TapeTests`) |

## Overview

Turns one downward camera frame (320×240) into:
- **whether tape is visible**;
- a **steering error in pixels**, positive when the tape is left of center, the same sign as the lab;
- whether the **yellow arrival strip** is in view.

The core comes from Lab 6: a color mask, the largest contour, a row-by-row midpoint line fit, and the offset from center. Three things were added: per-color ranges, size limits on the contour, and a small bend cue.

```mermaid
classDiagram
    class tape_vision {
        <<functions>>
        +make_mask(hsv, ranges) ndarray
        +find_tape(hsv, color, committed) tuple
        +line_error(shape, mask, contour) tuple
        +detect_arrival(hsv) bool
    }
    class settings {
        <<constants>>
        TAPE_COLORS
        TRUNK_COLOR
        ARRIVAL_COLOR
        MIN_LINE_AREA = 400
        MAX_LINE_FRACTION = 0.5
        FORK_SWITCH_AREA = 1500
        angle_weight = 0.0
        CURVE_LOOKAHEAD_ROW = 0.35
        CURVE_LOOKAHEAD_WEIGHT = 0.35
        MAX_CURVE_CORRECTION_PX = 15
        ARRIVAL_MIN_AREA = 3000
    }
    tape_vision --> settings
```

## Functions

| Function | Returns | Steps |
|---|---|---|
| `make_mask(hsv, ranges)` | Mask | OR of `cv2.inRange` over each `(low, high)` HSV range. Red has two ranges because its hue wraps around 0/180. |
| `find_tape(hsv, color, committed)` | `(mask, contour or None, committed)` | Mask of `TAPE_COLORS[color]`. If `TRUNK_COLOR` is set and the fork has not been passed yet, it also includes the trunk color until at least 1500 px of the chosen color is visible, then sets `committed`. Then a 5×5 morphological close, external contours, and the largest one. That contour is rejected if its area is below 400 px or above half the frame, which would be floor, not tape (D23). |
| `line_error(shape, mask, contour)` | `(error, offset, angle, slope, intercept)` | Fill the contour. For every row take the midpoint of the filled pixels, then fit `x = slope·y + intercept`. The offset is the frame center minus the fitted x at the middle row; then add `angle_weight × slope` (weight 0, as in the lab). **Bend cue (D33):** if tape is visible near both the middle row and the row 35% down from the top, add `0.35 × (median middle x − median ahead x)`, clipped to ±15 px. |
| `detect_arrival(hsv)` | bool | Mask of `ARRIVAL_COLOR` (yellow), close, largest contour. True if its area is at least 3000 px **and** it is at least as wide as it is tall. The runner requires 3 frames in a row (`ARRIVAL_FRAMES`). |

## Pipeline

```mermaid
sequenceDiagram
    participant R as Runner
    participant V as tape vision

    R->>R: Gaussian blur 5x5, BGR to HSV
    R->>V: find_tape(hsv, color, committed)
    V->>V: make_mask, trunk rule, close, contours
    V-->>R: mask, contour or None
    alt contour
        R->>V: line_error(shape, mask, contour)
        V->>V: row midpoints, straight fit, offset at middle row
        V->>V: add bend cue, at most 15 px
        V-->>R: error in px
    end
    R->>V: detect_arrival(hsv)
    V-->>R: true or false
```

## Color ranges (`TAPE_COLORS`, HSV, OpenCV hue 0–179)

| Color | Range | Status |
|---|---|---|
| `orange` | H 0–49, S 10–255, V 100–255 | Calibrated with `hsv_tuner.py`, 2026-11-18 |
| `orange_lab` | H 0–70, S 0–255, V 20–255 | Original lab range. Also matches gray, white and beige floor (D23) |
| `red` | H 0–8 and 170–179, S 120+, V 70+ | Starting guess |
| `green` | H 40–85, S 80+, V 50+ | Starting guess |
| `blue` | H 95–130, S 120+, V 50+ | Starting guess |
| `ARRIVAL_COLOR` (yellow) | H 20–35, S 100+, V 100+ | Starting guess |

Calibrate with `python hsv_tuner.py <color>` ([tools](../config/tools.md)).

## Related

- [follow-line](../controllers/follow-line.md), [basic-follow](../controllers/basic-follow.md)
- [settings](../config/settings.md)
