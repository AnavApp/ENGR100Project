"""Shared enums and data classes for the supply rover laptop software.

Design: docs/lld/models/domain-types.md
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Optional


class PathColor(Enum):
    RED = "red"
    GREEN = "green"
    BLUE = "blue"

    @classmethod
    def from_key(cls, key: str) -> "PathColor":
        """Map a keyboard key (r/g/b) to a color."""
        mapping = {"r": cls.RED, "g": cls.GREEN, "b": cls.BLUE}
        try:
            return mapping[key.lower()]
        except KeyError:
            raise ValueError(f"no path color for key {key!r}; use r, g or b") from None


class RoverState(Enum):
    BOOT = "BOOT"
    IDLE = "IDLE"
    DESTINATION_SELECTED = "DESTINATION_SELECTED"
    FOLLOWING_LINE = "FOLLOWING_LINE"
    OBSTACLE_STOPPED = "OBSTACLE_STOPPED"
    LINE_LOST_STOPPED = "LINE_LOST_STOPPED"
    ARRIVED = "ARRIVED"
    FAULT = "FAULT"

    def is_stopped(self) -> bool:
        """True in every state where the rover must not be driven."""
        return self is not RoverState.FOLLOWING_LINE


class StopReason(Enum):
    OBSTACLE = "OBSTACLE"
    LINE_LOST = "LINE_LOST"
    ARRIVED = "ARRIVED"
    CAMERA_ERROR = "CAMERA_ERROR"
    LINK_ERROR = "LINK_ERROR"
    NANO_WATCHDOG = "NANO_WATCHDOG"
    EXCEPTION = "EXCEPTION"
    OPERATOR = "OPERATOR"


class RunOutcome(Enum):
    COMPLETED = "COMPLETED"
    ABORTED = "ABORTED"
    FAULT = "FAULT"


@dataclass(frozen=True)
class LineObservation:
    timestamp: float
    found: bool
    offset_px: float = 0.0
    heading: float = 0.0
    error: float = 0.0
    confidence: float = 0.0
    branch: Optional[str] = None
    arrival: bool = False


@dataclass(frozen=True)
class MarkerObservation:
    timestamp: float
    color: Optional[PathColor]
    radius_px: float = 0.0
    center_px: tuple[int, int] = (0, 0)
    circularity: float = 0.0
    stable_count: int = 0
    is_stable: bool = False


@dataclass(frozen=True)
class RunRecord:
    run_id: str
    start_time: float
    destination: PathColor
    outcome: RunOutcome
    failure_reason: Optional[StopReason]
    duration_s: float
    obstacle_events: int
    line_lost_events: int
    notes: str = ""
