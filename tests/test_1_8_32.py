"""1.8.32 (issue #14, Daniel's follow-ups): a sensor marked outdoor = yes gets today's high and
low (climate.json keeps it like an outdoor kind), its card can show them ([card_temperature]
high_low), and the Maps pane keeps its height while a newly picked map loads, so the page
doesn't jump."""
import configparser
import re
import tempfile
import time
import unittest
from datetime import date
from pathlib import Path

from cc0ac import capture, config, display, sensor_config, store
from tests.test_1_8_3 import draw, text

ROOT = Path(__file__).resolve().parent.parent


def read(s):
    c = configparser.ConfigParser(interpolation=None)
    c.read_string(s)
    return c


class ClimateKeepsAMarkedSensor(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = Path(self.tmp.name) / "weather.db"
        con = store.open_db(self.db)
        for n, (sid, kind, temp) in enumerate([("00000001", "Atlas", 50.0), ("00000002", "tower", 41.0),
                                               ("00000003", "tower", 70.0)]):
            con.execute("INSERT INTO readings (received_utc, sensor_id, type, query, temp_f) VALUES (?, ?, ?, ?, ?)",
                        [store.epoch_to_iso(time.time() - 600 + n), sid, kind, f"q{n}", temp])
        con.commit()
        con.close()

    def tearDown(self):
        self.tmp.cleanup()

    def ids(self, ini):
        cfg = read(ini)
        return sorted(e["id"] for e in capture.climate_sensors(self.db, config.sensor_map(cfg), sensor_config.outdoor(cfg)))

    def test_the_outdoor_kind_alone_when_none_is_marked(self):
        self.assertEqual(self.ids(""), ["00000001"])

    def test_a_tower_marked_outdoor_is_kept(self):
        self.assertEqual(self.ids("[00000002]\noutdoor = yes\n"), ["00000001", "00000002"])

    def test_no_database_yet_is_none(self):
        self.assertEqual(capture.climate_sensors(Path(self.tmp.name) / "none.db", {}, frozenset()), [])


class TheRoomCardShowsThem(unittest.TestCase):
    CURRENT = {"sensors": [
        {"sensor_id": "1", "type": "Atlas", "name": "Atlas", "updated": "2026-12-28T20:17:00Z", "fields": {"temp_f": 50.0}},
        {"sensor_id": "2", "type": "tower", "name": "Porch", "updated": "2026-12-28T20:17:00Z", "fields": {"temp_f": 41.0}}]}
    CLIMATE = {"today": date.today().isoformat(), "sensors": [
        {"id": "1", "name": "Atlas", "high": 61.4, "low": 38.6}, {"id": "2", "name": "Porch", "high": 44.2, "low": 30.6}]}

    def test_off_by_default(self):
        out = draw("pane_rooms", self.CURRENT, climate=self.CLIMATE)
        self.assertEqual(out["errors"], [])
        self.assertIn("41", text(out["html"]))
        self.assertNotIn("high-low", out["html"])

    def test_on_beside_the_temperature(self):
        out = draw("pane_rooms", self.CURRENT, climate=self.CLIMATE, settings="[display.card_temperature]\nhigh_low = true\n")
        self.assertEqual(out["errors"], [])
        self.assertIn('<span class="high-low" title="Today\'s high and low"><span>▲ 44°</span><span>▼ 31°</span></span>',
                      text(out["html"]))

    def test_the_shipped_setting_is_there_to_edit(self):
        ini = read((ROOT / "display" / "dashboard.ini").read_text())
        self.assertEqual(ini.get("card_temperature", "high_low"), "false")


class TheMapsPaneHoldsItsHeight(unittest.TestCase):
    def test_show_map_holds_the_height_until_the_picture_is_in(self):
        page = (ROOT / "weather.html").read_text()
        body = re.search(r"function showMap\(box\) \{(.*?)\n\}", page, re.S).group(1)
        self.assertIn("card.style.minHeight = card.offsetHeight + 'px'", body)
        self.assertIn("box.querySelector('.card.maps')", body, "the card has the height; the pane has none")
        self.assertIn("!img.complete", body)
        self.assertIn("'load', free", body)
        self.assertIn("'error', free", body)
        self.assertLess(body.index("minHeight"), body.index("f.hidden"), "held before the pictures swap")


if __name__ == "__main__":
    unittest.main()
