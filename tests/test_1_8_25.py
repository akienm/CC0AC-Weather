"""1.8.25: the renames round, stage 3: the values (NAMES.md §2, §9, §12).

The wrangler's facts are wrangler.* (were station.*). The old source catalog dissolves into
the three it mixed, each under its own root: source_plugin.*, source.* and process.*, written
to wiring.json (was sources.json). Every old name still reads: an old filelet, an old value,
an old sources.json, an old setup page.
python3 -m unittest tests/test_1_8_25.py"""

import configparser
import json
import re
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from cc0ac import catalog, names, render, wizard  # noqa: E402


def station(folder: Path) -> Path:
    (folder / "current.json").write_text(json.dumps({
        "title": "Hilltop", "version": "1.8.25/1", "station": {"latitude": 32.8},
        "units": {"temperature": "f"}, "advisories": [], "sensors": []}))
    return folder


def cfg_of(text: str) -> configparser.ConfigParser:
    cfg = configparser.ConfigParser()
    cfg.read_string(text)
    return cfg


class TheWranglersFacts(unittest.TestCase):
    def setUp(self):
        self.v = names.gather(station(Path(tempfile.mkdtemp())))

    def test_under_wrangler_and_never_station(self):
        self.assertEqual(self.v["wrangler.name"], "Hilltop")
        self.assertEqual(self.v["wrangler.latitude"], 32.8)
        self.assertEqual(self.v["wrangler.units.temperature"], "f")
        self.assertEqual([k for k in self.v if k.startswith("station.")], [])

    def test_wrangler_is_a_root_and_station_is_kept_from_sensors(self):
        for root in ("wrangler", "outfit", "device", "output_plugin", "source_plugin", "process"):
            self.assertIn(root, names.ROOTS)
        self.assertNotIn("station", names.ROOTS)
        for old in ("station", "hub", "radio", "quakes", "acurite_access", "wrangler"):
            self.assertIn(old, names.RESERVED, old)


class OldNamesStillRead(unittest.TestCase):
    def draw(self, text, values):
        out = render.render({"files": {"p": text}, "root": "p", "surface": "dashboard", "values": values})
        out["html"] = re.sub(r"<[^>]+>", "", out["html"])   # each value comes in its own span
        return out

    def test_an_old_filelet_reads_the_new_value(self):
        out = self.draw("{{station.name}} at {{station.latitude}}",
                        {"database.wrangler.name": "Hilltop", "database.wrangler.latitude": 32.8})
        self.assertEqual(out["errors"], [])
        self.assertEqual(out["html"], "Hilltop at 32.8")

    def test_an_old_value_reaches_a_new_filelet(self):
        out = self.draw("{{wrangler.name}}", {"database.station.name": "Hilltop"})
        self.assertEqual((out["html"], out["errors"]), ("Hilltop", []))

    def test_an_old_source_name_reads_its_plugin(self):
        out = self.draw("{{source.quakes.host}}", {"database.source_plugin.usgs_quakes.host": "earthquake.usgs.gov"})
        self.assertEqual((out["html"], out["errors"]), ("earthquake.usgs.gov", []))

    def test_an_old_setup_page_sets_the_clock(self):
        _, settings = wizard._bound({"names": {"station.units.clock": "24"}}, {})
        self.assertEqual(list(settings.values()), ["24"])


class TheWiring(unittest.TestCase):
    def test_every_part_has_a_root(self):
        roots = {spec["root"] for spec in catalog.BUILT_IN.values()}
        self.assertEqual(roots, {"source_plugin", "source", "process"})
        self.assertEqual(catalog.BUILT_IN["acurite_access"]["root"], "source_plugin")
        self.assertEqual(catalog.BUILT_IN["measured"]["root"], "source")
        self.assertEqual(catalog.BUILT_IN["wrangler"]["root"], "process")
        self.assertFalse(set(catalog.BUILT_IN) & set(catalog.OLD_NAME) - {"console"})

    def test_write_makes_wiring_json_and_takes_sources_json_away(self):
        with tempfile.TemporaryDirectory() as tmp:
            wp = Path(tmp)
            (wp / "sources.json").write_text("{}")
            catalog.write(cfg_of("[source.river]\nurl = https://x.example/r\n"), wp)
            self.assertFalse((wp / "sources.json").exists())
            w = json.loads((wp / "wiring.json").read_text())
            self.assertEqual(w["usgs_quakes"]["root"], "source_plugin")
            self.assertEqual(w["river"]["root"], "source")
            self.assertNotIn("url", w["river"])

    def test_an_old_sources_json_reads_under_todays_names(self):
        with tempfile.TemporaryDirectory() as tmp:
            wp = Path(tmp)
            (wp / "sources.json").write_text(json.dumps({
                "hub": {"type": "triggered"}, "station": {"type": "programmed"}, "river": {"type": "fetched"}}))
            got = catalog.read(wp)
            self.assertEqual(sorted(got), ["acurite_access", "river", "wrangler"])
            self.assertEqual((got["acurite_access"]["root"], got["wrangler"]["root"], got["river"]["root"]),
                             ("source_plugin", "process", "source"))

    def test_served_under_each_root(self):
        with tempfile.TemporaryDirectory() as tmp:
            wp = station(Path(tmp))
            catalog.write(cfg_of(""), wp)
            v = names.gather(wp)
            self.assertEqual(v["source_plugin.usgs_quakes.type"], "fetched")
            self.assertEqual(v["process.climate.type"], "programmed")
            self.assertEqual(v["source.measured.type"], catalog.BUILT_IN["measured"]["type"])
            self.assertFalse([k for k in v if k.startswith(("source.hub.", "source.station."))])

    def test_the_editors_map_names_each_part_by_its_root(self):
        w = render.render({"wiring": {"values": {
            "database.sensors.all.count": 0, "database.air.pm25": 4,
            "database.source_plugin.open_meteo_air.type": "fetched",
            "database.source_plugin.open_meteo_air.enabled": True,
            "database.source_plugin.open_meteo_air.writes.count": 1,
            "database.source_plugin.open_meteo_air.writes.0": "air.*"}, "displays": []}})
        self.assertEqual([s["id"] for s in w["sources"]], ["source_plugin.open_meteo_air"])
        self.assertIn(("source_plugin.open_meteo_air", "database.air"), {(e["from"], e["to"]) for e in w["edges"]})


if __name__ == "__main__":
    unittest.main()
