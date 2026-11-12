"""Load and check project/config/rover.toml.

Design: docs/lld/config/rover-config.md

Every section becomes a frozen dataclass. Unknown keys are rejected so a typo
in the file is caught at startup instead of silently using a default.
"""

from __future__ import annotations

import dataclasses
import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from rover_types import PathColor

PROJECT_DIR = Path(__file__).resolve().parent.parent
DEFAULT_PATH = PROJECT_DIR / "config" / "rover.toml"


class ConfigError(ValueError):
    pass


# ------------------------------------------------------------- sections

@dataclass(frozen=True)
class NetworkConfig:
    down_cam_ip: str
    front_cam_ip: str
    command_port: int
    connect_timeout_s: float
    link_dead_s: float

    def down_stream_url(self) -> str:
        return f"http://{self.down_cam_ip}/stream"

    def front_stream_url(self) -> str:
        return f"http://{self.front_cam_ip}/stream"


@dataclass(frozen=True)
class HsvRange:
    low: tuple[int, int, int]
    high: tuple[int, int, int]


@dataclass(frozen=True)
class ColorRange:
    ranges: tuple[HsvRange, ...]


@dataclass(frozen=True)
class LineConfig:
    roi_top_fraction: float
    min_area_px: int
    good_area_px: int
    min_width_px: int
    max_width_px: int
    max_fit_residual: float
    max_jump_px: float
    angle_weight: float
    min_confidence: float
    lost_frames: int
    reacquire_frames: int
    fork_switch_ratio: float
    arrival_min_area_px: int
    arrival_frames: int


@dataclass(frozen=True)
class MarkerConfig:
    min_radius_px: int
    min_circularity: float
    stable_frames: int


@dataclass(frozen=True)
class ControlConfig:
    kp: float
    ki: float
    kd: float
    integral_limit: float
    base_speed: int
    min_speed: int
    max_speed: int
    slowdown_gain: float
    left_trim: float
    right_trim: float
    tick_hz: float
    start_delay_s: float


@dataclass(frozen=True)
class TeleopConfig:
    speed: int
    turn_speed: int


@dataclass(frozen=True)
class NanoConfig:
    stop_cm: int
    clear_cm: int
    watchdog_ms: int
    sensor_pins: tuple[str, ...] = ()
    buzzer_pin: str = ""


@dataclass(frozen=True)
class LoggingConfig:
    log_dir: Path
    save_debug_frames: bool


@dataclass(frozen=True)
class RoverConfig:
    network: NetworkConfig
    colors: dict[PathColor, ColorRange]
    trunk: ColorRange
    arrival: ColorRange
    line: LineConfig
    marker: MarkerConfig
    control: ControlConfig
    teleop: TeleopConfig
    nano: NanoConfig
    logging: LoggingConfig
    source: Path = field(default=DEFAULT_PATH)


# -------------------------------------------------------------- builders

def _section(data: dict[str, Any], name: str) -> dict[str, Any]:
    value = data.get(name)
    if not isinstance(value, dict):
        raise ConfigError(f"missing section [{name}]")
    return value


def _build(cls: type, table: dict[str, Any], where: str) -> Any:
    """Build a flat dataclass from a TOML table, checking keys and types."""
    fields = {f.name: f for f in dataclasses.fields(cls)}
    unknown = set(table) - set(fields)
    if unknown:
        raise ConfigError(f"unknown key(s) in [{where}]: {', '.join(sorted(unknown))}")
    kwargs: dict[str, Any] = {}
    for name, f in fields.items():
        if name not in table:
            if f.default is not dataclasses.MISSING:
                continue
            raise ConfigError(f"missing key {where}.{name}")
        kwargs[name] = _coerce(table[name], f.type, f"{where}.{name}")
    return cls(**kwargs)


def _coerce(value: Any, type_name: Any, where: str) -> Any:
    t = str(type_name)
    if t == "bool":
        if not isinstance(value, bool):
            raise ConfigError(f"{where} must be true or false")
        return value
    if t == "int":
        if isinstance(value, bool) or not isinstance(value, int):
            raise ConfigError(f"{where} must be a whole number")
        return value
    if t == "float":
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ConfigError(f"{where} must be a number")
        return float(value)
    if t == "str":
        if not isinstance(value, str):
            raise ConfigError(f"{where} must be text in quotes")
        return value
    if t == "Path":
        if not isinstance(value, str):
            raise ConfigError(f"{where} must be a path in quotes")
        return value  # resolved by the caller
    if t.startswith("tuple[str"):
        if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
            raise ConfigError(f"{where} must be a list of text values")
        return tuple(value)
    raise ConfigError(f"{where}: unsupported type {t}")  # pragma: no cover


def _triple(value: Any, where: str) -> tuple[int, int, int]:
    if (not isinstance(value, list) or len(value) != 3
            or not all(isinstance(v, int) and not isinstance(v, bool) for v in value)):
        raise ConfigError(f"{where} must be a list of three whole numbers [H, S, V]")
    h, s, v = value
    if not (0 <= h <= 179 and 0 <= s <= 255 and 0 <= v <= 255):
        raise ConfigError(f"{where} out of range: H must be 0-179, S and V 0-255 (got {value})")
    return (h, s, v)


def _color_range(table: dict[str, Any], where: str) -> ColorRange:
    unknown = set(table) - {"ranges"}
    if unknown:
        raise ConfigError(f"unknown key(s) in [{where}]: {', '.join(sorted(unknown))}")
    raw = table.get("ranges")
    if not isinstance(raw, list) or not raw:
        raise ConfigError(f"[{where}] needs a non-empty 'ranges' list")
    ranges = []
    for i, item in enumerate(raw):
        if not isinstance(item, dict) or set(item) != {"low", "high"}:
            raise ConfigError(f"{where}.ranges[{i}] must have exactly 'low' and 'high'")
        low = _triple(item["low"], f"{where}.ranges[{i}].low")
        high = _triple(item["high"], f"{where}.ranges[{i}].high")
        if any(lo > hi for lo, hi in zip(low, high)):
            raise ConfigError(f"{where}.ranges[{i}]: each low value must be <= its high value")
        ranges.append(HsvRange(low, high))
    return ColorRange(tuple(ranges))


# ---------------------------------------------------------------- checks

def _check(cfg: RoverConfig) -> None:
    def req(ok: bool, msg: str) -> None:
        if not ok:
            raise ConfigError(msg)

    n, ln, mk, c, nano = cfg.network, cfg.line, cfg.marker, cfg.control, cfg.nano
    req(n.down_cam_ip != n.front_cam_ip, "network.down_cam_ip and front_cam_ip must differ")
    req(1 <= n.command_port <= 65535, "network.command_port must be 1-65535")
    req(n.connect_timeout_s > 0 and n.link_dead_s > 0, "network timeouts must be above 0")
    req(0 <= ln.roi_top_fraction < 1, "line.roi_top_fraction must be in [0, 1)")
    req(0 < ln.min_confidence <= 1, "line.min_confidence must be in (0, 1]")
    req(ln.lost_frames >= 1 and ln.reacquire_frames >= 1, "line.lost_frames and reacquire_frames must be >= 1")
    req(ln.min_area_px < ln.good_area_px, "line.min_area_px must be below good_area_px")
    req(ln.min_width_px < ln.max_width_px, "line.min_width_px must be below max_width_px")
    req(0 <= ln.fork_switch_ratio <= 1, "line.fork_switch_ratio must be in [0, 1]")
    req(0 < mk.min_circularity <= 1, "marker.min_circularity must be in (0, 1]")
    req(mk.stable_frames >= 1, "marker.stable_frames must be >= 1")
    req(0 <= c.min_speed <= c.base_speed <= c.max_speed <= 255,
        "control speeds must satisfy 0 <= min_speed <= base_speed <= max_speed <= 255")
    req(c.tick_hz > 0, "control.tick_hz must be above 0")
    req(0 < cfg.teleop.speed <= 255 and 0 < cfg.teleop.turn_speed <= 255,
        "teleop speeds must be 1-255")
    req(nano.clear_cm > nano.stop_cm, "nano.clear_cm must be above nano.stop_cm")


# ------------------------------------------------------------------ load

def load_config(path: Path | str = DEFAULT_PATH) -> RoverConfig:
    """Read, build and check the config. Raises ConfigError naming the bad key."""
    path = Path(path)
    try:
        data = tomllib.loads(path.read_text())
    except FileNotFoundError:
        raise ConfigError(f"config file not found: {path}") from None
    except tomllib.TOMLDecodeError as e:
        raise ConfigError(f"{path}: {e}") from None

    known = {"network", "colors", "trunk", "arrival", "line", "marker",
             "control", "teleop", "nano", "logging"}
    unknown = set(data) - known
    if unknown:
        raise ConfigError(f"unknown section(s): {', '.join(sorted(unknown))}")

    colors_table = _section(data, "colors")
    colors: dict[PathColor, ColorRange] = {}
    for color in PathColor:
        if color.value not in colors_table:
            raise ConfigError(f"missing section [colors.{color.value}]")
        colors[color] = _color_range(colors_table[color.value], f"colors.{color.value}")
    extra = set(colors_table) - {c.value for c in PathColor}
    if extra:
        raise ConfigError(f"unknown color(s) in [colors]: {', '.join(sorted(extra))}")

    log_table = dict(_section(data, "logging"))
    logging_cfg = _build(LoggingConfig, log_table, "logging")
    log_dir = Path(logging_cfg.log_dir)
    if not log_dir.is_absolute():
        log_dir = PROJECT_DIR / log_dir
    logging_cfg = dataclasses.replace(logging_cfg, log_dir=log_dir)

    cfg = RoverConfig(
        network=_build(NetworkConfig, _section(data, "network"), "network"),
        colors=colors,
        trunk=_color_range(_section(data, "trunk"), "trunk"),
        arrival=_color_range(_section(data, "arrival"), "arrival"),
        line=_build(LineConfig, _section(data, "line"), "line"),
        marker=_build(MarkerConfig, _section(data, "marker"), "marker"),
        control=_build(ControlConfig, _section(data, "control"), "control"),
        teleop=_build(TeleopConfig, _section(data, "teleop"), "teleop"),
        nano=_build(NanoConfig, _section(data, "nano"), "nano"),
        logging=logging_cfg,
        source=path,
    )
    _check(cfg)
    return cfg


if __name__ == "__main__":
    import sys

    try:
        c = load_config(sys.argv[1] if len(sys.argv) > 1 else DEFAULT_PATH)
    except ConfigError as e:
        print(f"Config error: {e}")
        raise SystemExit(1)
    print(f"OK: {c.source}")
    print(f"  down camera  {c.network.down_stream_url()}")
    print(f"  front camera {c.network.front_stream_url()}")
    print(f"  commands     {c.network.down_cam_ip}:{c.network.command_port}")
