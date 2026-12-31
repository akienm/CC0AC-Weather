"""1.8.12: one piece talks to a service (SPEC 5.12), and the uploads use it first. A pace
remembers its last call across a restart, so a restarted station waits out the interval
instead of uploading at once (23 of Windy's 24 refusals in a week came within a minute of
a restart); and it honours a service's "wait": Retry-After, Windy's retry_after, a bare 429."""
import configparser
import tempfile
import threading
import time
import unittest
from datetime import datetime, timezone
from email.utils import formatdate
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

from cc0ac import service
from cc0ac.output_plugins import _station, weather_underground, weathercloud, windy
from cc0ac.source_plugins import Reading

# Windy's answer, as it came on Dec 30 2026, but three minutes from now so the wait is still ahead.
WINDY_UNTIL = float(int(time.time()) + 180)
WINDY_429 = ('{"retry_after":"%s.000Z"}'
             % datetime.fromtimestamp(WINDY_UNTIL, timezone.utc).strftime("%Y-%m-%dT%H:%M:%S"))


def reading(**fields) -> Reading:
    return Reading(source_plugin="rtl_433", sensor_id="00001234", type="Atlas",
                   received_utc="2026-12-30T18:00:00Z", raw="", fields=fields or {"temp_f": 50.0})


def cfg(text: str) -> configparser.ConfigParser:
    c = configparser.ConfigParser()
    c.read_string(text)
    return c


class Kept(unittest.TestCase):
    """Each test keeps its paces in a folder of its own, as the running station does."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.folder = Path(self.tmp.name) / "pace"
        service.keep(self.folder)

    def tearDown(self):
        service.STATE_DIR = None
        self.tmp.cleanup()


class APaceRemembersAcrossARestart(Kept):
    def test_a_new_pace_reads_the_last_call(self):
        service.Pace("windy").mark(now=1000)
        again = service.Pace("windy")                       # the station restarted
        self.assertFalse(again.due(300, now=1100))
        self.assertTrue(again.due(300, now=1301))

    def test_a_restarted_station_does_not_upload_at_once(self):
        c = cfg("[windy]\n")
        self.assertIsNotNone(_station.Station("windy", 5).take(c, reading()))
        restarted = _station.Station("windy", 5)
        self.assertIsNone(restarted.take(c, reading()))
        restarted.pace.last -= 301
        self.assertIsNotNone(restarted.take(c, reading()))

    def test_a_wait_survives_a_restart_too(self):
        service.Pace("windy").answered(service.Answer(429, "", retry_at=5000), 300, now=1000)
        self.assertFalse(service.Pace("windy").due(300, now=4999))
        self.assertTrue(service.Pace("windy").due(300, now=5000))

    def test_paces_are_kept_by_name(self):
        service.Pace("windy").mark(now=1000)
        self.assertTrue(service.Pace("pwsweather").due(300, now=1001))


class AServiceSaysWait(unittest.TestCase):
    def test_windys_retry_after(self):
        said = '{"retry_after":"2026-12-31T01:14:01.000Z"}'           # verbatim, from the log
        self.assertEqual(service.retry_at(429, {}, said),
                         datetime(2026, 12, 31, 1, 14, 1, tzinfo=timezone.utc).timestamp())

    def test_retry_after_header_in_seconds(self):
        self.assertEqual(service.retry_at(429, {"Retry-After": "120"}, "", now=1000), 1120)

    def test_retry_after_header_as_a_date(self):
        self.assertEqual(service.retry_at(503, {"Retry-After": formatdate(2000, usegmt=True)}, ""), 2000)

    def test_nothing_said_is_none(self):
        self.assertIsNone(service.retry_at(200, {}, "success"))
        self.assertIsNone(service.retry_at(400, {}, "{not json"))

    def test_a_bare_429_waits_one_interval(self):
        p = service.Pace("x")
        self.assertEqual(p.answered((429, "slow down"), 300, now=1000), 1300)
        self.assertFalse(p.due(300, now=1299))

    def test_a_wait_is_never_longer_than_a_day(self):
        p = service.Pace("x")
        self.assertEqual(p.answered(service.Answer(429, "", retry_at=10 ** 10), 300, now=1000), 1000 + 86400)

    def test_an_ok_answer_starts_no_wait(self):
        p = service.Pace("x")
        self.assertIsNone(p.answered((200, "ok"), 300, now=1000))
        self.assertTrue(p.due(0, now=1000))

    def test_a_clock_that_moved_back_is_not_a_reason_to_wait(self):
        p = service.Pace("x")
        p.mark(now=5000)
        self.assertTrue(p.due(300, now=1000))


class NothingKeptUntilAsked(unittest.TestCase):
    def test_without_keep_a_pace_writes_nothing(self):
        self.assertIsNone(service.STATE_DIR)
        with tempfile.TemporaryDirectory() as d, mock.patch.object(service, "CONFIG_DIR", Path(d)):
            service.Pace("windy").mark()
            self.assertEqual(list(Path(d).iterdir()), [])


class TheUploadsUseIt(Kept):
    def test_windy_holds_off_until_it_said(self):
        c = cfg("[windy]\nenabled = true\nstation_id = s\npassword = p\n")
        windy.station = _station.Station("windy", 5)
        calls = []

        def get(url, params):
            calls.append(params)
            return service.Answer(429, WINDY_429, service.retry_at(429, {}, WINDY_429))

        with mock.patch.object(windy, "get", get):
            windy.send(c, reading())
            windy.station.pace.last -= 301                  # the interval has passed, the wait hasn't
            windy.send(c, reading())
        self.assertEqual(len(calls), 1)
        kept = service.Pace("windy")                        # what a restart would read
        self.assertFalse(kept.due(0))
        self.assertEqual(kept.not_before, WINDY_UNTIL)

    def test_a_stubbed_plain_tuple_429_still_holds(self):
        c = cfg("[windy]\nenabled = true\nstation_id = s\npassword = p\n")
        windy.station = _station.Station("windy", 5)
        with mock.patch.object(windy, "get", lambda url, params: (429, WINDY_429)):
            windy.send(c, reading())
        self.assertEqual(windy.station.pace.not_before, WINDY_UNTIL)

    def test_weatherclouds_429_body_holds(self):
        c = cfg("[weathercloud]\nenabled = true\nweathercloud_id = w\nkey = k\n")
        weathercloud.station = _station.Station("weathercloud", 10)
        with mock.patch.object(weathercloud, "get", lambda url, params: (200, "429")):
            weathercloud.send(c, reading())
        self.assertIsNotNone(weathercloud.station.pace.not_before)

    def test_weather_underground_waits_when_asked(self):
        c = cfg("[weather_underground]\nenabled = true\nstation_id = s\nstation_key = k\n")
        weather_underground.pace = service.Pace("weather_underground")
        calls = []

        def call(url, params, timeout=20):
            calls.append(params)
            return service.Answer(429, "", time.time() + 600)

        with mock.patch.object(service, "call", call):
            weather_underground.send(c, reading())
            weather_underground.send(c, reading())
        self.assertEqual(len(calls), 1)


class TheCallItself(unittest.TestCase):
    """service.call against a real server: the contact header, and a wait read from the answer."""

    def test_call_reads_retry_after_and_sends_who_we_are(self):
        seen = {}

        class Slow(BaseHTTPRequestHandler):
            def do_GET(self):
                seen["agent"], seen["path"] = self.headers.get("User-Agent"), self.path
                self.send_response(429)
                self.send_header("Retry-After", "90")
                self.end_headers()
                self.wfile.write(b"too many")

            def log_message(self, *a):
                pass

        server = ThreadingHTTPServer(("127.0.0.1", 0), Slow)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            before = time.time()
            answer = service.call(f"http://127.0.0.1:{server.server_port}/up", {"ID": "s"})
        finally:
            server.shutdown()
            server.server_close()
        status, body = answer
        self.assertEqual((status, body), (429, "too many"))
        self.assertAlmostEqual(answer.retry_at, before + 90, delta=5)
        self.assertEqual(seen["agent"], service.SOFTWARE)
        self.assertEqual(seen["path"], "/up?ID=s")

    def test_a_server_that_cannot_be_reached_is_status_0(self):
        status, body = service.call("http://127.0.0.1:9/nothing", timeout=2)
        self.assertEqual(status, 0)
        self.assertTrue(body)


if __name__ == "__main__":
    unittest.main()
