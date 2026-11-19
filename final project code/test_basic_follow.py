import unittest

from basic_follow import LOSS_TIMEOUT_S, MAX_RETRACE_S, REACQUIRE_FRAMES, TapeRecovery


class TapeRecoveryTests(unittest.TestCase):
    def start_following(self, allow_retrace=True):
        recovery = TapeRecovery(allow_retrace)
        for i in range(REACQUIRE_FRAMES - 1):
            self.assertEqual(recovery.command(12.5, i * 0.05), "STOP")
        self.assertEqual(recovery.command(12.5, 0.1), "12.50")
        return recovery

    def test_short_gaps_do_not_accumulate(self):
        recovery = self.start_following()
        for start in (1, 2):
            self.assertEqual(recovery.command(None, start), "HOLD")
            self.assertEqual(recovery.command(None, start + LOSS_TIMEOUT_S / 2), "HOLD")
            self.assertEqual(recovery.command(-8, start + LOSS_TIMEOUT_S), "-8.00")

    def test_sustained_gap_retraces_once_then_stops(self):
        recovery = self.start_following()
        self.assertEqual(recovery.command(None, 1), "HOLD")
        retrace_at = 1 + LOSS_TIMEOUT_S + 0.01
        self.assertEqual(recovery.command(None, retrace_at), "RETRACE")
        self.assertIsNone(recovery.command(None, retrace_at + 0.05))
        self.assertEqual(recovery.command(None, retrace_at + MAX_RETRACE_S + 0.01), "STOP")
        self.assertEqual(recovery.command(None, retrace_at + 1), "STOP")

    def test_tape_sighting_cancels_reverse_before_reacquiring(self):
        recovery = self.start_following()
        recovery.command(None, 1)
        recovery.command(None, 1 + LOSS_TIMEOUT_S + 0.01)
        retrace_at = 1 + LOSS_TIMEOUT_S + 0.01
        self.assertEqual(recovery.command(5, retrace_at + 0.04), "STOP")
        for i in range(REACQUIRE_FRAMES - 2):
            self.assertEqual(recovery.command(5, retrace_at + 0.09 + i * 0.05), "STOP")
        self.assertEqual(recovery.command(5, retrace_at + 0.29), "5.00")

    def test_retracing_requires_opt_in(self):
        recovery = self.start_following(allow_retrace=False)
        self.assertEqual(recovery.command(None, 1), "HOLD")
        self.assertEqual(recovery.command(None, 1.99), "HOLD")
        self.assertEqual(recovery.command(None, 2.0), "LOST")
        self.assertEqual(recovery.command(None, 1 + LOSS_TIMEOUT_S + 0.05), "STOP")
