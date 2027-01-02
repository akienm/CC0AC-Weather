"""1.8 step 6 (SPEC 3.4.3): sources write channels. Every source is named, with its type and
the names it writes; an owner's fetched source is settings alone; the namespace serves them."""

import configparser
import json
import re
import tempfile
import unittest
from pathlib import Path

from cc0ac import catalog, iolog, names

ROOT = Path(__file__).resolve().parent.parent


def cfg_of(text: str) -> configparser.ConfigParser:
    c = configparser.ConfigParser(interpolation=None)
    c.read_string(text)
    return c


class EveryShownNameHasASource(unittest.TestCase):
    def test_each_name_a_shipped_filelet_shows_is_written_by_a_source(self):
        shown = set()
        for f in (ROOT / "display").glob("*.html"):
            for m in re.finditer(r"\{\{=?(?:if |repeat )?(?:not )?([^|}\s]+)", f.read_text()):
                n = m.group(1)
                if n[0] in ".@" or n in ("else", "end") or n.startswith(("include", "chart")):
                    continue
                shown.add((n, f.name))
        self.assertGreater(len(shown), 50)
        orphans = [(n, f) for n, f in sorted(shown)
                   if n.split(".")[0] not in catalog.SURFACE
                   and not catalog.writer_of(n, sensors={"atlas"})]
        self.assertEqual(orphans, [], "names shown that no source writes")

    def test_every_built_in_source_has_a_known_type_and_writes_something(self):
        for name, spec in catalog.BUILT_IN.items():
            self.assertIn(spec["type"], (catalog.FETCHED, catalog.TRIGGERED, catalog.PROGRAMMED), name)
            self.assertTrue(spec["writes"], name)
            self.assertIn(name, names.RESERVED, f"a sensor could be keyed {name!r}")

    def test_every_field_a_decoder_can_fill_has_a_channel_name(self):
        from cc0ac.source_plugins import FIELDS
        self.assertEqual(set(FIELDS) - set(names.CHANNELS), set())

    def test_writer_of(self):
        self.assertEqual(catalog.writer_of("quakes.items.0.mag"), "usgs_quakes")
        self.assertEqual(catalog.writer_of("wrangler.latitude"), "wrangler")
        self.assertEqual(catalog.writer_of("atlas.temperature", sensors={"atlas"}), "acurite_access")
        self.assertEqual(catalog.writer_of("atlas.dew_point", sensors={"atlas"}), "derived")
        self.assertIsNone(catalog.writer_of("atlas.temperature"))   # not a sensor's key
        self.assertIsNone(catalog.writer_of("nosuch.thing"))


class OwnersSources(unittest.TestCase):
    TEXT = """
[source.river]
url = https://waterservices.example/iv/?sites=09430500&key=SECRET
every = 30s
[source.Bad Name]
url = https://x.example/
[source.quakes]
url = https://x.example/
[source.ftp]
url = ftp://x.example/
[source.xml]
url = https://x.example/
parser = xml
[source.off]
url = https://x.example/
enabled = false
"""

    def test_settings_alone_make_a_fetched_source_and_bad_ones_are_named(self):
        found, problems = catalog.own(cfg_of(self.TEXT))
        self.assertEqual(sorted(found), ["off", "river"])
        river = found["river"]
        self.assertEqual((river["type"], river["parser"], river["every"]), ("fetched", "json", catalog.OWN_FLOOR_S))
        self.assertEqual(river["writes"], ["river.*"])
        self.assertFalse(found["off"]["enabled"])
        self.assertEqual(len(problems), 4, problems)
        self.assertTrue(any("already used" in p for p in problems))
        self.assertTrue(any("http or https" in p for p in problems))
        self.assertTrue(any("'xml'" in p for p in problems))

    def test_a_sensors_key_cannot_be_a_sources_name(self):
        found, problems = catalog.own(cfg_of(self.TEXT), taken={"river"})
        self.assertNotIn("river", found)

    def test_the_source_runs_keeps_its_answer_and_is_served_by_name_never_its_url(self):
        with tempfile.TemporaryDirectory() as tmp:
            wp = Path(tmp)
            iolog.keep(wp / "sent")
            try:
                cfg = cfg_of(self.TEXT + "\n[hub]\nenabled = true\n")
                catalog.write(cfg, wp)
                spec = catalog.own(cfg)[0]["river"]
                answers = [{"value": {"flow": 412}}, RuntimeError("down")]

                def get(url, contact):
                    a = answers.pop(0)
                    if isinstance(a, Exception):
                        raise a
                    return a
                # 1.8.33: the url source plugin asks it, and the database subscriber keeps it.
                from cc0ac import documents
                from cc0ac.source_plugins import url
                url.run_one(cfg, "river", spec, "test", lambda r: documents.record(r, wp, None, cfg),
                            get=get, rounds=2, sleep=lambda s: None)
                self.assertEqual(json.loads((wp / "river.json").read_text()), {"value": {"flow": 412}})
                v = names.gather(wp)
            finally:
                iolog.keep(None)
                iolog.SENT_DIR = None
        self.assertEqual(v["river.value.flow"], 412)
        self.assertEqual(v["source.river.type"], "fetched")
        self.assertEqual(v["source.river.host"], "waterservices.example")
        self.assertIs(v["source.river.last.ok"], False)          # the failed second round
        self.assertIsNotNone(v["source.river.last_ok"])          # and when the first went through
        self.assertTrue(v["source_plugin.acurite_access.enabled"])
        self.assertEqual(v["source_plugin.usgs_quakes.type"], "fetched")
        self.assertEqual(v["process.climate.type"], "programmed")
        self.assertNotIn("source.hub.enabled", v)                  # 1.8.0-1.8.24's name for it
        self.assertFalse((wp / "sources.json").exists())
        self.assertFalse(any("SECRET" in str(x) for x in v.values()), "a URL's key was served")
        self.assertNotIn("source.river.url", v)

    def test_capture_writes_wiring_json_and_starts_the_owners(self):
        src = (ROOT / "cc0ac" / "capture.py").read_text()
        self.assertIn("catalog.write(cfg, write_path, taken)", src)
        self.assertIn("url_plugin.TAKEN = taken", src)     # 1.8.33: started as the url plugin's instances


if __name__ == "__main__":
    unittest.main()
