"""
1.8.14: AcuRite is a subscriber (SPEC 5.6, 5.7, 5.11 step 3).

The station answers the hub itself, at once. Passing the post on to AcuRite is the
acurite subscriber's, from the reading's hub saddlebag, after the database has it.
AcuRite asks Weather Underground "are you sending?" and, if so, asks the owner which
of them should upload the hub's readings; Weather Underground asks the other
subscribers whether a reading already reaches it through them, and never knows who.
A station that relayed before keeps relaying; a new one starts with AcuRite off.
"""

import configparser
import json
import shutil
import sys
import tempfile
import threading
import time
import unittest
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from cc0ac import config, sanity, sensor_config, service, subscriber   # noqa: E402
from cc0ac.source_plugins import Reading, acurite_access, rtl_433   # noqa: E402,F401
from cc0ac.output_plugins import acurite, weather_underground   # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
PATH = "/weatherstation/updateweatherstation"
QUERY = "id=24C86E0B0000&sensor=00001234&mt=5N1x31&tempf=50&windspeedmph=3&windgustmph=200"
UA = "Atlas/051"


def now_utc() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def cfg_of(**sections) -> configparser.ConfigParser:
    cfg = configparser.ConfigParser()
    cfg.read_dict({"hub": {}, **sections})
    return cfg


def hub_reading(method="GET", body=None, ctype=None, received=None, agent=UA, suspect=None) -> Reading:
    path = f"{PATH}?{QUERY}" if method == "GET" else PATH
    query = QUERY if method == "GET" else body
    r = acurite_access.reading(query, received or now_utc(), method, path, body, ctype, agent)
    r.suspect = suspect or {}
    return r


class Recording:
    """service.call, recorded; answers what it is told to."""

    def __init__(self, status=200, text='{"timezone":"-07:00"}'):
        self.calls, self.status, self.text = [], status, text

    def __call__(self, url, params=None, body=None, headers=None, timeout=20):
        self.calls.append({"url": url, "params": params, "body": body, "headers": headers or {}})
        return service.Answer(self.status, self.text)


class TheHubIsAnsweredAtOnce(unittest.TestCase):
    """The hub's post is answered by the station, with no call to AcuRite on its way."""

    def post(self, cfg_extra=None):
        heard = []
        with tempfile.TemporaryDirectory() as d, \
                mock.patch.object(service, "call", side_effect=AssertionError("the hub's answer waited on a call")):
            cfg = cfg_of(hub={"raw_dir": d, **(cfg_extra or {})}, acurite={"enabled": "true"})
            httpd = ThreadingHTTPServer(("127.0.0.1", 0), acurite_access._make_hub_handler(
                cfg, lambda r: heard.append(r) or {"type": r.type, "name": "n", "fields": r.fields}))
            threading.Thread(target=httpd.serve_forever, daemon=True).start()
            try:
                with urllib.request.urlopen(urllib.request.Request(
                        f"http://127.0.0.1:{httpd.server_port}{PATH}?{QUERY}", headers={"User-Agent": UA}),
                        timeout=10) as resp:
                    return resp.status, json.loads(resp.read()), heard
            finally:
                httpd.shutdown()
                httpd.server_close()

    def test_the_timezone_without_asking_acurite(self):
        status, said, heard = self.post()
        self.assertEqual(status, 200)
        self.assertEqual(list(said), ["timezone"])
        self.assertEqual(len(heard), 1)

    def test_even_with_the_old_relay_setting_on(self):
        status, said, _ = self.post({"relay": "true"})
        self.assertEqual((status, list(said)), (200, ["timezone"]))

    def test_the_relay_code_is_gone_from_the_hub(self):
        self.assertFalse(hasattr(acurite_access, "_relay"))
        src = (ROOT / "cc0ac/source_plugins/acurite_access.py").read_text()
        handler = src[src.index("def _make_hub_handler"):src.index("def _hub_tls_context")]
        self.assertNotIn("urlopen", src)
        self.assertNotIn("relay", handler.replace("not a relay", ""))


class AcuRiteGetsThePostAsItCame(unittest.TestCase):
    def test_a_get(self):
        url, body, headers = acurite.forwarded(cfg_of(), hub_reading())
        self.assertEqual(url, f"{acurite.URL}{PATH}?{QUERY}")
        self.assertIsNone(body)
        self.assertEqual(headers, {"User-Agent": UA})

    def test_a_post_with_its_form_body(self):
        form = "application/x-www-form-urlencoded"
        url, body, headers = acurite.forwarded(cfg_of(), hub_reading("POST", QUERY, form))
        self.assertEqual((url, body, headers), (acurite.URL + PATH, QUERY.encode(), {"User-Agent": UA, "Content-Type": form}))

    def test_a_post_with_no_body_is_still_a_post(self):
        # The hub handler hands on None for an empty body (body.decode() if body else None).
        r = acurite_access.reading(QUERY, now_utc(), "POST", PATH, None, None, UA)
        _url, body, _h = acurite.forwarded(cfg_of(), r)
        self.assertEqual(body, b"")

    def test_the_address_can_be_set(self):
        url, _b, _h = acurite.forwarded(cfg_of(acurite={"url": "https://example.test/"}), hub_reading())
        self.assertTrue(url.startswith("https://example.test/weatherstation/"))

    def test_the_old_relay_url_still_counts(self):
        url, _b, _h = acurite.forwarded(cfg_of(hub={"relay_url": "https://old.test"}), hub_reading())
        self.assertTrue(url.startswith("https://old.test/weatherstation/"))

    def test_held_back_values_are_taken_out_when_asked(self):
        suspect = {"wind_gust_mph": {"value": 200, "why": "x"}}
        cfg = cfg_of(sanity={"hold_back_from_acurite": "yes"})
        url, _b, _h = acurite.forwarded(cfg, hub_reading(suspect=suspect))
        self.assertNotIn("windgustmph", url)
        self.assertIn("windspeedmph=3", url)
        form = "application/x-www-form-urlencoded"
        _u, body, _h = acurite.forwarded(cfg, hub_reading("POST", QUERY, form, suspect=suspect))
        self.assertNotIn(b"windgustmph", body)

    def test_otherwise_held_back_values_go_too(self):
        url, _b, _h = acurite.forwarded(cfg_of(), hub_reading(suspect={"wind_gust_mph": {"value": 200, "why": "x"}}))
        self.assertIn("windgustmph=200", url)

    def test_not_a_reading_another_pipe_carried(self):
        r = Reading(source_plugin="rtl_433", sensor_id="1234", type="5N1x31", received_utc=now_utc(), raw="{}", receiver="radio")
        self.assertIsNone(acurite.forwarded(cfg_of(), r))

    def test_not_one_read_back_from_the_raw_logs(self):
        self.assertIsNone(acurite.forwarded(cfg_of(), hub_reading(agent=None)))

    def test_not_an_old_one(self):
        old = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() - 2 * acurite.FRESH_S))
        self.assertIsNone(acurite.forwarded(cfg_of(), hub_reading(received=old)))


class WhatAcuRiteSays(unittest.TestCase):
    def send(self, status, text):
        call = Recording(status, text)
        with mock.patch.object(service, "call", call), mock.patch.object(acurite, "report") as report, \
                self.assertLogs("acurite", "INFO") as logs:
            acurite.log.info("start")
            acurite.send(cfg_of(), hub_reading())
        return call, report, [r for r in logs.output if "new" in r]

    def test_the_timezone_is_usual(self):
        call, report, new = self.send(200, '{"timezone":"-07:00"}')
        self.assertEqual(len(call.calls), 1)
        self.assertEqual(call.calls[0]["headers"]["User-Agent"], UA)
        self.assertTrue(report.call_args[0][1])
        self.assertEqual(new, [])

    def test_an_empty_answer_is_usual(self):
        self.assertEqual(self.send(200, "{}")[2], [])

    def test_anything_else_is_logged(self):
        self.assertEqual(len(self.send(200, '{"firmware":"052"}')[2]), 1)
        self.assertEqual(len(self.send(500, "oops")[2]), 1)

    def test_a_refusal_is_reported_as_one(self):
        _c, report, _n = self.send(403, "Invalid checkin data")
        self.assertFalse(report.call_args[0][1])

    def test_a_reading_it_doesnt_pass_on_calls_nothing(self):
        call = Recording()
        with mock.patch.object(service, "call", call):
            acurite.send(cfg_of(), hub_reading(agent=None))
        self.assertEqual(call.calls, [])


class ChosenOrNot(unittest.TestCase):
    def test_its_own_setting_decides(self):
        self.assertTrue(acurite.enabled(cfg_of(acurite={"enabled": "true"}, hub={"relay": "false"})))
        self.assertFalse(acurite.enabled(cfg_of(acurite={"enabled": "false"}, hub={"relay": "true"})))

    def test_without_one_the_old_relay_setting(self):
        self.assertTrue(acurite.enabled(cfg_of(hub={"relay": "true"})))
        self.assertFalse(acurite.enabled(cfg_of(hub={"relay": "false"})))

    def test_never_with_the_hub_off(self):
        self.assertFalse(acurite.enabled(cfg_of(acurite={"enabled": "true"}, hub={"enabled": "false"})))

    def test_a_new_station_starts_without_it(self):
        cfg = configparser.ConfigParser()
        cfg.read(ROOT / "config.ini.example")
        self.assertFalse(acurite.enabled(cfg))
        self.assertFalse(cfg.has_option("hub", "relay"))


def wu_on(**more) -> dict:
    return {"weather_underground": {"enabled": "true", "station_id": "KX", "station_key": "k"}, **more}


class AskingNotReaching(unittest.TestCase):
    def test_acurite_asks_when_wu_is_sending(self):
        cfg = cfg_of(**wu_on(acurite={"enabled": "true"}))
        asked = []
        got = acurite.questions(cfg, lambda name: asked.append(name) or True)
        self.assertEqual(asked, ["weather_underground"])
        self.assertEqual(got, [acurite.QUESTION])

    def test_through_the_listing(self):
        cfg = cfg_of(**wu_on(acurite={"enabled": "true"}))
        entry = next(e for e in subscriber.listing(cfg) if e["name"] == "acurite")
        self.assertEqual(entry["questions"], [acurite.QUESTION])

    def test_not_when_wu_is_not(self):
        self.assertEqual(acurite.questions(cfg_of(acurite={"enabled": "true"}), lambda n: False), [])

    def test_not_once_answered(self):
        for answer in ("no", "yes"):
            cfg = cfg_of(**wu_on(acurite={"enabled": "true", "sends_to_weather_underground": answer}))
            self.assertEqual(acurite.questions(cfg, lambda n: True), [], answer)

    def test_not_when_acurite_is_off(self):
        self.assertEqual(acurite.questions(cfg_of(**wu_on(acurite={"enabled": "false"})), lambda n: True), [])

    def test_wu_never_names_acurite(self):
        src = (ROOT / "cc0ac/output_plugins/weather_underground.py").read_text().replace('getLogger("acurite")', "")
        self.assertNotIn("acurite", src.lower())


class OneUploadOfEachReading(unittest.TestCase):
    """Weather Underground leaves a reading to whoever says it already reaches WU."""

    def setUp(self):
        self.folder = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.folder)
        service.keep(self.folder)
        self.addCleanup(setattr, service, "STATE_DIR", None)
        self.addCleanup(setattr, weather_underground, "pace", weather_underground.pace)
        weather_underground.pace = service.Pace("weather_underground")

    def wu_sends(self, reading, acurite_settings) -> bool:
        call = Recording(200, "success")
        cfg = cfg_of(**wu_on(acurite=acurite_settings))
        with mock.patch.object(service, "call", call), mock.patch.object(weather_underground, "report"):
            weather_underground.send(cfg, reading)
        return bool(call.calls)

    def radio(self) -> Reading:
        return Reading(source_plugin="rtl_433", sensor_id="1234", type="Atlas", received_utc=now_utc(), raw="{}",
                       fields={"temp_f": 50.0}, receiver="radio")

    def hub(self) -> Reading:
        r = hub_reading()
        r.type, r.fields = "Atlas", {"temp_f": 50.0}
        return r

    def test_the_hubs_readings_wait_while_unanswered(self):
        self.assertFalse(self.wu_sends(self.hub(), {"enabled": "true"}))

    def test_and_go_to_acurite_when_the_owner_says_it_uploads(self):
        self.assertFalse(self.wu_sends(self.hub(), {"enabled": "true", "sends_to_weather_underground": "yes"}))

    def test_we_upload_them_when_the_owner_says_acurite_doesnt(self):
        self.assertTrue(self.wu_sends(self.hub(), {"enabled": "true", "sends_to_weather_underground": "no"}))

    def test_we_upload_them_when_acurite_is_off(self):
        self.assertTrue(self.wu_sends(self.hub(), {"enabled": "false"}))

    def test_the_radios_readings_always_go(self):
        self.assertTrue(self.wu_sends(self.radio(), {"enabled": "true"}))

    def test_already_sent_to_names_who(self):
        cfg = cfg_of(acurite={"enabled": "true"})
        self.assertEqual(subscriber.already_sent_to(cfg, "weather_underground", self.hub()), ["acurite"])
        self.assertEqual(subscriber.already_sent_to(cfg, "weather_underground", self.radio()), [])
        self.assertEqual(subscriber.already_sent_to(cfg, "windy", self.hub()), [])


class NothingChangesTheDayItUpdates(unittest.TestCase):
    """add_new_settings writes [acurite] as the station behaved: relaying if a hub posted to it."""

    def added(self, hub: str, hub_logs: bool) -> configparser.ConfigParser:
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "config.ini"
            path.write_text("[station]\nname = x\n" + hub)
            if hub_logs:
                (Path(d) / "hub-raw").mkdir()
                (Path(d) / "hub-raw" / "2026-12-30.log").write_text("GET /x\n")
            names = config.add_new_settings(path)
            self.assertIn("acurite", names)
            cfg = config.read_config(path)
        return cfg

    def test_a_station_the_hub_posts_to_keeps_relaying(self):
        self.assertTrue(acurite.enabled(self.added("[hub]\nrelay = true\n", True)))

    def test_also_with_the_old_default(self):
        self.assertTrue(acurite.enabled(self.added("[hub]\nport = 443\n", True)))

    def test_one_that_turned_the_relay_off_stays_off(self):
        self.assertFalse(acurite.enabled(self.added("[hub]\nrelay = false\n", True)))

    def test_one_no_hub_ever_posted_to_starts_off(self):
        self.assertFalse(acurite.enabled(self.added("[hub]\nrelay = true\n", False)))

    def test_one_with_no_hub_section_starts_off(self):
        self.assertFalse(acurite.enabled(self.added("", True)))

    def test_only_the_acurite_enabled_line_changes(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "config.ini"
            path.write_text("[station]\nname = x\n[hub]\nrelay = true\n")
            (Path(d) / "hub-raw").mkdir()
            (Path(d) / "hub-raw" / "a.log").write_text("x")
            config.add_new_settings(path)
            cfg = config.read_config(path)
        self.assertFalse(cfg.getboolean("weather_underground", "enabled"))
        self.assertTrue(cfg.getboolean("acurite", "enabled"))


class TheSetupPageChooses(unittest.TestCase):
    def test_ticked_and_unticked(self):
        from cc0ac import wizard
        text = "[station]\nname = x\n[hub]\nenabled = true\nrelay = true\nrelay_url = https://old.test\n"
        for ticked in (True, False):
            out = wizard.apply_setup(text, {"hub": True, "acurite": ticked})
            cfg = configparser.ConfigParser()
            cfg.read_string(out)
            self.assertEqual(acurite.enabled(cfg), ticked)
            self.assertFalse(cfg.has_option("hub", "relay"))        # one setting says, not two
            self.assertEqual(cfg.get("hub", "relay_url"), "https://old.test")

    def test_the_page_shows_what_acurite_says(self):
        from cc0ac import wizard
        cfg = cfg_of(acurite={"enabled": "true"})
        self.assertTrue(wizard._subscriber_sending(cfg, "acurite"))
        self.assertFalse(wizard._subscriber_sending(cfg_of(acurite={"enabled": "false"}), "acurite"))
        page = (ROOT / "setup.html").read_text()
        self.assertIn('id="acurite_on"', page)
        self.assertIn("state.current.acurite", page)


class ASettingsSectionNotASensor(unittest.TestCase):
    def test_every_subscribers_section_is_the_programs(self):
        for name in subscriber.plugin_names():
            self.assertFalse(sensor_config.is_sensor(name), name)
            self.assertEqual(config.namespace_name(name), f"output_plugin.{name}", name)


if __name__ == "__main__":
    unittest.main()
