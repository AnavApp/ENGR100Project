"""Wire protocol between the laptop and the Nano (through the ESP32 bridge).

Design: docs/lld/models/protocol-messages.md
Must match project/firmware/nano_controller/nano_controller.ino.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from enum import IntEnum

MAX_PWM = 255
MAX_LINE = 32


class BeepPattern(IntEnum):
    OBSTACLE = 1
    LINE_LOST = 2
    ARRIVED = 3
    FAULT = 4


class ProtocolError(ValueError):
    """A line from the Nano that is not in the protocol grammar."""

    def __init__(self, line: str):
        super().__init__(f"unrecognised line from Nano: {line!r}")
        self.line = line


# --------------------------------------------------------------- commands

def _clamp(v: int) -> int:
    return max(-MAX_PWM, min(MAX_PWM, int(round(v))))


def encode_move(left: int, right: int) -> bytes:
    return f"M,{_clamp(left)},{_clamp(right)}\n".encode("ascii")


def encode_stop() -> bytes:
    return b"STOP\n"


def encode_heartbeat() -> bytes:
    return b"HB\n"


def encode_beep(pattern: BeepPattern) -> bytes:
    return f"BEEP,{int(BeepPattern(pattern))}\n".encode("ascii")


def encode_resume() -> bytes:
    return b"RESUME\n"


# ----------------------------------------------------------------- events

@dataclass(frozen=True)
class NanoEvent:
    received_at: float


@dataclass(frozen=True)
class DistanceReading(NanoEvent):
    cm1: int
    cm2: int

    NO_ECHO = 999

    @property
    def nearest_cm(self) -> int:
        return min(self.cm1, self.cm2)


@dataclass(frozen=True)
class ObstacleEvent(NanoEvent):
    sensor: int
    cm: int


@dataclass(frozen=True)
class ClearEvent(NanoEvent):
    pass


@dataclass(frozen=True)
class WatchdogEvent(NanoEvent):
    pass


@dataclass(frozen=True)
class BadCommandEvent(NanoEvent):
    pass


@dataclass(frozen=True)
class BootEvent(NanoEvent):
    pass


_DISTANCE = re.compile(r"D,(\d{1,3}),(\d{1,3})")
_OBSTACLE = re.compile(r"EV,OBSTACLE,([12]),(\d{1,3})")
_SIMPLE = {
    "EV,CLEAR": ClearEvent,
    "EV,WATCHDOG": WatchdogEvent,
    "EV,BADCMD": BadCommandEvent,
    "EV,BOOT": BootEvent,
}


def parse_event(line: str, now: float) -> NanoEvent:
    """Parse one line from the Nano (newline already removed)."""
    line = line.strip()
    simple = _SIMPLE.get(line)
    if simple is not None:
        return simple(now)
    m = _DISTANCE.fullmatch(line)
    if m:
        return DistanceReading(now, int(m.group(1)), int(m.group(2)))
    m = _OBSTACLE.fullmatch(line)
    if m:
        return ObstacleEvent(now, int(m.group(1)), int(m.group(2)))
    raise ProtocolError(line)
