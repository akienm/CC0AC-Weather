"""1.8.21: one reading, many saddlebags (SPEC 5.13). "One reading heard by both is still one
reading at one time, it can just have more than one transport attaching saddle bags to it." (Akien, when the pipes were
still called transports.)

A reading by another source plugin within [station] same_reading_seconds (20) of the one just
kept for its sensor, its temperature and humidity agreeing, is that reading: its bag and the
fields it lacked are added; a field both have keeps the first value. The row is updated, not
added; the bag goes into `carried`; reception counts both. Subscribers are handed it again only
when it gained fields, and one that names a source plugin (CARRIED_BY: AcuRite) when that bag arrives.
python3 -m unittest tests/test_1_8_21.py"""

import json
import signal
import sqlite3
import sys
import tempfile
import time
import types
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from cc0ac import capture, config, recorder, store  # noqa: E402
from cc0ac.output_plugins import acurite  # noqa: E402
from cc0ac.source_plugins import Reading, saddlebag  # noqa: E402

SENSOR = "00001234"


def iso(s: int) -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(1_800_000_000 + s))


def radio(at: int, **fields) -> Reading:
    return Reading(source_plugin="rtl_433", sensor_id=SENSOR, type="Atlas", received_utc=iso(at),
                   raw=f"radio line {at} {sorted(fields.items())}", fields=fields, receiver="rtl_433 dongle 0",
                   snr_db=20.0)


def hub(at: int, **fields) -> Reading:
    path = f"/weatherstation/updateweatherstation?id=X&sensor={SENSOR}&at={at}"
    bag = saddlebag("acurite_access", "24C86E0A1B2C", iso(at), iso(at - 2), method="GET", path=path,
                    body=None, user_agent="Atlas/1.0", content_type="")
    return Reading(source_plugin="acurite_access", sensor_id=SENSOR, type="Atlas", received_utc=iso(at),
                   raw=f"hub post {at}", fields=fields, receiver="24C86E0A1B2C", saddlebags=[bag])


class Recording(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.db = self.root / "weather.db"
        self.rec = recorder.Recorder()

    def tearDown(self):
        self.rec.close()
        self.tmp.cleanup()

    def keep(self, reading):
        return self.rec.record(reading, self.root, {SENSOR: "Atlas"}, {}, self.db)

    def rows(self):
        con = sqlite3.connect(self.db)
        con.row_factory = sqlite3.Row
        got = [dict(r) for r in con.execute("SELECT rowid, * FROM readings ORDER BY rowid")]
        carried = [dict(r) for r in con.execute("SELECT * FROM carried")]
        con.close()
        return got, carried


class OneReading(Recording):
    def test_the_hub_joins_what_the_radio_just_kept(self):
        self.keep(radio(0, temp_f=50.12, humidity_pct=40))
        kept = self.keep(hub(5, temp_f=50.1, humidity_pct=40, pressure_inhg=30.01))
        rows, carried = self.rows()
        self.assertEqual(len(rows), 1)
        self.assertEqual((rows[0]["temp_f"], rows[0]["pressure_inhg"], rows[0]["hub_id"]),
                         (50.12, 30.01, "rtl_433 dongle 0"))     # the first value stays; the gap fills
        self.assertEqual([(c["source_plugin"], c["receiver"], c["raw"], c["reading_id"]) for c in carried],
                         [("acurite_access", "24C86E0A1B2C", "hub post 5", rows[0]["rowid"])])
        self.assertEqual(json.loads(carried[0]["bag"])["user_agent"], "Atlas/1.0")
        self.assertEqual([b["source_plugin"] for b in kept.joined.saddlebags], ["rtl_433", "acurite_access"])
        self.assertEqual((kept.added, kept.joined.received_utc), ({"pressure_inhg": 30.01}, iso(0)))
        self.assertEqual(kept.joined.fields, {"temp_f": 50.12, "humidity_pct": 40, "pressure_inhg": 30.01})
        self.assertEqual(kept.entry["fields"]["pressure_inhg"], 30.01)

    def test_the_radio_joins_a_hub_post_too(self):
        self.keep(hub(0, temp_f=50.1, humidity_pct=40, pressure_inhg=30.01))
        kept = self.keep(radio(8, temp_f=50.1, humidity_pct=40, wind_mph=3))
        rows, carried = self.rows()
        self.assertEqual((len(rows), [c["source_plugin"] for c in carried], kept.added), (1, ["rtl_433"], {"wind_mph": 3}))

    def test_not_the_same_reading(self):
        cases = {"too late": (radio(0, temp_f=50.0), hub(21, temp_f=50.0)),
                 "temperatures differ": (radio(0, temp_f=50.0), hub(5, temp_f=51.0)),
                 "humidities differ": (radio(0, humidity_pct=40), hub(5, humidity_pct=42)),
                 "one source plugin twice": (radio(0, temp_f=50.0), radio(5, temp_f=50.0, wind_mph=2))}
        for why, (first, second) in cases.items():
            with self.subTest(why):
                self.rec = recorder.Recorder()
                self.db.unlink(missing_ok=True)
                self.keep(first)
                kept = self.keep(second)
                self.rec.close()
                rows, carried = self.rows()
                self.assertEqual((len(rows), carried, kept.joined), (2, [], None))

    def test_a_third_transport_joins_but_never_the_same_one_twice(self):
        self.keep(radio(0, temp_f=50.0))
        self.keep(hub(4, temp_f=50.0))
        console = Reading(source_plugin="console", sensor_id=SENSOR, type="Atlas", received_utc=iso(6), raw="console 6",
                          fields={"temp_f": 50.0, "uv_index": 2}, receiver="console")
        self.assertEqual(self.keep(console).added, {"uv_index": 2})
        self.assertIsNone(self.keep(hub(9, temp_f=50.0)).joined)
        rows, carried = self.rows()
        self.assertEqual((len(rows), len(carried)), (2, 2))

    def test_zero_seconds_means_never(self):
        self.rec = recorder.Recorder(same_reading_s=0)
        self.keep(radio(0, temp_f=50.0))
        self.assertIsNone(self.keep(hub(0, temp_f=50.0)).joined)   # even in the same second

    def test_a_copy_that_adds_nothing_leaves_history_alone(self):
        self.keep(radio(0, temp_f=50.0, humidity_pct=40))
        self.keep(hub(5, temp_f=50.0, humidity_pct=40))
        self.keep(hub(305, temp_f=50.0, pressure_inhg=30.0))      # its own reading: nothing to join
        lines = (self.root / "history.csv").read_text().splitlines()
        self.assertEqual(len(lines), 3)                          # header, the radio's, the later post


class TheSetting(unittest.TestCase):
    def test_read_safely(self):
        import configparser
        for text, want in (("", 20.0), ("45", 45.0), ("0", 0.0), ("-3", 0.0), ("soon", 20.0)):
            cfg = configparser.ConfigParser()
            cfg.read_dict({"station": {"same_reading_seconds": text}})
            with self.subTest(text), self.assertNoLogs("acurite", "ERROR"):
                self.assertEqual(config.same_reading_s(cfg), want)


class Reception(Recording):
    def test_both_receivers_heard_it_and_still_do_after_a_restart(self):
        self.keep(radio(0, temp_f=50.0))
        self.keep(hub(5, temp_f=50.0))
        now = 1_800_000_000 + 10
        self.assertEqual(sorted(self.rec.reception(SENSOR, now)), ["hub", "radio"])
        again = recorder.Recorder()
        with again.lock:
            again.seed_heard(self.db, now)
        self.assertEqual(sorted(again.reception(SENSOR, now)), ["hub", "radio"])

    def test_a_post_read_back_from_the_raw_logs_is_not_stored_again(self):
        self.keep(radio(0, temp_f=50.0))
        self.keep(hub(5, temp_f=50.0))
        con = store.open_db(self.db)
        self.assertIsNone(store.store_reading(con, hub(5, temp_f=50.0)))
        self.assertIsNotNone(store.store_reading(con, hub(600, temp_f=50.0)))
        con.close()


class Subscribers(unittest.TestCase):
    """run_daemon with made-up source plugins and subscribers: who is handed what."""

    def run_with(self, readings):
        got = {"windy": [], "acurite": []}
        source = types.SimpleNamespace(NAME="made-up", enabled=lambda cfg: True,
                                       run=lambda cfg, emit: [emit(r) for r in readings])
        outputs = [types.SimpleNamespace(NAME="windy", enabled=lambda cfg: True,
                                         send=lambda cfg, r: got["windy"].append(r)),
                   types.SimpleNamespace(NAME="acurite", enabled=lambda cfg: True, CARRIED_BY=acurite.CARRIED_BY,
                                         send=lambda cfg, r: got["acurite"].append(r))]
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            path = root / "config.ini"
            path.write_text(f"[device]\nwrite_path = {root}\n\n[storage]\ndatabase = {root / 'weather.db'}\n\n"
                            f"[sensors]\n{SENSOR} = Atlas\n")
            cfg = config.load_config(path)
            before = signal.getsignal(signal.SIGTERM)
            try:
                with mock.patch.object(capture, "load_sources", return_value=[source]), \
                     mock.patch.object(capture, "load_outputs", return_value=outputs), \
                     mock.patch.object(capture.iolog, "keep"), mock.patch.object(capture.service, "keep"), \
                     mock.patch.object(capture.upkeep, "forget_backup_if_unset"), \
                     mock.patch.object(capture.alerts, "service_started", return_value="started"), \
                     mock.patch.object(capture.alerts, "service_stopping", return_value="stopping"):
                    capture.run_daemon(cfg, path)
                time.sleep(0.5)
            finally:
                signal.signal(signal.SIGTERM, before)
        return {k: [([b["source_plugin"] for b in r.saddlebags], dict(r.fields)) for r in v] for k, v in got.items()}

    def test_radio_first_then_the_hub(self):
        got = self.run_with([radio(0, temp_f=50.0, humidity_pct=40), hub(5, temp_f=50.0, humidity_pct=40, pressure_inhg=30.0)])
        self.assertEqual(got["windy"], [(["rtl_433"], {"temp_f": 50.0, "humidity_pct": 40}),
                                        (["rtl_433", "acurite_access"], {"temp_f": 50.0, "humidity_pct": 40, "pressure_inhg": 30.0})])
        self.assertEqual([bags for bags, _ in got["acurite"]], [["rtl_433", "acurite_access"]])

    def test_a_copy_with_nothing_new_is_handed_once(self):
        got = self.run_with([radio(0, temp_f=50.0, humidity_pct=40), hub(5, temp_f=50.0, humidity_pct=40)])
        self.assertEqual([bags for bags, _ in got["windy"]], [["rtl_433"]])
        self.assertEqual([bags for bags, _ in got["acurite"]], [["rtl_433", "acurite_access"]])

    def test_hub_first_then_the_radio_never_sends_the_post_twice(self):
        got = self.run_with([hub(0, temp_f=50.0, pressure_inhg=30.0), radio(6, temp_f=50.0, wind_mph=3)])
        self.assertEqual([bags for bags, _ in got["acurite"]], [["acurite_access"]])
        self.assertEqual([bags for bags, _ in got["windy"]], [["acurite_access"], ["acurite_access", "rtl_433"]])

    def test_the_radio_alone_never_reaches_acurite(self):
        got = self.run_with([radio(0, temp_f=50.0), radio(30, temp_f=50.0)])
        self.assertEqual((len(got["windy"]), got["acurite"]), (2, []))


if __name__ == "__main__":
    unittest.main()
