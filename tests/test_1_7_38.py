"""1.7.38: a start-up task replaced on a fresh install, wider rain bars, and a sensor marked outdoor (#9, #11).

  - install.ps1 checks for a CC0AC-Weather start-up task left from before even when the folder
    was deleted (#9: Marian's fresh install met an old task made from an admin window and
    stopped at "Access is denied").
  - The rain bars are 5 minutes on Today, 15 on 24 hours and an hour on a week and longer, or
    the chart's step where that is wider (#11: 1.7.35 made them the chart's step, 5 minutes on 24 hours).
  - outdoor = yes on a sensor's section draws its temperature and humidity with the outdoor
    readings and takes it off the Indoor chart; the setup page has an Outdoor box for it (#11).
python3 -m unittest tests/test_1_7_38.py"""

import configparser
import sys
import tempfile
import time
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))
from cc0ac import config, sensor_config, store, wizard   # noqa: E402


class StartupTask(unittest.TestCase):
    def test_an_old_task_is_checked_without_state_json(self):
        ps = (HERE / "setup/install.ps1").read_text()
        at = ps.index("function Get-TaskState")
        end = ps.index("if ($replace) {", at)
        self.assertNotIn("state.json", ps[at:end])
        self.assertIn('GetTask("CC0AC-Weather")', ps[at:end])


class RainBars(unittest.TestCase):
    def step(self, period):
        with tempfile.TemporaryDirectory() as d:
            db_path = Path(d) / "w.db"
            con = store.open_db(db_path)
            first = time.time() - 400 * 86400
            con.execute("INSERT INTO readings (received_utc, sensor_id, type, query, rain_day_in) VALUES (?, 'a', 'Atlas', 'q', 0)",
                        [store.epoch_to_iso(first)])
            con.commit()
            con.close()
            got = store.history(db_path, config.sensor_map(configparser.ConfigParser()), {"period": period})
            return got["rain"]["step"], got["step"]

    def test_today_is_five_minutes(self):
        self.assertEqual(self.step("today")[0], 300)

    def test_24_hours_is_fifteen_minutes(self):
        rain, chart = self.step("24h")
        self.assertEqual((rain, chart), (900, 300))

    def test_a_week_is_an_hour(self):
        self.assertEqual(self.step("week")[0], 3600)

    def test_a_year_follows_the_chart(self):
        rain, chart = self.step("year")
        self.assertEqual(rain, chart)
        self.assertGreater(rain, 3600)

    def test_a_range_of_a_day_is_fifteen_minutes(self):
        self.assertEqual(store.rain_step("range", 0, 86400, 300), 900)
        self.assertEqual(store.rain_step("range", 0, 3 * 86400, 900), 3600)


class OutdoorSensor(unittest.TestCase):
    def cfg(self, text):
        c = configparser.ConfigParser()
        c.read_string(text)
        return c

    def test_marked_in_its_section(self):
        c = self.cfg("[tower1]\ntitle = Porch\noutdoor = yes\n[tower2]\ntitle = Den\n[web]\noutdoor = yes\n")
        self.assertEqual(sensor_config.outdoor(c), {"tower1"})
        self.assertEqual(config.sensor_map(c).outdoor, {"tower1"})

    def test_drawn_with_the_outdoor_readings_not_the_rooms(self):
        with tempfile.TemporaryDirectory() as d:
            db_path = Path(d) / "w.db"
            con = store.open_db(db_path)
            now = time.time()
            con.executemany("INSERT INTO readings (received_utc, sensor_id, type, query, temp_f, humidity_pct) VALUES (?, ?, 'Tower', ?, ?, ?)",
                            [(store.epoch_to_iso(now - 600 - i * 300), sid, f"q{i}{sid}", temp, 50)
                             for i in range(6) for sid, temp in (("t1", 31.0), ("t2", 70.0))])
            con.commit()
            con.close()
            c = self.cfg("[t1]\ntitle = Porch\noutdoor = yes\n[t2]\ntitle = Den\n")
            got = store.history(db_path, config.sensor_map(c), {"period": "today"})
        self.assertEqual([r["name"] for r in got["rooms"]], ["Den"])
        self.assertEqual([r["name"] for r in got["outside"]], ["Porch"])
        self.assertIn(31.0, got["outside"][0]["temp_f"])
        self.assertIn("held", got["outside"][0])

    def test_the_chart_cache_tells_them_apart(self):
        from cc0ac import chart_cache
        a, b = config.SensorNames({"t1": "Porch"}), config.SensorNames({"t1": "Porch"})
        b.outdoor = frozenset({"t1"})
        self.assertNotEqual(chart_cache._key(Path("w"), a, "today", None), chart_cache._key(Path("w"), b, "today", None))

    def test_the_setup_page_writes_it_and_takes_it_away(self):
        text = "[station]\nname = Home\n"
        on = wizard.apply_setup(text, {"sensors": [{"id": "t1", "name": "Porch", "outdoor": True},
                                                   {"id": "t2", "name": "Den", "outdoor": False}]})
        self.assertEqual(sensor_config.outdoor(self.cfg(on)), {"t1"})
        off = wizard.apply_setup(on, {"sensors": [{"id": "t1", "name": "Porch", "outdoor": False},
                                                  {"id": "t2", "name": "Den", "outdoor": False}]})
        self.assertEqual(sensor_config.outdoor(self.cfg(off)), frozenset())

    def test_an_older_page_leaves_it_alone(self):
        on = "[station]\nname = Home\n[t1]\ntitle = Porch\noutdoor = yes\n"
        kept = wizard.apply_setup(on, {"sensors": [{"id": "t1", "name": "Porch"}]})
        self.assertEqual(sensor_config.outdoor(self.cfg(kept)), {"t1"})

    def test_setup_state_says_which(self):
        c = self.cfg("[t1]\ntitle = Porch\noutdoor = yes\n")
        self.assertEqual(wizard.setup_state(c, leases=Path("/nonexistent"))["current"]["sensor_outdoor"], ["t1"])

    def test_the_pages_draw_it(self):
        charts = (HERE / "charts.html").read_text()
        self.assertIn("const outside = d.outside || []", charts)
        self.assertIn("...outside.map(r => r.humidity_pct)", charts)
        setup = (HERE / "setup.html").read_text()
        self.assertIn("data-out=", setup)
        self.assertIn("outdoor: !!r.outdoor", setup)


if __name__ == "__main__":
    unittest.main()
