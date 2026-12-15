"""1.7.7: on Windows a console window came up every minute: the boot loader (pythonw, no
console) ran the readings check with python.exe, and a console program started from a
windowless one gets a window of its own (akiendell 2026-12-15)."""
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE / "updates"))
import bootloader as bl   # noqa: E402
from cc0ac import no_windows   # noqa: E402

NO_WINDOW = 0x08000000


class EveryChildIsWindowless(unittest.TestCase):
    def setUp(self):
        self.plain = subprocess.Popen.__init__
        self.addCleanup(setattr, subprocess.Popen, "__init__", self.plain)

    def flags_after(self, hide, platform="win32", **kw):
        seen = {}

        def fake(self_, *args, **k):
            seen.update(k)
            raise RuntimeError("not really started")

        subprocess.Popen.__init__ = fake
        with mock.patch.object(sys, "platform", platform), \
             mock.patch.object(subprocess, "CREATE_NO_WINDOW", NO_WINDOW, create=True):
            hide()
            hide()   # twice is once
            with self.assertRaises(RuntimeError):
                subprocess.run(["arp", "-a"], capture_output=True, **kw)
        return seen.get("creationflags", 0)

    def test_the_boot_loader_and_the_station_hide_them(self):
        for hide in (bl.hide_child_windows, no_windows.hide_child_windows):
            self.assertEqual(self.flags_after(hide), NO_WINDOW)
            subprocess.Popen.__init__ = self.plain

    def test_flags_already_asked_for_are_kept(self):
        self.assertEqual(self.flags_after(bl.hide_child_windows, creationflags=0x200), NO_WINDOW | 0x200)

    def test_nothing_changes_off_windows(self):
        self.assertEqual(self.flags_after(bl.hide_child_windows, platform="linux"), 0)

    def test_the_run_loop_and_a_loader_started_station_call_it(self):
        self.assertIn("def run(boot: Boot) -> None:\n    hide_child_windows()",
                      (HERE / "updates" / "bootloader.py").read_text())
        capture = (HERE / "cc0ac" / "capture.py").read_text()
        self.assertIn("hide_child_windows()", capture[capture.index("def main()"):][:600])


class TheTimeZone(unittest.TestCase):
    """A time zone set on Windows logged an error every second (28 in 35 s on akiendell):
    Windows has no /usr/share/zoneinfo, and the boot loader reads its settings each second."""

    def cfg(self, tz):
        import configparser
        c = configparser.ConfigParser()
        c.read_string(f"[station]\ntimezone = {tz}\n")
        return c

    def test_windows_keeps_its_own_zone_quietly(self):
        from cc0ac import config
        with mock.patch.object(bl.time, "tzset", None, create=True), \
             mock.patch.dict(bl.os.environ, {}, clear=False):
            del bl.time.tzset
            with self.assertNoLogs(bl.log, "ERROR"):
                bl.station_timezone(self.cfg("America/Denver"))
            with self.assertNoLogs(config.log, "ERROR"):
                config.apply_timezone(self.cfg("America/Denver"))

    def test_a_zone_the_computer_lacks_is_said_once(self):
        bl._TZ_SAID.clear()
        with self.assertLogs(bl.log, "ERROR") as said:
            for _ in range(5):
                bl.station_timezone(self.cfg("Nowhere/Atlantis"))
        self.assertEqual(len(said.records), 1)


if __name__ == "__main__":
    unittest.main()
