"""Manual WASD driving over the rover protocol.

Design: docs/lld/controllers/teleop.md

  w/s       forward / reverse          a/d   spin left / right
  x, space  stop                       u     RESUME (clear obstacle latch)
  1-4       buzzer pattern test        q     stop and quit

The current command is re-sent every 100 ms to keep the Nano's watchdog fed.
If this script freezes or Wi-Fi drops, the Nano stops the motors within 300 ms.
Do not run this at the same time as rover_main.py.
"""

from __future__ import annotations

import argparse
import atexit
import select
import signal
import sys
import termios
import time
import tty
from typing import Optional

from config import ConfigError, load_config
from link import CommandLink, LinkError
from protocol import (
    BadCommandEvent,
    BeepPattern,
    BootEvent,
    ClearEvent,
    DistanceReading,
    ObstacleEvent,
    WatchdogEvent,
)

SEND_PERIOD_S = 0.1


class Teleop:
    def __init__(self, link: CommandLink, speed: int, turn_speed: int):
        self.link = link
        self.speed = speed
        self.turn_speed = turn_speed
        self.current: Optional[tuple[int, int]] = None  # None means STOP
        self.running = True
        self.status = "connected"
        self.distance = "-- / --"
        self._last_line_len = 0

    def on_key(self, ch: str) -> None:
        s, t = self.speed, self.turn_speed
        moves = {"w": (s, s), "s": (-s, -s), "a": (-t, t), "d": (t, -t)}
        if ch in moves:
            self.current = moves[ch]
        elif ch in ("x", " "):
            self.current = None
        elif ch == "u":
            self.link.resume()
            self.status = "sent RESUME"
        elif ch in "1234":
            self.link.beep(BeepPattern(int(ch)))
        elif ch == "q":
            self.current = None
            self.running = False

    def _send_current(self) -> None:
        if self.current is None:
            self.link.stop()
        else:
            self.link.move(*self.current)

    def _handle_events(self) -> None:
        for evt in self.link.poll_events():
            if isinstance(evt, DistanceReading):
                self.distance = f"{evt.cm1:>3} / {evt.cm2:>3}"
            elif isinstance(evt, ObstacleEvent):
                self.status = f"OBSTACLE sensor {evt.sensor} at {evt.cm} cm (latched)"
            elif isinstance(evt, ClearEvent):
                self.status = "path clear (press u to RESUME if latched)"
            elif isinstance(evt, WatchdogEvent):
                self.status = "Nano watchdog stop (commands arrived too late)"
            elif isinstance(evt, BadCommandEvent):
                self.status = "Nano rejected a command"
            elif isinstance(evt, BootEvent):
                self.status = "Nano rebooted (check power)"

    def _print_status(self) -> None:
        cmd = "STOP" if self.current is None else f"M,{self.current[0]},{self.current[1]}"
        line = f"[{cmd:>12}]  dist cm (L/R) {self.distance}  | {self.status}"
        pad = max(0, self._last_line_len - len(line))
        sys.stdout.write("\r" + line + " " * pad)
        sys.stdout.flush()
        self._last_line_len = len(line)

    def run(self) -> None:
        print(__doc__.split("\n\n")[1])
        fd = sys.stdin.fileno()
        old = termios.tcgetattr(fd)
        tty.setcbreak(fd)  # single keys, Ctrl-C still works
        try:
            self.link.stop()
            next_send = 0.0
            while self.running:
                ready, _, _ = select.select([sys.stdin], [], [], SEND_PERIOD_S / 2)
                if ready:
                    self.on_key(sys.stdin.read(1).lower())
                    next_send = 0.0  # send the new command now
                now = time.monotonic()
                if now >= next_send:
                    self._send_current()
                    next_send = now + SEND_PERIOD_S
                self._handle_events()
                self._print_status()
        finally:
            termios.tcsetattr(fd, termios.TCSADRAIN, old)
            print()


def main() -> int:
    parser = argparse.ArgumentParser(description="Drive the rover by keyboard.")
    parser.add_argument("--config", default=None, help="path to rover.toml")
    parser.add_argument("--speed", type=int, help="forward/reverse PWM (default from config)")
    parser.add_argument("--turn", type=int, help="spin PWM (default from config)")
    args = parser.parse_args()

    try:
        cfg = load_config(args.config) if args.config else load_config()
    except ConfigError as e:
        print(f"Config error: {e}")
        return 1

    speed = args.speed if args.speed is not None else cfg.teleop.speed
    turn = args.turn if args.turn is not None else cfg.teleop.turn_speed
    if not (0 < speed <= 255 and 0 < turn <= 255):
        print("Speeds must be 1-255.")
        return 1

    link = CommandLink(cfg.network)
    print(f"Connecting to {cfg.network.down_cam_ip}:{cfg.network.command_port} ...")
    try:
        link.connect()
    except LinkError as e:
        print(e)
        return 1

    atexit.register(link.close)
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))  # runs atexit -> STOP

    try:
        Teleop(link, speed, turn).run()
    except KeyboardInterrupt:
        pass
    except LinkError as e:
        print(f"\nLink lost: {e}. The Nano will stop the motors by itself.")
        return 1
    finally:
        link.close()
    print("Stopped.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
