"""TCP link from the laptop to the ESP32 bridge (and through it, the Nano).

Design: docs/lld/services/command-link.md

Rules:
  - Reads never block: poll_events() returns whatever has arrived.
  - Any socket problem raises LinkError. The link never reconnects by itself.
  - close() always tries to send STOP first.
"""

from __future__ import annotations

import logging
import socket
import time
from typing import Optional

from config import NetworkConfig
from protocol import (
    BeepPattern,
    DistanceReading,
    NanoEvent,
    ProtocolError,
    encode_beep,
    encode_heartbeat,
    encode_move,
    encode_resume,
    encode_stop,
    parse_event,
)

log = logging.getLogger(__name__)

_MAX_PENDING = 256  # bytes without a newline before we assume garbage


class LinkError(ConnectionError):
    pass


class CommandLink:
    def __init__(self, cfg: NetworkConfig):
        self.host = cfg.down_cam_ip
        self.port = cfg.command_port
        self.connect_timeout_s = cfg.connect_timeout_s
        self.link_dead_s = cfg.link_dead_s
        self.sock: Optional[socket.socket] = None
        self.rx_buffer = bytearray()
        self.last_rx_time = 0.0
        self.last_tx_time = 0.0
        self._last_distance: Optional[DistanceReading] = None

    # -------------------------------------------------------- connection

    def connect(self) -> None:
        try:
            sock = socket.create_connection((self.host, self.port), timeout=self.connect_timeout_s)
        except OSError as e:
            raise LinkError(f"cannot connect to bridge at {self.host}:{self.port}: {e}") from e
        sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        sock.setblocking(False)
        self.attach(sock)
        self.stop()

    def attach(self, sock: socket.socket) -> None:
        """Use an already-connected socket (used by connect() and by tests)."""
        sock.setblocking(False)
        self.sock = sock
        self.rx_buffer.clear()
        self.last_rx_time = time.monotonic()  # grace period before is_alive() can fail

    def close(self) -> None:
        """Best effort: send STOP, then close. Never raises; safe to call twice."""
        sock, self.sock = self.sock, None
        if sock is None:
            return
        try:
            sock.setblocking(True)
            sock.settimeout(0.2)
            sock.sendall(encode_stop())
            time.sleep(0.05)
        except OSError:
            pass
        finally:
            try:
                sock.close()
            except OSError:
                pass

    @property
    def connected(self) -> bool:
        return self.sock is not None

    # ---------------------------------------------------------- commands

    def move(self, left: int, right: int) -> None:
        self._send(encode_move(left, right))

    def stop(self) -> None:
        self._send(encode_stop())

    def heartbeat(self) -> None:
        self._send(encode_heartbeat())

    def beep(self, pattern: BeepPattern) -> None:
        self._send(encode_beep(pattern))

    def resume(self) -> None:
        self._send(encode_resume())

    def _send(self, data: bytes) -> None:
        if self.sock is None:
            raise LinkError("not connected")
        try:
            self.sock.sendall(data)
        except OSError as e:  # includes BlockingIOError when the send buffer is full
            raise LinkError(f"send failed: {e}") from e
        self.last_tx_time = time.monotonic()

    # ------------------------------------------------------------ events

    def poll_events(self) -> list[NanoEvent]:
        """Return all complete events received so far. Never blocks."""
        if self.sock is None:
            raise LinkError("not connected")
        while True:
            try:
                chunk = self.sock.recv(4096)
            except BlockingIOError:
                break
            except OSError as e:
                raise LinkError(f"receive failed: {e}") from e
            if not chunk:
                raise LinkError("bridge closed the connection (is another program already connected?)")
            self.rx_buffer.extend(chunk)

        now = time.monotonic()
        events: list[NanoEvent] = []
        for line in self._split_lines():
            self.last_rx_time = now
            try:
                evt = parse_event(line, now)
            except ProtocolError as e:
                log.warning("%s", e)
                continue
            if isinstance(evt, DistanceReading):
                self._last_distance = evt
            events.append(evt)
        return events

    def _split_lines(self) -> list[str]:
        lines = []
        while True:
            idx = self.rx_buffer.find(b"\n")
            if idx < 0:
                break
            raw = bytes(self.rx_buffer[:idx])
            del self.rx_buffer[: idx + 1]
            text = raw.decode("ascii", errors="replace").strip()
            if text:
                lines.append(text)
        if len(self.rx_buffer) > _MAX_PENDING:
            log.warning("dropping %d bytes of unterminated input", len(self.rx_buffer))
            self.rx_buffer.clear()
        return lines

    def is_alive(self, now: Optional[float] = None) -> bool:
        if self.sock is None:
            return False
        now = time.monotonic() if now is None else now
        return now - self.last_rx_time < self.link_dead_s

    def last_distance(self) -> Optional[DistanceReading]:
        return self._last_distance

    def last_distance_cm(self) -> Optional[int]:
        return None if self._last_distance is None else self._last_distance.nearest_cm
