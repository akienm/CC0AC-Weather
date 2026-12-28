"""1.7.36: an Access hub's pressure reaches the pressure chart with no outdoor sensor (#11).

An AcuRite Access hub has its own barometer and sends the pressure with every sensor's reading,
a room's or a rain gauge's too. The pressure chart read it only from outdoor sensors, so a
station with a hub, room sensors and a rain gauge had an empty pressure chart. Where no
outdoor sensor gave a pressure, a bucket now gets the others'.
python3 -m unittest tests/test_1_7_36.py"""

import sys
import tempfile
import time
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))
from cc0ac import config, store   # noqa: E402


class HubPressure(unittest.TestCase):
    def chart(self, rows):
        with tempfile.TemporaryDirectory() as d:
            db_path = Path(d) / "w.db"
            con = store.open_db(db_path)
            now = time.time()
            con.executemany("INSERT INTO readings (received_utc, sensor_id, type, query, temp_f, pressure_inhg) VALUES (?, ?, ?, ?, ?, ?)",
                            [(store.epoch_to_iso(now - 600 - i * 300), sid, kind, f"q{i}{sid}", temp, p)
                             for i in range(6) for sid, kind, temp, p in rows])
            con.commit()
            con.close()
            cfg = config.configparser.ConfigParser()
            return store.history(db_path, config.sensor_map(cfg), {"period": "24h"})["outdoor"]["pressure_inhg"]

    def test_a_hubs_pressure_on_a_room_reading_reaches_the_chart(self):
        got = [v for v in self.chart([("r1", "tower", 68.0, 30.12)]) if v is not None]
        self.assertTrue(got)
        self.assertAlmostEqual(got[-1], 30.12)

    def test_an_outdoor_sensors_pressure_is_kept_first(self):
        got = [v for v in self.chart([("o1", "Atlas", 40.0, 29.90), ("r1", "tower", 68.0, 30.12)]) if v is not None]
        self.assertTrue(got)
        self.assertEqual(set(got), {29.9})



if __name__ == "__main__":
    unittest.main()
