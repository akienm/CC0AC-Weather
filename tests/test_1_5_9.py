"""1.5.9: how often the station asks each service on the internet is a setting
(`every`, `forecast_every`, `observation_every`, `alerts_every`, `pollen_every`), never
faster than the service's floor; and Google's pollen is asked every 6 hours, not hourly."""

import configparser
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))

from cc0ac import air, forecast, service as pace   # noqa: E402  (pace.py folded into service.py, 1.8.15)
from cc0ac.transports import online   # noqa: E402


def config(text: str) -> configparser.ConfigParser:
    cfg = configparser.ConfigParser()
    cfg.read_string(text)
    return cfg


class Stop(Exception):
    pass


class Reading(unittest.TestCase):
    def test_the_forms_people_write(self):
        for text, s in [("6h", 21600), ("30m", 1800), ("90s", 90), ("2d", 172800), ("1.5h", 5400),
                        ("45", 2700), ("2 hours", 7200), ("10 min", 600), ("6H", 21600)]:
            self.assertEqual(pace.seconds(text), s, text)

    def test_what_is_not_a_length_of_time(self):
        for text in ["soon", "0", "0h", "-1h", "5x", "", "h"]:
            with self.assertRaises(ValueError, msg=text):
                pace.seconds(text)

    def test_said_back_plainly(self):
        self.assertEqual([pace.say(s) for s in (21600, 1800, 86400, 90)], ["6h", "30m", "1d", "90s"])


class Every(unittest.TestCase):
    def test_unset_is_the_default(self):
        self.assertEqual(pace.every(config("[air]\n"), "air", "every", 3600, 3600), 3600)
        self.assertEqual(pace.every(None, "air", "every", 3600, 3600), 3600)

    def test_slower_is_always_allowed(self):
        self.assertEqual(pace.every(config("[air]\nevery = 3h\n"), "air", "every", 3600, 3600), 10800)

    def test_faster_than_the_floor_is_the_floor_and_says_so(self):
        with self.assertLogs("acurite", "WARNING") as said:
            got = pace.every(config("[online]\nevery = 1m\n"), "online", "every", 900, 900)
        self.assertEqual(got, 900)
        self.assertIn("faster than this service allows; using 15m", said.output[0])

    def test_unreadable_is_the_default_and_says_so(self):
        with self.assertLogs("acurite", "WARNING") as said:
            got = pace.every(config("[forecast]\nalerts_every = often\n"), "forecast", "alerts_every", 600, 120)
        self.assertEqual(got, 600)
        self.assertIn("using the default, 10m", said.output[0])


class Pollen(unittest.TestCase):
    """Google's forecast is daily and its calls count against the keeper's key: every 6 hours.
    pollen.com stays hourly. [air] pollen_every overrides both."""

    def next_fetch(self, google_answers: bool, every=None) -> float:
        day = {"source": "x", "scale": 5, "days": [{"day": "2026-12-10", "index": 1, "types": []}]}
        google = mock.Mock(return_value=day) if google_answers else mock.Mock(side_effect=OSError("down"))
        sources = [("google-pollen", google), ("pollen-com", mock.Mock(return_value=day))]
        with mock.patch.object(air.iolog, "report"), self.assertNoLogs("acurite", "ERROR"):
            return air.fetch_pollen({"errors": {}}, sources, "KEY", None, every)

    def test_google_every_6_hours(self):
        self.assertEqual(self.next_fetch(True), 6 * 3600)

    def test_pollen_com_hourly(self):
        self.assertEqual(self.next_fetch(False), 3600)

    def test_the_setting_wins(self):
        self.assertEqual(self.next_fetch(True, 12 * 3600), 12 * 3600)
        self.assertEqual(self.next_fetch(False, 12 * 3600), 12 * 3600)


class Forecast(unittest.TestCase):
    """The Weather Service loop asks for alerts at [forecast] alerts_every."""

    def alerts_asked(self, ini: str, hours: float = 2) -> tuple[int, list]:
        clock = {"now": 1_800_000_000.0}

        def sleep(s):
            clock["now"] += s
            if clock["now"] >= 1_800_000_000.0 + hours * 3600:
                raise Stop
        point = {"properties": {"observationStations": "s", "forecastHourly": "h", "forecast": "f"},
                 "features": [{"properties": {"stationIdentifier": "KXXX"}}]}
        cfg = config("[station]\nlatitude = 32.7\nlongitude = -108.2\n[forecast]\nsource = nws\n" + ini)
        with tempfile.TemporaryDirectory() as d, \
             mock.patch.object(forecast, "_nws_get", return_value=point), \
             mock.patch.object(forecast, "_hourly", return_value=[]), \
             mock.patch.object(forecast, "_daily", return_value=[]), \
             mock.patch.object(forecast, "_observation", return_value={}), \
             mock.patch.object(forecast, "_alerts", return_value=[]) as alerts, \
             mock.patch.object(forecast.time, "time", side_effect=lambda: clock["now"]), \
             mock.patch.object(forecast.time, "sleep", side_effect=sleep), \
             mock.patch.object(forecast.iolog, "report"), \
             self.assertLogs("acurite", "INFO") as said:
            forecast.log.info("start")
            with self.assertRaises(Stop):
                forecast.run_forecast(cfg, Path(d))
        return alerts.call_count, said.output

    def test_the_default_is_every_10_minutes(self):
        self.assertEqual(self.alerts_asked("")[0], 12)

    def test_the_setting_is_used(self):
        self.assertEqual(self.alerts_asked("alerts_every = 30m\n")[0], 4)

    def test_slow_alerts_are_named_in_the_log(self):
        n, said = self.alerts_asked("alerts_every = 2h\n", hours=4)
        self.assertEqual(n, 2)
        self.assertTrue(any("can reach the page up to 2h late" in line for line in said))

    def test_never_faster_than_the_floor(self):
        self.assertEqual(self.alerts_asked("alerts_every = 10s\n")[0], 60)   # every 2 minutes


class Online(unittest.TestCase):
    def wait(self, ini: str) -> float:
        cfg = config("[station]\nlatitude = 32.7\nlongitude = -108.2\n[online]\nsource = open-meteo\n" + ini)
        with mock.patch.object(online, "_open_meteo", side_effect=OSError("x")), \
             mock.patch.object(online.time, "sleep", side_effect=Stop) as slept, \
             self.assertLogs("acurite", "WARNING"):
            with self.assertRaises(Stop):
                online.run(cfg, lambda r: None)
        return slept.call_args.args[0]

    def test_a_failure_still_retries_in_5_minutes(self):
        self.assertEqual(self.wait("every = 1h\n"), online.RETRY_S)


class OnlineSuccess(unittest.TestCase):
    def wait(self, ini: str) -> float:
        cfg = config("[station]\nlatitude = 32.7\nlongitude = -108.2\n[online]\nsource = open-meteo\n" + ini)
        with mock.patch.object(online, "_open_meteo", return_value={}), \
             mock.patch.object(online, "open_meteo_reading", return_value=None), \
             mock.patch.object(online.time, "sleep", side_effect=Stop) as slept:
            with self.assertRaises(Stop):
                online.run(cfg, lambda r: None)
        return slept.call_args.args[0]

    def test_default_and_setting_and_floor(self):
        self.assertEqual(self.wait(""), online.OPEN_METEO_EVERY_S)
        self.assertEqual(self.wait("every = 1h\n"), 3600)
        with self.assertLogs("acurite", "WARNING"):
            self.assertEqual(self.wait("every = 1m\n"), online.OPEN_METEO_FLOOR_S)


class Wired(unittest.TestCase):
    """run_daemon hands [air] every and pollen_every to air.run."""

    def asked(self, ini: str) -> dict:
        import signal
        from cc0ac import capture, config as station_config
        got = {}
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            path = root / "config.ini"
            path.write_text(f"[device]\nwrite_path = {root}\n[station]\nlatitude = 32.7\nlongitude = -108.2\n"
                            f"[air]\nenabled = true\npollen_zip = 12345\n{ini}")
            cfg = station_config.load_config(path)
            before = signal.getsignal(signal.SIGTERM)
            try:
                source = mock.Mock(NAME="none", enabled=lambda cfg: True, run=lambda cfg, emit: None)
                with mock.patch.object(capture, "load_sources", return_value=[source]), \
                     mock.patch.object(capture, "load_outputs", return_value=[]), \
                     mock.patch.object(capture.iolog, "keep"), mock.patch.object(capture.service, "keep"), \
                     mock.patch.object(capture.alerts, "service_started", return_value="started"), \
                     mock.patch.object(capture.alerts, "service_stopping", return_value="stopping"), \
                     mock.patch.object(capture.climate, "run"), \
                     mock.patch.object(air, "run", side_effect=lambda *a, **k: got.update(k)):
                    capture.run_daemon(cfg, path)
                    for _ in range(100):      # air.run is started on its own thread
                        if got:
                            break
                        time.sleep(0.02)
            finally:
                signal.signal(signal.SIGTERM, before)
        return got

    def test_unset(self):
        got = self.asked("")
        self.assertEqual((got["every"], got["pollen_every"]), (air.EVERY_S, None))

    def test_set(self):
        got = self.asked("every = 2h\npollen_every = 12h\n")
        self.assertEqual((got["every"], got["pollen_every"]), (7200, 43200))


if __name__ == "__main__":
    unittest.main()
