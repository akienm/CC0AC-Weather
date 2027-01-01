"""1.8.18: earthquakes are a sensor; the USGS lookup is its source plugin (SPEC 5.2, step 7).

The lookup asks and emits; it stores nothing. The database subscriber keeps the
quakes and writes quakes.json, so the page reads what it read before. A round that
fails still emits, with the error in its saddlebag. The uploads never see quakes.
python3 -m unittest tests/test_1_8_18.py"""

import json
import signal
import sqlite3
import sys
import tempfile
import time
import types
import unittest
import urllib.parse
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from cc0ac import capture, config, quakes, service, store, source_plugin  # noqa: E402
from cc0ac.source_plugins import usgs_quakes  # noqa: E402

LAT, LON = 37.70, -121.93


def feature(qid, t, mag, qlat=LAT + 0.05, qlon=LON, depth=6):
    return {"id": qid, "geometry": {"coordinates": [qlon, qlat, depth]},
            "properties": {"time": int(t * 1000), "updated": int(t * 1000), "mag": mag, "magType": "ml",
                           "place": f"near {qid}", "url": "", "status": "reviewed"}}


class TheTransport(unittest.TestCase):
    def test_it_is_a_transport_plugin_named_for_its_log(self):
        self.assertIn("usgs_quakes", source_plugin.plugin_names())
        plugin = source_plugin.load("usgs_quakes")
        self.assertEqual((plugin.NAME, plugin.SECTION), ("usgs_quakes", "quakes"))
        self.assertEqual(plugin.SADDLEBAG, ("asked", "answered", "error"))

    def test_a_round_is_one_reading_of_the_sensor_with_its_saddlebag(self):
        now = time.time()
        reading, memory = usgs_quakes.round_reading(
            LAT, LON, 100, 2.5, "test", {}, now, get=lambda url, c: {"features": [feature("nc1", now - 600, 3.0)]})
        self.assertEqual((reading.sensor_id, reading.source_plugin, reading.fields), ("quakes", "usgs_quakes", {}))
        self.assertEqual([q["id"] for q in reading.doc["quakes"]], ["nc1", "nc1"])     # backfill + poll
        self.assertEqual(reading.doc["signature"], quakes.signature(LAT, LON, 100, 2.5))
        bag = reading.saddlebags[0]
        self.assertEqual((bag["source_plugin"], bag["receiver"], bag["error"]), ("usgs_quakes", "earthquake.usgs.gov", None))
        self.assertEqual(len(bag["asked"]), 2)
        self.assertEqual(bag["answered"], 2)
        self.assertEqual(memory["signature"], reading.doc["signature"])

    def test_a_failed_round_emits_the_error_and_keeps_its_memory(self):
        def fail(url, contact):
            raise OSError("no route to host")
        before = {"signature": quakes.signature(LAT, LON, 100, 2.5), "backfilled_to": 1.0, "polled_to": 2.0}
        reading, memory = usgs_quakes.round_reading(LAT, LON, 100, 2.5, "test", before, time.time(), get=fail)
        self.assertEqual(reading.doc["quakes"], [])
        self.assertEqual(reading.saddlebags[0]["error"], "no route to host")
        self.assertEqual(memory, before)

    def test_it_stores_nothing_itself(self):
        source = (ROOT / "cc0ac" / "source_plugins" / "usgs_quakes.py").read_text()
        for word in ("sqlite3", "store.", "write_atomic", "quakes.json", "quakes.record", "quakes.take"):
            self.assertNotIn(word, source.split('"""', 2)[2], word)

    def test_its_memory_survives_a_restart(self):
        with tempfile.TemporaryDirectory() as d:
            saved = service.STATE_DIR
            service.STATE_DIR = Path(d) / "pace"
            try:
                usgs_quakes._remember({"signature": "s", "backfilled_to": 5.0, "polled_to": 6.0})
                self.assertEqual(usgs_quakes._recall(), {"signature": "s", "backfilled_to": 5.0, "polled_to": 6.0})
                self.assertTrue((Path(d) / "source_plugins" / "usgs_quakes.json").exists())
            finally:
                service.STATE_DIR = saved

    def test_the_loop_starts_from_what_it_remembered(self):
        cfg = config.configparser.ConfigParser()
        cfg["quakes"] = {"enabled": "true"}
        cfg["station"] = {"latitude": str(LAT), "longitude": str(LON)}
        given = []

        def fake_round(lat, lon, miles, min_mag, contact, memory, now, get=None):
            given.append(memory)
            raise StopIteration
        with mock.patch.object(usgs_quakes, "_recall", return_value={"signature": "remembered"}), \
             mock.patch.object(usgs_quakes, "round_reading", fake_round), self.assertRaises(StopIteration):
            usgs_quakes.run(cfg, lambda r: None)
        self.assertEqual(given, [{"signature": "remembered"}])

    def test_it_never_ends_when_the_place_is_missing(self):
        # A source plugin that returns reads as one that finished: the station would stop.
        cfg = config.configparser.ConfigParser()
        cfg["quakes"] = {"enabled": "true"}
        with mock.patch.object(usgs_quakes.threading, "Event") as event, self.assertLogs("acurite", "WARNING"):
            usgs_quakes.run(cfg, lambda r: None)
        event.return_value.wait.assert_called_once()


class TheDatabaseKeeps(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.TemporaryDirectory()
        self.root = Path(self.d.name)
        self.db = self.root / "weather.db"
        quakes._OUT.clear()

    def tearDown(self):
        self.d.cleanup()

    def round(self, features, memory=None, now=None, miles=100):
        now = now or time.time()
        return usgs_quakes.round_reading(LAT, LON, miles, 2.5, "test", memory or {}, now,
                                         get=lambda url, c: {"features": features})

    def test_it_stores_the_quakes_and_writes_the_page_file(self):
        now = time.time()
        reading, _ = self.round([feature("near", now - 1800, 3.5)], now=now)
        quakes.record(reading, self.root, self.db)
        con = sqlite3.connect(self.db)
        self.assertEqual(con.execute("SELECT id FROM quakes").fetchall(), [("near",)])
        con.close()
        page = json.loads((self.root / "quakes.json").read_text())
        self.assertEqual([q["id"] for q in page["felt"]], ["near"])
        self.assertEqual(page["errors"], {})
        self.assertEqual(page["updated"], reading.saddlebags[0]["received_utc"])
        self.assertTrue((self.root / "quakes.js").read_text().startswith("window.ACURITE_QUAKES = "))

    def test_a_failed_round_keeps_the_quakes_and_says_why(self):
        now = time.time()
        quakes.record(self.round([feature("near", now - 1800, 3.5)], now=now)[0], self.root, self.db)

        def fail(url, contact):
            raise OSError("timed out")
        bad, _ = usgs_quakes.round_reading(LAT, LON, 100, 2.5, "test", {}, now + 120, get=fail)
        quakes.record(bad, self.root, self.db)
        page = json.loads((self.root / "quakes.json").read_text())
        self.assertIn("timed out", page["errors"]["quakes"])
        self.assertEqual([q["id"] for q in page["week"]], ["near"])

    def test_a_new_circle_drops_the_old_quakes(self):
        now = time.time()
        quakes.record(self.round([feature("nc1", now - 600, 2.6)], now=now)[0], self.root, self.db)
        quakes.record(self.round([], now=now + 120, miles=50)[0], self.root, self.db)
        con = sqlite3.connect(self.db)
        self.assertEqual(con.execute("SELECT count(*) FROM quakes").fetchone()[0], 0)
        con.close()

    def test_an_updated_station_keeps_its_history(self):
        # Before 1.8.18 the quakes thread kept its signature in the database; the source plugin
        # starts with no memory of its own, and must not wipe ten years of quakes.
        now = time.time()
        con = sqlite3.connect(self.db)
        store.open_quakes(con)
        store.store_quakes(con, quakes.parse({"features": [feature("old", now - 5 * 365 * 86400, 4.0)]}, LAT, LON))
        store.set_quake_state(con, "signature", quakes.signature(LAT, LON, 100, 2.5))
        con.commit()
        con.close()
        quakes.record(self.round([feature("new", now - 60, 2.7)], now=now)[0], self.root, self.db)
        con = sqlite3.connect(self.db)
        self.assertEqual(sorted(r[0] for r in con.execute("SELECT id FROM quakes")), ["new", "old"])
        con.close()


class AtWork(unittest.TestCase):
    """run_daemon with the quakes source plugin made up: the reading reaches the database
    subscriber, never an upload, and nothing goes into the readings table."""

    def test_the_quakes_reach_the_database_and_no_upload(self):
        now = time.time()
        reading, _ = usgs_quakes.round_reading(LAT, LON, 100, 2.5, "test", {}, now,
                                               get=lambda url, c: {"features": [feature("near", now - 1800, 3.5)]})
        sent = []
        source = types.SimpleNamespace(NAME="usgs_quakes", enabled=lambda cfg: True, run=lambda cfg, emit: emit(reading))
        output = types.SimpleNamespace(NAME="windy", enabled=lambda cfg: True,
                                       send=lambda cfg, r: sent.append(r.sensor_id))
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            path = root / "config.ini"
            path.write_text(f"[device]\nwrite_path = {root}\n\n[storage]\ndatabase = {root / 'weather.db'}\n")
            cfg = config.load_config(path)
            before = signal.getsignal(signal.SIGTERM)
            quakes._OUT.clear()
            try:
                with mock.patch.object(capture, "load_sources", return_value=[source]), \
                     mock.patch.object(capture, "load_outputs", return_value=[output]), \
                     mock.patch.object(capture.iolog, "keep"), mock.patch.object(capture.service, "keep"), \
                     mock.patch.object(capture.upkeep, "forget_backup_if_unset"), \
                     mock.patch.object(capture.alerts, "service_started", return_value="started"), \
                     mock.patch.object(capture.alerts, "service_stopping", return_value="stopping"):
                    capture.run_daemon(cfg, path)
                time.sleep(0.5)
            finally:
                signal.signal(signal.SIGTERM, before)
            page = json.loads((root / "quakes.json").read_text())
            con = sqlite3.connect(root / "weather.db")
            has = con.execute("SELECT count(*) FROM sqlite_master WHERE name = 'readings'").fetchone()[0]
            readings = con.execute("SELECT count(*) FROM readings").fetchone()[0] if has else 0
            con.close()
            text = path.read_text()
        self.assertEqual([q["id"] for q in page["felt"]], ["near"])
        self.assertEqual(sent, [])
        self.assertEqual(readings, 0)
        self.assertNotIn("[quakes]", text)          # never added as a heard sensor

    def test_the_station_no_longer_starts_a_thread_of_its_own(self):
        source = (ROOT / "cc0ac" / "capture.py").read_text()
        self.assertNotIn("quakes.run", source)
        self.assertNotIn('name="quakes"', source)


if __name__ == "__main__":
    unittest.main()
