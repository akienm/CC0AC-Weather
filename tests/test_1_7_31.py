"""1.7.31 / Android 3.2: a kiosk can stay always on, chosen on its first page or from its
five-tap menu; dark when idle stays the default (Akien, 2026-12-25: the bedroom likes it
dark, the living room reads it from across the room)."""
import unittest
from pathlib import Path

K = Path(__file__).resolve().parent.parent / "android" / "kiosk" / "src" / "org" / "cc0ac" / "weatherkiosk"


class AKioskCanStayOn(unittest.TestCase):
    def test_dark_when_idle_stays_the_default(self):
        self.assertIn("static final int SLEEP_MINUTES = 10;", (K / "Kiosk.java").read_text())
        self.assertIn('p.getInt("sleep_minutes", Kiosk.SLEEP_MINUTES)', (K / "Config.java").read_text())

    def test_the_first_page_asks_and_start_saves_the_answer(self):
        info = (K / "InfoActivity.java").read_text()
        self.assertIn("Keep the screen on all the time", info)
        self.assertIn("awake.isChecked() ? 0 : Kiosk.SLEEP_MINUTES", info)
        self.assertIn('putInt("sleep_minutes", sleepMinutes)', (K / "Kiosk.java").read_text())

    def test_the_menu_switches_it_on_a_running_kiosk(self):
        src = (K / "KioskActivity.java").read_text()
        self.assertIn('"Keep the screen on all the time"', src)
        self.assertIn("setAlwaysOn(!alwaysOn)", src)
        body = src[src.index("private void setAlwaysOn("):]
        body = body[:body.index("\n    }\n")]
        for needed in ('putInt("sleep_minutes", on ? 0 : Kiosk.SLEEP_MINUTES)', "Config.load(this)", "wake()"):
            self.assertIn(needed, body)

    def test_always_on_holds_the_screen_and_schedules_no_sleep(self):
        src = (K / "KioskActivity.java").read_text()
        self.assertIn("if (cfg.wakeOnTouch || cfg.sleepMinutes == 0) {", src)
        self.assertIn("if (cfg.wakeOnTouch && cfg.sleepMinutes > 0) {", src)


if __name__ == "__main__":
    unittest.main()
