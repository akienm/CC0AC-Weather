"""1.7.12: the setup page's save messages name the right step (Akien 2026-12-15: "that's not
step 3 anymore"), and a radio alone is something to record."""
import json
import re
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))
PAGE = (HERE / "setup.html").read_text(encoding="utf-8")


def step_of(field: str) -> str:
    """What the page's stepOf() finds: the number of the last heading before the field."""
    n = "?"
    for m in re.finditer(rf'<h2>\s*<span class="n">(\d+)</span>|id="{field}"', PAGE):
        if m.group(1) is None:
            return n
        n = m.group(1)
    return n


class TheStepNumbers(unittest.TestCase):
    def test_each_field_is_under_the_step_a_reader_would_look_in(self):
        self.assertEqual(step_of("hubon"), "1")
        self.assertEqual(step_of("radioon"), "2")
        self.assertEqual(step_of("online"), step_of("where"))   # both under "Where is the station?"
        self.assertNotEqual(step_of("online"), "?")

    def test_no_message_names_a_step_by_a_fixed_number(self):
        self.assertEqual(re.findall(r"\(step \d+\)", PAGE), [])

    def test_a_radio_alone_is_enough_to_save(self):
        self.assertIn("!a.radio.enabled", PAGE)


if __name__ == "__main__":
    unittest.main()


from datetime import datetime, timedelta, timezone   # noqa: E402
from unittest import mock   # noqa: E402

from cc0ac.sources import online   # noqa: E402


def _report(minutes_ago: float, temp_c):
    when = (datetime.now(timezone.utc) - timedelta(minutes=minutes_ago)).isoformat(timespec="seconds")
    return {"properties": {"timestamp": when, "temperature": {"unitCode": "wmoUnit:degC", "value": temp_c}}}


def _station(sid):
    return {"properties": {"stationIdentifier": sid, "name": sid}}


class TheNearestStationKeepsTheCard(unittest.TestCase):
    """Silver City's card went to Deming, 48 miles off, when Grant County's newest report,
    12 miles off, came back without a temperature for a moment (Akien 2026-12-15)."""

    def pick(self, reports):
        def get(url, contact):
            sid = url.split("/stations/")[1].split("/")[0]
            return json.dumps({"features": reports[sid]})
        with mock.patch.object(online, "_get", side_effect=get):
            found = online._nws_latest([_station(s) for s in reports], "test")
        return found and found[0]["properties"]["stationIdentifier"]

    def test_a_blank_newest_report_falls_back_to_the_one_before_it(self):
        self.assertEqual(self.pick({"KSVC": [_report(5, None), _report(40, 5.7)], "KDMN": [_report(5, 7)]}), "KSVC")

    def test_a_station_with_nothing_recent_gives_way(self):
        self.assertEqual(self.pick({"KSVC": [_report(200, 5.7)], "KDMN": [_report(5, 7)]}), "KDMN")

    def test_none_usable_is_none(self):
        self.assertIsNone(self.pick({"KSVC": [_report(5, None)], "KDMN": []}))
