"""1.7.19: on a snowy day the outdoor card shows outside guesses at today's snow under the
rain, and anything you measured yourself, marked as yours (Akien 2026-12-22, the unheated
gauge under 1.25 in of snow: "any end user provided measurements could have places on that
page... and we would just mark them as user provided")."""
import configparser
import json
import sqlite3
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from datetime import date, datetime
from http.server import ThreadingHTTPServer
from pathlib import Path

from cc0ac import forecast_check, measured, snow, web

HERE = Path(__file__).resolve().parent.parent
PAGE = (HERE / "weather.html").read_text(encoding="utf-8")


def metar(report, precip=None, wx=""):
    return {"reportTime": report, "precip": precip, "wxString": wx,
            "obsTime": datetime.fromisoformat(report.replace("Z", "+00:00")).timestamp()}


# KSVC, 2026-12-22, as the Aviation Weather Center gave it (minutes :15/:35 between the hourly ones).
KSVC = [metar("2026-12-22T07:00:00.000Z", 0.05, "-RA"),          # last night's hour: before midnight MST
        metar("2026-12-22T13:00:00.000Z", None, "-RA"),
        metar("2026-12-22T13:15:00.000Z", 0.02, "-RA"),
        metar("2026-12-22T13:35:00.000Z", 0.06, "-SN"),
        metar("2026-12-22T14:00:00.000Z", 0.07, "-SN"),
        metar("2026-12-22T14:35:00.000Z", None, "-SN"),
        metar("2026-12-22T15:00:00.000Z", 0.01, "-SN"),
        metar("2026-12-22T15:15:00.000Z", 0.02, "-RA")]
MIDNIGHT_MST = datetime.fromisoformat("2026-12-22T07:00:00+00:00").timestamp()


class AirportWater(unittest.TestCase):
    def test_reports_between_hours_are_not_added_to_the_hourly_one(self):
        got = snow.airport_water(KSVC, MIDNIGHT_MST)
        # 0.07 + 0.01 from the hourly reports, + 0.02 so far in the hour under way: never 0.02+0.06+0.07...
        self.assertEqual(got["water_in"], 0.10)
        self.assertTrue(got["snowed"])

    def test_the_hour_before_midnight_is_yesterdays(self):
        self.assertEqual(snow.airport_water(KSVC[:1], MIDNIGHT_MST)["water_in"], 0.0)

    def test_the_morning_matches_the_airports_own_three_hours(self):
        # KSVC's 15:00 report carried 0.08 for the three hours: the hourly ones must sum to it.
        self.assertEqual(snow.airport_water(KSVC[:7], MIDNIGHT_MST)["water_in"], 0.08)


class ForecastSnow(unittest.TestCase):
    def test_todays_snowfall_from_the_grid_counts_only_todays_hours(self):
        day = date(2026, 12, 22)
        start = datetime.fromtimestamp(forecast_check._local(day, 6)).astimezone().isoformat()
        late = datetime.fromtimestamp(forecast_check._local(day, 30)).astimezone().isoformat()
        props = {"snowfallAmount": {"uom": "wmoUnit:mm", "values": [
            {"validTime": f"{start}/PT6H", "value": 25.4},       # 1 in this morning
            {"validTime": f"{late}/PT6H", "value": 50.8}]}}       # 2 in tomorrow
        self.assertEqual(snow.forecast_today(props, day), 1.0)
        self.assertIsNone(snow.forecast_today({}, day))


class Measurements(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = home = Path(self.tmp.name)
        cfg = configparser.ConfigParser()
        cfg.read_dict({"device": {"write_path": str(home)}})
        (home / "config.ini").write_text("[station]\nname = Test\n")
        sqlite3.connect(home / "w.db").close()      # a station that has recorded: the recorder made it
        handler = web._make_web_handler(home, home / "w.db", {}, config_path=home / "config.ini", cfg=cfg, mcp=False)
        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        self.base = f"http://127.0.0.1:{self.httpd.server_port}"

    def tearDown(self):
        self.httpd.shutdown()
        self.httpd.server_close()
        self.tmp.cleanup()

    def post(self, ask, header=True):
        req = urllib.request.Request(self.base + "/measured.cgi", data=json.dumps(ask).encode(), method="POST",
                                     headers={"X-CC0AC-Config": "save"} if header else {})
        try:
            with urllib.request.urlopen(req, timeout=10) as r:
                return r.status
        except urllib.error.HTTPError as e:
            return e.code

    def page_copy(self):
        with urllib.request.urlopen(self.base + "/measured.js", timeout=10) as r:
            text = r.read().decode()
        return json.loads(text.split("=", 1)[1].rstrip().rstrip(";"))

    def test_an_inch_and_a_quarter_is_kept_and_reaches_the_page(self):
        when = time.time() - 600
        self.assertEqual(self.post({"kind": "snowfall", "value_in": 1.25, "time": when}, header=False), 403,
                         "a form on another site can't")
        self.assertEqual(self.post({"kind": "snowfall", "value_in": 1.25, "time": when, "note": "white board"}), 200)
        entries = self.page_copy()["entries"]
        self.assertEqual([(e["kind"], e["value_in"], e["by"]) for e in entries], [("snowfall", 1.25, "hand")])
        self.assertEqual(self.post({"remove": entries[0]["id"]}), 200)
        self.assertEqual(self.page_copy()["entries"], [])

    def test_nonsense_is_refused(self):
        now = time.time()
        for ask in ({"kind": "snowfall", "value_in": -1}, {"kind": "snowfall", "value_in": 900},
                    {"kind": "sleet", "value_in": 1}, {"kind": "rain", "value_in": "lots"},
                    {"kind": "rain", "value_in": 0.5, "time": now + 86400},
                    {"kind": "rain", "value_in": 0.5, "time": now - 30 * 86400}, [1, 2]):
            self.assertEqual(self.post(ask), 400, ask)

    def test_the_rest_of_the_world_reads_it_but_never_writes_it(self):
        self.assertIn("/measured.js", web.OUTSIDE_PATHS)
        self.assertNotIn("/measured.cgi", web.OUTSIDE_PATHS)


class Page(unittest.TestCase):
    def test_the_outdoor_card_has_the_rows(self):
        for name in ("snow_forecast:", "airport_water:", "measured:"):
            self.assertIn(name, PAGE)
        self.assertIn("by-hand", PAGE, "what you measured is marked as yours")
        import re
        from cc0ac import config
        page_rows = re.findall(r"^  (\w+):\s", PAGE[PAGE.index("const OUTDOOR_ROWS = {"):PAGE.index("const SENSOR_ROWS")], re.M)
        self.assertEqual(tuple(page_rows), config.CARD_ROWS["outdoor_rows"], "[outdoor_rows] knows every row's name")

    def test_the_form_posts_to_the_station_and_shows_only_at_home(self):
        self.assertIn("'/measured.cgi'", PAGE)
        self.assertIn("'X-CC0AC-Config': 'save'", PAGE)
        self.assertIn('document.body.classList.add("local")', PAGE)
        self.assertIn("loadScript('measured', 'measured.js'", PAGE)

    def test_snow_follows_the_rain_choice(self):
        js = (HERE / "units.js").read_text()
        self.assertIn('snow: { in: [1, 0, " in", 2], mm: [2.54, 0, " cm", 1] }', js)
        self.assertIn('snow: "rain"', js)


if __name__ == "__main__":
    unittest.main()
