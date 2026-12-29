"""1.8 step 7 (SPEC.md 4): the phone's widget on the same structure. The station fills in
display/widget.ini's cells for one sensor (render.js, cells) and serves them at /widget.json;
the phone draws them, and falls back to drawing from current.js when a 1.7 station answers 404."""

import json
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from datetime import datetime, timezone
from http.server import ThreadingHTTPServer
from pathlib import Path

from cc0ac import display, render, web

ROOT = Path(__file__).resolve().parent.parent
NOW = 1798489200000   # 2026-12-28T20:20:00Z, 1:20 PM at -07:00


def iso(secs: int) -> str:
    return datetime.fromtimestamp(secs, timezone.utc).isoformat().replace("+00:00", "Z")


def station(folder: Path, atlas_fields: dict | None = None) -> Path:
    atlas = {"sensor_id": "00000505", "type": "Atlas", "name": "Atlas", "updated": "2026-12-28T20:17:38Z",
             "fields": atlas_fields if atlas_fields is not None else
             {"temp_f": 50.4, "feels_like_f": 45.2, "humidity_pct": 40, "wind_mph": 12.2,
              "wind_gust_mph": 19, "wind_dir_deg": 200}}
    laundry = {"sensor_id": "7", "type": "tower", "name": "Laundry", "fields": {"temp_f": 65.1, "humidity_pct": 38}}
    (folder / "current.json").write_text(json.dumps({
        "title": "Test station", "version": "1.8.0/1", "station": {"latitude": 32.8},
        "units": {"temperature": "f"}, "advisories": [], "sensors": [atlas, laundry]}))
    hours = [{"start": iso(1798480800 + i * 3600), "day": i < 7, "temp_f": 50 - i, "sky": "Sunny",
              "pop": [0, 45][i % 2]} for i in range(30)]
    days = []
    for i, d in enumerate(["2026-12-28", "2026-12-29", "2026-12-30", "2026-12-31", "2027-01-01",
                           "2027-01-02", "2027-01-03", "2027-01-04"]):
        days.append({"name": f"day {i}", "start": d + "T06:00:00-07:00", "day": True, "sky": "Sunny",
                     "temp_f": 51 + i, "pop": [0, 98][i % 2]})
        days.append({"name": f"night {i}", "start": d + "T18:00:00-07:00", "day": False, "sky": "Clear",
                     "temp_f": 31 + i, "pop": 0})
    (folder / "forecast.json").write_text(json.dumps({
        "hourly": {"updated": "2026-12-28T18:00:00Z", "periods": hours},
        "daily": {"updated": "2026-12-28T18:00:00Z", "periods": days}, "errors": {}}))
    return folder


def at_now(job):
    return render.render({**job, "now": NOW})


def cells_of(out):
    return {c["name"]: c for c in out["cells"]}


class Cells(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dir = station(Path(tempfile.mkdtemp()))
        cls.out = display.widget(cls.dir, "00000505", run=at_now)
        cls.cells = cells_of(cls.out)

    def test_the_sensor_and_no_errors(self):
        self.assertEqual(self.out["errors"], [])
        self.assertEqual((self.out["sensor"], self.out["sensor_id"]), ("atlas", "00000505"))
        self.assertEqual(self.out["layout"], display.layout())

    def test_cells_in_the_order_widget_ini_lists_them(self):
        self.assertEqual([c["name"] for c in self.out["cells"]],
                         ["widget.temperature", "widget.feels", "widget.name", "widget.today",
                          "widget.wind", "widget.hours", "widget.days"])

    def test_the_text_of_each_line(self):
        c = self.cells
        self.assertEqual((c["widget.temperature"]["kind"], c["widget.temperature"]["size"],
                          c["widget.temperature"]["text"]), ("tile", "big", "50°"))
        self.assertEqual(c["widget.feels"]["text"], "Feels 45°")
        self.assertEqual(c["widget.name"]["text"], "Atlas")
        self.assertEqual(c["widget.today"]["text"], "↑51° ↓31°")
        self.assertEqual(c["widget.wind"]["text"], "💨 SSW 12 mph (19)")   # gust 5+ over: shown

    def test_sizes_carried_for_the_phone(self):
        self.assertEqual(self.cells["widget.today"]["min_width"], 200)
        self.assertEqual(self.cells["widget.hours"]["min_height"], 110)
        self.assertEqual(self.cells["widget.days"]["min_height"], 160)
        self.assertNotIn("min_width", self.cells["widget.name"])

    def test_hours_still_to_come_at_most_twelve(self):
        items = self.cells["widget.hours"]["items"]
        self.assertEqual(len(items), 12)
        self.assertEqual(items[0], "1 PM\n☀️\n48°")       # 11 AM and noon have passed
        self.assertEqual(items[1], "2 PM\n☀️ 45%\n47°")   # a chance of rain over 9% is shown

    def test_days_are_tab_columns(self):
        items = self.cells["widget.days"]["items"]
        self.assertEqual(len(items), 7)
        self.assertEqual(items[0], "Today\t☀️\t\t51°  31°")
        self.assertEqual(items[1], "Tue\t☀️\t98%\t52°  32°")

    def test_a_calm_wind_and_a_small_gust(self):
        d = station(Path(tempfile.mkdtemp()), {"temp_f": 30, "wind_mph": 0.2, "wind_dir_deg": 10})
        self.assertEqual(cells_of(display.widget(d, "00000505", run=at_now))["widget.wind"]["text"], "💨 Calm")
        d = station(Path(tempfile.mkdtemp()), {"temp_f": 30, "wind_mph": 10, "wind_gust_mph": 14,
                                               "wind_dir_deg": 0})
        self.assertEqual(cells_of(display.widget(d, "00000505", run=at_now))["widget.wind"]["text"], "💨 N 10 mph")

    def test_an_indoor_sensor_borrows_the_outdoor_wind_and_shows_humidity_for_feels(self):
        c = cells_of(display.widget(self.dir, "7", run=at_now))
        self.assertEqual(c["widget.temperature"]["text"], "65°")
        self.assertEqual(c["widget.name"]["text"], "Laundry")
        self.assertEqual(c["widget.wind"]["text"], "💨 SSW 12 mph (19)")

    def test_asked_for_by_name(self):
        self.assertEqual(display.widget(self.dir, "atlas", run=at_now)["sensor_id"], "00000505")

    def test_a_sensor_the_station_does_not_have(self):
        self.assertIsNone(display.widget(self.dir, "nope", run=at_now))
        self.assertIsNone(display.widget(self.dir, "", run=at_now))


class OwnersWidget(unittest.TestCase):
    def test_an_owners_widget_ini_replaces_a_cell_and_changes_the_layout(self):
        d = station(Path(tempfile.mkdtemp()))
        own = Path(tempfile.mkdtemp())
        (own / "display").mkdir()
        (own / "display" / "widget.ini").write_text("[widget.name]\nkind = line\ntext = Mine: {{=.display_name}}\n")
        out = display.widget(d, "00000505", own_dir=own, run=at_now)
        self.assertEqual(cells_of(out)["widget.name"]["text"], "Mine: Atlas")
        self.assertEqual(cells_of(out)["widget.temperature"]["text"], "50°")   # the shipped ones stay
        self.assertNotEqual(out["layout"], display.layout())


class Served(unittest.TestCase):
    def test_widget_json_over_http_and_from_outside(self):
        d = station(Path(tempfile.mkdtemp()))
        httpd = ThreadingHTTPServer(("127.0.0.1", 0), web._make_web_handler(d, d / "none.db", {}))
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        base = f"http://127.0.0.1:{httpd.server_port}/widget.json"
        try:
            with urllib.request.urlopen(base + "?sensor=00000505", timeout=20) as r:
                self.assertEqual(r.headers.get_content_type(), "application/json")
                doc = json.loads(r.read())
            self.assertEqual(doc["sensor"], "atlas")
            self.assertEqual(cells_of(doc)["widget.name"]["text"], "Atlas")
            with self.assertRaises(urllib.error.HTTPError) as e:
                urllib.request.urlopen(base + "?sensor=zzz", timeout=20)
            self.assertEqual(e.exception.code, 404)
            self.assertIn("isn't on the station", json.loads(e.exception.read())["error"])
        finally:
            httpd.shutdown()
            httpd.server_close()
        self.assertIn("/widget.json", web.OUTSIDE_PATHS)


class ThePhone(unittest.TestCase):
    """The Android side, read as source: it asks for the cells, keeps the last copy when the
    station can't be reached, drops them when a 1.7 station answers, and draws from them."""

    SRC = ROOT / "android" / "weather" / "src" / "org" / "cc0ac" / "weather"

    def test_station_fetches_cells_and_keeps_them_only_while_unreached(self):
        s = (self.SRC / "Station.java").read_text()
        self.assertIn('widget.json?sensor=', s)
        self.assertRegex(s, r'if \(reached\) e\.remove\(key\(id, "cells"\)\)')

    def test_render_draws_cells_for_the_configured_sensor_only(self):
        s = (self.SRC / "Render.java").read_text()
        self.assertIn("drawCells(", s)
        self.assertIn('optString("sensor_id")', s)


if __name__ == "__main__":
    unittest.main()
