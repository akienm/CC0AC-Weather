"""1.7.37: earthquakes near the station, from USGS.

A record of what already happened, never a warning: a line on the dashboard when a quake
was likely felt here, a card for the last 7 days, a chart of every quake by time and
magnitude, and two setup options (how far, how small).
python3 -m unittest tests/test_1_7_37.py"""

import configparser
import sqlite3
import sys
import tempfile
import time
import unittest
import urllib.parse
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))
from cc0ac import config, publish, quakes, sensor_config, store, web, wizard   # noqa: E402

LAT, LON = 37.70, -121.93     # Dublin, CA


def feature(qid, t, mag, qlat, qlon, depth, updated=None):
    return {"id": qid, "geometry": {"coordinates": [qlon, qlat, depth]},
            "properties": {"time": int(t * 1000), "updated": int((updated or t) * 1000), "mag": mag, "magType": "ml",
                           "place": f"near {qid}", "url": f"https://earthquake.usgs.gov/earthquakes/eventpage/{qid}",
                           "status": "reviewed"}}


class Shaking(unittest.TestCase):
    def test_a_small_close_quake_is_felt_and_a_far_one_is_not(self):
        self.assertGreater(quakes.intensity(4.0, 10, 5), 3.5)            # M4 ten km away: plainly felt
        self.assertLess(quakes.intensity(2.5, 100, 10), quakes.FELT_MMI)  # M2.5 a hundred km away: not
        self.assertGreater(quakes.intensity(3.0, 10, 8), quakes.intensity(3.0, 10, 30))   # deeper is weaker

    def test_distance_and_bearing(self):
        km, bearing = quakes.distance_bearing(LAT, LON, LAT + 1, LON)
        self.assertAlmostEqual(km, 111.2, delta=0.5)
        self.assertAlmostEqual(bearing, 0, delta=0.5)
        self.assertEqual(quakes.compass(quakes.distance_bearing(LAT, LON, LAT, LON + 0.5)[1]), "E")
        self.assertEqual(quakes.compass(350), "N")
        self.assertEqual(quakes.compass(225), "SW")

    def test_the_query_asks_for_the_circle_and_no_closer_than_a_kilometre(self):
        q = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(
            quakes.query_url(37.70123, -121.93456, 100, 2.5, 0)).query))
        self.assertEqual((q["latitude"], q["longitude"]), ("37.70", "-121.93"))
        self.assertEqual(q["maxradiuskm"], "160.9")
        self.assertEqual(q["minmagnitude"], "2.5")


class Fetching(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.TemporaryDirectory()
        self.con = sqlite3.connect(Path(self.d.name) / "w.db")
        self.asked = []
        self.answer = []

    def tearDown(self):
        self.con.close()
        self.d.cleanup()

    def get(self, url, contact):
        self.asked.append(dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(url).query)))
        return {"features": self.answer}

    memory: dict = {}

    def step(self, now, miles=100):
        # The source plugin asks (with its own memory), the database subscriber keeps.
        rows, _, self.memory = quakes.ask(LAT, LON, miles, 2.5, "test", self.memory, now, self.get)
        return quakes.take(self.con, quakes.signature(LAT, LON, miles, 2.5), rows)

    def test_the_backfill_goes_back_a_year_a_round_until_ten_years(self):
        now = time.time()
        for _ in range(quakes.BACKFILL_YEARS + 3):
            self.step(now)
        backfills = [a for a in self.asked if "updatedafter" not in a]
        self.assertEqual(len(backfills), quakes.BACKFILL_YEARS)
        self.assertTrue(all("endtime" in a for a in backfills))

    def test_each_quake_is_kept_once_and_a_revision_replaces_it(self):
        now = time.time()
        self.answer = [feature("nc1", now - 600, 2.6, LAT + 0.1, LON, 8)]
        self.step(now)
        self.answer = [feature("nc1", now - 600, 3.1, LAT + 0.1, LON, 8, updated=now - 60)]
        self.step(now + 120)
        rows = self.con.execute("SELECT id, mag FROM quakes").fetchall()
        self.assertEqual(rows, [("nc1", 3.1)])

    def test_a_new_circle_starts_over(self):
        now = time.time()
        self.answer = [feature("nc1", now - 600, 2.6, LAT + 0.1, LON, 8)]
        self.step(now)
        self.answer = []
        self.asked.clear()
        self.step(now + 120, miles=50)
        self.assertEqual(self.con.execute("SELECT count(*) FROM quakes").fetchone()[0], 0)
        self.assertEqual(self.asked[0]["maxradiuskm"], "80.5")

    def test_the_summary_names_only_the_likely_felt_on_the_line(self):
        now = time.time()
        self.answer = [feature("near", now - 1800, 3.5, LAT + 0.05, LON, 6),      # ~5.5 km: felt
                       feature("far", now - 3600, 2.7, LAT + 1.2, LON, 6),        # ~133 km: not felt
                       feature("old", now - 3 * 86400, 3.8, LAT + 0.05, LON, 6)]  # felt, but days ago
        self.step(now)
        s = quakes.summary(self.con, 100, 2.5, now)
        self.assertEqual([q["id"] for q in s["felt"]], ["near"])
        self.assertEqual([q["id"] for q in s["week"]], ["near", "far", "old"])
        self.assertEqual(s["felt"][0]["dir"], "N")

    def test_the_file_the_dashboard_loads(self):
        quakes.write(Path(self.d.name), {"felt": [], "week": []})
        self.assertTrue((Path(self.d.name) / "quakes.js").read_text().startswith("window.ACURITE_QUAKES = "))


class Charts(unittest.TestCase):
    def history(self, with_quakes, period="month"):
        with tempfile.TemporaryDirectory() as d:
            db_path = Path(d) / "w.db"
            con = store.open_db(db_path)
            now = time.time()
            con.execute("INSERT INTO readings (received_utc, sensor_id, type, query, temp_f) VALUES (?, 'o1', 'Atlas', 'q', 40)",
                        [store.epoch_to_iso(now - 600)])
            if with_quakes:
                store.open_quakes(con)
                store.store_quakes(con, quakes.parse({"features": [
                    feature("recent", now - 86400, 3.0, LAT + 0.1, LON, 7),
                    feature("ancient", now - 5 * 365 * 86400, 4.2, LAT + 0.2, LON, 12)]}, LAT, LON))
            con.commit()
            con.close()
            return store.history(db_path, config.sensor_map(configparser.ConfigParser()), {"period": period})["quakes"]

    def test_no_table_means_earthquakes_are_off(self):
        self.assertIsNone(self.history(False))

    def test_a_period_shows_its_quakes_and_all_time_the_whole_fill(self):
        self.assertEqual(self.history(True)["mag"], [3.0])
        got = self.history(True, "all")
        self.assertEqual(got["mag"], [4.2, 3.0])              # from before the station's first reading
        self.assertEqual(len(got["depth_km"]), 2)


class Wiring(unittest.TestCase):
    def test_served_inside_and_out_and_published(self):
        self.assertIn("/quakes.js", web.DATA_FILES)
        self.assertIn("/quakes.js", web.OUTSIDE_PATHS)
        self.assertIn("quakes.js", publish.DASHBOARD_DATA)
        self.assertIn("quakes", sensor_config.SETTINGS)     # never read as a sensor

    def test_off_by_default_with_the_two_options(self):
        cfg = configparser.ConfigParser(interpolation=None)
        cfg.read(HERE / "config.ini.example")
        self.assertFalse(cfg.getboolean("quakes", "enabled"))
        self.assertEqual(cfg.getfloat("quakes", "miles"), 100)
        self.assertEqual(cfg.getfloat("quakes", "min_magnitude"), 2.5)

    def test_setup_saves_the_options(self):
        text = "[station]\nlatitude = 37.7\nlongitude = -121.9\n"
        out = wizard.apply_setup(text, {"station": {"latitude": "37.7", "longitude": "-121.9"},
                                        "quakes": {"enabled": True, "miles": "80", "min_magnitude": "3"}})
        cfg = configparser.ConfigParser(interpolation=None)
        cfg.read_string(out)
        self.assertEqual(wizard.setup_state(cfg)["current"]["quakes"],
                         {"enabled": True, "miles": "80", "min_magnitude": "3"})
        for bad in ({"miles": "0"}, {"miles": "far"}, {"min_magnitude": "10"}):
            with self.assertRaises(ValueError):
                wizard.apply_setup(text, {"quakes": {"enabled": True, **bad}})

    def test_the_pages(self):
        setup = (HERE / "setup.html").read_text()
        for k in ("quakes_on", "quakes_miles", "quakes_mag"):
            self.assertIn(f'id="{k}"', setup)
        dash = (HERE / "weather.html").read_text()
        self.assertIn('id="quake-line"', dash)
        self.assertIn('id="p-quakes"', dash)
        self.assertIn("loadQuakes", dash)
        # Not a warning: the line never wears the alerts' orange or red.
        css = dash[dash.index("#quake-line a {"):dash.index("#quake-line .ts")]
        self.assertNotIn("--warn", css)
        self.assertNotIn("#f90", css)
        self.assertIn(".dataset.chart = \"quakes\"", (HERE / "charts.html").read_text())


if __name__ == "__main__":
    unittest.main()
