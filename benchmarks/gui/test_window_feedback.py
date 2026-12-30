"""Offline validation tests for the Windows composited button probe."""
import ctypes as ct
import unittest

from window_feedback import Timing, check_sample


class FeedbackTests(unittest.TestCase):
    def setUp(self):
        self.before = Timing(period=83333, refresh_count=20, confirmed=10, late=1)
        self.after = Timing(period=83333, refresh_count=24, confirmed=12, late=2)

    def check(self, seen=105, marker=0x123456):
        return check_sample(self.before, self.after, 45, 98, seen, marker, 0x563412)

    def test_windows_sdk_layout(self):
        self.assertEqual(ct.sizeof(Timing), 292)
        self.assertEqual(Timing.confirmed.offset, 88)

    def test_valid(self):
        self.assertEqual(self.check(), [105, 4, 2, 1])

    def test_wrong_marker(self):
        with self.assertRaisesRegex(ValueError, "desktop pixel"):
            self.check(marker=0x654321)

    def test_impossible_time(self):
        with self.assertRaisesRegex(ValueError, "timing"):
            self.check(seen=97)

    def test_counter_reset_stall_or_rate_change(self):
        for field, value in (("refresh_count", 20), ("confirmed", 9), ("late", 0), ("period", 166666)):
            with self.subTest(field=field):
                old = getattr(self.after, field)
                setattr(self.after, field, value)
                with self.assertRaisesRegex(ValueError, "DWM"):
                    self.check()
                setattr(self.after, field, old)


if __name__ == "__main__":
    unittest.main()
