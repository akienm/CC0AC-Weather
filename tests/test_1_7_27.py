"""1.7.27: the charts read half-hour summaries, so a long period doesn't read every reading in it.

A year's chart averaged 1.3 million readings on every visit, and the all-time rain total read
every reading since the station began even for Today: 20 seconds for Today and a minute for
Year on a small computer. Now:

  - `slots` keeps each finished half-hour's sums, counts, lows and highs per sensor; a chart
    whose buckets are whole half-hours reads those, and the readings only at its two ends;
  - the rain by day reads the `daily` summaries, and the readings only since the last of them;
  - the few readings held back as suspect, with strikes, or with rain have their own indexes.

The answers are the same as before, which is what these tests hold.
python3 -m unittest tests/test_1_7_27.py"""

import datetime as dt
import math
import os
import shutil
import sqlite3
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))
from cc0ac import config, store   # noqa: E402

PERIODS = [{"period": p} for p in ("today", "24h", "week", "month", "year", "all")]


def close(test, a, b, path=""):
    """a and b the same, numbers to within rounding (a wind direction near north either side)."""
    if isinstance(a, dict):
        test.assertEqual(set(a), set(b), path)
        for k in a:
            close(test, a[k], b[k], f"{path}.{k}")
    elif isinstance(a, list):
        test.assertEqual(len(a), len(b), path)
        for i, (x, y) in enumerate(zip(a, b)):
            close(test, x, y, f"{path}[{i}]")
    elif isinstance(a, float) and isinstance(b, (int, float)):
        d = abs(a - b)
        if "wind_dir" in path:
            d = min(d, 360 - d)
        test.assertLessEqual(d, 0.011, f"{path}: {a} vs {b}")
    else:
        test.assertEqual(a, b, path)


def fill(db: Path, now: float) -> None:
    """140 days of an outdoor sensor, a room and a hidden sensor, with two months of nothing."""
    con = store.open_db(db)
    rows = []
    t = now - 140 * 86400
    n = 0
    while t < now:
        gap = now - 100 * 86400 <= t < now - 40 * 86400
        if not gap:
            day_frac = (t % 86400) / 86400
            rows.append((store.epoch_to_iso(t), "00000001", "Atlas", f"a{n}", 40 + 20 * math.sin(day_frac * 6.28),
                         50 + n % 40, 3 + n % 9, 5 + n % 17, (330 + (n * 7) % 90) % 360,   # mostly from the northwest, across north
                         29.5 + (n % 50) / 100,
                         n % 11, (n * 113) % 90000, 30 + n % 7, 38 + n % 5, round((n % 300) / 1000, 2)))
            if n % 3 == 0:
                rows.append((store.epoch_to_iso(t + 13), "00000003", "tower", f"t{n}", 68 + n % 5,
                             35 + n % 10, None, None, None, None, None, None, None, None, None))
            if n % 5 == 0:
                rows.append((store.epoch_to_iso(t + 29), "00000002", "Atlas", f"h{n}", 120.0,
                             99, 60, 80, 0, 25.0, 15, 0, 90, 130, 9.0))
        n += 1
        t += 419          # every 7 minutes or so, never on a half-hour's edge for long
    con.executemany("""INSERT INTO readings (received_utc, sensor_id, type, query, temp_f, humidity_pct,
        wind_mph, wind_gust_mph, wind_dir_deg, pressure_inhg, uv_index, light_lux, dew_point_f,
        feels_like_f, rain_day_in) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""", rows)
    con.commit()
    con.close()


class InAZone(unittest.TestCase):
    zone = "America/Los_Angeles"

    def setUp(self):
        self.was = os.environ.get("TZ")
        os.environ["TZ"] = self.zone
        time.tzset()
        self.tmp = tempfile.TemporaryDirectory()
        self.now = time.time()
        fixed = dt.datetime.fromtimestamp(self.now).astimezone()

        class Clock(dt.datetime):
            @classmethod
            def now(cls, tz=None):
                return fixed if tz is None else fixed.astimezone(tz)

        self.clock = mock.patch.object(store, "datetime", Clock)
        self.clock.start()
        self.raw = Path(self.tmp.name) / "raw.db"           # as before: no summaries at all
        fill(self.raw, self.now)
        self.summed = Path(self.tmp.name) / "summed.db"
        shutil.copy(self.raw, self.summed)
        con = store.open_db(self.summed)
        store.roll_up(con, self.now)
        self.pieces = 0
        while not store.roll_up_slots(con, self.now, most_s=7 * 86400):
            self.pieces += 1
        con.close()
        cfg = config.configparser.ConfigParser()
        cfg.read_string("[00000001]\ntitle = Yard\n\n[00000002]\ndisposition = hide\n\n[00000003]\ntitle = Den\n")
        self.names = config.sensor_map(cfg)

    def tearDown(self):
        self.clock.stop()
        self.tmp.cleanup()
        if self.was is None:
            os.environ.pop("TZ", None)
        else:
            os.environ["TZ"] = self.was
        time.tzset()

    def test_every_period_reads_the_same_from_the_summaries(self):
        con = sqlite3.connect(self.summed)
        self.assertGreater(con.execute("SELECT count(*) FROM slots").fetchone()[0], 1000)
        self.assertGreater(con.execute("SELECT count(*) FROM daily").fetchone()[0], 50)
        con.close()
        for q in PERIODS + [{"from": store.epoch_to_day(self.now - 120 * 86400),
                             "to": store.epoch_to_day(self.now - 30 * 86400)}]:
            with self.subTest(q=q):
                close(self, store.history(self.raw, self.names, q), store.history(self.summed, self.names, q))

    def test_the_hidden_sensor_stays_out_of_the_summaries_too(self):
        h = store.history(self.summed, self.names, {"period": "year"})
        self.assertLess(max(v for v in h["outdoor"]["temp_max"] if v is not None), 100)
        self.assertEqual([r["id"] for r in h["rooms"]], ["00000003"])


class HalfAnHourOff(InAZone):
    zone = "Asia/Kolkata"           # +5:30: the half-hours still line up


class FortyFiveMinutesOff(InAZone):
    zone = "Asia/Kathmandu"         # +5:45: they don't, and the charts read the readings as before


class TheSummariesAreKept(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = Path(self.tmp.name) / "weather.db"
        self.now = time.time()
        fill(self.db, self.now)

    def tearDown(self):
        self.tmp.cleanup()

    def slots(self, con):
        return con.execute("SELECT * FROM slots ORDER BY slot, sensor_id").fetchall()

    def test_a_week_at_a_time_gets_across_two_empty_months_to_the_same_place(self):
        con = store.open_db(self.db)
        pieces = 1
        while not store.roll_up_slots(con, self.now, most_s=7 * 86400):
            pieces += 1
            self.assertLess(pieces, 40, "it stopped moving")
        self.assertIn(pieces, (20, 21), "140 days, a week a piece")
        bit_by_bit = self.slots(con)
        self.assertTrue(store.roll_up_slots(con, self.now, rebuild=True))
        self.assertEqual(self.slots(con), bit_by_bit)
        self.assertEqual(store.slots_through(con), int(self.now) // 1800 * 1800)
        con.close()

    def test_a_finished_half_hour_is_summed_once_and_the_new_one_waits(self):
        con = store.open_db(self.db)
        store.roll_up_slots(con, self.now)
        before = len(self.slots(con))
        later = int(self.now) // 1800 * 1800 + 1800 + 60   # a minute into the next half-hour
        con.execute("INSERT INTO readings (received_utc, sensor_id, type, query, temp_f) VALUES (?, ?, ?, ?, ?)",
                    [store.epoch_to_iso(later - 30), "00000001", "Atlas", "late", 55.0])
        con.commit()
        store.roll_up_slots(con, later)                   # the half-hour it fell in isn't over
        newest = con.execute("SELECT max(slot) FROM slots").fetchone()[0]
        self.assertLess(newest, int(later) // 1800 * 1800)
        store.roll_up_slots(con, later + 1800)
        self.assertEqual(con.execute("SELECT max(slot) FROM slots").fetchone()[0], int(later) // 1800 * 1800)
        self.assertGreaterEqual(len(self.slots(con)), before + 1)
        con.close()

    def test_rain_by_day_is_the_same_with_the_daily_summaries_behind(self):
        raw = store.open_db(self.db)
        want = store._local_days(raw)
        store.roll_up(raw, self.now - 20 * 86400)           # summaries only up to three weeks ago
        self.assertEqual(store._local_days(raw), want)
        store.roll_up(raw, self.now)
        self.assertEqual(store._local_days(raw), want)
        lo, hi = self.now - 30 * 86400, self.now - 10 * 86400 + 3600
        raw.execute("DELETE FROM daily")
        some = store._local_days(raw, lo, hi)
        store.roll_up(raw, self.now)
        self.assertEqual(store._local_days(raw, lo, hi), some)
        raw.close()

    def test_the_few_readings_have_their_own_indexes(self):
        con = store.open_db(self.db)
        names = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type = 'index'")}
        self.assertLessEqual({"readings_suspect", "readings_strikes", "readings_rain"}, names)
        plan = " ".join(r[-1] for r in con.execute(
            "EXPLAIN QUERY PLAN SELECT received_utc FROM readings WHERE suspect IS NOT NULL AND received_utc >= '2026'"))
        self.assertIn("readings_suspect", plan)
        con.close()

    def test_the_recorder_and_the_imports_keep_them(self):
        src = (HERE / "cc0ac" / "recorder.py").read_text()
        self.assertIn("roll_up_slots(self._db, iso_to_epoch(now), most_s=7 * 86400)", src)
        self.assertEqual((HERE / "cc0ac" / "capture.py").read_text().count("roll_up_slots(con, time.time(), rebuild=True)"), 2)


if __name__ == "__main__":
    unittest.main()
