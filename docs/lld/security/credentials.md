# LLD: Wi-Fi Credentials

| Field | Value |
|---|---|
| Category | security |
| Files | `final project code/pid_esp32/secrets.h`, `final project code/marker_cam_esp32/secrets.h` |
| Decisions | D16 (moved out of the sketches), D17 (committed) |

## Overview

Each ESP32 sketch includes `secrets.h`, which defines `WIFI_SSID` and `WIFI_PASSWORD` for the lab router `ENGR100-400`. The files are **committed**, so labmates can compile straight after `git pull`.

The repository is public, so the lab network password is publicly readable. It was already visible in the older lab sketches. If the network ever needs a private password, make the repository private or stop committing `secrets.h`.

```mermaid
classDiagram
    class secrets_h {
        <<header, committed>>
        WIFI_SSID
        WIFI_PASSWORD
    }
    class pid_esp32_ino
    class marker_cam_esp32_ino
    pid_esp32_ino ..> secrets_h : include
    marker_cam_esp32_ino ..> secrets_h : include
```

## Network exposure

- The ESP32 command port (TCP 5005) has **no authentication**. Anyone on `ENGR100-400` could connect.
- The ESP32 serves one client at a time, and the Nano's safety stops do not depend on the network.
- Testing is always supervised, with the battery switch in reach.

## Related

- [pid-esp32](../controllers/pid-esp32.md), [nano-safety-controller](nano-safety-controller.md)
