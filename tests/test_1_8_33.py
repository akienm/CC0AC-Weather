"""1.8.33 (SPEC 3.11 step 1): the owner's fetched sources are the url source plugin's
instances. Each carries one sensor, emits a document reading with a saddlebag, and the
database subscriber keeps its answer as <name>.json. A key lives in the instance's .creds,
goes into the address at {key}, and is never in a saddlebag, an error or wiring.json."""
import configparser
import json
import logging
import tempfile
import unittest
from pathlib import Path

from cc0ac import catalog, config, documents, source_plugin
from cc0ac.source_plugins import url

ROOT = Path(__file__).resolve().parent.parent


def station(tmp, files):
    d = Path(tmp)
    (d / "config.ini").write_text("[station]\nname = T\n")
    for name, text in files.items():
        (d / name).write_text(text)
    return config.load_config(d / "config.ini")


class Instances(unittest.TestCase):
    def test_two_files_of_one_plugin_are_two_instances_each_in_its_own_section(self):
        with tempfile.TemporaryDirectory() as tmp:
            cfg = station(tmp, {
                "river.source_plugin.ini": "[source_plugin]\nplugin = url\nurl = https://water.example/a\nevery = 5m\n",
                "tide.source_plugin.ini": "[source_plugin]\nplugin = url\nurl = https://tide.example/{key}/b\n",
                "tide.source_plugin.creds": "key = SECRETKEY\n"})
            found, problems = url.instances(cfg)
        self.assertEqual(problems, [])
        self.assertEqual(sorted(found), ["river", "tide"])
        self.assertEqual(found["river"]["every"], 300)
        self.assertEqual(cfg.get("source.tide", "key"), "SECRETKEY")
        self.assertFalse(any("problem" in f for f in source_plugin.FILES), source_plugin.FILES)

    def test_a_plugin_of_one_instance_still_refuses_a_second_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            station(tmp, {"a.source_plugin.ini": "[source_plugin]\nplugin = usgs_quakes\n",
                          "b.source_plugin.ini": "[source_plugin]\nplugin = usgs_quakes\n"})
            problems = [f["problem"] for f in source_plugin.FILES if "problem" in f]
        self.assertEqual(len(problems), 1)
        self.assertIn("already uses", problems[0])

    def test_a_source_in_source_ini_is_still_an_instance(self):
        cfg = configparser.ConfigParser(interpolation=None)
        cfg.read_string("[source.river]\nurl = https://water.example/a\n")
        self.assertIn("river", url.instances(cfg)[0])
        self.assertTrue(url.enabled(cfg))

    def test_a_taken_name_is_no_instance(self):
        cfg = configparser.ConfigParser(interpolation=None)
        cfg.read_string("[source.river]\nurl = https://water.example/a\n")
        url.TAKEN = {"river"}
        try:
            self.assertEqual(url.instances(cfg)[0], {})
            self.assertFalse(url.enabled(cfg))
        finally:
            url.TAKEN = set()


class Rounds(unittest.TestCase):
    def cfg(self, key="SECRETKEY"):
        c = configparser.ConfigParser(interpolation=None)
        c.read_string(f"[source.tide]\nurl = https://tide.example/q?k={{key}}\nkey = {key}\n")
        return c

    def run_rounds(self, cfg, answers, wp):
        asked, got = [], []

        def get(u, contact):
            asked.append(u)
            a = answers.pop(0)
            if isinstance(a, Exception):
                raise a
            return a
        spec = url.instances(cfg)[0]["tide"]
        url.run_one(cfg, "tide", spec, "test", lambda r: (got.append(r), documents.record(r, wp, None, cfg)),
                    get=get, rounds=len(answers), sleep=lambda s: None)
        return asked, got

    def test_the_key_goes_into_the_address_and_nowhere_else(self):
        with tempfile.TemporaryDirectory() as tmp:
            wp = Path(tmp)
            cfg = self.cfg()
            with self.assertLogs("acurite", logging.WARNING) as logs:
                asked, got = self.run_rounds(cfg, [{"level": 3}, RuntimeError("500 from https://tide.example/q?k=SECRETKEY")], wp)
            self.assertEqual(asked, ["https://tide.example/q?k=SECRETKEY"] * 2)
            self.assertEqual(json.loads((wp / "tide.json").read_text()), {"level": 3})   # the failed round kept it
            catalog.write(cfg, wp)
            wiring = (wp / "wiring.json").read_text()
        self.assertNotIn("SECRETKEY", json.dumps([r.saddlebags for r in got]))
        self.assertNotIn("SECRETKEY", "\n".join(logs.output))
        self.assertNotIn("SECRETKEY", wiring)
        self.assertEqual(got[1].saddlebags[0]["error"], "500 from tide.example")

    def test_a_reading_is_a_document_of_its_own_sensor_with_a_saddlebag(self):
        with tempfile.TemporaryDirectory() as tmp:
            _, got = self.run_rounds(self.cfg(), [{"level": 3}], Path(tmp))
        r = got[0]
        self.assertEqual((r.source_plugin, r.sensor_id, r.doc), ("url", "tide", {"level": 3}))
        bag = r.saddlebags[0]
        self.assertEqual(set(bag), {"source_plugin", "receiver", "received_utc", "sensor_utc", *url.SADDLEBAG})
        self.assertEqual((bag["asked"], bag["error"]), ("tide.example", None))

    def test_a_key_the_address_wants_but_is_not_set_fails_the_round_and_says_so(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertLogs("acurite", logging.WARNING):
                asked, got = self.run_rounds(self.cfg(key=""), [{"level": 3}], Path(tmp))
            self.assertFalse((Path(tmp) / "tide.json").exists())
        self.assertEqual(asked, [])
        self.assertIn("no key", got[0].saddlebags[0]["error"])


class Wiring(unittest.TestCase):
    def test_the_own_source_thread_is_gone_and_the_station_starts_the_plugin(self):
        self.assertFalse(hasattr(catalog, "run_own"))
        self.assertFalse(hasattr(catalog, "start_own"))
        self.assertIn("url", source_plugin.plugin_names())
        self.assertIn("url_plugin.TAKEN = taken", (ROOT / "cc0ac" / "capture.py").read_text())

    def test_the_key_is_a_secret_setting(self):
        self.assertEqual([s.key for s in url.SETTINGS if s.secret], ["key"])


if __name__ == "__main__":
    unittest.main()
