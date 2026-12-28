"""1.8.0: the namespace (SPEC.md 3.4) and the renderer (3.5)."""

import json
import tempfile
import unittest
from pathlib import Path

import shutil
import subprocess

from cc0ac import names, render, units


def station(folder: Path, sensors: list[dict], **docs) -> Path:
    (folder / "current.json").write_text(json.dumps({
        "title": "Test station", "version": "1.8.0/1", "station": {"latitude": 32.8},
        "units": {"temperature": "f"}, "zambretti": "Fine weather", "advisories": [],
        "sensor_cards": {"1": {"icon": "sky"}}, "sensors": sensors}))
    for name, doc in docs.items():
        (folder / f"{name}.json").write_text(json.dumps(doc))
    return folder


ATLAS = {"sensor_id": "1", "type": "Atlas", "name": "Atlas", "fields": {"temp_f": 50.5, "wind_gust_mph": 12}}
PORCH = {"sensor_id": "2", "type": "tower", "name": "Front Porch!", "fields": {"temp_f": 40.0}}


class Keys(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        self.keys = names.Keys(self.dir / "names.json")

    def test_a_key_is_made_from_the_name(self):
        self.assertEqual(names.key_from("Front Porch!"), "front_porch")
        self.assertEqual(names.key_from("2nd floor"), "s_2nd_floor")
        self.assertEqual(names.key_from("🛋️"), "sensor")

    def test_a_key_is_kept_when_the_sensor_is_renamed(self):
        self.assertEqual(self.keys.key("2", "Front Porch"), "front_porch")
        self.assertEqual(names.Keys(self.dir / "names.json").key("2", "Back yard"), "front_porch")

    def test_a_clash_gets_the_next_number(self):
        self.assertEqual(self.keys.key("1", "Living room"), "living_room")
        self.assertEqual(self.keys.key("2", "Living Room"), "living_room2")
        self.assertEqual(self.keys.key("3", "living room"), "living_room3")

    def test_a_retired_key_is_never_given_again(self):
        self.keys.key("1", "Garage")
        self.keys.retire("1")
        again = names.Keys(self.dir / "names.json")
        self.assertEqual(again.key("9", "Garage"), "garage2")

    def test_a_root_or_document_name_is_never_a_key(self):
        self.assertEqual(self.keys.key("1", "Station"), "station2")
        self.assertEqual(self.keys.key("2", "Forecast"), "forecast2")


class Gather(unittest.TestCase):
    def setUp(self):
        self.dir = station(Path(tempfile.mkdtemp()), [ATLAS, PORCH], air={"aqi": 29, "band": {"name": "Good"}},
                           quakes={"felt": [{"mag": 3.1}, {"mag": 2.6}]})
        self.v = names.gather(self.dir)

    def test_sensor_channels_have_names(self):
        self.assertEqual(self.v["atlas.temperature"], 50.5)
        self.assertEqual(self.v["atlas.gust"], 12)
        self.assertEqual(self.v["front_porch.temperature"], 40.0)
        self.assertEqual(self.v["front_porch.display_name"], "Front Porch!")
        self.assertEqual(self.v["atlas.icon"], "sky")

    def test_station_facts_are_under_station(self):
        self.assertEqual(self.v["station.name"], "Test station")
        self.assertEqual(self.v["station.latitude"], 32.8)
        self.assertEqual(self.v["station.units.temperature"], "f")

    def test_documents_are_under_their_names_and_lists_are_numbered(self):
        self.assertEqual(self.v["air.aqi"], 29)
        self.assertEqual(self.v["air.band.name"], "Good")
        self.assertEqual(self.v["quakes.felt.count"], 2)
        self.assertEqual(self.v["quakes.felt.1.mag"], 2.6)
        self.assertEqual(self.v["advisories.count"], 0)

    def test_where_a_channel_is_stored(self):
        self.assertEqual(names.where("atlas.temperature", self.v), ("readings", "temp_f", "1"))
        self.assertEqual(self.v["database.atlas.temperature.kind"], "temperature")
        self.assertIsNone(names.where("atlas.nothing", self.v))

    def test_every_name_is_well_formed(self):
        self.assertEqual([k for k in self.v if not names.valid(k)], [])

    def test_a_missing_file_is_no_names_not_an_error(self):
        self.assertEqual(names.gather(Path(tempfile.mkdtemp())).get("atlas.temperature"), None)


class Renderer(unittest.TestCase):
    """render.js run by the qjs we carry. The cases are the renderer's contract: the browser
    runs the same file and gave the same HTML for every one (headless Chrome, Dec 28)."""

    def test_every_case(self):
        cases = json.loads((Path(__file__).parent / "render_cases.json").read_text())
        self.assertGreaterEqual(len(cases), 20)
        for case in cases:
            with self.subTest(case["case"]):
                out = render.render(case["input"])
                self.assertEqual(out["html"], case["html"])
                self.assertEqual(out["errors"], case["errors"])

    def test_the_used_names_are_listed_so_the_station_can_gather_them(self):
        out = render.render({"files": {"p": "{{a.b}} {{include q}}", "q": "{{c.d|degrees}}"}, "root": "p"})
        self.assertEqual(out["used"], ["a.b", "c.d"])

    def test_units_are_the_same_table_as_the_station_uses(self):
        run = subprocess.run(render.command() + ["--std", "-I", str(render.RENDER_JS), "-e",
                                                 "print(JSON.stringify(CC0AC.KINDS))"],
                             input='{"root": "x"}', capture_output=True, text=True, encoding="utf-8")
        js = json.loads(run.stdout.strip().splitlines()[-1])
        for kind, choices in units.KINDS.items():
            for choice, (factor, offset, label, places) in choices.items():
                f, o, lab, pl = js[kind][choice]
                self.assertAlmostEqual(f, factor, places=9, msg=f"{kind} {choice}")
                self.assertAlmostEqual(o, offset, places=9, msg=f"{kind} {choice}")
                self.assertEqual((lab, pl), (label, places), f"{kind} {choice}")
        self.assertEqual(set(js), set(units.KINDS))

    def test_a_changed_qjs_is_refused(self):
        bad = Path(tempfile.mkdtemp()) / "qjs.com"
        shutil.copy(render.QJS, bad)
        with open(bad, "ab") as f:
            f.write(b"\0")
        with self.assertRaisesRegex(render.RenderError, "isn't the qjs"):
            render.render({"files": {"p": "x"}, "root": "p"}, qjs=bad)

    def test_the_carried_qjs_is_the_pinned_release(self):
        import hashlib
        self.assertEqual(hashlib.sha256(render.QJS.read_bytes()).hexdigest(), render.QJS_SHA256)


if __name__ == "__main__":
    unittest.main()


# ── Step 3: the dashboard as units and filelets (SPEC 3.7) ─────────────────────────────

import configparser
import threading
import urllib.request
from http.server import ThreadingHTTPServer

from cc0ac import display, publish, web

HELD = {**PORCH, "battery_low": None, "updated": "2026-12-28T20:00:00Z",
        "fields": {"temp_f": 40.0, "humidity_pct": 99, "battery": "low", "signal": 3},
        "reception": {"hub": {"heard": 12, "expected": 12, "percent": 100, "window_s": 3600, "every_s": 300.0},
                      "radio": {"heard": 200, "expected": 343, "percent": 58, "snr_db": 21.4,
                                "window_s": 3600, "every_s": 10.5}},
        "suspect": {"humidity_pct": {"why": "jumped 40% in a minute", "since": "2026-12-28T19:00:00Z"}}}
GAUGE = {"sensor_id": "3", "type": "rain", "name": "Gauge <2>", "updated": "2026-12-28T19:00:00Z",
         "fields": {"rain_day_in": 0.0}}


class GatherForCards(unittest.TestCase):
    def setUp(self):
        self.v = names.gather(station(Path(tempfile.mkdtemp()), [ATLAS, HELD, GAUGE]))

    def test_the_sensors_are_listed_outdoor_and_indoor_in_display_order(self):
        v = self.v
        self.assertEqual([v[f"sensors.all.{i}"] for i in range(v["sensors.all.count"])], ["atlas", "front_porch", "gauge_2"])
        self.assertEqual((v["sensors.outdoor.count"], v["sensors.outdoor.0"]), (1, "atlas"))
        self.assertEqual([v["sensors.indoor.0"], v["sensors.indoor.1"]], ["front_porch", "gauge_2"])

    def test_receivers_held_values_and_the_sensor_id(self):
        v = self.v
        self.assertEqual(v["front_porch.sensor_id"], "2")
        self.assertEqual(v["front_porch.receivers.count"], 2)
        radio = [i for i in range(2) if v[f"front_porch.receivers.{i}.who"] == "radio"][0]
        self.assertEqual((v[f"front_porch.receivers.{radio}.percent"], v[f"front_porch.receivers.{radio}.snr_db"]), (58, 21.4))
        self.assertEqual(v["front_porch.held.humidity.why"], "jumped 40% in a minute")

    def test_sensors_is_never_a_sensor_key(self):
        self.assertIn("sensors", names.RESERVED)


class RoomsPane(unittest.TestCase):
    """The shipped rooms pane, rendered by qjs: the markup weather.html's sensorCard draws
    (the screenshot comparison is in the step-3 commit's message; these hold its parts)."""

    @classmethod
    def setUpClass(cls):
        values = names.gather(station(Path(tempfile.mkdtemp()), [ATLAS, HELD, GAUGE]))
        mp = display.load()
        cls.out = render.render({"files": mp["files"], "units": mp["units"], "root": "pane_rooms",
                                 "surface": "dashboard", "values": values,
                                 "now": 1798489200000})   # 2026-12-28T20:20:00Z

    def test_no_errors_and_one_card_per_indoor_sensor(self):
        self.assertEqual(self.out["errors"], [])
        self.assertEqual(self.out["html"].count('<div class="card">'), 2)
        self.assertNotIn("Atlas", self.out["html"])

    def test_a_temperature_card(self):
        html = self.out["html"]
        self.assertIn('<a class="to-chart" href="charts.html?chart=indoor&amp;sensor=2" title="Chart">Front Porch!</a>', html)
        self.assertIn('<span class="stale" data-age="2026-12-28T20:00:00Z"', html)   # 20 min, stale past 10
        self.assertIn("20 min ago</span>", html)
        self.assertIn("°<small>F</small>", html)
        self.assertIn('<span>💧 Humidity</span>', html)
        self.assertNotIn("Dew point", html)        # no value, no row

    def test_the_foot_says_what_was_held_and_how_it_was_heard(self):
        html = self.out["html"]
        self.assertIn("⚠ humidity not believed: jumped 40% in a minute</div>", html)
        self.assertIn('<span class="low">🪫 battery low</span>', html)
        # The radio before the hub; the radio's weak hour marked; the hub's bars once.
        self.assertLess(html.index("📡 radio 58% · 21 dB"), html.index("📡 hub 100% · 3/4"))
        self.assertIn('class="low">📡 radio 58%', html)

    def test_a_rain_only_gauge_gets_the_rain_card(self):
        html = self.out["html"]
        self.assertIn('href="charts.html?chart=rain&amp;sensor=3" title="Chart">Gauge &lt;2&gt;</a>', html)
        self.assertIn('<span class="icon">☔</span>', html)
        self.assertNotIn("Last hour", html)       # no hourly value

    def test_a_missing_icon_draws_no_icon(self):
        self.assertNotIn('<span class="icon"></span>', self.out["html"])


class DisplayMap(unittest.TestCase):
    def test_the_owner_adds_and_replaces(self):
        own = Path(tempfile.mkdtemp())
        (own / "display").mkdir()
        (own / "display" / "rain_card.html").write_text("mine\n")
        (own / "display" / "kind.reading.html").write_text("{{@value}}")
        (own / "display" / "extra.ini").write_text("[pane_rooms]\nkind = group\ntitle = Rooms\n")
        mp = display.load(own)
        self.assertEqual(mp["files"]["rain_card"], "mine")
        self.assertEqual(mp["files"]["kind:reading"], "{{@value}}")
        self.assertEqual(mp["units"]["pane_rooms"]["title"], "Rooms")
        self.assertIn("temperature_card", mp["files"])   # the shipped ones stay

    def test_the_station_serves_both_scripts_also_from_outside(self):
        root = Path(tempfile.mkdtemp())
        station(root, [ATLAS])
        httpd = ThreadingHTTPServer(("127.0.0.1", 0), web._make_web_handler(root, root / "none.db", {}))
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        try:
            for path, var in (("/display.js", "CC0AC_DISPLAY"), ("/values.js", "CC0AC_VALUES"), ("/render.js", "CC0AC")):
                with urllib.request.urlopen(f"http://127.0.0.1:{httpd.server_port}{path}", timeout=10) as r:
                    self.assertIn(var, r.read().decode())
                self.assertIn(path, web.OUTSIDE_PATHS)
        finally:
            httpd.shutdown()
            httpd.server_close()

    def test_a_published_copy_carries_them(self):
        d = Path(tempfile.mkdtemp())
        station(d, [ATLAS])
        cfg = configparser.ConfigParser()
        cfg.read_string(f"[device]\nwrite_path = {d}\n[station]\nname = Test\n")
        made = {f.name for f in publish.compose(cfg, d, d / "published", "dashboard")}
        self.assertTrue({"render.js", "display.js", "values.js"} <= made)
        self.assertIn('"atlas.temperature":50.5', (d / "published" / "values.js").read_text())
