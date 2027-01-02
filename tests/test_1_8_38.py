"""
1.8.38: earlier settings, loaded from the History page (SPEC 3.13 step 1).

"you just have a file that doesn't have a date time prefix and that's the active one. And
then you can also load any prior one and save it as the active one. But it will overwrite
the active one and the old active one will become a new time-stamped one" (Akien, Jan 1).
"""

import http.server
import json
import os
import stat
import sys
import threading
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from cc0ac import archive, config, release, sensor, source_plugin, subscriber, web  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent


class Folder(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        (self.dir / "archive").mkdir(mode=0o700)

    def copy(self, when, name, text, mode=0o644):
        p = self.dir / "archive" / f"{when}.{name}"
        p.write_text(text)
        p.chmod(mode)
        return p.name


class Listing(Folder):
    def test_active_files_and_their_copies_newest_first(self):
        (self.dir / "wrangler.ini").write_text("[wrangler.units]\ntemperature = C\n")
        (self.dir / "notes.txt").write_text("mine")
        self.copy("2027-01-01_10-00-00", "wrangler.ini", "a")
        self.copy("2027-01-02_10-00-00", "wrangler.ini", "b")
        self.copy("2026-12-30_09-00-00", "gone.source_plugin.ini", "c")
        (self.dir / "archive" / "README").write_text("someone's own")
        got = {f["name"]: f for f in archive.listing(self.dir)}
        self.assertEqual(sorted(got), ["gone.source_plugin.ini", "wrangler.ini"])
        self.assertEqual([c["when"] for c in got["wrangler.ini"]["copies"]],
                         ["2027-01-02_10-00-00", "2027-01-01_10-00-00"])
        self.assertTrue(got["wrangler.ini"]["active"])
        self.assertFalse(got["gone.source_plugin.ini"]["active"])

    def test_a_file_of_keys_is_marked(self):
        (self.dir / "windy.output_plugin.creds").write_text("[windy]\npassword = x\n")
        (self.dir / "secrets.env").write_text("K=v\n")
        got = {f["name"]: f["private"] for f in archive.listing(self.dir)}
        self.assertEqual(got, {"windy.output_plugin.creds": True, "secrets.env": True})


class Difference(Folder):
    def test_what_loading_it_would_change(self):
        (self.dir / "wrangler.ini").write_text("[wrangler.units]\ntemperature = C\n")
        name = self.copy("2027-01-01_10-00-00", "wrangler.ini", "[wrangler.units]\ntemperature = F\n")
        diff = archive.difference(self.dir, name)
        self.assertIn("-temperature = C", diff)
        self.assertIn("+temperature = F", diff)

    def test_a_key_is_never_shown_only_that_it_differs(self):
        (self.dir / "windy.output_plugin.creds").write_text("[windy]\npassword = now-secret\nkey = same\n")
        name = self.copy("2027-01-01_10-00-00", "windy.output_plugin.creds",
                         "[windy]\npassword = then-secret\nkey = same\n", 0o600)
        diff = archive.difference(self.dir, name)
        self.assertNotIn("secret", diff)
        self.assertIn("-password = (the active one's)", diff)
        self.assertIn("+password = (this copy's)", diff)
        self.assertNotIn("key =", diff.replace(" key = (set)", ""))   # the same key isn't a change

    def test_the_same_says_so(self):
        (self.dir / "wrangler.ini").write_text("x = 1\n")
        self.assertEqual(archive.difference(self.dir, self.copy("2027-01-01_10-00-00", "wrangler.ini", "x = 1\n")),
                         "The same as the active one.")

    def test_only_a_copy_in_the_archive(self):
        (self.dir / "wrangler.ini").write_text("x = 1\n")
        for bad in ("../wrangler.ini", "2027-01-01_10-00-00.../../wrangler.ini", "wrangler.ini",
                    "2027-01-01_10-00-00.notes.txt", "2027-01-01_10-00-00.sub/../../x.ini",
                    "2027-01-01_10-00-00.sub\\..\\..\\x.ini", ""):
            with self.assertRaises(ValueError, msg=bad):
                archive.difference(self.dir, bad)
        with self.assertRaises(LookupError):
            archive.difference(self.dir, "2027-01-01_10-00-00.wrangler.ini")


class Loading(Folder):
    def test_the_copy_becomes_active_and_the_active_one_is_kept(self):
        active = self.dir / "wrangler.ini"
        active.write_text("[wrangler.units]\ntemperature = C\n")
        name = self.copy("2027-01-01_10-00-00", "wrangler.ini", "[wrangler.units]\ntemperature = F\n")
        self.assertEqual(archive.restore(self.dir, name), "wrangler.ini")
        self.assertEqual(active.read_text(), "[wrangler.units]\ntemperature = F\n")
        kept = [c for c in archive.listing(self.dir)[0]["copies"] if c["file"] != name]
        self.assertEqual(len(kept), 1)
        self.assertEqual((self.dir / "archive" / kept[0]["file"]).read_text(), "[wrangler.units]\ntemperature = C\n")
        self.assertTrue((self.dir / "archive" / name).exists(), "the loaded copy stays, to come back to")

    def test_going_back_is_undone_the_same_way(self):
        active = self.dir / "wrangler.ini"
        active.write_text("[a]\nx = now\n")
        archive.restore(self.dir, self.copy("2027-01-01_10-00-00", "wrangler.ini", "[a]\nx = then\n"))
        newest = archive.listing(self.dir)[0]["copies"][0]["file"]
        time.sleep(1.1)
        archive.restore(self.dir, newest)
        self.assertEqual(active.read_text(), "[a]\nx = now\n")

    def test_a_key_file_stays_the_owners_alone(self):
        active = self.dir / "windy.output_plugin.creds"
        active.write_text("[windy]\npassword = a\n")
        active.chmod(0o600)
        archive.restore(self.dir, self.copy("2027-01-01_10-00-00", active.name, "[windy]\npassword = b\n", 0o600))
        self.assertEqual(stat.S_IMODE(active.stat().st_mode), 0o600)
        for f in (self.dir / "archive").iterdir():
            self.assertEqual(stat.S_IMODE(f.stat().st_mode), 0o600, f.name)

    def test_a_removed_file_comes_back(self):
        name = self.copy("2027-01-01_10-00-00", "gauge.source_plugin.ini", "[url.gauge]\nurl = http://x\n")
        archive.restore(self.dir, name)
        self.assertEqual((self.dir / "gauge.source_plugin.ini").read_text(), "[url.gauge]\nurl = http://x\n")

    def test_a_copy_the_station_wouldnt_read_changes_nothing(self):
        active = self.dir / "wrangler.ini"
        active.write_text("[a]\nx = now\n")
        active.chmod(0o640)
        name = self.copy("2027-01-01_10-00-00", "wrangler.ini", "[a]\nx = then\n", 0o600)
        before = sorted(p.name for p in (self.dir / "archive").iterdir())

        def check():
            raise ValueError("two homes")
        with self.assertRaises(ValueError):
            archive.restore(self.dir, name, check=check)
        self.assertEqual(active.read_text(), "[a]\nx = now\n")
        self.assertEqual(stat.S_IMODE(active.stat().st_mode), 0o640)
        self.assertEqual(sorted(p.name for p in (self.dir / "archive").iterdir()), before)

    def test_a_copy_that_isnt_settings_is_refused(self):
        active = self.dir / "wrangler.ini"
        active.write_text("[a]\nx = now\n")
        with self.assertRaises(ValueError):
            archive.restore(self.dir, self.copy("2027-01-01_10-00-00", "wrangler.ini", "x = no section\n"))
        self.assertEqual(active.read_text(), "[a]\nx = now\n")

    def test_the_same_as_active_is_refused(self):
        (self.dir / "wrangler.ini").write_text("[a]\n")
        with self.assertRaises(ValueError):
            archive.restore(self.dir, self.copy("2027-01-01_10-00-00", "wrangler.ini", "[a]\n"))


class TheDoors(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.saved = [(m.FILES, list(m.FILES)) for m in (source_plugin, subscriber, sensor)]
        self.addCleanup(lambda: [live.__setitem__(slice(None), was) for live, was in self.saved])
        self.config = self.dir / "config.ini"
        config.save_config(self.config, "[station]\nname = Home\n\n[units]\ntemperature = C\n")
        config.save_config(self.config, config.read_text(self.config).replace("temperature = C", "temperature = F"))
        handler = web._make_web_handler(self.dir, config_path=self.config, mcp=False, cfg=config.load_config(self.config))
        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

    def call(self, path, body=None, header="save"):
        req = urllib.request.Request(f"http://127.0.0.1:{self.server.server_port}{path}",
                                     data=None if body is None else json.dumps(body).encode(),
                                     headers={"Host": "localhost", **({"X-CC0AC-Config": header} if header else {})})
        with mock.patch.object(web, "restart_soon") as restart, mock.patch.object(web.alerts, "mark_restart"):
            try:
                with urllib.request.urlopen(req, timeout=10) as r:
                    return r.status, r.read().decode(), restart.called
            except urllib.error.HTTPError as e:
                return e.code, e.read().decode(), restart.called

    def copy_of(self, name):
        return next(f for f in json.loads(self.call("/earlier.json")[1])["files"] if f["name"] == name)["copies"][0]["file"]

    def test_the_page_lists_copies_and_shows_a_difference(self):
        status, page, _ = self.call("/earlier")
        self.assertEqual(status, 200)
        self.assertIn("/earlier.cgi", page)
        state = json.loads(self.call("/earlier.json")[1])
        self.assertEqual(state["keep_days"], 30)
        self.assertFalse(state["software"]["offered"], "a station no boot loader runs offers no versions")
        diff = json.loads(self.call("/earlier.json?copy=" + self.copy_of("wrangler.ini"))[1])["difference"]
        self.assertIn("+temperature = C", diff)

    def test_loading_a_copy_then_a_restart(self):
        status, said, restarted = self.call("/earlier.cgi", {"copy": self.copy_of("wrangler.ini")})
        self.assertEqual((status, restarted), (200, True), said)
        self.assertEqual(config.load_config(self.config).get("units", "temperature"), "C")

    def test_a_refusal_restarts_nothing(self):
        status, said, restarted = self.call("/earlier.cgi", {"copy": "../config.ini"})
        self.assertEqual((status, restarted), (400, False))
        self.assertIn("Not loaded", said)

    def test_only_the_pages_own_script_loads(self):
        status, _, restarted = self.call("/earlier.cgi", {"copy": self.copy_of("wrangler.ini")}, header=None)
        self.assertEqual((status, restarted), (403, False))
        self.assertEqual(config.load_config(self.config).get("units", "temperature"), "F")


class Linked(unittest.TestCase):
    def test_from_the_status_and_setup_pages(self):
        for page in ("status.html", "setup.html"):
            self.assertIn('href="/earlier"', (ROOT / page).read_text(), page)


if __name__ == "__main__":
    unittest.main()
