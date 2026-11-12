import unittest

from protocol import (
    MAX_LINE,
    BadCommandEvent,
    BeepPattern,
    BootEvent,
    ClearEvent,
    DistanceReading,
    ObstacleEvent,
    ProtocolError,
    WatchdogEvent,
    encode_beep,
    encode_heartbeat,
    encode_move,
    encode_resume,
    encode_stop,
    parse_event,
)


class EncodeTests(unittest.TestCase):
    def test_move(self):
        self.assertEqual(encode_move(120, 95), b"M,120,95\n")
        self.assertEqual(encode_move(-80, 80), b"M,-80,80\n")

    def test_move_clamps_and_rounds(self):
        self.assertEqual(encode_move(400, -999), b"M,255,-255\n")
        self.assertEqual(encode_move(99.6, 0.4), b"M,100,0\n")

    def test_longest_command_fits_nano_buffer(self):
        self.assertLessEqual(len(encode_move(-255, -255)) - 1, MAX_LINE)

    def test_simple_commands(self):
        self.assertEqual(encode_stop(), b"STOP\n")
        self.assertEqual(encode_heartbeat(), b"HB\n")
        self.assertEqual(encode_resume(), b"RESUME\n")
        self.assertEqual(encode_beep(BeepPattern.ARRIVED), b"BEEP,3\n")

    def test_beep_rejects_unknown_pattern(self):
        with self.assertRaises(ValueError):
            encode_beep(7)


class ParseTests(unittest.TestCase):
    def test_distance(self):
        evt = parse_event("D,42,999", 1.0)
        self.assertIsInstance(evt, DistanceReading)
        self.assertEqual((evt.cm1, evt.cm2, evt.nearest_cm), (42, 999, 42))
        self.assertEqual(evt.received_at, 1.0)

    def test_obstacle(self):
        evt = parse_event("EV,OBSTACLE,2,14", 0.0)
        self.assertIsInstance(evt, ObstacleEvent)
        self.assertEqual((evt.sensor, evt.cm), (2, 14))

    def test_simple_events(self):
        cases = {"EV,CLEAR": ClearEvent, "EV,WATCHDOG": WatchdogEvent,
                 "EV,BADCMD": BadCommandEvent, "EV,BOOT": BootEvent}
        for line, cls in cases.items():
            self.assertIsInstance(parse_event(line, 0.0), cls)

    def test_trailing_carriage_return_ok(self):
        self.assertIsInstance(parse_event("EV,CLEAR\r", 0.0), ClearEvent)

    def test_rejects_garbage(self):
        for line in ["", "D,42", "D,1,2,3", "EV,OBSTACLE,3,10", "EV,OBSTACLE,14",
                     "ev,clear", "WiFi connected.", "D,-1,5"]:
            with self.subTest(line=line), self.assertRaises(ProtocolError):
                parse_event(line, 0.0)


if __name__ == "__main__":
    unittest.main()
