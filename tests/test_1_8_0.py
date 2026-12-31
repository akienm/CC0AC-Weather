"""1.8.0: the namespace (SPEC.md 3.4) and the renderer (3.5)."""

import json
import os
import re
import time
from datetime import datetime, timezone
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

    def test_the_wranglers_facts_are_under_wrangler(self):
        self.assertEqual(self.v["wrangler.name"], "Test station")
        self.assertEqual(self.v["wrangler.latitude"], 32.8)
        self.assertEqual(self.v["wrangler.units.temperature"], "f")

    def test_documents_are_under_their_names_and_lists_are_numbered(self):
        self.assertEqual(self.v["air.aqi"], 29)
        self.assertEqual(self.v["air.band.name"], "Good")
        self.assertEqual(self.v["quakes.felt.count"], 2)
        self.assertEqual(self.v["quakes.felt.1.mag"], 2.6)
        self.assertEqual(self.v["advisories.count"], 0)

    def test_where_a_channel_is_stored(self):
        self.assertEqual(names.where("atlas.temperature", self.v), ("readings", "temp_f", "1"))
        self.assertEqual(self.v["atlas.temperature.kind"], "temperature")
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



class ClimatePane(unittest.TestCase):
    """Records & normals: the station's own sensor's records against NOAA's normals, drawn as
    weather.html's climateCard draws them (screenshots and markup compared: the step-3 commit)."""

    @staticmethod
    def sensor(**kw):
        rec = lambda v, d: {"value": v, "day": d}
        s = {"id": "00000505", "name": "Atlas", "high": 50.4, "low": 22.8, "month_rain": 1.43,
             "year_rain": 19.84, "year_rain_since": None, "year_rain_normal": 16.9, "since": "2021-03-22",
             "records": {
                 "month": {"hottest": rec(65.3, "2026-12-20"), "coldest": rec(8.9, "2026-12-24")},
                 "year": {"hottest": rec(102.0, "2026-06-23"), "coldest": rec(8.9, "2026-12-24")},
                 "all": {"hottest": rec(105.0, "2022-06-08"), "coldest": rec(8.0, "2025-01-21"),
                         "highest_gust": rec(246.0, "2022-04-22"), "wettest_day": rec(2.5, "2021-11-01"),
                         "highest_pressure": rec(30.71, "2026-10-16"), "lowest_pressure": rec(29.63, "2024-01-07")}},
             "heating": {"month": 716.3, "season": 1448.15, "season_from": "2026-07-01"},
             "cooling": {"month": 0.0, "season": 0, "season_from": "2026-01-01"},
             "et0": {"today": 0.05, "month": 1.53}}
        s.update(kw)
        return s

    NORMAL = {"high": 53.7, "low": 30.9, "rain_mtd": 1.13, "source": "NOAA 1991-2020 normals",
              "station": "FORT BAYARD, NM US", "miles": 6.9}

    @staticmethod
    def draw(sensors, normal=NORMAL, units=None):
        folder = Path(tempfile.mkdtemp())
        doc = {"today": "2026-12-28", "sensors": sensors}
        if normal is not None:
            doc["normal"] = normal
        station(folder, [ATLAS], climate=doc)
        values = names.gather(folder)
        for k, v in (units or {}).items():
            values["wrangler.units." + k] = v
        mp = display.load()
        return render.render({"files": mp["files"], "units": mp["units"], "root": "pane_climate",
                              "surface": "dashboard", "values": names.as_database(values)})

    def rows(self, html):
        return [re.sub(r"<[^>]+>", "", r).strip() for r in re.findall(r'<div class="row">(.*?)</div>', html)]

    def test_the_card(self):
        out = self.draw([self.sensor()])
        self.assertEqual(out["errors"], [])
        rows = self.rows(out["html"])
        self.assertIn("📊 Records &amp; normals · Atlas", out["html"])
        self.assertIn("🔺 High today50.4° · normal 54° (-3)", rows)
        self.assertIn('<span class="below">(-3)</span>', out["html"])
        self.assertIn("☔ Rain this month1.43 · normal 1.13 in (+0.30)", rows)
        self.assertIn("☔ Rain this year19.84 · normal 16.90 in (+2.94)", rows)
        self.assertIn("♨️ Heating degree days716 this month", rows)
        self.assertTrue(any(r.startswith("♨️ Heating season1448 since ") for r in rows), rows)
        self.assertFalse(any("Cooling" in r for r in rows), "a season with none yet is left off")
        self.assertIn("💧 ET0 today0.05 in", rows)
        self.assertIn("⏲️ Pressure range29.63 – 30.71 inHg", rows)
        self.assertTrue(any(r.startswith("🌬️ Highest gust246 mph") for r in rows), rows)
        # Dates: the station writes them its own way (qjs: 03/22/2021), the page the viewer's (SPEC 3.5, step 4).
        self.assertRegex(out["html"], r"records since (Mar 22, 2021|03/22/2021) · NOAA 1991-2020 normals, FORT BAYARD, NM US \(6\.9 mi\)")

    def test_the_hottest_and_coldest_leave_out_a_repeat(self):
        rows = self.rows(self.draw([self.sensor()])["html"])
        hot = [r for r in rows if r.startswith(("🔥", "🧊"))]
        self.assertEqual([r.split("°")[0] for r in hot],
                         ["🔥 Hottest this month65.3", "🔥 Hottest this year102.0", "🔥 Hottest ever105.0",
                          "🧊 Coldest this month8.9", "🧊 Coldest ever8.0"])   # this year's coldest is this month's
        # The same cold on another day is another record.
        s = self.sensor()
        s["records"]["year"]["coldest"] = {"value": 8.9, "day": "2026-01-14"}
        rows = self.rows(self.draw([s])["html"])
        self.assertEqual(len([r for r in rows if r.startswith("🧊")]), 3, rows)

    def test_the_station_own_sensor_over_internet_weather(self):
        net = self.sensor(id="open_meteo", name="Internet", high=99)
        out = self.draw([net, self.sensor()])
        self.assertIn("· Atlas", out["html"])
        self.assertNotIn("Internet", out["html"])
        out = self.draw([self.sensor(id="nws_KSVC", name="NWS"), self.sensor()])
        self.assertIn("· Atlas", out["html"])
        # Only internet weather: it is shown.
        out = self.draw([self.sensor(id="nws_KSVC", name="NWS <KSVC>")])
        self.assertIn("· NWS &lt;KSVC&gt;", out["html"])
        self.assertEqual(self.draw([])["html"].strip(), "")

    def test_no_normals_and_a_young_station(self):
        s = self.sensor(year_rain_normal=None, year_rain_since="2026-03-04")
        del s["since"], s["records"]["all"]["highest_gust"], s["et0"]["today"]
        out = self.draw([s], normal=None)
        rows = self.rows(out["html"])
        self.assertIn("🔺 High today50.4°", rows)
        self.assertIn("☔ Rain this month1.43 in", rows)          # no normal: the unit comes with it
        self.assertTrue(any(r.startswith("☔ Rain this year since ") and r.endswith("19.84 in") for r in rows), rows)
        self.assertFalse(any("gust" in r or "ET0 today" in r for r in rows), rows)
        self.assertIn("records since —</div>", out["html"])

    def test_metric(self):
        out = self.draw([self.sensor()], units={"temperature": "c", "rain": "mm", "pressure": "hpa", "distance": "km", "wind": "kmh"})
        rows = self.rows(out["html"])
        self.assertIn("🔺 High today10.2° · normal 12° (-2)", rows)
        self.assertIn("☔ Rain this month36.3 · normal 28.7 mm (+7.6)", rows)
        self.assertIn("♨️ Heating degree days398 this month", rows)
        self.assertIn("⏲️ Pressure range1003.4 – 1040.0 hPa", rows)
        self.assertIn("(11.1 km)", out["html"])



class AirPane(unittest.TestCase):
    """Air quality: Open-Meteo's AQI and pollutants, the days' highest, and the pollen forecast,
    drawn as weather.html's airCard draws them (screenshots and markup compared: the step-3 commit)."""

    NOW = 1798489200000     # 2026-12-28T20:20:00Z

    @staticmethod
    def air(**kw):
        band = lambda n, c: {"name": n, "colour": c}
        a = {"source": "Open-Meteo (CAMS model)", "errors": {}, "aqi": 29, "band": band("Good", "#00e400"),
             "main_pollutant": "Ozone", "uv_index": 3.74, "pollen": [],
             "pollutants": {"pm2_5": {"value": 4.64, "unit": "μg/m³"}, "ozone": {"value": 99.0, "unit": "μg/m³"}},
             "days": [{"day": "2026-12-28", "max_aqi": 44, "band": band("Good", "#00e400")},
                      {"day": "2026-12-31", "max_aqi": 151.6, "band": band("Unhealthy", "#ff0000")}],
             "updated": "2026-12-28T19:37:27+00:00"}
        a.update(kw)
        return a

    def draw(self, air):
        folder = Path(tempfile.mkdtemp())
        station(folder, [ATLAS], air=air)
        mp = display.load()
        return render.render({"files": mp["files"], "units": mp["units"], "root": "pane_air",
                              "surface": "dashboard", "values": names.database(folder), "now": self.NOW})

    def rows(self, html):
        return [re.sub(r"<[^>]+>", "", r).strip() for r in re.findall(r'<div class="row">(.*?)</div>', html, re.S)]

    def test_the_card(self):
        out = self.draw(self.air())
        self.assertEqual(out["errors"], [])
        rows = self.rows(out["html"])
        self.assertEqual(rows[:3], ["US AQI● 29 Good", "Mostly fromOzone", "📈 Highest today● 44 Good"])
        self.assertEqual(rows[3], "📈 Highest Thursday● 152 Unhealthy")
        self.assertIn('<span style="color:#ff0000">●</span> 152', out["html"])
        self.assertIn("PM2.54.6 µg/m³", rows)
        self.assertIn("Ozone99 µg/m³", rows)
        self.assertIn("☀️ UV index3.7", rows)
        self.assertFalse(any(r.startswith("PM10") for r in rows))
        self.assertIn("issued 43 min ago", out["html"])
        self.assertIn("Open-Meteo (CAMS model) · an estimate for this spot, not a monitor</div>", out["html"])
        self.assertIn("charts.html?chart=pollen#year", out["html"])

    def test_no_reading_yet_no_card_and_a_failed_fetch(self):
        self.assertEqual(self.draw({"source": "x", "errors": {"air": "boom"}})["html"].strip(), "")
        out = self.draw(self.air(errors={"air": 'timed out "<x>"'}, aqi=None, main_pollutant=None, uv_index=None))
        self.assertIn('title="timed out &quot;&lt;x&gt;&quot;"', out["html"])
        self.assertIn("· last fetch failed", out["html"])
        rows = self.rows(out["html"])
        self.assertFalse(any(r.startswith(("US AQI", "Mostly", "☀️")) for r in rows), rows)
        # UV without an AQI still shows; a day with no reading has no "highest" row.
        days = [{"day": "2026-12-28", "max_aqi": None}, {"day": "2026-12-29", "max_aqi": 40}]
        rows = self.rows(self.draw(self.air(aqi=None, uv_index=0, days=days))["html"])
        self.assertIn("☀️ UV index0", rows)
        peaks = [r for r in rows if r.startswith("📈")]
        self.assertEqual(len(peaks), 1, rows)
        self.assertTrue(peaks[0].endswith("● 40"), rows)

    def test_pollen_from_the_air_service(self):
        rows = self.rows(self.draw(self.air(pollen=[{"name": "Grass & weeds", "value": 12.6, "unit": "grains/m³"}]))["html"])
        self.assertIn("🌼 Grass &amp; weeds pollen13 grains/m³", rows)

    def test_the_pollen_forecast(self):
        day = lambda d, i, types, lv=None: {"day": d, "index": i, "level": lv, "types": [{"name": n} for n in types]}
        low = {"name": "Low-medium", "colour": "#c8d22d"}
        fc = {"source": "pollen.com", "scale": 12, "updated": "2026-12-28T18:20:00+00:00",
              "days": [day("2026-12-27", 9, ["Old"], low), day("2026-12-28", 4.44, ["Juniper"], low),
                       day("2026-12-29", 4.6, ["Juniper"], low)]}
        fc["days"][1]["types"][0]["level"] = {"name": "High"}       # only Google's scale names it
        out = self.draw(self.air(pollen_forecast=fc))
        rows = self.rows(out["html"])
        # Yesterday is gone; the plants once, as the days agree.
        self.assertEqual([r for r in rows if r.startswith(("🌼", "🌿"))],
                         ["🌼 Pollen today● 4.4 of 12 Low-medium", "🌼 Pollen tomorrow● 4.6 of 12 Low-medium",
                          "🌿 Pollen fromJuniper"])
        self.assertIn("· pollen: pollen.com</div>", out["html"])
        # Google's scale of 5 names each plant's level; days that differ each name theirs.
        fc = {"source": "Google Pollen", "scale": 5, "updated": "2026-12-28T18:20:00+00:00",
              "days": [{"day": "2026-12-28", "index": 2, "types": [{"name": "Juniper", "level": {"name": "Moderate"}}]},
                       {"day": "2026-12-29", "index": None, "types": [{"name": "Elm"}]}]}
        out = self.draw(self.air(pollen_forecast=fc, errors={"pollen": "down"}))
        rows = self.rows(out["html"])
        self.assertEqual([r for r in rows if r.startswith(("🌼", "🌿"))],
                         ["🌼 Pollen today● 2 of 5issued 2 h ago · last fetch failed",   # main has no space either
                          "🌿 Today fromJuniper moderate", "🌿 Tomorrow fromElm"])



class QuakesPane(unittest.TestCase):
    """Earthquakes: the week's list and map around the station, and the line at the top for one
    likely felt today, drawn as weather.html's quakeCard and quakeLine draw them."""

    NOW = 1798489200000     # 2026-12-28T20:20:00Z

    @staticmethod
    def quake(i, **kw):
        q = {"id": f"us{i}", "mag": 3.04, "mi": 12.3, "bearing": 90, "dir": "E", "depth_km": 8.0,
             "t": 1798489200 - 3600 * (i + 1), "place": "Dublin & <Pleasanton>", "url": f"https://usgs.test/?a=1&b={i}",
             "mmi": 1.5}
        q.update(kw)
        return q

    def draw(self, root, quakes, units=None):
        folder = Path(tempfile.mkdtemp())
        station(folder, [ATLAS], quakes=quakes)
        values = names.gather(folder)
        if units:
            values["wrangler.units.distance"] = units
        mp = display.load()
        return render.render({"files": mp["files"], "units": mp["units"], "root": root,
                              "surface": "dashboard", "values": names.as_database(values), "now": self.NOW})

    def doc(self, week, felt=(), **kw):
        d = {"source": "USGS", "miles": 100.0, "min_magnitude": 2.5, "felt_mmi": 2.5, "errors": {},
             "updated": "2026-12-28T20:15:00+00:00", "week": list(week), "felt": list(felt)}
        d.update(kw)
        return d

    def test_the_card(self):
        week = [self.quake(0, mmi=2.6, depth_km=3.0, mi=150), self.quake(1, mag=4.96)]
        out = self.draw("pane_quakes", self.doc(week))
        self.assertEqual(out["errors"], [])
        html = out["html"]
        items = re.findall(r"<li>(.*?)</li>", html, re.S)
        self.assertEqual(len(items), 2)
        self.assertIn('<b>M3.0</b> · 150 mi E · 2 mi deep · <span title="Likely felt here">✋</span>', items[0])
        self.assertIn('<b>M5.0</b> · 12 mi E · 5 mi deep<div', items[1])
        self.assertIn('href="https://usgs.test/?a=1&amp;b=0"', items[0])
        self.assertIn("Dublin &amp; &lt;Pleasanton&gt;", items[0])
        self.assertIn('data-prefix="checked "\n    data-stale="Infinity">checked 5 min ago</span>', html)
        self.assertIn("USGS · M2.5 and up within 100 mi ·", html)
        # The map: the oldest drawn first, the station on top; a quake past the edge sits on it.
        self.assertEqual(re.findall(r'<circle cx="([\d.]+)" cy="([\d.]+)"\n      r', html),
                         [("124.3", "112.0"), ("212.0", "112.0")])
        self.assertIn('fill="#ffd27a"', html)
        self.assertIn('fill="#ff9f43"', html)
        self.assertIn("<title>M5.0 · Dublin &amp; &lt;Pleasanton&gt; · ", html)
        self.assertIn('fill="var(--muted)">10 mi</text>', html)
        # Exactly at the felt level is felt; 4.35 rounds up as the page rounds it (toFixed alone gives 4.3).
        items = re.findall(r"<li>(.*?)</li>", self.draw("pane_quakes", self.doc([self.quake(0, mmi=2.5, mag=4.35)]))["html"], re.S)
        self.assertIn("<b>M4.4</b>", items[0])
        self.assertIn("✋", items[0])
        # Exactly 12 is not cut.
        self.assertNotIn("the newest", self.draw("pane_quakes", self.doc([self.quake(i) for i in range(12)]))["html"])

    def test_the_newest_12_a_failed_check_and_km(self):
        out = self.draw("pane_quakes", self.doc([self.quake(i) for i in range(15)], errors={"quakes": 'HTTP "503"'},
                                                 miles=60, min_magnitude=3), units="km")
        html = out["html"]
        self.assertEqual(len(re.findall(r"<li>", html)), 12)
        self.assertEqual(html.count('stroke-width="0.5"'), 15)
        self.assertIn(" (the newest 12 of 15) ·", html)
        self.assertIn('<span class="stale" title="HTTP &quot;503&quot;">last check failed</span>', html)
        self.assertIn("M3 and up within 97 km", html)
        self.assertIn("20 km E · 8 km deep", html)

    def test_no_quakes_no_card(self):
        self.assertEqual(self.draw("pane_quakes", self.doc([]))["html"].strip(), "")
        self.assertEqual(self.draw("pane_quakes", {"errors": {}})["html"].strip(), "")

    def test_the_line_names_the_one_most_felt(self):
        self.assertEqual(self.draw("row_quakes_felt", self.doc([]))["html"], "")
        felt = [self.quake(0, mmi=2.6), self.quake(1, mmi=4.1, mag=4.44, dir="SSE", t=1798489200 - 3 * 86400)]
        html = self.draw("row_quakes_felt", self.doc([], felt))["html"]
        self.assertTrue(html.startswith('<a href="https://usgs.test/?a=1&amp;b=1" target="_blank" rel="noopener">'
                                        "🫨 Earthquake M4.4 · 12 mi SSE · 5 mi deep · 3 days ago"), html)
        self.assertIn('<span class="ts">· and 1 more likely felt today</span>', html)
        self.assertIn('<div class="ts">Dublin &amp; &lt;Pleasanton&gt; · likely felt here · from USGS</div></a>', html)
        html = self.draw("row_quakes_felt", self.doc([], felt[:1]))["html"]
        self.assertIn("· 1 h ago<div", html)
        self.assertNotIn("more likely felt", html)



class TopOfThePage(unittest.TestCase):
    """Above the panes: when the station last heard, its system advisories, its own alerts, and
    the weather service's, drawn as weather.html's renderWarnings, renderStationAlerts and
    renderAlerts draw them."""

    NOW = 1798489200000     # 2026-12-28T20:20:00Z
    T = 1798489200

    def draw(self, root, current=None, extra=None, **docs):
        folder = Path(tempfile.mkdtemp())
        station(folder, [ATLAS], **docs)
        if current:
            doc = json.loads((folder / "current.json").read_text())
            doc.update(current)
            (folder / "current.json").write_text(json.dumps(doc))
        values = names.gather(folder)
        values.update(extra or {})
        mp = display.load()
        out = render.render({"files": mp["files"], "units": mp["units"], "root": root,
                             "surface": "dashboard", "values": names.as_database(values), "now": self.NOW})
        self.assertEqual(out["errors"], [])
        return out["html"]

    def test_system_advisories_fold_into_one_line(self):
        self.assertEqual(self.draw("notice_system_advisories", {"advisories": []}), "")
        one = self.draw("notice_system_advisories", {"advisories": [{"what": "Porch battery low", "short": "Battery & co",
                                                                  "fix": "", "since": self.T - 600}]})
        self.assertTrue(one.startswith('<details class="warning"><summary>🛠️ System advisory: Battery &amp; co</summary>'), one)
        self.assertRegex(one, r'<div class="item">Porch battery low <span class="when">since 1:10 PM</span></div></details>$')
        two = self.draw("notice_system_advisories", {"advisories": [{"what": "Disk <sda>", "short": "Disk", "fix": "Replace it"},
                                                                  {"what": "Backup", "short": "Backup", "fix": ""}]},
                        extra={"display.page.open": True})
        self.assertTrue(two.startswith('<details class="warning" open><summary>🛠️ System advisories (Disk, Backup)</summary>'), two)
        self.assertIn('<div class="item">Disk &lt;sda&gt;<div class="fix">👉 Replace it</div></div>', two)

    def test_the_stations_own_alerts_less_the_cancelled(self):
        alerts = {"alerts": [{"id": "x1", "kind": "lightning", "since": self.T - 120, "title": "lightning nearby",
                              "message": "Strike <3 mi>"},
                             {"id": "x2", "kind": "freeze", "title": "pipes", "message": "Cold"},
                             {"kind": "other", "title": "no id", "message": "m"}]}
        html = self.draw("notice_station_alerts", alerts=alerts)
        self.assertEqual(html.count('<div class="alert'), 3)
        self.assertTrue(html.startswith('<div class="alert severe"><button class="cancel" title="Cancel this alert" '
                                        'aria-label="Cancel this alert" data-id="x1">✕</button><span class="when" title="'), html)
        self.assertIn("<b>🔔 Lightning nearby</b><div class=\"text\">Strike &lt;3 mi&gt;</div>", html)
        self.assertIn('<div class="alert"><b>🔔 No id</b>', html)
        html = self.draw("notice_station_alerts", alerts=alerts, extra={"display.page.cancelled": ["x1", "x2"]})
        self.assertEqual(html.count('<div class="alert'), 1)
        self.assertNotIn("Lightning", html)

    def test_weather_alerts_one_opens_to_its_text(self):
        self.assertEqual(self.draw("notice_weather_alerts", forecast={"alerts": []}), "")
        fc = {"alerts": [{"event": "Winter Storm Warning", "severity": "Severe", "onset": "2026-12-27T22:00:00-07:00",
                          "ends": None, "headline": "Snow & ice", "description": "Lots", "instruction": None}]}
        html = self.draw("notice_weather_alerts", forecast=fc)
        self.assertTrue(html.startswith('<details class="alert severe"><summary>⚠️ Winter Storm Warning · from '), html)
        self.assertTrue(html.endswith('<div class="text">Snow &amp; ice\n\nLots</div></details>'), html)

    def test_weather_alerts_fold_worst_first(self):
        fc = {"alerts": [
            {"event": "Wind Advisory", "severity": "Moderate", "onset": "2026-12-28T10:00:00-07:00", "ends": "2026-12-29T05:00:00-07:00",
             "headline": "w1"},
            {"event": "Cold Weather Advisory", "severity": "Severe", "onset": "2026-12-29T22:00:00-07:00",
             "ends": "2026-12-30T09:00:00-07:00", "headline": "c"},
            {"event": "Wind Advisory", "severity": "Moderate", "onset": "2026-12-30T10:00:00-07:00", "ends": "2026-12-30T18:00:00-07:00",
             "headline": "w2"}]}
        html = self.draw("notice_weather_alerts", forecast=fc, extra={"display.page.open": True})
        self.assertRegex(html, r'^<details class="alert group severe" open><summary>⚠️ Weather advisories '
                               r'\(Cold Weather, Wind ×2\) · until .+</summary><details class="alert severe">')
        self.assertLess(html.index(">c</div>"), html.index(">w1</div>"))
        self.assertLess(html.index(">w1</div>"), html.index(">w2</div>"))
        # Kinds that differ are "Weather alerts"; a group with an open end runs "from" its first start.
        fc = {"alerts": [{"event": "Flood Watch", "severity": "Moderate", "ends": "2026-12-29T05:00:00-07:00"},
                         {"event": "Red Flag Warning", "severity": "Moderate", "onset": "2026-12-27T05:00:00-07:00"}]}
        html = self.draw("notice_weather_alerts", forecast=fc)
        self.assertTrue(html.startswith('<details class="alert group"><summary>⚠️ Weather alerts (Flood Watch, Red Flag Warning) · from '), html)

    def test_the_updated_line(self):
        html = self.draw("row_updated", {"written": "2026-12-28T20:17:38Z"}, extra={"display.page.stale_minutes": 10})
        self.assertTrue(html.startswith('<span class="ts" data-age="2026-12-28T20:17:38Z" data-prefix="updated "\n    '
                                        'data-stale="10">updated 2 min ago</span> · '), html)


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
                                 "surface": "dashboard", "values": names.as_database(values),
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
        (own / "display" / "card_rain.html").write_text("mine\n")
        (own / "display" / "kind.reading.html").write_text("{{@value}}")
        (own / "display" / "extra.ini").write_text("[pane_rooms]\nkind = group\ntitle = Rooms\n")
        mp = display.load(own)
        self.assertEqual(mp["files"]["card_rain"], "mine")
        self.assertEqual(mp["files"]["kind:reading"], "{{@value}}")
        self.assertEqual(mp["units"]["pane_rooms"]["title"], "Rooms")
        self.assertIn("card_temperature", mp["files"])   # the shipped ones stay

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
        self.assertIn('"database.atlas.temperature":50.5', (d / "published" / "values.js").read_text())


class OutdoorPane(unittest.TestCase):
    """The shipped outdoor pane, rendered by qjs: the markup weather.html's outdoorCard draws
    (screenshots compared pixel for pixel, day and night, °F and metric: the step-3 commit)."""

    NOW = 1798489200000   # 2026-12-28T20:20:00Z

    @classmethod
    def draw(cls, units=None, rows=None, second=False):
        folder = Path(tempfile.mkdtemp())
        atlas = {"sensor_id": "1", "type": "Atlas", "name": "Atlas", "updated": "2026-12-28T20:17:00Z",
                 "fields": {"temp_f": 50.0, "humidity_pct": 19, "dew_point_f": 9.2, "feels_like_f": 45.3,
                            "wind_mph": 12.0, "wind_avg_mph": 11, "wind_dir_deg": 205, "wind_gust_mph": 15,
                            "pressure_inhg": 30.36, "rain_day_in": 0.4, "rain_hour_in": 0.12,
                            "uv_index": 7, "light_lux": 64430, "strikes_today": 1,
                            "last_strike_mi": 7, "last_strike_ts": "2026-12-28 19:02:00"}}
        doc = {"title": "Test", "version": "1.8.0/1", "station": {"latitude": 32.8},
               "units": units or {"temperature": "f"}, "zambretti": "Fine weather",
               "pressure_change_3h": -0.07, "sensor_cards": {},
               "sensors": [atlas] + ([dict(atlas, sensor_id="9", name="Back")] if second else [])}
        (folder / "current.json").write_text(json.dumps(doc))
        (folder / "forecast.json").write_text(json.dumps({"snow": {
            "forecast": {"day": "2026-12-28", "snow_in": 1.4},
            "airport": {"station": "KSVC", "day": "2026-12-28", "water_in": 0.3, "snowed": True}}}))
        (folder / "measured.json").write_text(json.dumps({"written": 1, "kinds": {}, "entries": [
            {"time": 1798480800, "kind": "snowfall", "value_in": 1.25},
            {"time": 1798400000, "kind": "rain", "value_in": 0.2}]}))   # yesterday's: not shown
        values = names.gather(folder)
        values.update({"sky.sun_up": True, "sky.moon.emoji": "🌖"})
        own = None
        if rows:
            own = configparser.ConfigParser(interpolation=None)
            own.read_string("[outdoor_rows]\n" + "".join(f"{i} = {r}\n" for i, r in enumerate(rows, 1)))
        mp = display.load(cfg=own)
        return render.render({"files": mp["files"], "units": mp["units"], "root": "pane_outdoor",
                              "surface": "dashboard", "values": names.as_database(values), "now": cls.NOW})

    @classmethod
    def setUpClass(cls):
        cls.out = cls.draw()
        cls.html = cls.out["html"]

    def rows(self, html):
        import re
        return re.findall(r'<div class="row[^"]*"[^>]*><span>([^<]+)</span>', html)

    def test_no_errors_and_the_card(self):
        self.assertEqual(self.out["errors"], [])
        self.assertEqual(self.html.count('<div class="card outdoor">'), 1)
        self.assertIn('<div class="icon">☀️</div>', self.html)
        self.assertIn("°<small>F</small>", self.html)

    def test_the_rows_in_their_usual_order(self):
        self.assertEqual(self.rows(self.html), [
            "🌡️ Feels like", "💧 Humidity", "🌫️ Dew point", "💨 Wind", "🌬️ Gust", "⏲️ Pressure",
            "🔮 Outlook", "☔ Rain today", "🌧️ Rain rate", "❄️ Snow today, NWS", "🛬 Water at KSVC",
            "📏 New snow", "📏 Measured something?", "🔆 UV index", "☀️ Light", "⚡ Lightning", "⚡ Last strike"])

    def test_the_owners_order_comes_first(self):
        rows = self.rows(self.draw(rows=["pressure", "last_strike", "humidity"])["html"])
        self.assertEqual(rows[:3], ["⏲️ Pressure", "⚡ Last strike", "💧 Humidity"])
        self.assertEqual(rows[3], "🌡️ Feels like")

    def test_values_with_their_units_in_one_piece(self):
        # One tagged span per value, its unit inside: a refresh rewrites both, and the line lays
        # out as the old page's did (a split text node moved the browser's spacing by a pixel).
        for shown in ("45.3°</span>", "19%</span>", "0.12 in/h</span>", "64430 lux</span>",
                      " · 7 mi</span>"):
            self.assertIn(shown, self.html)
        self.assertIn('11.0 mph from SSW <span class="arrow" style="transform: rotate(205deg)">↓</span>', self.html)
        self.assertIn("30.36 inHg</span> ↘ -0.07", self.html)
        self.assertIn("1 strike today", self.html)
        self.assertIn("12/28/26 12:02 PM · 7 mi", self.html)   # the station's clock

    def test_metric(self):
        html = self.draw(units={"temperature": "c", "wind": "kmh", "pressure": "hpa",
                                "rain": "mm", "distance": "km"})["html"]
        for shown in ("10.0</span>°<small>C</small>", "17.7 km/h from SSW", "1028.1 hPa", "3.0 mm/h",
                      "about 3.6 cm", "3.2 cm · 11:00", "· 11 km</span>"):
            self.assertIn(shown, html)

    def test_measurements_and_the_add_row_are_on_the_first_outdoor_card_only(self):
        html = self.draw(second=True)["html"]
        self.assertEqual(html.count('<div class="card outdoor">'), 2)
        self.assertEqual(html.count("📏 New snow"), 1)
        self.assertEqual(html.count("Measured something?"), 1)
        self.assertLess(html.index("📏 New snow"), html.index(">Back</a>"))


class HourlyPane(unittest.TestCase):
    """The shipped hourly strip, rendered by qjs: the markup weather.html's hourlyCard draws
    (screenshots compared pixel for pixel, day and night, 24 h and 48 h: the step-3 commit)."""

    NOW = 1798489200000   # 2026-12-28T20:20:00Z, 1:20 PM at -07:00

    @classmethod
    def draw(cls, hours=24, error=None, now=None):
        folder = Path(tempfile.mkdtemp())
        periods = []
        for i in range(48):   # from 11 AM local: 11 AM and noon have passed, 1 PM is under way
            start = 1798480800 + i * 3600
            periods.append({"start": __import__("datetime").datetime.fromtimestamp(start, __import__("datetime").timezone.utc)
                            .isoformat().replace("+00:00", "Z"),
                            "day": i < 7, "temp_f": 50 - i * 0.6, "sky": ["Sunny", "Chance Rain Showers then Snow", "Clear"][i % 3],
                            "pop": [0, 45, None][i % 3], "wind_mph": [12, None, 0][i % 3], "wind_from": "SE"})
        fc = {"hourly": {"updated": "2026-12-28T18:00:00Z", "periods": periods}, "errors": {}}
        if error:
            fc["errors"]["forecast"] = error
        station(folder, [ATLAS], forecast=fc)
        values = names.gather(folder)
        values.update({"sky.moon.emoji": "🌖", "display.page.hours": hours})
        mp = display.load()
        return render.render({"files": mp["files"], "units": mp["units"], "root": "pane_hourly",
                              "surface": "dashboard", "values": names.as_database(values), "now": now or cls.NOW})

    @classmethod
    def setUpClass(cls):
        cls.out = cls.draw()
        cls.html = cls.out["html"]

    def test_no_errors_and_the_hours_still_to_come(self):
        self.assertEqual(self.out["errors"], [])
        self.assertEqual(self.html.count('<div class="hour"'), 24)
        self.assertEqual(self.draw(hours=48)["html"].count('<div class="hour"'), 46)   # 2 have passed

    def test_the_button_says_what_it_switches_to(self):
        self.assertIn('onclick="showHours = showHours === 24 ? 48 : 24; drawForecast()">show 48 h</button>', self.html)
        self.assertIn(">show 24 h</button>", self.draw(hours=48)["html"])

    def test_a_cell(self):
        first = self.html[self.html.index('<div class="hour"'):]
        first = first[:first.index("</div>\n    </div>") + 6]
        self.assertIn('title="Clear"', first)          # the hour under way (1 PM) is first
        self.assertIn('<div class="e">☀️</div>', first)   # clear by day: the sun
        self.assertIn('<div class="t">49°</div>', first)
        self.assertIn("<div>&nbsp;</div>", first)        # no chance given: no drop
        self.assertIn('rotate(135deg)">↓</span> 0</div>', first)   # calm is a wind

    def test_rain_night_and_a_missing_wind(self):
        self.assertIn('<span class="pop">💧45%</span>', self.html)
        self.assertIn('<div class="e">🌖</div>', self.html)      # clear at night: the moon
        self.assertIn('<div class="e">🌦️</div>', self.html)      # a chance of rain by day
        self.assertIn('<div class="ts"></div>', self.html)       # no wind given
        self.assertIn('rotate(135deg)">↓</span> 12</div>', self.html)
        self.assertIn("<div>&nbsp;</div>", self.html)    # 0%: no drop either

    def test_midnight_is_the_new_days_name_but_never_first(self):
        self.assertEqual(self.html.count('<span class="day">'), 1)
        # At 12:20 AM the strip starts at midnight: that one is written as an hour.
        import time
        midnight = next(s for s in range(1798480800, 1798480800 + 48 * 3600, 3600)
                        if time.localtime(s).tm_hour == 0)
        html = self.draw(hours=48, now=(midnight + 1200) * 1000)["html"]
        first = html[html.index('<div class="hour"'):]
        self.assertNotIn('class="day"', first[:first.index("</div>")])
        self.assertEqual(html.count('<span class="day">'), 1)   # the next midnight, 24 h on

    def test_a_failed_fetch_is_said(self):
        html = self.draw(error='timed out "x"')["html"]
        self.assertIn('<span class="stale" title="timed out &quot;x&quot;"><span class="stale" data-age="2026-12-28T18:00:00Z"', html)
        self.assertIn("· last fetch failed</span>", html)
        self.assertIn('data-stale="Infinity">issued 2 h ago</span>', self.html)


class DailyPane(unittest.TestCase):
    """The 7-day pane: names.forecast_days pairs the halves on the station; render.js draws the
    markup weather.html's dailyCard draws (screenshots and markup compared: the step-3 commit)."""

    NOW = 1798489200000   # 2026-12-28T20:20:00Z

    @staticmethod
    def forecast(night_first=False, local=True, vs=0.0, units=None):
        periods = []
        for i in range(14):
            day = i % 2 == 0
            d = 28 + i // 2
            start = (f"2026-12-{d:02d}" if d <= 31 else f"2027-01-{d - 31:02d}") + ("T06:00:00-07:00" if day else "T18:00:00-07:00")
            periods.append({"name": ["Today", "Tonight"][i % 2] if i < 2 else f"Day {i}", "start": start, "day": day,
                            "temp_f": 50 if day else 30, "pop": [0, 15, 25, 5, 85, 10][i % 6], "sky": "Sunny" if day else "Clear",
                            "wind": "5 to 10 mph" if day else "3 mph", "wind_from": "NE" if day else None,
                            "detail": f"Detail {i} & more."})
        if night_first:
            periods = periods[1:]
        fc = {"daily": {"updated": "2026-12-28T18:00:00Z", "periods": periods}, "errors": {}}
        if local:
            fc["local"] = {"today": "2026-12-28", "sensor_name": "Atlas", "vs_yesterday_f": vs,
                           "corrections": {"high": [{"add": 0.1, "days": 7}, {"add": 2.4, "days": 9}] + [{"add": 0, "days": 0}] * 5,
                                           "low": [{"add": 0, "days": 0}, {"add": -2.7, "days": 16}, {"add": 0.2, "days": 3}] + [{"add": 0, "days": 0}] * 4},
                           "rain": [{"from": 0, "to": 20, "days": 15, "rained": 0}, {"from": 20, "to": 40, "days": 3, "rained": 1},
                                    {"from": 80, "to": 100, "days": 6, "rained": 5}]}
        return fc

    @classmethod
    def draw(cls, **kw):
        units = kw.pop("units", None)
        folder = Path(tempfile.mkdtemp())
        station(folder, [ATLAS], forecast=cls.forecast(**kw))
        values = names.gather(folder)
        values["sky.moon.emoji"] = "🌖"
        if units:
            values["wrangler.units.temperature"] = units
        mp = display.load()
        out = render.render({"files": mp["files"], "units": mp["units"], "root": "pane_daily",
                             "surface": "dashboard", "values": names.as_database(values), "now": cls.NOW})
        return out, values

    def test_halves_paired_by_date_with_their_corrections(self):
        days = names.forecast_days(self.forecast())
        self.assertEqual(len(days), 7)
        self.assertEqual((days[0]["name"], days[0]["high_f"], days[0]["low_f"], days[0]["lead"]), ("Today", 50, 30, 0))
        self.assertTrue(days[0]["today"])
        self.assertEqual(days[0]["high_add"], 0.1)
        self.assertEqual(days[0]["low_add"], -2.7)     # tonight's low is tomorrow morning's: lead 1
        self.assertEqual(days[1]["high_add"], 2.4)
        self.assertEqual(days[1]["low_add"], 0.2)
        self.assertEqual(days[3]["high_add"], 0)         # no days behind it: not corrected
        self.assertEqual(days[0]["pop"], 15)             # the wetter half
        self.assertEqual([h["name"] for h in days[0]["halves"]], ["Today", "Tonight"])

    def test_a_night_only_first_day_and_no_local(self):
        days = names.forecast_days(self.forecast(night_first=True))
        self.assertEqual((days[0]["name"], days[0]["day"], days[0]["today"], days[0].get("high_f")), ("Tonight", False, False, None))
        plain = names.forecast_days(self.forecast(local=False))
        self.assertEqual((plain[0]["lead"], plain[0]["high_add"], plain[0]["low_add"], plain[0]["today"]), (None, 0, 0, False))

    def test_the_rows(self):
        out, _ = self.draw()
        html = out["html"]
        self.assertEqual(out["errors"], [])
        self.assertEqual(html.count("<details><summary>"), 7)
        self.assertIn('<span>Today<span class="vs">as yesterday</span></span>', html)
        self.assertIn("<span>50° / <span class=\"ts\">27°</span> <span class=\"ts\">(NWS 50°/30°)</span></span>", html)
        self.assertIn("<span>52° / <span class=\"ts\">30°</span> <span class=\"ts\">(NWS 50°/30°)</span></span>", html)
        self.assertIn('<span class="sky-text">Sunny · about the same as yesterday</span>', html)
        self.assertIn("<p><b>Today 2026-12-28: Sunny</b><br>High: 50°F; NE winds 5 to 10 mph<br>Detail 0 &amp; more.</p>"
                      "<p><b>Tonight 2026-12-28: Clear</b><br>Low: 30°F; Winds 3 mph<br>Detail 1 &amp; more.</p>", html)
        self.assertIn("the high +0.1°, the low -2.7°.</p>", html)
        self.assertIn('<span><span class="pop">💧15%</span></span>', html)

    def test_a_halfs_wind_in_the_stations_unit(self):
        html = self.draw(units="c")[0]["html"]
        self.assertIn("High: 10°C;", html)
        folder = Path(tempfile.mkdtemp())
        station(folder, [ATLAS], forecast=self.forecast())
        values = names.gather(folder)
        values["wrangler.units.wind"] = "kmh"
        mp = display.load()
        out = render.render({"files": mp["files"], "units": mp["units"], "root": "pane_daily",
                             "surface": "dashboard", "values": names.as_database(values), "now": self.NOW})
        self.assertIn("NE winds 8 to 16 km/h", out["html"])

    def test_rain_here_only_with_five_days_behind_it(self):
        html = self.draw()[0]["html"]
        self.assertIn("of the 15 days the forecast gave a 0–20% chance of rain, it rained on none.", html)
        self.assertIn("of the 6 days the forecast gave a 80–100% chance of rain, it rained on 5.", html)
        self.assertNotIn("of the 3 days", html)
        self.assertNotIn("<b>Here:</b>", self.draw(local=False)[0]["html"])

    def test_celsius_and_yesterday(self):
        html = self.draw(vs=-7.6, units="c")[0]["html"]
        self.assertIn('<span class="vs">4° cooler</span>', html)
        self.assertIn("Sunny · 4° cooler than yesterday", html)
        self.assertIn("(NWS 10°/-1°)", html)
        self.assertIn("the high +0.1°, the low -1.5°.", html)

    def test_a_night_first_day_has_no_comparison(self):
        html = self.draw(night_first=True, vs=9)[0]["html"]
        self.assertIn("<span>Tonight</span>", html)
        self.assertIn("<span><span class=\"ts\">27°</span>", html)
        self.assertNotIn('class="vs"', html)


class SkyPane(unittest.TestCase):
    """The sun & moon pane: sky.js works out the sun and the moon in both places (the page and the
    station's qjs), and render.js draws the markup weather.html's skyCard draws (screenshots and
    markup compared: the step-3 commit). Times are the station's clock's: these check the parts
    that don't depend on how qjs writes a time (SPEC 3.5, step 4)."""

    DAY = 1798489200000     # 2026-12-28T20:20:00Z, early afternoon in Silver City
    NIGHT = 1798513200000   # 2026-12-29T03:00:00Z, evening

    @staticmethod
    def draw(now=DAY, lat=32.789, lon=-108.271, elevation=6024.0, observation=None, units=None, icon=None, extra=None):
        folder = Path(tempfile.mkdtemp())
        station(folder, [ATLAS], forecast={"observation": observation} if observation else {})
        values = names.gather(folder)
        values.pop("wrangler.latitude", None)
        if lat is not None:
            values.update({"wrangler.latitude": lat, "wrangler.longitude": lon})
        if elevation is not None:
            values["wrangler.elevation_ft"] = elevation
        if units:
            values["wrangler.units.distance"] = units
        if icon:
            values["sky.icon"] = icon
        values.update(extra or {})
        mp = display.load()
        return render.render({"files": mp["files"], "units": mp["units"], "root": "pane_sky",
                              "surface": "dashboard", "values": names.as_database(values), "now": now})

    @staticmethod
    def sky_values(now, lat, lon):
        run = subprocess.run(render.command() + ["--std", "-I", str(render.SKY_JS), "-e",
                             f"print(JSON.stringify(CC0AC_SKY.values({{latitude: {lat}, longitude: {lon}}}, {now})))"],
                             capture_output=True, text=True, encoding="utf-8", timeout=30)
        return json.loads(run.stdout)

    def test_the_sun_and_moon_where_the_station_is(self):
        v = self.sky_values(self.DAY, 32.789, -108.271)
        # Silver City, Dec 28 2026: sunrise 7:14 AM and sunset 5:14 PM MST (NOAA's calculator).
        rise, sset = (datetime.fromisoformat(v[k].replace("Z", "+00:00")) for k in ("sky.sun.rise", "sky.sun.set"))
        self.assertLess(abs((rise - datetime(2026, 12, 28, 14, 14, tzinfo=timezone.utc)).total_seconds()), 180)
        self.assertLess(abs((sset - datetime(2026, 12, 29, 0, 14, tzinfo=timezone.utc)).total_seconds()), 180)
        self.assertTrue(v["sky.sun_up"])
        self.assertFalse(self.sky_values(self.NIGHT, 32.789, -108.271)["sky.sun_up"])
        # The next new moon: Jan 7, 2027 (USNO), so about 10 days on.
        self.assertAlmostEqual(v["sky.moon.to_new"], 10.0, delta=1)
        self.assertEqual(v["sky.moon.name"], "Waning gibbous")

    def test_the_card(self):
        out = self.draw()
        self.assertEqual(out["errors"], [])
        h = out["html"]
        self.assertIn("☀️ sun is up", h)
        self.assertIn("Waning gibbous · ", h)
        self.assertIn("% lit", h)
        self.assertIn("full moon in about 25 days · new moon in about 10 days", h)
        self.assertIn("<span>🌇 Sunset</span>", h)
        self.assertIn("<span>⏳ Daylight</span>", h)
        self.assertIn("10 h 0 min", h)
        self.assertIn("32.789° N", h)
        self.assertIn("108.271° W", h)
        self.assertRegex(h, r"6,?024 ft")
        self.assertIn("Daylight through the year", h)
        self.assertIn("Winter solstice", h)          # in the sun-angles table
        self.assertNotIn("Visibility", h)            # no airport, no airport rows
        self.assertIn("🌙 sun is down", self.draw(now=self.NIGHT)["html"])

    def test_the_moon_or_the_sun_as_its_icon(self):
        moon = re.search(r'<div class="moon">(.*?)</div>', self.draw()["html"]).group(1)
        self.assertEqual(moon, "🌖")
        self.assertIn('<div class="moon">☀️</div>', self.draw(icon="sky")["html"])
        self.assertIn('<div class="moon">🌝</div>', self.draw(icon="🌝")["html"])

    def test_polar_night_and_the_far_south(self):
        h = self.draw(lat=78.22, lon=15.65, elevation=None)["html"]
        self.assertIn("<span>sun stays down</span>", h)
        self.assertNotIn("Sunset", h)
        self.assertNotIn("Elevation", h)
        h = self.draw(lat=-33.87, lon=151.21, elevation=12000.4, units="km")["html"]
        self.assertIn("33.870° S", h)
        self.assertIn("151.210° E", h)
        self.assertRegex(h, r"3,?658 m")
        self.assertIn("Summer solstice", h)

    def test_the_airport(self):
        obs = {"station": "KSVC", "distance_mi": 13.1, "visibility_mi": 1.5, "sky": "Light snow",
               "time": "2026-12-28T19:15:00+00:00",
               "clouds": [{"amount": "BKN", "base_ft": 1234}, {"amount": "OVC", "base_ft": 25600}, {"amount": "XYZ"}]}
        h = self.draw(observation=obs)["html"]
        self.assertIn("<span>👁️ Visibility</span><span>", h)
        self.assertIn("1.5 mi", h)
        self.assertIn("Light snow", h)
        self.assertRegex(h, r"broken clouds at 1,?200 ft, overcast at 25,?600 ft, XYZ")
        self.assertIn("visibility and clouds from KSVC, 13 mi away · ", h)
        self.assertIn('data-stale="Infinity">1 h ago</span>; cloud heights are above the airport', h)
        h = self.draw(observation={"station": "KSVC", "name": "Grant County", "distance_mi": 13.1, "clouds": []})["html"]
        self.assertNotIn("Clouds", h)
        self.assertNotIn("Visibility", h)
        self.assertIn("from Grant County, ", h)

    def test_no_place_no_card(self):
        self.assertEqual(self.draw(lat=None)["html"], "")

    def test_values_that_come_with_the_page_win(self):
        out = self.draw(extra={"sky.sun_up": False, "sky.moon.name": "Full moon", "sky.moon.lit": 0.999,
                               "sky.moon.to_full": 0.2, "sky.moon.to_new": 14.8, "sky.moon.emoji": "🌕"})
        h = out["html"]
        self.assertIn("🌙 sun is down", h)
        self.assertIn("Full moon · 100% lit", h)
        self.assertIn("full moon in about a day · new moon in about 15 days", h)
        self.assertIn('<div class="moon">🌕</div>', h)


class StationClock(unittest.TestCase):
    """Every date and time a page shows is written on the station's clock (sky.js CC0AC_TIME),
    in the zone the station sends with its values (station.zone): never the viewer's, never
    qjs's own locale. So the browser and the station write the same page, wherever either is."""

    NOW = 1798489200000   # 2026-12-28T20:20:00Z: 1:20 PM in Denver, 7:20 AM on the 29th in Sydney

    def setUp(self):
        self.saved = os.environ.get("TZ")

    def tearDown(self):
        if self.saved is None:
            os.environ.pop("TZ", None)
        else:
            os.environ["TZ"] = self.saved
        time.tzset()
        names._ZONES.clear()

    def zone(self, tz):
        os.environ["TZ"] = tz
        time.tzset()
        names._ZONES.clear()
        return names.zone_offsets(self.NOW / 1000)

    def js(self, offsets, expr, tz="UTC"):
        """expr evaluated by the qjs we carry, with the station's zone set and qjs's own TZ elsewhere."""
        run = subprocess.run(render.command() + ["--std", "-I", str(render.SKY_JS), "-e",
                             f"CC0AC_TIME.zone({json.dumps(offsets)}); print(JSON.stringify({expr}))"],
                             capture_output=True, text=True, timeout=30, env={**os.environ, "TZ": tz})
        self.assertEqual(run.returncode, 0, run.stderr)
        return json.loads(run.stdout)

    def test_the_zone_with_its_changes(self):
        denver = self.zone("America/Denver")
        ms = lambda s: int(datetime.fromisoformat(s).timestamp() * 1000)
        self.assertIn([ms("2026-03-08T09:00:00+00:00"), -360], denver)   # 2 AM MST becomes 3 AM MDT
        self.assertIn([ms("2026-11-01T08:00:00+00:00"), -420], denver)   # 2 AM MDT becomes 1 AM MST
        self.assertEqual({o for _, o in denver}, {-420, -360})
        self.assertEqual([o for _, o in self.zone("Asia/Kolkata")], [330])
        self.assertEqual({o for _, o in self.zone("Australia/Sydney")}, {600, 660})

    def test_the_formats(self):
        denver = self.zone("America/Denver")
        self.assertEqual(self.js(denver, f"""[CC0AC_TIME.hour({self.NOW}), CC0AC_TIME.clock({self.NOW}),
            CC0AC_TIME.full({self.NOW}), CC0AC_TIME.short({self.NOW}), CC0AC_TIME.weekday({self.NOW}),
            CC0AC_TIME.weekday('2026-12-31', true), CC0AC_TIME.monthDay({self.NOW}), CC0AC_TIME.monthDay('2026-01-01', true),
            CC0AC_TIME.day({self.NOW})]""", tz="Asia/Tokyo"),
            ["1 PM", "1:20 PM", "12/28/2026, 1:20:00 PM", "12/28/26, 1:20 PM", "Mon", "Thursday",
             "Dec 28", "Jan 1, 2026", "2026-12-28"])

    def test_across_the_clock_change(self):
        denver = self.zone("America/Denver")
        # 8:30 and 9:30 UTC on March 8: 1:30 AM MST, then 3:30 AM MDT.
        self.assertEqual(self.js(denver, "[CC0AC_TIME.hour(Date.UTC(2026,2,8,8,30)), CC0AC_TIME.hour(Date.UTC(2026,2,8,9,30)),"
                                 "CC0AC_TIME.daysBetween('2026-03-07', Date.UTC(2026,2,9,12)), CC0AC_TIME.daysBetween(Date.UTC(2026,2,7,7), Date.UTC(2026,2,9,6)),"
                                 "CC0AC_TIME.midnight(Date.UTC(2026,2,9,12)) - Date.UTC(2026,2,9,6)]"),
                         ["1 AM", "3 AM", 2, 2, 0])

    def test_an_old_date_keeps_its_own_clock(self):
        # The status page's oldest reading, 2021-03-22 06:04 UTC, was 12:04 AM MDT: summer time
        # had begun on March 14 that year. Before 1.8.0 the zone began last year, and it read 3/21.
        denver = self.zone("America/Denver")
        self.assertEqual(self.js(denver, "[CC0AC_TIME.date('2021-03-22T06:04:51Z'), CC0AC_TIME.clock('2021-03-22T06:04:51Z')]"),
                         ["3/22/2021", "12:04 AM"])

    def test_another_zone_is_not_the_viewers(self):
        sydney = self.zone("Australia/Sydney")
        self.assertEqual(self.js(sydney, f"[CC0AC_TIME.full({self.NOW}), CC0AC_TIME.weekday({self.NOW}, true)]", tz="America/Denver"),
                         ["12/29/2026, 7:20:00 AM", "Tuesday"])

    def test_a_page_written_where_the_station_is(self):
        # The station in Sydney gathers its values; the renderer runs in Denver; the page says Sydney.
        self.zone("Australia/Sydney")
        folder = station(Path(tempfile.mkdtemp()), [ATLAS])
        doc = json.loads((folder / "current.json").read_text())
        doc["written"] = "2026-12-28T20:17:38Z"
        (folder / "current.json").write_text(json.dumps(doc))
        values = names.gather(folder)
        self.zone("America/Denver")
        mp = display.load()
        out = render.render({"files": mp["files"], "units": mp["units"], "root": "row_updated",
                             "surface": "dashboard", "values": names.as_database(values), "now": self.NOW})
        self.assertEqual(out["errors"], [])
        self.assertIn("12/29/2026, 7:17:38 AM", out["html"])

    def test_a_24_hour_clock(self):
        denver = self.zone("America/Denver")
        self.assertEqual(self.js(denver, f"""(CC0AC_TIME.hours24(true), [CC0AC_TIME.hour({self.NOW}), CC0AC_TIME.clock({self.NOW}),
            CC0AC_TIME.clock(Date.UTC(2026,11,28,20,0), true), CC0AC_TIME.hour(Date.UTC(2026,11,29,7)),
            CC0AC_TIME.full({self.NOW}), CC0AC_TIME.short({self.NOW})])"""),
            ["13:00", "13:20", "13:00", "00:00", "12/28/2026, 13:20:00", "12/28/26, 13:20"])
        self.assertEqual(self.js(denver, "[CC0AC_TIME.clock(Date.UTC(2026,11,28,20,0), true), CC0AC_TIME.clock(Date.UTC(2026,11,28,20,0))]"),
                         ["1 PM", "1:00 PM"])

    def test_the_setting(self):
        import configparser
        from cc0ac import units as u
        def clock(text):
            cfg = configparser.ConfigParser(); cfg.read_string("[units]\n" + text)
            return u.chosen(cfg)["clock"]
        self.assertEqual([clock(""), clock("system = metric"), clock("system = uk"), clock("clock = 24"),
                          clock("clock = 24h"), clock("system = metric\nclock = 12"), clock("clock = 25")],
                         ["12", "24", "24", "24", "24", "12", "12"])

    def test_a_page_on_a_24_hour_clock(self):
        self.zone("America/Denver")
        folder = station(Path(tempfile.mkdtemp()), [ATLAS])
        doc = json.loads((folder / "current.json").read_text())
        doc.update(written="2026-12-28T20:17:38Z", units={"temperature": "f", "clock": "24"})
        (folder / "current.json").write_text(json.dumps(doc))
        mp = display.load()
        out = render.render({"files": mp["files"], "units": mp["units"], "root": "row_updated",
                             "surface": "dashboard", "values": names.database(folder), "now": self.NOW})
        self.assertIn("12/28/2026, 13:17:38<", out["html"] + "<")
