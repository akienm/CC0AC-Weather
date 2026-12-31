"""1.8.11: saddlebags (SPEC 5.2, 5.11 step 1). The sensor emits and the transport carries: each
reading carries one saddlebag per transport that carried it, packed by that transport, shaped
as the transport publishes (BAG_KEYS + its SADDLEBAG). The hub's bag is its post as it came, so
it can be passed on unchanged; reception is counted from the bags, one receiver per bag."""
import configparser
import json
import tempfile
import threading
import time
import unittest
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

from cc0ac import recorder
from cc0ac.sources import BAG_KEYS, Reading, acurite_access, console_upload, online, rtl_433, saddlebag

HERE = Path(__file__).resolve().parent.parent
AT = "2026-12-30T18:00:00Z"
HUB_QUERY = "id=24C86E0A1B2C&sensor=00001234&mt=Atlas&tempf=50&humidity=40&dateutc=2026-12-30%2017:59:58"


def shape(module) -> tuple:
    return BAG_KEYS + tuple(module.SADDLEBAG)


class EachTransportPacksItsOwn(unittest.TestCase):
    def test_the_hub(self):
        r = acurite_access.reading(HUB_QUERY, AT)
        self.assertEqual(len(r.saddlebags), 1)
        bag = r.saddlebags[0]
        self.assertEqual(tuple(bag), shape(acurite_access))
        self.assertEqual((bag["transport"], bag["receiver"], bag["received_utc"], bag["sensor_utc"]),
                         ("acurite-access", "24C86E0A1B2C", AT, "2026-12-30 17:59:58Z"))   # the hub's own, as before

    def test_the_radio(self):
        line = json.dumps({"time": "2026-12-30 17:59:59", "model": "Acurite-5n1", "id": 1234, "channel": "A",
                           "message_type": 56, "temperature_F": 50.0, "humidity": 40, "wind_avg_km_h": 0,
                           "freq": 433.92, "rssi": -0.1, "snr": 21.3, "noise": -21.4, "mic": "CHECKSUM"})
        got = list(rtl_433.readings([line], "rtl_433 dongle 0", rtl_433.RainCounter(None)))
        self.assertEqual(len(got), 1)
        bag = got[0].saddlebags[0]
        self.assertEqual(tuple(bag), shape(rtl_433))
        self.assertEqual((bag["transport"], bag["receiver"], bag["model"], bag["frequency_mhz"], bag["snr_db"],
                          bag["noise_db"], bag["line"]),
                         ("rtl_433", "rtl_433 dongle 0", "Acurite-5n1", 433.92, 21.3, -21.4, line))

    def test_the_console_and_no_key_in_its_bag(self):
        params = {"ID": "KXX1", "PASSWORD": "hunter2", "tempf": "50", "humidity": "40",
                  "dateutc": "2026-12-30 17:59:00"}
        got = console_upload.readings(params, "GET", AT, console_upload._shown(params))
        self.assertTrue(got)
        for r in got:
            bag = r.saddlebags[0]
            self.assertEqual(tuple(bag), shape(console_upload))
            self.assertEqual((bag["transport"], bag["method"]), ("console", "GET"))
            self.assertNotIn("hunter2", json.dumps(bag))

    def test_the_web_services(self):
        meteo = json.dumps({"utc_offset_seconds": -25200,
                            "current": {"time": "2026-12-30T10:45", "temperature_2m": 50.0}})
        bag = online.open_meteo_reading(meteo).saddlebags[0]
        self.assertEqual(tuple(bag), shape(online))
        self.assertEqual((bag["transport"], bag["receiver"], bag["sensor_utc"]),
                         ("online", "api.open-meteo.com", "2026-12-30T17:45:00Z"))

    def test_a_reading_made_without_one_gets_the_common_keys(self):
        r = Reading(source="import-wu", sensor_id="s", type="Atlas", received_utc=AT, raw="x", receiver="import")
        self.assertEqual(r.saddlebags, [{"transport": "import-wu", "receiver": "import", "received_utc": AT,
                                         "sensor_utc": None}])


class TheHubsBagIsItsPostAsItCame(unittest.TestCase):
    def posted(self, query: str, body: bytes | None):
        heard, relay = [], acurite_access._relay
        acurite_access._relay = lambda *a: (200, "application/json", b"{}")
        cfg = configparser.ConfigParser()
        with tempfile.TemporaryDirectory() as d:
            cfg.read_dict({"hub": {"raw_dir": d, "relay": "false"}})
            httpd = ThreadingHTTPServer(("127.0.0.1", 0), acurite_access._make_hub_handler(
                cfg, lambda r: heard.append(r) or {"type": r.type, "name": "n", "fields": r.fields}))
            threading.Thread(target=httpd.serve_forever, daemon=True).start()
            try:
                req = urllib.request.Request(
                    f"http://127.0.0.1:{httpd.server_port}/weatherstation/updateweatherstation?{query}", data=body,
                    headers={"User-Agent": "AcuRite-Access/051", "Content-Type": "application/x-www-form-urlencoded"})
                urllib.request.urlopen(req, timeout=10).read()
            finally:
                httpd.shutdown()
                httpd.server_close()
                acurite_access._relay = relay
        self.assertEqual(len(heard), 1)
        return heard[0].saddlebags[0]

    def test_a_get(self):
        bag = self.posted("id=X&sensor=1&mt=Atlas&tempf=50", None)
        self.assertEqual((bag["method"], bag["path"], bag["body"], bag["user_agent"]),
                         ("GET", "/weatherstation/updateweatherstation?id=X&sensor=1&mt=Atlas&tempf=50", None,
                          "AcuRite-Access/051"))

    def test_a_post_keeps_its_body(self):
        bag = self.posted("id=X", b"sensor=1&mt=Atlas&tempf=50")
        self.assertEqual((bag["method"], bag["path"], bag["body"], bag["content_type"]),
                         ("POST", "/weatherstation/updateweatherstation?id=X", "sensor=1&mt=Atlas&tempf=50",
                          "application/x-www-form-urlencoded"))

    def test_read_back_from_the_raw_log(self):
        with tempfile.TemporaryDirectory() as d:
            Path(d, "2026-12-30.log").write_text(
                f"{AT}\tGET /weatherstation/updateweatherstation?{HUB_QUERY}\n", encoding="utf-8")
            cfg = configparser.ConfigParser()
            cfg.read_dict({"hub": {"raw_dir": d}})
            got = [r for r in acurite_access.raw_readings(cfg) if r is not None]
        self.assertEqual(len(got), 1)
        self.assertEqual((got[0].saddlebags[0]["method"], got[0].saddlebags[0]["path"]),
                         ("GET", f"/weatherstation/updateweatherstation?{HUB_QUERY}"))


class ReceptionIsCountedFromTheBags(unittest.TestCase):
    def test_one_reading_two_pipes_counts_on_both(self):
        # Now, not AT: recording a reading prunes reception older than the hour.
        now = int(time.time())
        at, later = (time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(t)) for t in (now - 2, now - 1))
        hub = saddlebag("acurite-access", "24C86E0A1B2C", at, None, method="GET", path="/", body=None,
                        content_type=None, user_agent=None)
        radio = saddlebag("rtl_433", "rtl_433 dongle 0", later, None, snr_db=18.0)
        r = Reading(source="acurite-access", sensor_id="00001234", type="Atlas", received_utc=at, raw="q",
                    receiver="24C86E0A1B2C", fields={"temp_f": 50}, saddlebags=[hub, radio])
        rec = recorder.Recorder()
        with tempfile.TemporaryDirectory() as d:
            rec.record_reading(r, Path(d), {})
            rec.close()
        got = rec.reception("00001234", now)
        self.assertEqual(sorted(got), ["hub", "radio"])
        self.assertEqual((got["hub"]["heard"], got["radio"]["heard"], got["radio"]["snr_db"]), (1, 1, 18.0))
        self.assertNotIn("snr_db", got["hub"])


class Published(unittest.TestCase):
    def test_every_transport_publishes_its_bag(self):
        for module in (acurite_access, rtl_433, console_upload, online):
            with self.subTest(module.NAME):
                self.assertIsInstance(module.SADDLEBAG, tuple)
                self.assertFalse(set(module.SADDLEBAG) & set(BAG_KEYS))


if __name__ == "__main__":
    unittest.main()
