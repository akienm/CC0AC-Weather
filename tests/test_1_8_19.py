"""1.8.19: air quality and pollen are sensors; the Open-Meteo / pollen lookup is their
source plugin (SPEC 5.2, step 7).

The lookup asks and emits a reading of `air` or `pollen`; it stores nothing. The
database subscriber keeps the hours and days and writes air.json, so the page reads
what it read before. A failed fetch still emits, with the error in its saddlebag,
and the page keeps the last good copy. The uploads never see either sensor.
python3 -m unittest tests/test_1_8_19.py"""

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

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from cc0ac import air, capture, config, store, source_plugin  # noqa: E402
from cc0ac.source_plugins import open_meteo_air  # noqa: E402

NOW = 1_800_000_000.0
FORECAST = {"source": "pollen.com", "scale": 12,
            "days": [{"day": "2027-01-01", "index": 3.6, "types": [{"name": "Juniper"}]}]}


def hours(*ats):
    return [{"hour_utc": int(a), "aqi": 20} for a in ats]


class TheTransport(unittest.TestCase):
    def setUp(self):
        self.quiet = mock.patch.object(open_meteo_air.iolog, "report")
        self.quiet.start()

    def tearDown(self):
        self.quiet.stop()

    def test_it_is_a_transport_plugin_named_for_its_log(self):
        self.assertIn("open_meteo_air", source_plugin.plugin_names())
        plugin = source_plugin.load("open_meteo_air")
        self.assertEqual((plugin.NAME, plugin.SECTION), ("open_meteo_air", "air"))
        self.assertEqual(plugin.SADDLEBAG, ("asked", "error"))

    def test_an_air_round_is_one_reading_with_its_saddlebag(self):
        with mock.patch.object(air, "fetch", return_value={"aqi": 30}), \
             mock.patch.object(air, "fetch_history", return_value=hours(NOW - 7200, NOW - 3600)):
            reading, memory = open_meteo_air.air_round(1, 2, "test", {}, True, NOW)
        self.assertEqual((reading.sensor_id, reading.source_plugin, reading.fields), ("air", "open_meteo_air", {}))
        self.assertEqual(reading.doc["now"], {"aqi": 30})
        self.assertEqual(len(reading.doc["hours"]), 2)
        bag = reading.saddlebags[0]
        self.assertEqual((bag["source_plugin"], bag["receiver"], bag["error"]),
                         ("open_meteo_air", "air-quality-api.open-meteo.com", None))
        self.assertEqual(bag["asked"], [f"history, {air.BACKFILL_DAYS} days", "now"])
        self.assertEqual(memory, {"last_hour": int(NOW - 3600)})

    def test_it_asks_only_since_the_hour_it_remembers(self):
        with mock.patch.object(air, "fetch", return_value={"aqi": 30}), \
             mock.patch.object(air, "fetch_history", return_value=[]) as asked:
            open_meteo_air.air_round(1, 2, "test", {"last_hour": NOW - 3600}, True, NOW)
        self.assertEqual(asked.call_args[0][3], 1)

    def test_a_failed_fetch_emits_the_error_and_nothing_else(self):
        with mock.patch.object(air, "fetch", side_effect=OSError("timed out")), \
             mock.patch.object(air, "fetch_history", side_effect=OSError("timed out")):
            reading, memory = open_meteo_air.air_round(1, 2, "test", {"last_hour": 5}, True, NOW)
        self.assertEqual(reading.doc, {"now": None, "hours": []})
        self.assertEqual(reading.saddlebags[0]["error"], "timed out")
        self.assertEqual(memory, {"last_hour": 5})

    def test_without_history_it_never_asks_for_it(self):
        with mock.patch.object(air, "fetch", return_value={"aqi": 30}), \
             mock.patch.object(air, "fetch_history") as asked:
            open_meteo_air.air_round(1, 2, "test", {}, False, NOW)
        asked.assert_not_called()

    def test_pollen_comes_from_the_first_that_answers_and_never_carries_the_key(self):
        def google():
            raise OSError("403 for key=SECRETKEY")
        reading, answered = open_meteo_air.pollen_round(
            [("google_pollen", google), ("pollen_com", lambda: FORECAST)], "SECRETKEY", [])
        self.assertEqual((reading.sensor_id, answered, reading.saddlebags[0]["receiver"]),
                         ("pollen", "pollen_com", "pollen_com"))
        self.assertEqual(reading.doc["forecast"], FORECAST)
        reading, answered = open_meteo_air.pollen_round([("google_pollen", google)], "SECRETKEY", [])
        self.assertEqual(answered, "")
        self.assertNotIn("SECRETKEY", json.dumps(reading.saddlebags))
        self.assertIn("google_pollen: 403 for key=***", reading.saddlebags[0]["error"])

    def test_the_loop_starts_from_what_it_remembered(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(service_dir(), "STATE_DIR", Path(d) / "services"):
            open_meteo_air._remember({"last_hour": NOW - 3600})
            emitted = []

            def stop(_s):
                raise KeyboardInterrupt
            with mock.patch.object(air, "fetch", return_value={"aqi": 30}), \
                 mock.patch.object(air, "fetch_history", return_value=[]) as asked, \
                 mock.patch.object(open_meteo_air.time, "time", return_value=NOW), \
                 mock.patch.object(open_meteo_air.time, "sleep", side_effect=stop):
                with self.assertRaises(KeyboardInterrupt):
                    open_meteo_air.carry(1, 2, "test", emitted.append)
        self.assertEqual(asked.call_args[0][3], 1)
        self.assertEqual([r.sensor_id for r in emitted], ["air"])


def service_dir():
    from cc0ac import service
    return service


class TheDatabaseKeeps(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.db = self.root / "weather.db"
        air._OUT.clear()

    def tearDown(self):
        self.tmp.cleanup()

    def reading(self, sensor, doc, error=None):
        return open_meteo_air._reading(sensor, "x", doc, [], error)

    def page(self):
        return json.loads((self.root / "air.json").read_text())

    def test_an_air_reading_writes_the_page_and_the_hours(self):
        air.record(self.reading("air", {"now": {"aqi": 42}, "hours": hours(NOW - 3600, NOW)}), self.root, self.db)
        page = self.page()
        self.assertEqual((page["aqi"], page["errors"], page["source"]), (42, {}, "Open-Meteo (CAMS model)"))
        self.assertIn("updated", page)
        con = sqlite3.connect(self.db)
        self.assertEqual(con.execute("SELECT count(*) FROM air_hours").fetchone()[0], 2)
        con.close()
        self.assertIn("window.ACURITE_AIR", (self.root / "air.js").read_text())

    def test_a_failed_reading_keeps_the_last_good_copy_and_names_the_error(self):
        air.record(self.reading("air", {"now": {"aqi": 42}, "hours": []}), self.root, self.db)
        updated = self.page()["updated"]
        air.record(self.reading("air", {"now": None, "hours": []}, "timed out"), self.root, self.db)
        page = self.page()
        self.assertEqual((page["aqi"], page["updated"]), (42, updated))
        self.assertTrue(page["errors"]["air"].endswith(": timed out"))
        air.record(self.reading("air", {"now": {"aqi": 43}, "hours": []}), self.root, self.db)
        self.assertEqual(self.page()["errors"], {})

    def test_pollen_and_air_share_the_page_and_their_errors_stay_apart(self):
        air.record(self.reading("air", {"now": {"aqi": 42}, "hours": []}), self.root, self.db)
        air.record(self.reading("pollen", {"forecast": None, "history": []}, "pollen_com: down"), self.root, self.db)
        page = self.page()
        self.assertEqual((page["aqi"], list(page["errors"])), (42, ["pollen"]))
        air.record(self.reading("pollen", {"forecast": FORECAST, "history": []}), self.root, self.db)
        page = self.page()
        self.assertEqual((page["pollen_forecast"]["days"], page["errors"]), (FORECAST["days"], {}))

    def test_a_backfilled_day_never_overwrites_a_forecast_that_named_its_plants(self):
        air.record(self.reading("pollen", {"forecast": FORECAST, "history": []}), self.root, self.db)
        backfill = [{"day": "2027-01-01", "index": 9.9, "types": []}, {"day": "2026-12-31", "index": 5.0, "types": []}]
        air.record(self.reading("pollen", {"forecast": None, "history": backfill}), self.root, self.db)
        con = sqlite3.connect(self.db)
        rows = con.execute("SELECT * FROM pollen_days ORDER BY day").fetchall()
        con.close()
        self.assertEqual(len(rows), 2)
        self.assertIn(3.6, rows[1])

    def test_without_a_database_only_the_page_is_written(self):
        air.record(self.reading("air", {"now": {"aqi": 42}, "hours": hours(NOW)}), self.root, None)
        self.assertEqual(self.page()["aqi"], 42)
        self.assertFalse(self.db.exists())


class AtWork(unittest.TestCase):
    """run_daemon with the air source plugin made up: the readings reach the database
    subscriber, never an upload, and nothing goes into the readings table."""

    def test_air_and_pollen_reach_the_database_and_no_upload(self):
        readings = [open_meteo_air._reading("air", "x", {"now": {"aqi": 42}, "hours": hours(NOW)}, ["now"], None),
                    open_meteo_air._reading("pollen", "pollen_com", {"forecast": FORECAST, "history": []}, [], None)]
        sent = []
        source = types.SimpleNamespace(NAME="open_meteo_air", enabled=lambda cfg: True,
                                       run=lambda cfg, emit: [emit(r) for r in readings])
        output = types.SimpleNamespace(NAME="windy", enabled=lambda cfg: True,
                                       send=lambda cfg, r: sent.append(r.sensor_id))
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            path = root / "config.ini"
            path.write_text(f"[device]\nwrite_path = {root}\n\n[storage]\ndatabase = {root / 'weather.db'}\n")
            cfg = config.load_config(path)
            before = signal.getsignal(signal.SIGTERM)
            air._OUT.clear()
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
            page = json.loads((root / "air.json").read_text())
            con = sqlite3.connect(root / "weather.db")
            has = con.execute("SELECT count(*) FROM sqlite_master WHERE name = 'readings'").fetchone()[0]
            kept = con.execute("SELECT count(*) FROM readings").fetchone()[0] if has else 0
            air_hours = con.execute("SELECT count(*) FROM air_hours").fetchone()[0]
            con.close()
            text = path.read_text()
        self.assertEqual((page["aqi"], page["pollen_forecast"]["source"]), (42, "pollen.com"))
        self.assertEqual((sent, kept, air_hours), ([], 0, 1))
        self.assertNotIn("[pollen]", text)          # never added as a heard sensor

    def test_the_station_no_longer_starts_a_thread_of_its_own(self):
        source = (ROOT / "cc0ac" / "capture.py").read_text()
        self.assertNotIn("air.run", source)
        self.assertNotIn('name="air"', source)


if __name__ == "__main__":
    unittest.main()
