"""1.8.0: the status page (status.html) drawn from display/status.ini and its filelets by the
shared renderer, the station's qjs here, the browser on the page."""

import copy
import json
import os
import time
import unittest

from cc0ac import display, names, render

NOW = 1798503600000      # 2026-12-29T00:20:00Z: 5:20 PM in Denver

STATUS = {
    "title": "Test Station", "version": "1.8.0/1", "now": "2026-12-29T00:18:39Z", "timezone": "MST",
    "started": "2026-12-28T21:02:14Z", "uptime_s": 11785, "machine_uptime_s": 3801600,
    "readings_written": "2026-12-29T00:18:39Z",
    "history": {"first": "2021-03-22T06:04:51Z", "readings": 3860958, "sensors": 8, "bytes": 4289994400},
    "sensors": [{
        "id": "00005358", "name": "Living Room", "type": "tower", "updated": "2026-12-29T00:18:30Z",
        "battery": "normal", "calibration": None, "held_back_24h": 0,
        "suspect": {"temperature": {"why": "jumped 40° in a minute"}, "humidity": {"why": "worked out from the dew point"}},
        "reception": {"hub": {"heard": 12, "every_s": 300.0, "percent": 100},
                      "radio": {"heard": 211, "every_s": 16.2, "percent": 95, "snr_db": 21.9}},
        "logs": {"hub": {"f": "hub-raw/2026-12-29.log", "find": "sensor=00005358"},
                 "radio": {"f": "radio-raw/2026-12-29.log", "find": "\"id\" : 5358,"}},
    }],
    "sources": [{"name": "hub", "last": "2026-12-28T20:00:00Z", "logs": ["hub-raw/2026-12-29.log"]},
                {"name": "radio", "last": "2026-12-29T00:18:30Z", "logs": []}],
    "sends": [{"name": "windy", "day": "2026-12-29", "ok_count": 4, "failed_count": 2,
               "last": {"at": "2026-12-29T00:10:00Z", "ok": False, "detail": "503 <busy>"},
               "last_ok": "2026-12-29T00:05:00Z", "logs": ["sent/windy/2026-12-29.log"]}],
    "warnings": ["low", "The radio <stopped> & restarted"],
    "backup": {"at": "2026-12-28T10:00:00Z", "ok": False, "problem": "the NAS didn't answer"},
    "charts": {"since": "2026-12-24T19:49:57Z",
               "today": {"asked": 153, "made": 79, "made_s": 26.261, "last_s": 0.361, "most_s": 0.951},
               "week": {"asked": 0, "made": 0, "made_s": 0, "last_s": None, "most_s": None}},
}


class StatusPage(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        saved = os.environ.get("TZ")
        os.environ["TZ"] = "America/Denver"
        time.tzset()
        names._ZONES.clear()
        cls.zone = {}
        names._flat("database.wrangler.zone", [{"from": f, "offset": o} for f, o in names.zone_offsets(NOW / 1000)], cls.zone)
        if saved is None:
            os.environ.pop("TZ")
        else:
            os.environ["TZ"] = saved
        time.tzset()
        names._ZONES.clear()

    def draw(self, root, status=STATUS):
        mp = display.load()
        out = render.render({"files": mp["files"], "units": mp["units"], "root": root, "surface": "status",
                             "values": dict(self.zone), "status": status, "now": NOW})
        self.assertEqual(out["errors"], [])
        return out["html"]

    def test_the_station_card(self):
        html = self.draw("card_status_station")
        self.assertIn("<td>3 h, since 12/28/2026, 2:02:14 PM</td>", html)
        self.assertIn("<td>44 days</td>", html)
        self.assertIn('<span class="" title="12/28/2026, 5:18:39 PM">81 s ago</span>', html)
        # The first reading's day is the station's, in summer time that year.
        self.assertIn("3/22/2021 to now, 2108 days: 3,860,958 readings from 8 sensors, 4.3 GB", html)
        self.assertIn('<span class="bad">the NAS didn', html)
        self.assertIn('answer</span> <span class="" title="12/28/2026, 3:00:00 AM">14 h ago</span>', html)

    def test_a_sensor_row(self):
        html = self.draw("card_status_sensors")
        self.assertIn("<td>hub 100% every 300 s<br>radio 95% every 16 s, SNR 21.9 dB</td>", html)
        # A held-back reading the station since worked out is not shown.
        self.assertIn('0<div class="detail bad">temperature: jumped 40° in a minute</div></td>', html)
        self.assertNotIn("worked out", html)
        # The log link is form-encoded, as the old page's URLSearchParams wrote it.
        self.assertIn('href="/log?f=radio-raw%2F2026-12-29.log&amp;find=%22id%22+%3A+5358%2C"', html)
        self.assertIn(">radio 2026-12-29</a>", html)

    def test_quiet_and_failed_are_red(self):
        html = self.draw("card_status_source_plugins")
        self.assertIn('<span class="bad" title="12/28/2026, 1:00:00 PM">4 h ago</span>', html)
        self.assertIn('<span class="muted">no log kept</span>', html)
        html = self.draw("card_status_subscribers")
        self.assertIn('<span class="bad">FAILED</span> <span class="detail">503 &lt;busy&gt;</span>', html)
        self.assertIn('<div class="detail">last ok <span class="" title="12/28/2026, 5:05:00 PM">15 min ago</span></div>', html)
        self.assertIn('4 ok, <span class="bad">2 failed</span>', html)

    def test_an_unnamed_sensor_and_a_clean_day(self):
        doc = copy.deepcopy(STATUS)
        doc["sensors"][0]["name"] = None
        doc["sends"][0]["failed_count"] = 0
        self.assertIn("<tr><td>00005358<div class=\"detail\">tower 00005358</div>", self.draw("card_status_sensors", doc))
        self.assertIn("<td>4 ok</td>", self.draw("card_status_subscribers", doc))

    def test_warnings_are_text(self):
        self.assertEqual(self.draw("notice_status_warnings"), "<div>low</div><div>The radio &lt;stopped&gt; &amp; restarted</div>")

    def test_the_charts_card(self):
        html = self.draw("card_status_charts")
        self.assertIn("<tr><td>today</td><td>153</td><td>79</td><td>0.36 s</td><td>0.95 s</td><td>0.33 s</td></tr>", html)
        self.assertIn("<tr><td>week</td><td>0</td><td>0</td><td>—</td><td>—</td><td>—</td></tr>", html)
        self.assertIn("counted since 12/24/2026, 12:49:57 PM", html)

    def test_nothing_yet(self):
        empty = copy.deepcopy(STATUS)
        empty.update(sends=[], charts={}, backup=None, history={}, uptime_s=None)
        html = self.draw("page_status", empty)
        self.assertIn("Nothing sent yet since this version started.", html)
        self.assertIn("No chart asked for yet.", html)
        self.assertIn('<span class="muted">none made</span>', html)
        self.assertIn("<th>Running</th><td>—, since", html)
        empty["history"] = {"error": "database locked"}
        self.assertIn('<span class="bad">database locked</span>', self.draw("card_status_station", empty))

    def test_a_24_hour_station(self):
        mp = display.load()
        out = render.render({"files": mp["files"], "units": mp["units"], "root": "row_status_written", "surface": "status",
                             "values": {**self.zone, "database.wrangler.units.clock": "24"}, "status": STATUS, "now": NOW})
        self.assertEqual(out["html"], "version 1.8.0/1 · as of 12/28/2026, 17:18:39 (MST)")


if __name__ == "__main__":
    unittest.main()
