"""
1.8.13: subscribers (SPEC 5.3–5.6, 5.11 step 2).

The database is the first subscriber and the uploads are plugins handed what it
emits. Each can have a file of its own, <name>.output_plugin.ini, and its credentials
in <name>.output_plugin.creds; a file names its plugin, never a path; things ask each
other "are you sending?" and never reach inside; a .creds file is never served,
and what it holds is in no page and no diagnostics file.
"""

import configparser
import json
import shutil
import sys
import tarfile
import tempfile
import threading
import types
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from cc0ac import capture, config, diagnostics, private, status, subscriber, web   # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
SECRET = "pw-%-7c41e9"       # a % in it, as passwords have


class Folder(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.home = Path(self.dir.name)
        self.saved_files = list(subscriber.FILES), set(subscriber.FROM_CREDS)

    def tearDown(self):
        subscriber.FILES[:] = self.saved_files[0]
        subscriber.FROM_CREDS.clear()
        subscriber.FROM_CREDS.update(self.saved_files[1])
        self.dir.cleanup()

    def write(self, name, text):
        (self.home / name).write_text(text)

    def windy_files(self, ini_extra="", creds=f"password = {SECRET}\n"):
        self.write("windy.output_plugin.ini", "[output_plugin]\nplugin = windy\nmode = push\n"
                   "station_id = from-file\nevery_minutes = 7\n" + ini_extra)
        if creds is not None:
            self.write("windy.output_plugin.creds", creds)

    def settings(self):
        cfg = private.parser(self.home / "config.ini")
        cfg["windy"] = {"enabled": "false", "station_id": "from-settings", "password": "old"}
        return cfg


class AFileOfItsOwn(Folder):
    def test_the_file_and_its_creds_are_read_over_the_settings(self):
        self.windy_files()
        cfg = self.settings()
        found = subscriber.overlay(cfg, self.home)
        self.assertEqual(cfg.get("windy", "station_id"), "from-file")
        self.assertEqual(cfg.get("windy", "password"), SECRET)       # the % is kept as written
        self.assertEqual(cfg.getint("windy", "every_minutes"), 7)
        self.assertTrue(cfg.getboolean("windy", "enabled"))          # a file of its own switches it on
        self.assertEqual(found, [{"name": "windy", "file": "windy.output_plugin.ini", "creds": True,
                                  "plugin": "windy", "mode": "push"}])

    def test_a_file_may_still_switch_it_off(self):
        self.windy_files("enabled = false\n")
        cfg = self.settings()
        subscriber.overlay(cfg, self.home)
        self.assertFalse(cfg.getboolean("windy", "enabled"))

    def test_without_files_the_settings_are_as_they_were(self):
        cfg = self.settings()
        self.assertEqual(subscriber.overlay(cfg, self.home), [])
        self.assertEqual(dict(cfg["windy"]), {"enabled": "false", "station_id": "from-settings", "password": "old"})

    def test_the_station_reads_them_with_its_settings(self):
        shutil.copy(ROOT / "config.ini.example", self.home / "config.ini")
        self.windy_files()
        cfg = config.load_config(self.home / "config.ini")
        self.assertEqual((cfg.get("windy", "station_id"), cfg.get("windy", "password")), ("from-file", SECRET))
        cfg = config.read_config(self.home / "config.ini")
        self.assertEqual(cfg.get("windy", "password"), SECRET)

    def test_the_creds_reach_the_upload(self):
        from cc0ac.output_plugins import windy
        self.windy_files()
        cfg = self.settings()
        subscriber.overlay(cfg, self.home)
        self.assertTrue(windy.enabled(cfg))


class APluginByNameOnly(Folder):
    def test_only_a_shipped_plugin_loads(self):
        self.assertEqual(subscriber.load("windy").NAME, "windy")
        for name in ("../../etc/passwd", "os", "_station", "Windy", "windy.py", "", None, "cc0ac.output_plugins.windy"):
            with self.subTest(name=name), self.assertRaises(LookupError):
                subscriber.load(name)

    def test_a_file_naming_a_path_is_left_out_and_said(self):
        self.write("evil.output_plugin.ini", "[output_plugin]\nplugin = ../../tmp/evil\n")
        cfg = self.settings()
        with self.assertLogs("acurite", "ERROR") as said:
            found = subscriber.overlay(cfg, self.home)
        self.assertIn("no output plugin", found[0]["problem"])
        self.assertIn("evil.output_plugin.ini left out", said.output[0])
        self.assertEqual(cfg.sections(), ["windy"])

    def test_an_upload_is_push_only(self):
        self.windy_files()
        (self.home / "windy.output_plugin.ini").write_text("[output_plugin]\nplugin = windy\nmode = pull\n")
        cfg = self.settings()
        with self.assertLogs("acurite", "ERROR"):
            found = subscriber.overlay(cfg, self.home)
        self.assertIn("windy can only be push", found[0]["problem"])
        self.assertEqual(cfg.get("windy", "station_id"), "from-settings")   # left out whole: creds too
        self.assertEqual(cfg.get("windy", "password"), "old")

    def test_a_mode_that_is_neither(self):
        self.write("w.output_plugin.ini", "[output_plugin]\nplugin = windy\nmode = sideways\n")
        with self.assertLogs("acurite", "ERROR"):
            found = subscriber.overlay(self.settings(), self.home)
        self.assertIn("push or pull", found[0]["problem"])

    def test_one_file_per_plugin(self):
        self.windy_files()
        self.write("zz.output_plugin.ini", "[output_plugin]\nplugin = windy\nstation_id = second\n")
        cfg = self.settings()
        with self.assertLogs("acurite", "ERROR"):
            found = subscriber.overlay(cfg, self.home)
        self.assertEqual(cfg.get("windy", "station_id"), "from-file")
        self.assertIn("windy.output_plugin.ini already uses the windy plugin", found[1]["problem"])

    def test_a_broken_file_leaves_the_others_working(self):
        self.write("a.output_plugin.ini", "this is not an ini file\n")
        self.windy_files()
        cfg = self.settings()
        with self.assertLogs("acurite", "ERROR"):
            found = subscriber.overlay(cfg, self.home)
        self.assertIn("problem", found[0])
        self.assertEqual(cfg.get("windy", "password"), SECRET)

    def test_a_credential_in_the_ini_is_used_and_said(self):
        self.windy_files(f"password = {SECRET}\n", creds=None)
        cfg = self.settings()
        with self.assertLogs("acurite", "WARNING") as said:
            found = subscriber.overlay(cfg, self.home)
        self.assertEqual(cfg.get("windy", "password"), SECRET)
        self.assertIn("password belongs in windy.output_plugin.creds", found[0]["warning"])
        self.assertIn("belongs in", said.output[0])


class EveryPluginPublishes(unittest.TestCase):
    def test_its_settings(self):
        for name in subscriber.plugin_names():
            plugin = subscriber.load(name)
            with self.subTest(plugin=name):
                self.assertTrue(plugin.SETTINGS)
                self.assertTrue(all(isinstance(s, subscriber.Setting) for s in plugin.SETTINGS))
                keys = [s.key for s in plugin.SETTINGS]
                self.assertEqual(len(keys), len(set(keys)))
                # Every credential is one the settings already keep private (secrets.env,
                # diagnostics), so moving it to .creds loses none of that.
                for s in plugin.SETTINGS:
                    if s.secret:
                        self.assertTrue(private.is_private(name, s.key), s.key)

    def test_the_settings_it_publishes_are_the_ones_it_reads(self):
        shared = (ROOT / "cc0ac" / "output_plugins" / "_station.py").read_text()   # sensor, every_minutes
        for name in subscriber.plugin_names():
            source = (ROOT / "cc0ac" / "output_plugins" / f"{name}.py").read_text()
            body = source.split("SETTINGS = ", 1)[0] + source.split("SETTINGS = ", 1)[1].split("\n", 1)[1]
            for s in subscriber.load(name).SETTINGS:
                with self.subTest(plugin=name, key=s.key):
                    self.assertTrue(f'"{s.key}"' in body + shared, f"{name} publishes {s.key} and never reads it")


class AskingNotReaching(Folder):
    def test_are_you_sending(self):
        cfg = self.settings()
        ask = subscriber.asker(cfg)
        self.assertFalse(ask("windy"))
        cfg["windy"]["enabled"] = "true"
        self.assertTrue(ask("windy"))
        self.assertTrue(ask("database"))
        self.assertIsNone(ask("nobody"))
        self.assertIsNone(ask("../windy"))

    def test_a_plugin_puts_a_question_to_the_owner_by_asking_another(self):
        cfg = self.settings()
        asker = types.ModuleType("asker")
        asker.NAME = "asker"
        asker.questions = lambda cfg, ask: ["Windy is sending too: one of us should stop."] if ask("windy") else []
        self.assertEqual(subscriber.questions(asker, cfg), [])
        cfg["windy"]["enabled"] = "true"
        self.assertEqual(subscriber.questions(asker, cfg), ["Windy is sending too: one of us should stop."])

    def test_a_plugin_that_cannot_answer_says_no(self):
        broken = types.ModuleType("broken")
        broken.NAME = "broken"
        broken.sending = lambda cfg: 1 / 0
        broken.questions = lambda cfg, ask: 1 / 0
        with self.assertLogs("acurite", "WARNING"):
            self.assertFalse(subscriber.sending(broken, self.settings()))
            self.assertEqual(subscriber.questions(broken, self.settings()), [])


class TheDatabaseFirst(Folder):
    def test_the_listing(self):
        self.windy_files()
        cfg = self.settings()
        subscriber.overlay(cfg, self.home)
        listed = subscriber.listing(cfg)
        self.assertEqual((listed[0]["name"], listed[0]["builtin"], listed[0]["sending"]), ("database", True, True))
        self.assertEqual([s["plugin"] for s in listed[1:]], subscriber.plugin_names())
        windy = next(s for s in listed if s["plugin"] == "windy")
        self.assertEqual((windy["sending"], windy["from"], windy["creds"], windy["mode"]),
                         (True, "windy.output_plugin.ini", True, "push"))
        mqtt = next(s for s in listed if s["plugin"] == "mqtt")
        self.assertEqual((mqtt["sending"], mqtt["from"]), (False, "settings"))
        self.assertNotIn(SECRET, json.dumps(listed))
        self.assertNotIn("from-file", json.dumps(listed))

    def test_a_file_left_out_is_listed_with_why(self):
        self.write("evil.output_plugin.ini", "[output_plugin]\nplugin = os\n")
        cfg = self.settings()
        with self.assertLogs("acurite", "ERROR"):
            subscriber.overlay(cfg, self.home)
        bad = subscriber.listing(cfg)[-1]
        self.assertEqual((bad["name"], bad["sending"]), ("evil", False))
        self.assertIn("no output plugin", bad["problem"])

    def test_the_station_loads_its_uploads_by_name(self):
        asked = []
        real = subscriber.load
        subscriber.load = lambda name: asked.append(name) or real(name)
        try:
            loaded = capture.load_outputs()
        finally:
            subscriber.load = real
        self.assertEqual(asked, subscriber.plugin_names())
        self.assertEqual([p.NAME for p in loaded], [real(n).NAME for n in asked])


class NeverServedNeverShown(Folder):
    def setUp(self):
        super().setUp()
        self.saved = (status.CONFIG_DIR, diagnostics.CONFIG_DIR, diagnostics.service_log)
        status.CONFIG_DIR = diagnostics.CONFIG_DIR = self.home
        (self.home / "out").mkdir()
        cfg = configparser.ConfigParser()
        cfg["device"] = {"write_path": str(self.home / "out")}
        cfg["storage"] = {"database": str(self.home / "weather.db")}
        cfg["web"] = {"pages": str(self.home)}
        with (self.home / "config.ini").open("w") as f:
            cfg.write(f)
        # The odd name is on purpose: a credential called something no list knows.
        self.windy_files(creds=f"password = {SECRET}\nsauce = sauce-0d2b77\n")
        self.cfg = config.read_config(self.home / "config.ini")
        handler = web._make_web_handler(self.home / "out", None, {}, own_dir=self.home,
                                        config_path=self.home / "config.ini", cfg=self.cfg)
        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    def tearDown(self):
        self.httpd.shutdown()
        self.httpd.server_close()
        status.CONFIG_DIR, diagnostics.CONFIG_DIR, diagnostics.service_log = self.saved
        super().tearDown()

    def get(self, path):
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{self.httpd.server_port}{path}", timeout=10) as r:
                return r.status, r.read()
        except urllib.error.HTTPError as e:
            return e.code, b""

    def test_a_creds_file_is_never_served(self):
        for path in ("/windy.output_plugin.creds", "/windy.output_plugin.ini", "/windy.output_plugin.creds?x=1",
                     "/./windy.output_plugin.creds", "/WINDY.SUBSCRIBER.CREDS"):
            with self.subTest(path=path):
                code, body = self.get(path)
                self.assertNotEqual(code, 200)
                self.assertNotIn(SECRET.encode(), body)

    def test_the_status_page_shows_where_settings_come_from_not_what_they_are(self):
        code, body = self.get("/status.json")
        self.assertEqual(code, 200)
        subs = json.loads(body)["subscribers"]
        self.assertEqual(subs[0]["name"], "database")
        windy = next(s for s in subs if s["plugin"] == "windy")
        self.assertEqual((windy["from"], windy["creds"]), ("windy.output_plugin.ini", True))
        for secret in (SECRET, "sauce-0d2b77"):
            self.assertNotIn(secret.encode(), body)

    def test_the_settings_page_does_not_show_them(self):
        code, body = self.get("/config.cgi")
        self.assertNotIn(SECRET.encode(), body)
        self.assertNotIn(b"sauce-0d2b77", body)

    def test_a_diagnostics_file_leaves_them_out(self):
        diagnostics.service_log = lambda: f"uploading with {SECRET} and sauce-0d2b77\n"
        made = diagnostics.bundle(self.cfg, self.home)
        with tarfile.open(made) as tar:
            text = "".join(tar.extractfile(m).read().decode("utf-8", "replace")
                           for m in tar.getmembers() if m.isfile())
        self.assertIn("uploading with", text)
        self.assertNotIn(SECRET, text)
        self.assertNotIn("sauce-0d2b77", text)


if __name__ == "__main__":
    unittest.main()
