"""1.8.34 (SPEC 3.11 step 2): your own sources are made, changed and taken away on /things.
A new one is the url source plugin's instance in its own <name>.source_plugin.ini, a key in
its .creds; every save is checked the way the station reads it before anything is written;
a name taken now or ever is refused; taking one away retires its name for good."""
import json
import os
import stat
import tempfile
import unittest
from pathlib import Path

from cc0ac import config, names, things

ROOT = Path(__file__).resolve().parent.parent


class Sources(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.folder = Path(self.tmp.name) / "conf"
        self.wp = Path(self.tmp.name) / "data"
        self.folder.mkdir()
        self.wp.mkdir()
        (self.folder / "config.ini").write_text(f"[station]\nname = T\nfolder = {self.wp}\n")
        (self.folder / "wrangler.ini").write_text("[wrangler]\nname = T\n")     # moved into the namespace files
        (self.folder / "source.ini").write_text("[source.sensors]\n\n[source.old]\nurl = https://old.example/a\nevery = 10m\n\n[source.lightning]\n")
        (self.wp / "names.json").write_text(json.dumps({"sensors": {"00001234": "atlas"}, "retired": ["gone"]}))

    def tearDown(self):
        self.tmp.cleanup()

    def cfg(self):
        return config.read_config(self.folder / "config.ini")

    def own(self):
        return {c["instance"]: c for c in things.instances(self.cfg())["instances"]}

    def test_a_new_source_is_its_own_file_and_its_key_is_in_creds_alone(self):
        saved = things.save_instance(self.folder, self.wp, "tide", {"url": "https://tide.example/q?k={key}", "every": "5m"},
                                     {"key": "SECRETKEY"}, new=True)
        self.assertEqual(saved, "tide.source_plugin.ini")
        ini = (self.folder / "tide.source_plugin.ini").read_text()
        self.assertIn("plugin = url", ini)
        self.assertNotIn("SECRETKEY", ini)
        creds = self.folder / "tide.source_plugin.creds"
        self.assertEqual(stat.S_IMODE(creds.stat().st_mode), 0o600)
        self.assertIn("SECRETKEY", creds.read_text())
        card = self.own()["tide"]
        self.assertEqual((card["host"], card["every"], card["file"]), ("tide.example", 300, "tide.source_plugin.ini"))
        self.assertNotIn("SECRETKEY", json.dumps(things.instances(self.cfg())))
        self.assertEqual([f for f in card["fields"] if f["key"] == "key"], [{"key": "key", "label": "Key", "secret": True, "set": True}])

    def test_the_old_form_in_source_ini_is_a_card_too(self):
        self.assertEqual(self.own()["old"]["file"], "source.ini [source.old]")

    def test_a_taken_name_is_refused_and_nothing_is_written(self):
        for name in ("atlas", "gone", "old", "rtl_433", "windy", "river!", "Tide", ""):
            with self.subTest(name=name), self.assertRaises(ValueError):
                things.save_instance(self.folder, self.wp, name, {"url": "https://x.example/"}, new=True)
        self.assertEqual(sorted(p.name for p in self.folder.iterdir()), ["config.ini", "source.ini", "wrangler.ini"])

    def test_what_the_station_would_leave_out_is_refused(self):
        for values, creds, why in (({"url": "ftp://x.example/"}, None, "http"),
                                   ({"url": "https://x.example/{key}"}, None, "no key"),
                                   ({"every": "5m"}, None, "address")):
            with self.subTest(values=values), self.assertRaises(ValueError) as e:
                things.save_instance(self.folder, self.wp, "tide", values, creds, new=True)
            self.assertIn(why, str(e.exception))
        self.assertFalse(list(self.folder.glob("tide.*")))

    def test_a_clock_faster_than_a_minute_reads_as_a_minute(self):
        things.save_instance(self.folder, self.wp, "tide", {"url": "https://x.example/", "every": "10s"}, new=True)
        self.assertEqual(self.own()["tide"]["every"], 60)

    def test_changing_an_old_form_source_keeps_its_address(self):
        things.save_instance(self.folder, self.wp, "old", {"every": "15m"})
        card = self.own()["old"]
        self.assertEqual((card["host"], card["every"]), ("old.example", 900))
        with self.assertRaises(ValueError):
            things.save_instance(self.folder, self.wp, "nosuch", {"every": "15m"})

    def test_taking_one_away_removes_its_files_and_section_and_retires_its_name(self):
        things.save_instance(self.folder, self.wp, "tide", {"url": "https://tide.example/"}, {"key": "K"}, new=True)
        gone = things.remove_instance(self.folder, self.wp, "tide")
        self.assertEqual(sorted(gone), ["tide.source_plugin.creds", "tide.source_plugin.ini"])
        things.save_instance(self.folder, self.wp, "old", {"every": "15m"})       # old-form, with a file of its own too
        gone = things.remove_instance(self.folder, self.wp, "old")
        self.assertEqual(sorted(gone), ["old.source_plugin.ini", "source.ini"])
        text = (self.folder / "source.ini").read_text()
        self.assertNotIn("[source.old]", text)
        self.assertIn("[source.sensors]", text)
        self.assertIn("[source.lightning]", text)
        self.assertEqual(self.own(), {})
        self.assertEqual(set(names.Keys(self.wp / "names.json").retired), {"gone", "tide", "old"})
        with self.assertRaises(ValueError):
            things.save_instance(self.folder, self.wp, "tide", {"url": "https://tide.example/"}, new=True)


class Door(unittest.TestCase):
    def test_the_web_door_makes_changes_and_takes_away(self):
        web = (ROOT / "cc0ac" / "web.py").read_text()
        self.assertIn("things.save_instance(config_path.parent, write_path", web)
        self.assertIn("things.remove_instance(config_path.parent, write_path", web)
        self.assertIn('state["own"] = things.instances(now)', web)

    def test_the_page_draws_them(self):
        page = (ROOT / "things.html").read_text()
        for bit in ("function ownSources", "New source", "button class=\"remove\"", "remove: true", "ask.new = true"):
            self.assertIn(bit, page)


if __name__ == "__main__":
    unittest.main()
