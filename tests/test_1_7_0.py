"""1.7.0: several hubs and several radio dongles, each its own receiver.
python3 -m unittest tests/test_1_7_0.py

Born of a question (2026-12-11): someone with more than one Access hub. hub_id and
device_index take a comma-separated list; one value works exactly as before. These
need no network or radio: the hubs are requests made here, the dongles are commands.
"""
import configparser
import json
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
import sys
from datetime import datetime, timezone
from http.server import ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from cc0ac import alerts, recorder, wizard   # noqa: E402
from cc0ac.config import hub_ids, receiver_kind, receiver_names   # noqa: E402
from cc0ac.sources import acurite_access, rtl_433   # noqa: E402

NOW = datetime(2026, 12, 12, 12, 0, tzinfo=timezone.utc).timestamp()


def iso(t):
    return datetime.fromtimestamp(t, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def config(**sections):
    cfg = configparser.ConfigParser()
    cfg.read_dict(sections)
    return cfg


class Names(unittest.TestCase):
    def test_one_of_each_keeps_the_old_names(self):
        names = receiver_names(config(hub={"hub_id": "24c86e0b0000"}, capture={"device_index": "0"}))
        self.assertEqual(names, {"24C86E0B0000": "hub", "rtl_433 dongle 0": "radio"})

    def test_several_are_numbered_in_config_order(self):
        names = receiver_names(config(hub={"hub_id": "BBBB, aaaa,"}, capture={"device_index": "1,0"}))
        self.assertEqual(names, {"BBBB": "hub 1", "AAAA": "hub 2",
                                 "rtl_433 dongle 1": "radio 1", "rtl_433 dongle 0": "radio 2"})

    def test_nothing_listed(self):
        self.assertEqual(hub_ids(config()), [])
        self.assertEqual(receiver_names(config()), {"rtl_433 dongle 0": "radio"})

    def test_kind(self):
        self.assertEqual([receiver_kind(w) for w in ("hub", "hub 2", "radio 1", "console")],
                         ["hub", "hub", "radio", "console"])

    def test_a_reading_is_put_to_its_receiver(self):
        names = receiver_names(config(hub={"hub_id": "AAAA,BBBB"}))
        self.assertEqual(recorder._receiver_of("acurite-access", "bbbb", names), "hub 2")
        self.assertEqual(recorder._receiver_of("acurite-access", "CCCC", names), "hub")   # unlisted
        self.assertEqual(recorder._receiver_of("acurite-access", "AAAA", None), "hub")    # as before
        self.assertEqual(recorder._receiver_of("", "rtl_433 dongle 0", names), "radio")   # a stored row

    def test_reception_is_counted_per_hub(self):
        rec = recorder.Recorder(receivers=receiver_names(config(hub={"hub_id": "AAAA,BBBB"})))
        for i in range(10):
            rec._note_heard("t1", "hub 1", NOW - 600 + i * 30, None)
        rec._note_heard("t1", "hub 2", NOW - 10, None)
        got = rec.reception("t1", NOW)
        self.assertEqual(got["hub 1"]["heard"], 10)
        self.assertEqual(got["hub 2"]["heard"], 1)


class Hubs(unittest.TestCase):
    def send(self, hub_ids_setting, ids):
        got, codes = [], []
        relay = acurite_access._relay
        acurite_access._relay = lambda url, path, *a: (200, "application/json", b"{}")
        with tempfile.TemporaryDirectory() as d:
            cfg = config(hub={"raw_dir": d, "hub_id": hub_ids_setting})
            httpd = ThreadingHTTPServer(("127.0.0.1", 0), acurite_access._make_hub_handler(
                cfg, lambda r: got.append(r.receiver) or {"type": r.type, "name": "n", "fields": r.fields}))
            threading.Thread(target=httpd.serve_forever, daemon=True).start()
            try:
                for hub in ids:
                    try:
                        codes.append(urllib.request.urlopen(
                            f"http://127.0.0.1:{httpd.server_port}/weatherstation/updateweatherstation"
                            f"?id={hub}&sensor=1&mt=tower&tempf=50", timeout=10).status)
                    except urllib.error.HTTPError as e:
                        codes.append(e.code)
                kept = [r for r in acurite_access.raw_readings(cfg) if r is not None]
            finally:
                httpd.shutdown()
                httpd.server_close()
                acurite_access._relay = relay
        return got, codes, len(kept)

    def test_each_listed_hub_is_recorded_and_another_is_not(self):
        got, codes, kept = self.send("AAAA, bbbb", ["aaaa", "BBBB", "CCCC"])
        self.assertEqual(codes, [200, 200, 403])
        self.assertEqual([g.upper() for g in got], ["AAAA", "BBBB"])
        self.assertEqual(kept, 2)    # a rebuild from the raw logs applies the same list

    def test_one_hub_as_before(self):
        got, codes, _ = self.send("AAAA", ["AAAA", "BBBB"])
        self.assertEqual(codes, [200, 403])

    def test_none_listed_takes_any(self):
        got, codes, _ = self.send("", ["AAAA", "BBBB"])
        self.assertEqual(codes, [200, 200])


class Dongles(unittest.TestCase):
    def cmd(self, device=None, **capture):
        cfg = config(capture={"enabled": "true", **capture})
        return rtl_433.command(cfg) if device is None else rtl_433.command(cfg, device)

    def test_one_dongle_as_before(self):
        cmd = self.cmd(device_index="0", frequency="433.92M, 915M")
        self.assertIn("0", cmd[cmd.index("-d") + 1])
        self.assertEqual(cmd.count("-f"), 2)

    def test_as_many_frequencies_as_dongles_gives_each_its_own(self):
        a = self.cmd("0", device_index="0, 1", frequency="433.92M, 915M")
        b = self.cmd("1", device_index="0, 1", frequency="433.92M, 915M")
        self.assertEqual((a[a.index("-d") + 1], a[a.index("-f") + 1], a.count("-f")), ("0", "433.92M", 1))
        self.assertEqual((b[b.index("-d") + 1], b[b.index("-f") + 1], b.count("-f")), ("1", "915M", 1))

    def test_otherwise_every_dongle_gets_the_whole_setting(self):
        a = self.cmd("1", device_index="0, 1", frequency="433.92M")
        self.assertEqual((a[a.index("-d") + 1], a[a.index("-f") + 1]), ("1", "433.92M"))

    def test_each_dongle_runs_its_own(self):
        ran = []
        one = rtl_433._run_one
        rtl_433._run_one = lambda cfg, emit, device: ran.append(device)
        try:
            rtl_433.run(config(capture={"device_index": "0, 1"}), lambda r: {})
            rtl_433.run(config(capture={"device_index": "0"}), lambda r: {})
        finally:
            rtl_433._run_one = one
        self.assertEqual(sorted(ran[:2], key=str), ["0", "1"])
        self.assertEqual(ran[2:], [None])     # one dongle: the old path, the old rain file


class Quiet(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.sent = []
        self.saved = alerts.send, alerts.RTL_433_LAST_EXIT, alerts._raw_log_written
        alerts.send = lambda cfg, title, message, targets=None: self.sent.append((title, message)) or []
        alerts.RTL_433_LAST_EXIT = self.root / "rtl_433-last-exit.txt"
        alerts._raw_log_written = lambda cfg: {"hub": NOW - 30}    # one of the hubs is still sending

    def tearDown(self):
        alerts.send, alerts.RTL_433_LAST_EXIT, alerts._raw_log_written = self.saved
        self.tmp.cleanup()

    def test_one_of_two_hubs_quiet_is_told_by_its_name(self):
        cfg = config(station={"name": "Test Station"}, device={"write_path": str(self.root)},
                     alerts={"enabled": "true", "ntfy_topic": "t"}, hub={"enabled": "true", "hub_id": "AAAA, BBBB"})
        self.assertEqual(alerts._receivers_on(cfg), ["hub 1", "hub 2"])
        for at, hub2_ago in ((NOW, 1), (NOW + 45 * 60, 46)):
            reception = {"hub 1": {"last": iso(at - 60)}, "hub 2": {"last": iso(at - hub2_ago * 60)}}
            sensors = [{"sensor_id": "a1", "name": "Den", "type": "tower", "updated": iso(at - 60),
                        "fields": {}, "reception": reception}]
            (self.root / "current.json").write_text(json.dumps({"written": iso(at), "sensors": sensors}))
            alerts.check_sensors(cfg, self.root, at, self.root / "alert-state.json")
        self.assertEqual(len(self.sent), 1)
        message = self.sent[0][1]
        self.assertIn("Hub 2 hasn't heard any sensor since", message)
        self.assertNotIn("Hub 1", message)


class Setup(unittest.TestCase):
    def test_the_setup_page_hears_any_hub(self):
        with tempfile.TemporaryDirectory() as d:
            sensors = [{"sensor_id": "a1", "reception": {"hub 1": {"last": iso(NOW - 600)},
                                                         "hub 2": {"last": iso(NOW - 60)},
                                                         "radio": {"last": iso(NOW - 5)}}}]
            (Path(d) / "current.json").write_text(json.dumps({"sensors": sensors}))
            cfg = config(device={"write_path": d})
            self.assertAlmostEqual(wizard.hub_heard(cfg, NOW), 1.0, delta=0.05)


if __name__ == "__main__":
    unittest.main()
