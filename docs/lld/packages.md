# Module Hierarchy

## Files

```text
final project code/
├── follow_line.py            full delivery runner + tape vision + marker vision + trial log
├── basic_follow.py           baseline runner (imports from follow_line.py)
├── hsv_tuner.py              color calibration tool (imports from follow_line.py)
├── stream_fps.py             camera frame-rate check
├── test_follow_line.py       26 computer tests
├── test_basic_follow.py      4 computer tests
├── TEST_CHECKLIST.md         rover test steps
├── README.md, BUILD_PLAN.md
├── pid_esp32/                downward ESP32-CAM (.227): stream + PID + HOLD/RETRACE
│   ├── pid_esp32.ino
│   ├── apphttpd.cpp          lab camera web server
│   ├── camera_pins.h
│   └── secrets.h             Wi-Fi name and password
├── marker_cam_esp32/         front ESP32-CAM (.228): stream only
│   └── marker_cam_esp32.ino, app_httpd.cpp, camera_pins.h, secrets.h
├── pid_receive_arduino/      Nano: motors + safety
│   └── pid_receive_arduino.ino
├── sim/                      computer simulation of the sketches
│   └── Arduino.h, sim_nano.cpp, sim_esp32_parse.cpp, run.sh
└── trial_logs/trials.csv     created by follow_line.py
```

Not used by the rover: `project/` (an earlier rewrite that was replaced), and the original lab folders `line_follow/`, `wireless_comms/` and `object_detection/`, which are kept as the baseline.

## Python dependencies

```mermaid
graph TB
    FL["follow_line.py"]
    BF["basic_follow.py"]
    HT["hsv_tuner.py"]
    SF["stream_fps.py"]
    TF["test_follow_line.py"]
    TB["test_basic_follow.py"]
    CV["OpenCV, NumPy"]

    BF --> FL
    HT --> FL
    TF --> FL
    TB --> BF
    FL --> CV
    SF --> CV
```

## Runtime connections

```mermaid
graph LR
    FL["follow_line.py / basic_follow.py"] -- "TCP 5005" --> ESP["pid_esp32 (.227)"]
    ESP -- "MJPEG" --> FL
    MC["marker_cam_esp32 (.228)"] -- "MJPEG" --> FL
    ESP -- "UART 115200" --> NANO["pid_receive_arduino"]
    SIM["sim/run.sh"] -. "compiles logic of" .-> ESP
    SIM -. "compiles logic of" .-> NANO
```
