"""1.8.20: the forecast, the airport's weather now and the Weather Service's alerts are
sensors; the Weather Service lookup is their source plugin (SPEC 5.2, step 7).

The lookup asks, each part on its own clock, and emits a reading of `forecast`,
`airport` or `weather_alerts`; it stores nothing. The database subscriber keeps
the grid and the sky and writes forecast.json, so the page reads what it read
before. A part that fails is named in the saddlebag; the page keeps its last good
copy and names the error. The uploads never see them.
python3 -m unittest tests/test_1_8_20.py"""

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

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from cc0ac import capture, config, forecast, source_plugin  # noqa: E402
from cc0ac.source_plugins import weather_service  # noqa: E402

POINT = {"properties": {"observationStations": "stations", "forecastHourly": "h", "forecast": "f",
                        "forecastGridData": "grid", "radarStation": "KEPZ"},
         "features": [{"properties": {"stationIdentifier": "KSVC", "name": "Airport"},
                       "geometry": {"coordinates": [-108.2, 32.6]}}]}
EVERY = {"point": 86400, "forecast": 3600, "grid": 3600, "observation": 1200, "alerts": 600}


def nws(url, contact):
    if url == "grid":
        return {"properties": {"updateTime": "2027-01-01T00:00:00+00:00"}}
    return POINT


class Clock:
    def __init__(self):
        self.now = 1_800_000_000.0

    def time(self):
        return self.now


class TheTransport(unittest.TestCase):
    def setUp(self):
        self.clock = Clock()
        for p in (mock.patch.object(weather_service.iolog, "report"),
                  mock.patch.object(weather_service.time, "time", side_effect=self.clock.time),
                  mock.patch.object(forecast, "_hourly", return_value=[{"h": 1}]),
                  mock.patch.object(forecast, "_daily", return_value=[{"d": 1}]),
                  mock.patch.object(forecast, "_observation", return_value={"station": "KSVC", "sky": "Cloudy"}),
                  mock.patch.object(forecast, "_alerts", return_value=[{"event": "Wind Advisory"}]),
                  mock.patch.object(weather_service.snow, "fetch_metars", return_value=[{"m": 1}])):
            p.start()
            self.addCleanup(p.stop)
        self.lookup = weather_service.Lookup(32.7, -108.2, "test", EVERY)

    def test_it_is_a_transport_plugin_named_for_its_log(self):
        self.assertIn("weather_service", source_plugin.plugin_names())
        plugin = source_plugin.load("weather_service")
        self.assertEqual((plugin.NAME, plugin.SECTION), ("weather_service", "forecast"))
        self.assertEqual(plugin.SADDLEBAG, ("asked", "errors"))

    def test_a_round_is_one_reading_a_sensor_each_with_its_saddlebag(self):
        with mock.patch.object(forecast, "_nws_get", side_effect=nws):
            got = {r.sensor_id: r for r in self.lookup.round()}
        self.assertEqual(sorted(got), ["airport", "forecast", "weather_alerts"])
        fc = got["forecast"]
        self.assertEqual((fc.source_plugin, fc.fields, fc.doc["radar"]), ("weather_service", {}, "KEPZ"))
        self.assertEqual(fc.doc["cards"], {"hourly": [{"h": 1}], "daily": [{"d": 1}]})
        self.assertIn("grid", fc.doc)
        self.assertEqual(fc.saddlebags[0]["asked"], ["point", "forecast", "grid"])
        self.assertEqual(fc.saddlebags[0]["errors"], {})
        self.assertEqual(got["airport"].doc["metars"], [{"m": 1}])
        self.assertEqual(got["weather_alerts"].doc["alerts"], [{"event": "Wind Advisory"}])
        self.assertEqual(got["weather_alerts"].saddlebags[0]["receiver"], "api.weather.gov")

    def test_each_part_waits_for_its_own_clock(self):
        with mock.patch.object(forecast, "_nws_get", side_effect=nws):
            self.lookup.round()
            self.clock.now += 60
            self.assertEqual(self.lookup.round(), [])
            self.clock.now += 600
            self.assertEqual([r.sensor_id for r in self.lookup.round()], ["weather_alerts"])

    def test_a_failed_part_is_named_and_asked_again_in_5_minutes(self):
        with mock.patch.object(forecast, "_nws_get", side_effect=nws), \
             mock.patch.object(forecast, "_alerts", side_effect=OSError("503")):
            got = {r.sensor_id: r for r in self.lookup.round()}
        self.assertEqual(got["weather_alerts"].saddlebags[0]["errors"], {"alerts": "503"})
        self.assertNotIn("alerts", got["weather_alerts"].doc)
        self.assertEqual(self.lookup.due["alerts"], self.clock.now + weather_service.RETRY_S)

    def test_the_metars_failing_never_costs_the_observation(self):
        with mock.patch.object(forecast, "_nws_get", side_effect=nws), \
             mock.patch.object(weather_service.snow, "fetch_metars", side_effect=OSError("down")):
            got = {r.sensor_id: r for r in self.lookup.round()}
        doc = got["airport"].doc
        self.assertEqual((doc["observation"]["station"], doc["metars_error"]), ("KSVC", "down"))
        self.assertEqual(got["airport"].saddlebags[0]["errors"], {})

    def test_without_a_point_nothing_else_is_asked(self):
        with mock.patch.object(forecast, "_nws_get", side_effect=OSError("no route")):
            got = self.lookup.round()
        self.assertEqual([(r.sensor_id, r.saddlebags[0]["errors"]) for r in got], [("forecast", {"point": "no route"})])

    def test_outside_the_us_it_is_open_meteo(self):
        with mock.patch.object(weather_service.online, "open_meteo_forecast", return_value={"daily": [1]}):
            r = weather_service.open_meteo_round(50, 10, "test")
        self.assertEqual((r.sensor_id, r.doc["source"], r.doc["cards"]), ("forecast", "Open-Meteo", {"daily": [1]}))


class TheDatabaseKeeps(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.db = self.root / "weather.db"
        forecast._OUT.clear()

    def tearDown(self):
        self.tmp.cleanup()

    def keep(self, sensor, doc, asked, errors=None):
        forecast.record(weather_service.reading(sensor, "x", doc, asked, errors or {}), self.root, self.db)
        return json.loads((self.root / "forecast.json").read_text())

    def test_the_parts_share_the_page(self):
        self.keep("forecast", {"source": "National Weather Service", "radar": "KEPZ",
                               "cards": {"hourly": [1], "daily": [2]}}, ["point", "forecast"])
        page = self.keep("weather_alerts", {"alerts": [{"event": "Wind Advisory"}]}, ["alerts"])
        self.assertEqual((page["radar"], page["hourly"], page["alerts"][0]["event"], page["errors"]),
                         ("KEPZ", [1], "Wind Advisory", {}))
        self.assertIn("window.ACURITE_FORECAST", (self.root / "forecast.js").read_text())

    def test_a_failed_part_keeps_its_last_good_copy_and_is_named(self):
        self.keep("weather_alerts", {"alerts": [{"event": "Wind Advisory"}]}, ["alerts"])
        page = self.keep("weather_alerts", {}, ["alerts"], {"alerts": "503"})
        self.assertEqual(page["alerts"][0]["event"], "Wind Advisory")
        self.assertTrue(page["errors"]["alerts"].endswith(": 503"))
        page = self.keep("forecast", {"cards": {"daily": [3]}}, ["forecast"])
        self.assertIn("alerts", page["errors"])          # another part's success never clears it
        page = self.keep("weather_alerts", {"alerts": []}, ["alerts"])
        self.assertEqual(page["errors"], {})

    def test_the_sky_goes_into_the_database(self):
        obs = {"station": "KSVC", "time": "2027-01-01T12:00:00+00:00", "cover_pct": 75, "sky": "Cloudy"}
        with mock.patch.object(forecast.forecast_check, "keep_sky") as kept:
            self.keep("airport", {"observation": obs}, ["observation"])
        self.assertEqual(kept.call_args[0][1], obs)

    def test_the_airport_water_is_worked_out_from_its_metars(self):
        obs = {"station": "KSVC"}
        with mock.patch.object(forecast.snow, "airport_water", return_value={"water_in": 0.12}), \
             mock.patch.object(forecast.forecast_check, "keep_sky"):
            page = self.keep("airport", {"observation": obs, "metars": [{"m": 1}]}, ["observation"])
            self.assertEqual(page["snow"]["airport"]["water_in"], 0.12)
            page = self.keep("airport", {"observation": obs, "metars_error": "down"}, ["observation"])
        self.assertEqual(page["snow"]["airport_error"], "down")


class AtWork(unittest.TestCase):
    """run_daemon with the Weather Service source plugin made up: the readings reach the
    database subscriber, never an upload, and nothing goes into the readings table."""

    def test_the_forecast_reaches_the_database_and_no_upload(self):
        readings = [weather_service.reading("forecast", "x", {"source": "National Weather Service", "radar": "KEPZ",
                                                              "cards": {"daily": [{"d": 1}]}}, ["point", "forecast"], {}),
                    weather_service.reading("weather_alerts", "x", {"alerts": []}, ["alerts"], {})]
        sent = []
        source = types.SimpleNamespace(NAME="weather_service", enabled=lambda cfg: True,
                                       run=lambda cfg, emit: [emit(r) for r in readings])
        output = types.SimpleNamespace(NAME="windy", enabled=lambda cfg: True,
                                       send=lambda cfg, r: sent.append(r.sensor_id))
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            path = root / "config.ini"
            path.write_text(f"[device]\nwrite_path = {root}\n\n[storage]\ndatabase = {root / 'weather.db'}\n")
            cfg = config.load_config(path)
            before = signal.getsignal(signal.SIGTERM)
            forecast._OUT.clear()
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
            page = json.loads((root / "forecast.json").read_text())
            con = sqlite3.connect(root / "weather.db")
            has = con.execute("SELECT count(*) FROM sqlite_master WHERE name = 'readings'").fetchone()[0]
            kept = con.execute("SELECT count(*) FROM readings").fetchone()[0] if has else 0
            con.close()
            text = path.read_text()
        self.assertEqual((page["radar"], page["daily"], page["alerts"]), ("KEPZ", [{"d": 1}], []))
        self.assertEqual((sent, kept), ([], 0))
        self.assertNotIn("[airport]", text)          # never added as a heard sensor
        self.assertNotIn("[weather_alerts]", text)

    def test_the_station_no_longer_starts_a_thread_of_its_own(self):
        source = (ROOT / "cc0ac" / "capture.py").read_text()
        self.assertNotIn("run_forecast", source)


class WithoutAPlace(unittest.TestCase):
    def test_no_latitude_means_no_forecast_and_a_warning(self):
        cfg = configparser.ConfigParser()
        cfg.read_string("[forecast]\nenabled = true\n")
        emitted = []
        with self.assertLogs("acurite", "WARNING") as said:
            weather_service.carry(cfg, emitted.append)
        self.assertEqual(emitted, [])
        self.assertIn("latitude/longitude are not set", said.output[0])


if __name__ == "__main__":
    unittest.main()
