"""1.7.23: every box says when (Anthony, 2026-12-23, by Akien: the boxes at the top didn't say
when they began). 🔔 station alerts show their start in the corner, NWS alerts their span
("Wed 12 AM – 8 AM"), the folded line the whole group's, and each system problem "since"."""
import json
import tempfile
import unittest
from pathlib import Path

from cc0ac import upkeep

HERE = Path(__file__).resolve().parent.parent
PAGE = (HERE / "weather.html").read_text(encoding="utf-8")


def adv(short):
    return {"what": f"{short} is wrong.", "short": short, "fix": "mend it"}


class SystemProblemsSayWhenTheyBegan(unittest.TestCase):
    def test_first_seen_is_kept_across_snapshots(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            first = upkeep.stamped([adv("Atlas battery")], d, now=1000.0)
            self.assertEqual(first[0]["since"], 1000.0)
            later = upkeep.stamped([adv("Atlas battery"), adv("backup")], d, now=5000.0)
            self.assertEqual([a["since"] for a in later], [1000.0, 5000.0])

    def test_kept_by_its_name_while_its_numbers_move(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            upkeep.stamped([{**adv("Kitchen reception"), "what": "Kitchen is heard only 40% of the time."}], d, now=1000.0)
            again = upkeep.stamped([{**adv("Kitchen reception"), "what": "Kitchen is heard only 63% of the time."}], d, now=9000.0)
            self.assertEqual(again[0]["since"], 1000.0)

    def test_a_restart_keeps_it_and_gone_then_back_is_new(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            upkeep.stamped([adv("disk sda")], d, now=1000.0)
            # a new process reads the file: still the first time
            self.assertEqual(upkeep.stamped([adv("disk sda")], d, now=2000.0)[0]["since"], 1000.0)
            upkeep.stamped([], d, now=3000.0)                      # mended
            self.assertEqual(upkeep.stamped([adv("disk sda")], d, now=4000.0)[0]["since"], 4000.0)

    def test_a_broken_file_starts_afresh(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            (d / upkeep.SINCE_FILE).write_text("not json")
            self.assertEqual(upkeep.stamped([adv("backup")], d, now=7.0)[0]["since"], 7.0)
            self.assertEqual(json.loads((d / upkeep.SINCE_FILE).read_text()), {"backup": 7.0})

    def test_the_snapshot_carries_since(self):
        src = (HERE / "cc0ac" / "recorder.py").read_text()
        self.assertIn("upkeep.stamped(upkeep.advisories(", src)

    def test_the_file_is_not_shown_outsiders(self):
        from cc0ac import web
        self.assertNotIn(upkeep.SINCE_FILE, " ".join(map(str, web.OUTSIDE_PATHS)))


class ThePageSaysWhen(unittest.TestCase):
    def test_one_way_of_writing_a_time(self):
        self.assertIn("function when(t, sameDayAs)", PAGE)
        self.assertIn("weekday: 'short'", PAGE)

    def test_station_alerts_show_their_start(self):
        part = PAGE.split("function renderStationAlerts")[1].split("\n}\n")[0]
        self.assertIn("when(a.since)", part)

    def test_nws_alerts_show_their_span_and_the_group_its_whole(self):
        part = PAGE.split("function renderAlerts")[1].split("\n}\n")[0]
        self.assertIn("span(a.onset, a.ends)", part)
        self.assertIn("Math.min(...starts)", part)
        self.assertIn("Math.max(...ends)", part)
        self.assertNotIn("toLocaleString([], { weekday", part)   # the old "until" only

    def test_system_problems_say_since(self):
        part = PAGE.split("function renderWarnings")[1].split("\n}\n")[0]
        self.assertIn("since ${esc(when(a.since))}", part)


if __name__ == "__main__":
    unittest.main()
