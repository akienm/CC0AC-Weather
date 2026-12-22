"""1.7.20: advisories fold into one line each, weather and system, that opens to all of them,
and each system problem says what to do (Akien 2026-12-22: "instead of 3 taking up space at
the top ... and remediation steps, like replace batteries, or move hub or sensor, or replace
ssd because SMART error")."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from cc0ac import recorder, upkeep

HERE = Path(__file__).resolve().parent.parent
PAGE = (HERE / "weather.html").read_text(encoding="utf-8")


def sensor(name, percent=None, expected=100, battery=None, **more):
    e = {"sensor_id": name, "type": "Atlas", "name": name, "fields": {}, **more}
    if battery:
        e["fields"]["battery"] = battery
    if percent is not None:
        e["reception"] = {"hub": {"percent": percent, "expected": expected, "heard": 1, "window_s": 3600}}
    return e


class EachProblemSaysWhatToDo(unittest.TestCase):
    def test_every_kind_of_problem_has_a_remedy(self):
        lines = ["The battery in Atlas is low.", "The hub's batteries are low.",
                 "Disk sda: says it is failing", "Disk nvme0n1: 3 media errors",
                 "The backup to //nas/share failed: no route to host",
                 "Kitchen is heard only 40% of the time."]
        got = upkeep.advisories(lines)
        self.assertEqual([a["what"] for a in got], lines)
        self.assertEqual([a["short"] for a in got],
                         ["Atlas battery", "hub batteries", "disk sda", "disk nvme0n1", "backup", "Kitchen reception"])
        self.assertTrue(all(a["fix"] for a in got))
        self.assertIn("fresh batteries in Atlas", got[0]["fix"])
        self.assertIn("replace the disk", got[2]["fix"])
        self.assertIn("//nas/share", got[4]["fix"])
        self.assertIn("closer", got[5]["fix"])

    def test_a_problem_with_no_remedy_still_shows(self):
        self.assertEqual(upkeep.advisories(["Something new."]),
                         [{"what": "Something new.", "short": "Something new", "fix": ""}])

    def test_the_problems_the_station_writes_all_match(self):
        """Each line upkeep writes today has its remedy: a new line needs one too."""
        shown = [sensor("Atlas", battery="low"), sensor("Kitchen", percent=40)]
        lines = upkeep.low_batteries(shown) + upkeep.weak_reception(shown)
        self.assertTrue(all(a["fix"] for a in upkeep.advisories(lines)), lines)


class SensorsMostlyMissed(unittest.TestCase):
    def test_only_a_sensor_every_receiver_mostly_misses(self):
        both = sensor("Both", percent=50)
        both["reception"]["radio"] = {"percent": 95, "expected": 100}
        self.assertEqual(upkeep.weak_reception([sensor("Weak", percent=55), sensor("Fine", percent=92), both]),
                         ["Weak is heard only 55% of the time."])

    def test_not_while_too_few_readings_were_expected(self):
        self.assertEqual(upkeep.weak_reception([sensor("New", percent=30, expected=4)]), [])

    def test_not_a_sensor_without_a_pace(self):
        self.assertEqual(upkeep.weak_reception([sensor("Quiet"), {"name": "x", "reception": {"hub": {"heard": 3}}}]), [])


class TheSnapshotCarriesThem(unittest.TestCase):
    def test_current_json_has_advisories_and_warnings_stay_as_they_were(self):
        with tempfile.TemporaryDirectory() as d:
            out = Path(d)
            (out / "current.json").write_text(json.dumps({"written": "2026-12-22T19:00:00Z", "sensors": [
                sensor("Atlas", battery="low")]}))
            with mock.patch.object(upkeep, "problems", return_value=["Disk sda: says it is failing"]):
                recorder.Recorder().refresh_snapshot(out, {}, None)
            now = json.loads((out / "current.json").read_text())
        self.assertEqual(now["warnings"], ["Disk sda: says it is failing", "The battery in Atlas is low."])
        self.assertEqual([a["short"] for a in now["advisories"]], ["disk sda", "Atlas battery"])


class ThePageFoldsThem(unittest.TestCase):
    def test_system_advisories_are_one_line_that_opens(self):
        self.assertIn("System advisories (", PAGE)
        self.assertIn("data.advisories", PAGE)
        self.assertIn('class="fix"', PAGE)

    def test_weather_alerts_fold_when_there_are_two(self):
        self.assertIn("if (list.length < 2)", PAGE)
        self.assertIn("Weather ${plural}", PAGE)
        self.assertIn("advisory: 'advisories'", PAGE)

    def test_an_open_group_stays_open_when_redrawn(self):
        self.assertIn("details.group[open]", PAGE)
        self.assertIn("box.querySelector('details[open]')", PAGE)


if __name__ == "__main__":
    unittest.main()
