"""1.5.8: a diagnostics file leaves out the station's name, which heads every alert it sent;
and the air quality is fetched hourly while pollen alone is retried."""

import configparser
import sys
import tarfile
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))

from unittest import mock   # noqa: E402

from cc0ac import air, diagnostics   # noqa: E402

ADDRESS = "12 Example Lane, Springfield, ZZ"


class StationName(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.conf, self.out = root / "conf", root / "out"
        (self.conf / "sent" / "email").mkdir(parents=True)
        (self.conf / "sent" / "ntfy").mkdir(parents=True)
        self.out.mkdir()
        (root / "readings").mkdir()
        self.saved = diagnostics.CONFIG_DIR
        diagnostics.CONFIG_DIR = self.conf
        from datetime import datetime, timezone
        today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        for kind in ("email", "ntfy"):
            (self.conf / "sent" / kind / f"{today}.log").write_text(
                f"{today}T06:20:58Z\tok\t{ADDRESS}: frost risk\n")
        self.cfg = configparser.ConfigParser()
        self.cfg.read_dict({"device": {"write_path": str(root / "readings")}, "station": {"name": ADDRESS}})

    def tearDown(self):
        diagnostics.CONFIG_DIR = self.saved
        self.tmp.cleanup()

    def parts(self):
        with tarfile.open(diagnostics.bundle(self.cfg, self.out)) as tar:
            return {m.name.split("/", 1)[1]: tar.extractfile(m).read().decode() for m in tar.getmembers()}

    def test_the_station_name_is_not_in_the_file(self):
        p = self.parts()
        self.assertIn("sent/email/", " ".join(p))
        for name, text in p.items():
            self.assertNotIn("Example Lane", text, name)
        email = next(t for n, t in p.items() if n.startswith("sent/email/"))
        self.assertIn("****: frost risk", email)             # what was sent is still there

    def test_the_default_name_is_left_alone(self):
        self.cfg.set("station", "name", "CC0AC Weather")
        email = next(t for n, t in self.parts().items() if n.startswith("sent/email/"))
        self.assertIn("frost risk", email)


class Stop(Exception):
    pass


class PollenDown(unittest.TestCase):
    """A station's file, 2026-12-09: pollen.com timed out for a day or more, and the whole
    loop went to 5-minute retries, so Open-Meteo's air quality was fetched 12 times an hour."""

    def test_pollen_is_retried_alone_and_the_air_stays_hourly(self):
        clock = {"now": 1_800_000_000.0}
        slept = []

        def sleep(s):
            slept.append(s)
            clock["now"] += s
            if clock["now"] >= 1_800_000_000.0 + 2 * 3600:
                raise Stop
        with tempfile.TemporaryDirectory() as d, \
             mock.patch.object(air, "fetch", return_value=air.parse({"current": {"us_aqi": 30}})) as fetched, \
             mock.patch.object(air, "fetch_pollen_com", side_effect=OSError("timed out")) as pollen, \
             mock.patch.object(air.time, "time", side_effect=lambda: clock["now"]), \
             mock.patch.object(air.time, "sleep", side_effect=sleep), \
             mock.patch.object(air.iolog, "report"):
            with self.assertRaises(Stop):
                air.run(32.77, -108.28, "test", Path(d), zip_code="12345")
        self.assertEqual(fetched.call_count, 2)                     # hourly, over two hours
        self.assertEqual(pollen.call_count, 2 * 3600 // air.RETRY_S)  # every 5 minutes
        self.assertTrue(all(s <= air.RETRY_S for s in slept))


if __name__ == "__main__":
    unittest.main()
