"""1.8.30: a System advisory the station can check again has a Try now button (Akien
2027-01-01: "we need a 'Try Now' button in system alerts for once something is fixed"),
and a failed backup is tried again each day, not left until the next week's backup day.
Measured: a NAS down for one night kept "backup failed" up after it was back."""

import configparser
import json
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from datetime import datetime
from http.server import ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE / "updates"))

from cc0ac import upkeep, web   # noqa: E402
import bootloader as bl         # noqa: E402
from tests.test_1_8_3 import draw, text   # noqa: E402

FAILED = "The backup to /mnt/nas/backups failed: [Errno 19] No such device: '/mnt/nas/backups'"


class TheAdvisorySaysItCanBeTried(unittest.TestCase):
    def test_a_failed_backup_can_be_tried_again(self):
        [a] = upkeep.advisories([FAILED])
        self.assertEqual(a["retry"], "backup")
        self.assertIn("Try now", a["fix"])
        self.assertIn("each day", a["fix"])

    def test_what_asking_again_cant_fix_has_no_button(self):
        for line in ("Disk sda: SMART 5 = 8", "The battery in Yard is low.", "Yard is heard only 40% of the time."):
            self.assertNotIn("retry", upkeep.advisories([line])[0], line)

    def test_the_dashboard_draws_the_button(self):
        out = draw("notice_system_advisories", {"advisories": upkeep.advisories([FAILED])})
        self.assertEqual(out["errors"], [])
        html = text(out["html"])
        self.assertIn('<button class="retry" data-retry="backup">Try now</button>', html)
        html = text(draw("notice_system_advisories", {"advisories": upkeep.advisories(["The battery in Yard is low."])})["html"])
        self.assertNotIn("retry", html)

    def test_the_page_sends_it_and_draws_it_without_the_renderer_too(self):
        page = (HERE / "weather.html").read_text()
        self.assertIn("fetch('retry.cgi'", page)
        self.assertIn('class="retry" data-retry="${esc(a.retry)}"', page)


class TheStationTriesAgain(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = Path(self.tmp.name)
        self.record = self.home / "backup.json"
        self.real = upkeep.backup, upkeep.backup_record_path
        upkeep.backup_record_path = lambda: self.record
        self.gate = threading.Event()
        self.calls = []

        def fake(cfg, config_path):
            self.calls.append(config_path)
            self.gate.wait(5)
            return {"at": "now", "to": "/mnt/nas/backups", "ok": True, "file": "f.tar.gz", "bytes": 1, "kept": 1}
        upkeep.backup = fake
        self.config = self.home / "config.ini"
        self.config.write_text("[station]\nname = Test\n")
        self.record.write_text(json.dumps({"to": "/mnt/nas/backups", "ok": False, "problem": "No such device"}))

    def tearDown(self):
        self.gate.set()
        upkeep.backup, upkeep.backup_record_path = self.real
        self.tmp.cleanup()

    def wait_done(self):
        for _ in range(100):
            if not upkeep._retrying.locked():
                return
            time.sleep(0.05)
        self.fail("the try never finished")

    def test_it_runs_once_at_a_time_and_the_advisory_goes(self):
        self.assertEqual(len(upkeep.problems(None)), 1)
        self.assertTrue(upkeep.retry("backup", self.config))
        self.assertFalse(upkeep.retry("backup", self.config), "one at a time")
        self.gate.set()
        self.wait_done()
        self.assertEqual(self.calls, [self.config])
        self.assertEqual(upkeep.problems(None), [], "a backup that works clears the advisory")

    def test_nothing_else_can_be_asked_for(self):
        self.assertFalse(upkeep.retry("disks", self.config))
        self.assertFalse(upkeep.retry("../../bin/sh", self.config))
        self.assertEqual(self.calls, [])

    def test_the_endpoint(self):
        handler = web._make_web_handler(self.home, self.home / "w.db", {}, config_path=self.config,
                                        cfg=configparser.ConfigParser(), mcp=False)
        httpd = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        url = f"http://127.0.0.1:{httpd.server_port}/retry.cgi"

        def post(body, header=True):
            req = urllib.request.Request(url, data=body, method="POST",
                                         headers={"X-CC0AC-Config": "save"} if header else {})
            try:
                with urllib.request.urlopen(req, timeout=10) as r:
                    return r.status
            except urllib.error.HTTPError as e:
                return e.code
        try:
            self.assertEqual(post(b"backup", header=False), 403, "a form on another site can't")
            self.assertEqual(post(b"disks"), 400)
            self.assertEqual(post(b"backup"), 202)
            self.assertEqual(post(b"backup"), 409, "already trying")
            self.gate.set()
            self.wait_done()
            self.assertEqual(len(self.calls), 1)
        finally:
            httpd.shutdown()
            httpd.server_close()


class TheBootLoaderTriesEachDay(unittest.TestCase):
    def boot(self, **state):
        c = configparser.ConfigParser()
        c["updates"] = {"automatic": "no", "time": "06:00"}
        return SimpleNamespace(state={"weekday": 2, "jitter_min": 7, **state}, cfg=lambda: c, save=lambda: None)

    def test_after_a_failure_the_backup_is_due_every_day(self):
        self.assertEqual(bl.upkeep_due(self.boot(), datetime(2026, 10, 22, 6, 37)), "disks")
        self.assertEqual(bl.upkeep_due(self.boot(backup_failed=True), datetime(2026, 10, 22, 6, 37)), "disks+backup")

    def test_the_run_remembers_whether_it_failed(self):
        with tempfile.TemporaryDirectory() as d:
            version = Path(d)
            (version / "upkeep.py").write_text("")
            c = configparser.ConfigParser()
            c["backup"] = {"path": "/mnt/nas"}
            boot = SimpleNamespace(state={}, cfg=lambda: c, save=lambda: None, version_dir=lambda: version,
                                   settings={"python": sys.executable}, root=version, config=version / "config.ini",
                                   as_station_user=lambda cmd: cmd, station_env=lambda: None)
            real = bl.subprocess.run
            try:
                bl.subprocess.run = lambda *a, **k: SimpleNamespace(returncode=1, stdout="not backed up: gone", stderr="")
                bl.upkeep(boot, "backup")
                self.assertTrue(boot.state["backup_failed"])
                bl.subprocess.run = lambda *a, **k: SimpleNamespace(returncode=0, stdout="backed up: f", stderr="")
                bl.upkeep(boot, "backup")
                self.assertFalse(boot.state["backup_failed"])
            finally:
                bl.subprocess.run = real


if __name__ == "__main__":
    unittest.main()
