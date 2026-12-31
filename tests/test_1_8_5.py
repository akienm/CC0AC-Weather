"""1.8.5 (SPEC 3.4.5): the database is the only door. A display reads database names and
nothing else: the station hands the pages and the widget its values under database.*, with
the surfaces' own settings under display.*, and the renderer takes in nothing more. A name a
filelet writes without a root is the database's, so the files people already have keep
working (Akien, 2026-12-30: "display elements only ever talk to database elements ... if we
added an animated map, lets say, the source is still the db, even tho it might be that all
that's there is a url that the player knows how to fetch")."""

import configparser
import json
import re
import sys
import tempfile
import unittest
from pathlib import Path

from cc0ac import catalog, display, names, publish, render

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "tests"))
from test_1_8_0_widget import station   # noqa: E402

OWN_ROOTS = ("database.", "display.")


def outside(values: dict) -> list[str]:
    return sorted(k for k in values if not k.startswith(OWN_ROOTS))


def draw(text: str, values: dict, surface: str = "dashboard") -> dict:
    return render.render({"files": {"p": text}, "root": "p", "surface": surface, "values": values})


class WhatTheStationHandsOver(unittest.TestCase):
    """Every way the station gives a display its values carries database and display names only."""

    @classmethod
    def setUpClass(cls):
        cls.dir = station(Path(tempfile.mkdtemp()))
        (cls.dir / "sources.json").write_text(json.dumps({"quakes": {"type": "fetched", "host": "earthquake.usgs.gov"}}))

    def values_of(self, js: bytes) -> dict:
        text = js.decode("utf-8")
        return json.loads(text[text.index("=") + 1:].strip().rstrip(";"))

    def test_the_served_values(self):
        v = self.values_of(display.values_js(self.dir))
        self.assertEqual(outside(v), [])
        self.assertEqual(v["database.atlas.temperature"], 50.4)
        self.assertEqual(v["database.source_plugin.usgs_quakes.host"], "earthquake.usgs.gov")   # an older sources.json, read under today's names
        self.assertIn("display.layout", v)

    def test_the_published_values(self):
        cfg = configparser.ConfigParser()
        cfg.read_string(f"[device]\nwrite_path = {self.dir}\n[station]\nname = Test\n")
        publish.compose(cfg, self.dir, self.dir / "published", "dashboard")
        self.assertEqual(outside(self.values_of((self.dir / "published" / "values.js").read_bytes())), [])

    def test_the_widget(self):
        given = {}

        def run(job):
            given.update(job["values"])
            return render.render(job)
        out = display.widget(self.dir, "00000505", run=run)
        self.assertTrue(given)
        self.assertEqual(outside(given), [])
        self.assertEqual(out["errors"], [])
        self.assertEqual(out["sensor_id"], "00000505")

    def test_where_a_channel_is_kept_is_the_database_s_own(self):
        v = names.gather(self.dir)
        self.assertEqual(v["atlas.temperature.stored"], "readings.temp_f")
        self.assertEqual(names.where("atlas.temperature", v), ("readings", "temp_f", "00000505"))


class TheRendererTakesInNothingElse(unittest.TestCase):
    def test_a_short_name_is_the_database_s(self):
        out = draw("{{atlas.temperature}}", {"database.atlas.temperature": 50.4})
        self.assertIn(">50.4<", out["html"])
        self.assertEqual(out["errors"], [])

    def test_the_full_name_is_the_same_value(self):
        out = draw("{{database.atlas.temperature}}", {"database.atlas.temperature": 50.4})
        self.assertIn(">50.4<", out["html"])

    def test_a_name_from_anywhere_else_is_never_shown_and_is_said(self):
        out = draw("{{source.quakes.host}} {{atlas.temperature}}",
                   {"source.quakes.host": "earthquake.usgs.gov", "atlas.temperature": 50.4})
        self.assertNotIn("usgs", out["html"])
        self.assertNotIn("50.4", out["html"])
        self.assertEqual(out["errors"], ["not from the database, so not shown: source.quakes.host, atlas.temperature"])

    def test_the_database_root_can_t_carry_a_display_s_settings(self):
        out = draw("{{display.dashboard.x}}", {"database.display.dashboard.x": "smuggled"})
        self.assertNotIn("smuggled", out["html"])

    def test_the_page_s_own_state_is_a_display_name(self):
        out = draw("{{page.hours}}", {"display.page.hours": 48})
        self.assertIn(">48<", out["html"])

    def test_a_surface_s_own_setting_wins_over_the_database(self):
        values = {"database.atlas.temperature.color": "white", "display.dashboard.atlas.temperature.color": "orange"}
        self.assertIn(">orange<", draw("{{atlas.temperature.color}}", values)["html"])
        self.assertIn(">white<", draw("{{atlas.temperature.color}}", values, surface="kiosk")["html"])


class ThePagesAskByTheFullName(unittest.TestCase):
    """weather.html, status.html and charts.html read the values by their full names and give the
    renderer their own state as display.*: a bare name there would quietly read nothing."""

    READS = re.compile(r"(?:CC0AC_VALUES \|\| \{\}\)|\bv)\['([^']+)'\]")
    EXTRAS = re.compile(r"drawUnit\('[^']+', \{'([^']+)'|values: \{\.\.\.values, ([^}]*)\}")

    def test_every_name_a_page_reads(self):
        seen = []
        for page in ("weather.html", "status.html", "charts.html"):
            text = (REPO / page).read_text()
            for m in self.READS.finditer(text):
                seen.append((page, m.group(1)))
            for m in self.EXTRAS.finditer(text):
                if m.group(1):
                    seen.append((page, m.group(1)))
                else:
                    seen += [(page, k) for k in re.findall(r"'([^']+)':", m.group(2))]
        self.assertGreater(len(seen), 10)
        self.assertEqual([(p, n) for p, n in seen if not n.startswith(OWN_ROOTS)], [])


class MapsAreData(unittest.TestCase):
    def test_the_maps_are_database_names_with_a_source(self):
        d = Path(tempfile.mkdtemp())
        (d / "current.json").write_text(json.dumps({"maps": [{"title": "Radar", "url": "https://m.test/r.gif"}],
                                                    "map_radar": "KDIX"}))
        v = names.database(d)
        self.assertEqual((v["database.maps.count"], v["database.maps.0.url"], v["database.maps.radar"]),
                         (1, "https://m.test/r.gif", "KDIX"))
        self.assertNotIn("database.station.maps.count", v)
        self.assertEqual(catalog.writer_of("maps.0.url"), "maps")
        self.assertIn("{{=maps.count|map_gallery}}", (REPO / "display" / "pane_maps.html").read_text())



class ASaveIsRestartingBeforeItIsAnswered(unittest.TestCase):
    """The settings save sets the restart going before it answers. Answered first, the
    restart was called after the caller had moved on: a test's stand-in was gone by then,
    and the real restart_soon ended the whole test run, exit code 0, with no summary."""

    def test_the_restart_is_asked_for_before_the_answer_arrives(self):
        import http.server, json, tempfile, threading, time, urllib.request
        from unittest import mock
        from cc0ac import web
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        cfg_path = root / "config.ini"
        cfg_path.write_text("[station]\nname = Home\n")
        asked = []
        def slow_restart():     # slower than the answer would be, if the answer went first
            time.sleep(0.3)
            asked.append(time.monotonic())
        handler = web._make_web_handler(root / "out", config_path=cfg_path, mcp=False)
        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        req = urllib.request.Request(f"http://127.0.0.1:{server.server_port}/setup.cgi",
                                     data=json.dumps({"station": {"name": "Home"}}).encode(), method="POST",
                                     headers={"X-CC0AC-Config": "save"})
        with mock.patch.object(web, "restart_soon", slow_restart), mock.patch.object(web.alerts, "mark_restart"):
            with urllib.request.urlopen(req, timeout=10) as r:
                self.assertEqual(r.status, 200)
                self.assertEqual(len(asked), 1, "answered before the restart was asked for")


if __name__ == "__main__":
    unittest.main()
