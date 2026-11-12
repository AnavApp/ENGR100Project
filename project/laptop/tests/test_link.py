import socket
import time
import unittest

from config import NetworkConfig
from link import CommandLink, LinkError
from protocol import BeepPattern, ClearEvent, DistanceReading, ObstacleEvent

NET = NetworkConfig(down_cam_ip="127.0.0.1", front_cam_ip="127.0.0.2",
                    command_port=5005, connect_timeout_s=1.0, link_dead_s=0.5)


class LinkTests(unittest.TestCase):
    def setUp(self):
        self.ours, self.theirs = socket.socketpair()
        self.theirs.settimeout(1.0)
        self.link = CommandLink(NET)
        self.link.attach(self.ours)

    def tearDown(self):
        self.link.close()
        self.theirs.close()

    def recv_all(self) -> bytes:
        time.sleep(0.02)
        self.theirs.setblocking(False)
        try:
            return self.theirs.recv(4096)
        except BlockingIOError:
            return b""
        finally:
            self.theirs.settimeout(1.0)

    def test_commands_on_the_wire(self):
        self.link.move(110, -95)
        self.link.heartbeat()
        self.link.beep(BeepPattern.LINE_LOST)
        self.link.resume()
        self.link.stop()
        self.assertEqual(self.recv_all(), b"M,110,-95\nHB\nBEEP,2\nRESUME\nSTOP\n")

    def test_partial_lines_reassembled(self):
        self.theirs.sendall(b"D,4")
        time.sleep(0.02)
        self.assertEqual(self.link.poll_events(), [])
        self.theirs.sendall(b"2,57\r\nEV,CL")
        time.sleep(0.02)
        events = self.link.poll_events()
        self.assertEqual(len(events), 1)
        self.assertIsInstance(events[0], DistanceReading)
        self.theirs.sendall(b"EAR\nEV,OBSTACLE,1,12\n")
        time.sleep(0.02)
        events = self.link.poll_events()
        self.assertIsInstance(events[0], ClearEvent)
        self.assertIsInstance(events[1], ObstacleEvent)
        self.assertEqual(self.link.last_distance_cm(), 42)

    def test_garbage_lines_skipped(self):
        self.theirs.sendall(b"WiFi connected.\nD,30,40\n")
        time.sleep(0.02)
        with self.assertLogs("link", level="WARNING"):
            events = self.link.poll_events()
        self.assertEqual(len(events), 1)

    def test_poll_does_not_block(self):
        start = time.monotonic()
        self.assertEqual(self.link.poll_events(), [])
        self.assertLess(time.monotonic() - start, 0.05)

    def test_server_close_raises(self):
        self.theirs.close()
        time.sleep(0.02)
        with self.assertRaises(LinkError):
            self.link.poll_events()

    def test_liveness(self):
        now = time.monotonic()
        self.assertTrue(self.link.is_alive(now))
        self.assertFalse(self.link.is_alive(now + 1.0))
        self.theirs.sendall(b"D,99,99\n")
        time.sleep(0.02)
        self.link.poll_events()
        self.assertTrue(self.link.is_alive())

    def test_close_sends_stop_and_is_idempotent(self):
        self.link.close()
        self.assertEqual(self.recv_all(), b"STOP\n")
        self.link.close()
        self.assertFalse(self.link.is_alive())
        with self.assertRaises(LinkError):
            self.link.move(10, 10)

    def test_connect_failure_is_link_error(self):
        net = NetworkConfig("127.0.0.1", "127.0.0.2", 1, 0.5, 0.5)  # nothing listens on port 1
        with self.assertRaises(LinkError):
            CommandLink(net).connect()


if __name__ == "__main__":
    unittest.main()
