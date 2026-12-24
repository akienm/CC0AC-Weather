"""1.7.28: one kept answer per chart period, shared by every visitor and by publishing.

Ten people opening the Year chart at once used to be ten copies of the same database work;
now it is made once per pace (chart_cache.PACE_S), and while it is being made again, anyone
else gets the copy from before at once. A Range can't be kept, so ranges run one at a time.
"""

import json
import tempfile
import threading
import time
import unittest
from pathlib import Path

from cc0ac import chart_cache


class Clock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


class Counted:
    """A stand-in for store.history: counts its calls, and can be held until let go."""

    def __init__(self) -> None:
        self.calls = 0
        self.inside = 0
        self.most_inside = 0
        self.hold: threading.Event | None = None
        self.entered = threading.Event()
        self._lock = threading.Lock()

    def __call__(self, db, names, q, beyond=None):
        with self._lock:
            self.calls += 1
            n = self.calls
            self.inside += 1
            self.most_inside = max(self.most_inside, self.inside)
        self.entered.set()
        if self.hold is not None:
            self.hold.wait(5)
        else:
            time.sleep(0.01)
        with self._lock:
            self.inside -= 1
        return {"period": q.get("period", "range"), "made": n}


class KeptAnswers(unittest.TestCase):
    def setUp(self):
        chart_cache.forget()
        self.clock, self.made = Clock(), Counted()

    def ask(self, q, names=None, beyond=None):
        return chart_cache.history(Path("/x.db"), names or {}, q, beyond, compute=self.made, clock=self.clock)

    def test_many_visitors_one_working_out(self):
        for _ in range(10):
            self.assertEqual(self.ask({"period": "year"})["made"], 1)
        self.assertEqual(self.made.calls, 1)

    def test_made_again_only_past_its_pace(self):
        self.ask({"period": "today"})
        self.clock.now += chart_cache.PACE_S["today"] - 1
        self.assertEqual(self.ask({"period": "today"})["made"], 1)
        self.clock.now += 2
        self.assertEqual(self.ask({"period": "today"})["made"], 2)

    def test_each_period_and_each_station_setup_kept_apart(self):
        self.ask({"period": "today"})
        self.ask({"period": "week"})
        self.ask({"period": "week"}, names={"0001": "Kitchen"})   # a sensor renamed
        self.ask({"period": "week"}, beyond=10)                   # far lightning cut off
        self.assertEqual(self.made.calls, 4)

    def test_while_one_makes_it_the_others_get_the_copy_from_before(self):
        self.ask({"period": "month"})
        self.clock.now += chart_cache.PACE_S["month"] + 1
        self.made.hold, self.made.entered = threading.Event(), threading.Event()
        maker = threading.Thread(target=self.ask, args=({"period": "month"},))
        maker.start()
        self.assertTrue(self.made.entered.wait(5))
        began = time.monotonic()
        self.assertEqual(self.ask({"period": "month"})["made"], 1)     # the old copy, without waiting
        self.assertLess(time.monotonic() - began, 1)
        self.made.hold.set()
        maker.join(5)
        self.assertEqual(self.ask({"period": "month"})["made"], 2)
        self.assertEqual(self.made.calls, 2)

    def test_the_very_first_visitors_wait_for_one_working_out(self):
        self.made.hold = threading.Event()
        got = []
        crowd = [threading.Thread(target=lambda: got.append(self.ask({"period": "all"})["made"])) for _ in range(5)]
        for t in crowd:
            t.start()
        self.assertTrue(self.made.entered.wait(5))
        time.sleep(0.05)
        self.made.hold.set()
        for t in crowd:
            t.join(5)
        self.assertEqual(got, [1] * 5)
        self.assertEqual(self.made.calls, 1)

    def test_a_range_is_never_kept_and_runs_one_at_a_time(self):
        q = {"from": "2026-12-01T00:00", "to": "2026-12-02T00:00"}
        crowd = [threading.Thread(target=self.ask, args=(q,)) for _ in range(6)]
        for t in crowd:
            t.start()
        for t in crowd:
            t.join(5)
        self.assertEqual(self.made.calls, 6)
        self.assertEqual(self.made.most_inside, 1)

    def test_a_period_with_more_asked_is_not_mistaken_for_the_button(self):
        self.ask({"period": "today"})
        self.ask({"period": "today", "from": "2026-12-01T00:00"})
        self.assertEqual(self.made.calls, 2)


class Counts(unittest.TestCase):
    def setUp(self):
        chart_cache.forget()

    def tearDown(self):
        chart_cache.forget()

    def test_asked_and_made_counted_and_kept_over_a_restart(self):
        clock, made = Clock(), Counted()
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "chart-stats.json"
            chart_cache.keep_stats_in(f)
            for _ in range(3):
                chart_cache.history(Path("/x.db"), {}, {"period": "week"}, compute=made, clock=clock)
            s = chart_cache.stats()["week"]
            self.assertEqual((s["asked"], s["made"]), (3, 1))
            self.assertIsNotNone(s["last_s"])
            chart_cache.keep_stats_in(f)        # again: what wasn't written yet is kept
            self.assertEqual(chart_cache.stats()["week"]["asked"], 3)
            chart_cache.forget()                # a restart: only the file is left
            chart_cache.keep_stats_in(f)
            self.assertEqual(chart_cache.stats()["week"]["asked"], 3)
            self.assertTrue(json.loads(f.read_text())["since"])

    def test_the_status_page_shows_them(self):
        page = (Path(__file__).parent.parent / "status.html").read_text()
        self.assertIn('id="charts"', page)
        src = (Path(__file__).parent.parent / "cc0ac" / "status.py").read_text()
        self.assertIn('"charts": chart_cache.stats()', src)


class EveryDoorUsesThem(unittest.TestCase):
    ROOT = Path(__file__).parent.parent / "cc0ac"

    def test_the_web_server_and_its_mcp(self):
        src = (self.ROOT / "web.py").read_text()
        self.assertIn("return chart_cache.history(db, names, q, beyond)", src)
        self.assertIn('keep_stats_in(write_path / "chart-stats.json")', src)

    def test_publishing_has_no_pace_of_its_own(self):
        src = (self.ROOT / "publish.py").read_text()
        self.assertIn("chart_cache.history(", src)
        self.assertNotIn("CHART_STALE_S", src)
        self.assertNotIn("def due(", src)


if __name__ == "__main__":
    unittest.main()
