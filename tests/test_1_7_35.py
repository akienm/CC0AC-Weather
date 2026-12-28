"""1.7.35: a rain gauge on its own, rain bars at the chart's step, and sparse lines drawn (#11, #12).

  - An AcuRite 00899 rain gauge (hub type rain899, rtl_433 Rain899) counts toward the station's
    rain like the outdoor sensors, and its dashboard card shows rain, not "0 °F".
  - With two gauges, each one's running total is worked out on its own and a bar gets the most
    either caught: mixed into one sequence, one gauge's 0.30 after another's 0.10 read as rain.
  - Today's rain bars are 5 minutes, the chart's own step, not an hour.
  - A line whose readings come less often than the chart's step is bridged between them,
    so it draws (uPlot breaks a line at every empty step otherwise); a real outage still breaks it.
python3 -m unittest tests/test_1_7_35.py"""

import re
import sqlite3
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))
from cc0ac import store   # noqa: E402


def db(rows):
    """rows: [(sensor, type, minutes after 00:00Z, daily total)]"""
    con = sqlite3.connect(":memory:")
    con.execute("CREATE TABLE readings (sensor_id TEXT, type TEXT, received_utc TEXT, rain_day_in REAL)")
    for sid, kind, minute, total in rows:
        con.execute("INSERT INTO readings VALUES (?, ?, ?, ?)",
                    [sid, kind, f"2026-12-27T{minute // 60:02d}:{minute % 60:02d}:00Z", total])
    return con


LO = store.iso_to_epoch("2026-12-27T00:00:00Z")


class Gauges(unittest.TestCase):
    def test_a_rain_gauge_on_its_own_counts(self):
        con = db([("g", "rain899", 0, 0.0), ("g", "rain899", 60, 0.2)])
        self.assertAlmostEqual(sum(store._rain_buckets(con, LO, LO + 86400, 3600, 0)["in"]), 0.2)

    def test_rtl_433s_spelling_counts_too(self):
        con = db([("g", "Rain899", 0, 0.0), ("g", "Rain899", 60, 0.2)])
        self.assertAlmostEqual(sum(store._rain_buckets(con, LO, LO + 86400, 3600, 0)["in"]), 0.2)

    def test_two_gauges_dont_mix_their_totals(self):
        # Both caught 0.2 in the same hour; their readings interleave.
        con = db([("a", "Atlas", 0, 0.10), ("g", "rain899", 1, 0.30),
                  ("a", "Atlas", 30, 0.20), ("g", "rain899", 31, 0.40),
                  ("a", "Atlas", 59, 0.30), ("g", "rain899", 58, 0.50)])
        out = store._rain_buckets(con, LO, LO + 86400, 3600, 0)
        self.assertAlmostEqual(sum(out["in"]), 0.2)

    def test_a_room_sensor_doesnt_count(self):
        con = db([("r", "Tower", 0, 0.0), ("r", "Tower", 60, 0.2)])
        self.assertAlmostEqual(sum(store._rain_buckets(con, LO, LO + 86400, 3600, 0)["in"]), 0.0)

    def test_todays_bars_are_five_minutes(self):
        con = db([("a", "Atlas", 0, 0.0), ("a", "Atlas", 7, 0.05), ("a", "Atlas", 13, 0.12)])
        out = store._rain_buckets(con, LO, LO + 86400, 300, 0)
        self.assertEqual(out["step"], 300)
        self.assertEqual(out["t"][1] - out["t"][0], 300)
        self.assertAlmostEqual(out["in"][1], 0.05)   # 00:05–00:10
        self.assertAlmostEqual(out["in"][2], 0.07)   # 00:10–00:15

    def test_a_gauge_is_out_of_the_rooms(self):
        self.assertIn("type NOT IN {GAUGES}", (HERE / "cc0ac/store.py").read_text())


class Pages(unittest.TestCase):
    def test_the_card_shows_rain_when_there_is_no_temperature(self):
        page = (HERE / "weather.html").read_text()
        self.assertIn("rainOnly(f)", page)
        self.assertRegex(page, r"rainOnly = f => f\.temp_f == null && \(f\.rain_day_in != null")

    def test_the_rain_title_names_minutes(self):
        self.assertIn('300: "5 minutes"', (HERE / "charts.html").read_text())

    def test_sparse_lines_are_bridged_in_plot(self):
        page = (HERE / "charts.html").read_text()
        body = page[page.index("function plot("):]
        self.assertIn("bridgeSparse(vals)", body[:600])
        bridge = page[page.index("function bridgeSparse("):page.index("function plot(")]
        self.assertIn("out[i] = undefined", bridge)     # uPlot spans undefined, breaks at null
        self.assertIn("2 * usual", bridge)               # a longer run is a real gap


if __name__ == "__main__":
    unittest.main()
