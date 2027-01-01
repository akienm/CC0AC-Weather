"""1.8.31: issues #15 and #16.

#16 (Daniel E. Weeks): after 1.8.29, the Weather Service showed twice ("nws-kagc" and
"nws_kagc"), and the setup page wouldn't save: "Not saved: not a sensor ID: 'nws_kagc'".
The 1.8.23 names gave the internet's sensors an underscore; the setup page's ID check
didn't allow one, and the snapshot carried over a restart kept the old name beside it.

#15 (yawaymi): a backup set up, failed, then cleared and saved, still showed its
failure on the dashboard."""

import configparser
import json
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))

from cc0ac import recorder, upkeep, wizard   # noqa: E402


def entry(sid, updated, temp):
    return {"sensor_id": sid, "type": "outdoor", "name": f"Sensor {sid}", "updated": updated,
            "fields": {"temp_f": temp}}


class TheOldNamesDontComeBack(unittest.TestCase):
    def carried(self, sensors):
        with tempfile.TemporaryDirectory() as d:
            out = Path(d)
            (out / "current.json").write_text(json.dumps({"written": "2027-01-01T16:00:00Z", "sensors": sensors}))
            recorder.Recorder().refresh_snapshot(out, {}, None)
            return {s["sensor_id"]: s for s in json.loads((out / "current.json").read_text())["sensors"]}

    def test_the_old_beside_the_new_goes(self):
        got = self.carried([entry("nws-kagc", "2027-01-01T16:18:00Z", 30.0),
                            entry("nws_kagc", "2027-01-01T17:02:00Z", 31.0),
                            entry("00010549", "2027-01-01T17:02:00Z", 29.0)])
        self.assertEqual(sorted(got), ["00010549", "nws_kagc"])
        self.assertEqual(got["nws_kagc"]["fields"]["temp_f"], 31.0, "the live one")

    def test_the_old_alone_takes_the_new_name(self):
        got = self.carried([entry("nws-kpit", "2026-12-28T16:49:03Z", 30.2), entry("open-meteo", "2026-12-28T16:49:03Z", 30)])
        self.assertEqual(sorted(got), ["nws_kpit", "open_meteo"])


class TheSetupPageSaves(unittest.TestCase):
    def test_an_underscored_sensor_saves(self):
        out = wizard.apply_setup("[wrangler]\nname = T\n", {"sensors": [
            {"id": "nws_kagc", "name": "Airport", "disposition": "hide"},
            {"id": "00010549", "name": "Yard"}]})
        self.assertIn("[nws_kagc]", out)

    def test_an_id_with_a_dot_or_a_space_still_doesnt(self):
        for bad in ("display.x", "a b", "x" * 25):
            with self.assertRaises(ValueError, msg=bad):
                wizard.apply_setup("", {"sensors": [{"id": bad, "name": "X"}]})

    def test_the_page_lists_an_underscored_sensor_heard(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "current.json").write_text(json.dumps({"sensors": [entry("nws_kagc", "2027-01-01T17:02:00Z", 31)]}))
            cfg = configparser.ConfigParser()
            cfg.read_dict({"station": {"folder": d}})
            self.assertEqual(wizard.heard_sensors(cfg), [{"id": "nws_kagc", "type": "outdoor"}])


class ABackupTakenAwayIsForgotten(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.record = Path(self.tmp.name) / "backup.json"
        self.real, upkeep.backup_record_path = upkeep.backup_record_path, lambda: self.record
        self.record.write_text(json.dumps({"to": "/mnt/x", "ok": False, "problem": "Permission denied"}))

    def tearDown(self):
        upkeep.backup_record_path = self.real
        self.tmp.cleanup()

    def cfg(self, path):
        c = configparser.ConfigParser()
        c.read_dict({"backup": {"path": path}})
        return c

    def test_cleared_the_advisory_goes(self):
        self.assertEqual(len(upkeep.problems(None)), 1)
        self.assertTrue(upkeep.forget_backup_if_unset(self.cfg("")))
        self.assertEqual(upkeep.problems(None), [])

    def test_still_set_it_stays(self):
        self.assertFalse(upkeep.forget_backup_if_unset(self.cfg("/mnt/x")))
        self.assertEqual(len(upkeep.problems(None)), 1)

    def test_a_good_record_is_left_alone(self):
        self.record.write_text(json.dumps({"to": "/mnt/x", "ok": True}))
        self.assertFalse(upkeep.forget_backup_if_unset(self.cfg("")))
        self.assertTrue(self.record.exists())

    def test_the_station_forgets_it_at_start(self):
        self.assertIn("upkeep.forget_backup_if_unset(cfg)", (HERE / "cc0ac" / "capture.py").read_text())


if __name__ == "__main__":
    unittest.main()
