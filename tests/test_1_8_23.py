"""1.8.23: the renames round, stage 1: source plugins and output plugins (NAMES.md §12).

Transports are source plugins, subscribers that send outside are output plugins, a
sensor's file is a source's file, and a name has no hyphens. A station updated past
this keeps working: on start, what it wrote under an old name moves to the new one,
once, and nothing is lost on the way.
python3 -m unittest tests/test_1_8_23.py"""

import json
import os
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from cc0ac import config, renames, store  # noqa: E402


class TheirOwnFiles(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.d = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_a_transport_file_becomes_a_source_plugin_file(self):
        (self.d / "radio.transport.ini").write_text("[transport]\nplugin = rtl_433\nfrequency = 915M\n")
        (self.d / "radio.transport.creds").write_text("key = k\n")
        renames.files(self.d)
        self.assertEqual((self.d / "radio.source_plugin.ini").read_text(),
                         "[source_plugin]\nplugin = rtl_433\nfrequency = 915M\n")
        self.assertTrue((self.d / "radio.source_plugin.creds").exists())
        self.assertFalse((self.d / "radio.transport.ini").exists())
        self.assertFalse((self.d / "radio.transport.creds").exists())

    def test_a_subscriber_file_becomes_an_output_plugin_file_and_keeps_its_mode(self):
        ini = self.d / "wu.subscriber.ini"
        ini.write_text("[subscriber]\nplugin = weather-underground\n")
        ini.chmod(0o640)
        renames.files(self.d)
        new = self.d / "wu.output_plugin.ini"
        self.assertEqual(new.read_text(), "[output_plugin]\nplugin = weather_underground\n")
        self.assertEqual(new.stat().st_mode & 0o777, 0o640)

    def test_a_sensor_file_becomes_a_source_file(self):
        (self.d / "atlas.sensor.ini").write_text("[sensor]\nid = 00001234\n")
        renames.files(self.d)
        self.assertEqual((self.d / "atlas.source.ini").read_text(), "[source]\nid = 00001234\n")

    def test_console_upload_is_console(self):
        (self.d / "c.transport.ini").write_text("[transport]\nplugin = console_upload\n")
        renames.files(self.d)
        self.assertIn("plugin = console\n", (self.d / "c.source_plugin.ini").read_text())

    def test_one_already_there_is_left_alone_and_nothing_is_lost(self):
        (self.d / "w.subscriber.ini").write_text("[subscriber]\nplugin = windy\nold = 1\n")
        (self.d / "w.output_plugin.ini").write_text("[output_plugin]\nplugin = windy\nnew = 1\n")
        renames.files(self.d)
        self.assertIn("old = 1", (self.d / "w.subscriber.ini").read_text())
        self.assertIn("new = 1", (self.d / "w.output_plugin.ini").read_text())

    def test_a_second_start_moves_nothing(self):
        (self.d / "radio.transport.ini").write_text("[transport]\nplugin = rtl_433\n")
        self.assertTrue(renames.files(self.d))
        self.assertEqual(renames.files(self.d), [])

    def test_loading_the_settings_moves_them(self):
        (self.d / "config.ini").write_text("[station]\nname = Test\n")
        (self.d / "radio.transport.ini").write_text("[transport]\nplugin = rtl_433\n")
        config.load_config(self.d / "config.ini")
        self.assertTrue((self.d / "radio.source_plugin.ini").exists())


class WhatTheyRemember(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.d = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_transports_folder_becomes_source_plugins_with_its_names_underscored(self):
        (self.d / "transports").mkdir()
        (self.d / "transports" / "usgs-quakes.json").write_text('{"polled_to": 6}')
        renames.state(self.d)
        self.assertFalse((self.d / "transports").exists())
        self.assertEqual((self.d / "source_plugins" / "usgs_quakes.json").read_text(), '{"polled_to": 6}')

    def test_the_send_logs_are_underscored(self):
        (self.d / "sent" / "open-meteo-air-history").mkdir(parents=True)
        (self.d / "sent" / "open-meteo-air-history" / "x.jsonl").write_text("{}\n")
        (self.d / "sent" / "windy").mkdir()
        renames.state(self.d)
        self.assertEqual(sorted(p.name for p in (self.d / "sent").iterdir()), ["open_meteo_air_history", "windy"])
        self.assertTrue((self.d / "sent" / "open_meteo_air_history" / "x.jsonl").exists())

    def test_a_second_start_moves_nothing(self):
        (self.d / "sent" / "usgs-quakes").mkdir(parents=True)
        self.assertTrue(renames.state(self.d))
        self.assertEqual(renames.state(self.d), [])


def old_database(path: Path):
    """A database as 1.8.22 left it: carried.transport, hyphenated names."""
    con = sqlite3.connect(path)
    con.execute("CREATE TABLE readings (sensor_id TEXT, received_utc TEXT, raw TEXT)")
    con.execute("CREATE TABLE carried (reading_id INTEGER NOT NULL, transport TEXT NOT NULL, receiver TEXT, "
                "received_utc TEXT NOT NULL, sensor_utc TEXT, raw TEXT NOT NULL UNIQUE, bag TEXT)")
    con.executemany("INSERT INTO readings VALUES (?, ?, ?)", [
        ("nws-KSVC", "2026-12-30T00:00:00Z", "a"), ("open-meteo", "2026-12-30T00:00:00Z", "b"),
        ("00001234", "2026-12-30T00:00:00Z", "c"), ("nwsx", "2026-12-30T00:00:00Z", "d")])
    con.executemany("INSERT INTO carried VALUES (?, ?, NULL, '2026-12-30T00:00:00Z', NULL, ?, NULL)", [
        (1, "acurite-access", "p"), (2, "rtl_433", "q"), (3, "console_upload", "r")])
    con.commit()
    con.close()


class TheDatabase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "weather.db"
        old_database(self.path)

    def tearDown(self):
        self.tmp.cleanup()

    def test_carried_names_its_source_plugin(self):
        con = sqlite3.connect(self.path)
        renames.database(con)
        self.assertEqual(sorted(r[0] for r in con.execute("SELECT source_plugin FROM carried")),
                         ["acurite_access", "console", "rtl_433"])

    def test_the_internets_sensors_are_underscored_and_no_other(self):
        con = sqlite3.connect(self.path)
        renames.database(con)
        self.assertEqual(sorted(r[0] for r in con.execute("SELECT sensor_id FROM readings")),
                         ["00001234", "nws_KSVC", "nwsx", "open_meteo"])

    def test_a_second_open_changes_nothing(self):
        con = sqlite3.connect(self.path)
        self.assertTrue(renames.database(con))
        self.assertEqual(renames.database(con), [])

    def test_open_db_does_it(self):
        con = store.open_db(self.path)
        self.assertIn("source_plugin", {r[1] for r in con.execute("PRAGMA table_info(carried)")})
        self.assertEqual(con.execute("SELECT count(*) FROM readings WHERE sensor_id LIKE '%-%'").fetchone()[0], 0)
        con.close()

    def test_a_new_database_needs_nothing(self):
        con = store.open_db(Path(self.tmp.name) / "new.db")
        self.assertEqual(renames.database(con), [])
        con.close()


class TheirKeys(unittest.TestCase):
    def test_a_renamed_sensor_keeps_its_key(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "names.json"
            p.write_text(json.dumps({"sensors": {"nws-KSVC": "airport", "00001234": "atlas"}, "retired": ["x"]}))
            renames.keys(p)
            self.assertEqual(json.loads(p.read_text()),
                             {"sensors": {"nws_KSVC": "airport", "00001234": "atlas"}, "retired": ["x"]})
            self.assertEqual(renames.keys(p), [])


class TheirSettings(unittest.TestCase):
    def test_an_internet_sensors_section_is_underscored(self):
        self.assertEqual(renames.config_text("[nws-KSVC]\ntitle = Airport\n[open-meteo]\n[windy]\n"),
                         "[nws_KSVC]\ntitle = Airport\n[open_meteo]\n[windy]\n")

    def test_values_are_left_alone(self):
        self.assertEqual(renames.config_text("[online]\nurl = https://api.open-meteo.com/\n"),
                         "[online]\nurl = https://api.open-meteo.com/\n")


class NoNameHasAHyphen(unittest.TestCase):
    def test_every_plugin(self):
        from cc0ac import output_plugins, source_plugins
        from tests.test_names import plugins
        for package in (source_plugins, output_plugins):
            for name in plugins(package):
                self.assertNotIn("-", name, name)

    def test_the_old_folders_are_gone(self):
        for old in ("cc0ac/transports", "cc0ac/subscribers", "cc0ac/transport.py",
                    "cc0ac/source_plugins/console_upload.py"):
            self.assertFalse(os.path.exists(ROOT / old), old)


if __name__ == "__main__":
    unittest.main()
