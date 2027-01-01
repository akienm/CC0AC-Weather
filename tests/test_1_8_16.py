"""
1.8.16: sensors (SPEC 5.2, 5.4, 5.11 step 5).

A sensor can have a file of its own, <name>.source.ini, read over its section of
the settings. `also` names the same sensor under another ID on another source plugin,
so one sensor is carried by many source plugins; `subscribers` names who is handed its
readings. A file with a problem is left out whole, loudly.
"""

import configparser
import json
import signal
import sqlite3
import sys
import tempfile
import time
import types
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from cc0ac import capture, config, private, sensor, sensor_config, status  # noqa: E402
from cc0ac.source_plugins import Reading  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent


class Folder(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.home = Path(self.dir.name)
        self.saved = list(sensor.FILES)

    def tearDown(self):
        sensor.FILES[:] = self.saved
        self.dir.cleanup()

    def write(self, name, text):
        (self.home / name).write_text(text)

    def settings(self, text="[00001234]\ntitle = Old name\nicon = 🌡️\n"):
        cfg = private.parser(self.home / "config.ini")
        cfg.read_string(text)
        return cfg


class AFileOfItsOwn(Folder):
    def test_read_over_its_section(self):
        self.write("atlas.source.ini", "[source]\nid = 00001234\ntitle = Atlas\ncalibration = temp_f -1.5\n")
        cfg = self.settings()
        found = sensor.overlay(cfg, self.home)
        self.assertEqual(found, [{"name": "atlas", "file": "atlas.source.ini", "id": "00001234"}])
        self.assertEqual(sensor_config.title(cfg, "00001234"), "Atlas")
        self.assertEqual(sensor_config.calibration(cfg)["00001234"], "temp_f -1.5")
        self.assertEqual(cfg.get("00001234", "icon"), "🌡️")                 # what the file doesn't say stays

    def test_a_sensor_with_no_section_yet_gets_one(self):
        self.write("porch.source.ini", "[source]\nid = 5678\ntitle = Porch\noutdoor = yes\ndisposition = hide\n")
        cfg = self.settings("")
        sensor.overlay(cfg, self.home)
        self.assertEqual(sensor_config.titles(cfg), {"5678": "Porch"})
        self.assertEqual(sensor_config.outdoor(cfg), {"5678"})
        self.assertEqual(sensor_config.disposition(cfg, "5678"), "hide")

    def test_the_station_reads_them_with_its_settings(self):
        (self.home / "config.ini").write_text((ROOT / "config.ini.example").read_text())
        self.write("atlas.source.ini", "[source]\nid = 00001234\ntitle = Atlas 100%\n")
        for cfg in (config.load_config(self.home / "config.ini"), config.read_config(self.home / "config.ini")):
            self.assertEqual(sensor_config.title(cfg, "00001234"), "Atlas 100%")


class LeftOutWholeAndSaid(Folder):
    def check(self, text, why):
        self.write("bad.source.ini", text)
        cfg = self.settings()
        with self.assertLogs("acurite", "ERROR") as said:
            found = sensor.overlay(cfg, self.home)
        self.assertIn(why, found[0]["problem"])
        self.assertIn("bad.source.ini left out", said.output[0])
        self.assertEqual(sensor_config.title(cfg, "00001234"), "Old name")

    def test_no_section(self):
        self.check("[atlas]\nid = 00001234\ntitle = New\n", "no [source] section")

    def test_no_id_or_a_bad_one(self):
        self.check("[source]\ntitle = New\n", "give the sensor's ID")
        self.check("[source]\nid = ../x\ntitle = New\n", "give the sensor's ID")
        self.check("[source]\nid = web\ntitle = New\n", "give the sensor's ID")         # a settings section

    def test_a_transport_that_isnt_one(self):
        self.check("[source]\nid = 00001234\ntitle = New\nalso = carrier_pigeon:1\n", "give a source plugin")
        self.check("[source]\nid = 00001234\ntitle = New\nalso = rtl_433\n", "give a source plugin")

    def test_a_subscriber_that_isnt_one(self):
        self.check("[source]\nid = 00001234\ntitle = New\nsubscribers = windy, myspace\n", "no subscriber called that")

    def test_two_files_one_sensor(self):
        self.write("a.source.ini", "[source]\nid = 00001234\ntitle = First\n")
        self.write("b.source.ini", "[source]\nid = 00001234\ntitle = Second\n")
        cfg = self.settings()
        with self.assertLogs("acurite", "ERROR"):
            found = sensor.overlay(cfg, self.home)
        self.assertIn("a.source.ini is already sensor 00001234", found[1]["problem"])
        self.assertEqual(sensor_config.title(cfg, "00001234"), "First")


class OneSensorManyTransports(Folder):
    def test_also_spelled_either_way(self):
        cfg = self.settings("[00001234]\nalso = rtl_433:1234, acurite_access:a-1, console:console-outdoor\n")
        self.assertEqual(sensor.aliases(cfg), {("rtl_433", "1234"): "00001234",
                                               ("acurite_access", "a-1"): "00001234",
                                               ("console", "console-outdoor"): "00001234"})

    def test_two_sensors_claiming_one_id_get_neither(self):
        cfg = self.settings("[00001234]\nalso = rtl_433:9\n\n[5678]\nalso = rtl_433:9\n")
        with self.assertLogs("acurite", "WARNING"):
            self.assertEqual(sensor.aliases(cfg), {})

    def test_subscribers_spelled_either_way(self):
        cfg = self.settings("[00001234]\nsubscribers = weather_underground, windy, database\n\n[5678]\ntitle = x\n")
        chosen = sensor.subscribers(cfg)
        self.assertEqual(chosen, {"00001234": {"weather_underground", "windy", "database"}})
        self.assertTrue(sensor.handed(chosen, "00001234", "windy"))
        self.assertFalse(sensor.handed(chosen, "00001234", "cwop"))
        self.assertTrue(sensor.handed(chosen, "5678", "cwop"))                # not listed: every one

    def test_an_empty_list_hands_it_to_no_upload(self):
        chosen = sensor.subscribers(self.settings("[00001234]\nsubscribers =\n"))
        self.assertFalse(sensor.handed(chosen, "00001234", "windy"))


class AtWork(unittest.TestCase):
    """run_daemon with a made-up source plugin and two made-up subscribers: the radio hears the
    sensor under another ID; one subscriber is chosen and the other isn't."""

    def run_station(self, sensor_files, readings):
        sent = {"windy": [], "cwop": []}
        source = types.SimpleNamespace(NAME="fake", enabled=lambda cfg: True,
                                       run=lambda cfg, emit: [emit(r) for r in readings])
        outputs = [types.SimpleNamespace(NAME=n, enabled=lambda cfg: True,
                                         send=lambda cfg, reading, n=n: sent[n].append(reading.sensor_id))
                   for n in sent]
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            path = root / "config.ini"
            path.write_text(f"[device]\nwrite_path = {root}\n\n[00001234]\ntitle = Atlas\n")
            for name, text in sensor_files.items():
                (root / name).write_text(text)
            cfg = config.load_config(path)
            before = signal.getsignal(signal.SIGTERM)
            try:
                with mock.patch.object(capture, "load_sources", return_value=[source]), \
                     mock.patch.object(capture, "load_outputs", return_value=outputs), \
                     mock.patch.object(capture.iolog, "keep"), mock.patch.object(capture.service, "keep"), \
                     mock.patch.object(capture.upkeep, "forget_backup_if_unset"), \
                     mock.patch.object(capture.alerts, "service_started", return_value="started"), \
                     mock.patch.object(capture.alerts, "service_stopping", return_value="stopping"):
                    capture.run_daemon(cfg, path)
                time.sleep(0.5)
            finally:
                signal.signal(signal.SIGTERM, before)
            con = sqlite3.connect(root / "weather.db")
            recorded = sorted(r for r in con.execute("SELECT sensor_id, temp_f FROM readings"))
            con.close()
            shown = [s["sensor_id"] for s in json.loads((root / "current.json").read_text())["sensors"]]
            text = path.read_text()
        return recorded, sent, shown, text

    def reading(self, source, sid, temp, at):
        return Reading(source_plugin=source, sensor_id=sid, type="Atlas", received_utc=f"2026-12-31T12:00:{at:02d}Z",
                       raw=f"q{at}", fields={"temp_f": temp})

    def test_the_radio_carries_the_hubs_sensor(self):
        recorded, sent, shown, text = self.run_station(
            {"atlas.source.ini": "[source]\nid = 00001234\nalso = rtl_433:1234\nsubscribers = windy\n"},
            [self.reading("acurite_access", "00001234", 40.0, 1), self.reading("rtl_433", "1234", 41.0, 2),
             self.reading("rtl_433", "999", 50.0, 3)])
        self.assertEqual(recorded[:2], [("00001234", 40.0), ("00001234", 41.0)])
        self.assertEqual(sent["windy"], ["00001234", "00001234", "999"])
        self.assertEqual(sent["cwop"], ["999"])                               # 00001234 isn't handed to it
        self.assertEqual(shown[0], "00001234")
        self.assertNotIn("[1234]", text)                                       # never a sensor of its own

    def test_without_files_as_before(self):
        recorded, sent, shown, text = self.run_station(
            {}, [self.reading("acurite_access", "00001234", 40.0, 1), self.reading("rtl_433", "1234", 41.0, 2)])
        self.assertEqual(recorded, [("00001234", 40.0), ("1234", 41.0)])
        self.assertEqual(sent, {"windy": ["00001234", "1234"], "cwop": ["00001234", "1234"]})


class TheStatusPage(Folder):
    def test_lists_the_files_and_why_one_was_left_out(self):
        self.write("atlas.source.ini", "[source]\nid = 00001234\ntitle = Atlas\n")
        self.write("bad.source.ini", "[source]\ntitle = x\n")
        with self.assertLogs("acurite", "ERROR"):
            sensor.overlay(self.settings(), self.home)
        files = {f["file"]: f for f in sensor.listing()}
        self.assertEqual(files["atlas.source.ini"]["id"], "00001234")
        self.assertIn("give the sensor's ID", files["bad.source.ini"]["problem"])
        self.assertIn("sensor.listing()", (ROOT / "cc0ac" / "status.py").read_text())
        self.assertIn('id="sensor_files"', (ROOT / "status.html").read_text())


if __name__ == "__main__":
    unittest.main()
