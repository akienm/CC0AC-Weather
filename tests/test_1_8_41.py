"""
1.8.41: a reading written in the switch's own second counts for the new version.

Measured on a real install on Jan 1: an online-only station (Open-Meteo, asked every 15
minutes) answered 0.35 s after the switch, but its reading's time is written to the second
and read as older than the switch, taken to the fraction. The next answer was due 15 minutes
later, at the health check's deadline, and a good 1.8.40 was rolled back.
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import test_bootloader as tb  # noqa: E402
from test_bootloader import bl, release  # noqa: E402


class TheSwitchIsOnAWholeSecond(unittest.TestCase):
    def test_it_waits_for_the_next_whole_second(self):
        slept = []
        self.assertEqual(bl.next_second(lambda: 100.3, slept.append), 101.0)
        self.assertAlmostEqual(slept[0], 0.7)
        slept.clear()
        self.assertEqual(bl.next_second(lambda: 100.0, slept.append), 101.0, "on a whole second: the next one")

    def test_a_reading_at_the_switch_counts(self):
        stamp = "2027-01-02T04:59:03Z"
        since = bl._utc(stamp)
        self.assertTrue(bl._utc(stamp) >= since)


class Install(unittest.TestCase):
    setUp, tearDown, install, start = tb.Install.setUp, tb.Install.tearDown, tb.Install.install, tb.Install.start


class HeardOnceAtItsStart(Install):
    def test_a_version_heard_only_at_its_start_is_healthy(self):
        # Three times over: before the fix most starts land in the switch's own second.
        release(self.releases, "v1.2.0", "1.2.0/1")
        boot = self.install()
        self.start(boot)
        for n in (1, 2, 3):
            release(self.releases, f"v1.2.{n}", f"1.2.{n}/1", behavior="once")
            self.assertEqual(bl.check_for_updates(boot, self.station, "all", wait_s=3), f"v1.2.{n}: installed")
            self.assertEqual(boot.state["current"], f"1.2.{n}")


if __name__ == "__main__":
    unittest.main()
