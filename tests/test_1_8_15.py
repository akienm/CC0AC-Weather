"""
1.8.15: source plugins (SPEC 5.2, 5.4–5.5, 5.11 step 4, 5.12).

The pipes a sensor's readings come out of are source plugins in source_plugins/
(the folder was sources/), loaded by name. Each can have a file of its own,
<name>.source_plugin.ini, read over its section of the settings, and credentials in
<name>.source_plugin.creds, never served and in no diagnostics file. Downloads go
through the service piece, which waits out a service that asks us to (429,
Retry-After); pace.py's how-often settings fold into it.
"""

import configparser
import email.message
import io
import json
import shutil
import sys
import tarfile
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from cc0ac import capture, config, diagnostics, plugins, private, service, status, subscriber, source_plugin, web  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
TOKEN = "tok-%-5e19a2"


class TheFolder(unittest.TestCase):
    def test_sources_is_now_transports(self):
        self.assertFalse((ROOT / "cc0ac" / "sources").exists())
        self.assertEqual(sorted(source_plugin.plugin_names()), ["acurite_access", "console", "online", "open_meteo_air", "rtl_433", "url", "usgs_quakes", "weather_service"])

    def test_the_station_loads_its_transports_by_name(self):
        loaded = capture.load_sources()
        self.assertEqual([m.__name__ for m in loaded],
                         [f"cc0ac.source_plugins.{n}" for n in source_plugin.plugin_names()])

    def test_pace_folds_into_service(self):
        self.assertFalse((ROOT / "cc0ac" / "pace.py").exists())
        self.assertEqual(service.seconds("20m"), 1200)
        self.assertEqual(service.say(5400), "90m")
        cfg = configparser.ConfigParser()
        cfg["online"] = {"every": "2m"}
        with self.assertLogs("acurite", "WARNING"):
            self.assertEqual(service.every(cfg, "online", "every", 1200, 600), 600)   # below the floor
        for path in (ROOT / "cc0ac").rglob("*.py"):
            with self.subTest(path=path.name):
                self.assertNotIn("import pace", path.read_text())
                self.assertNotIn("pace.every(", path.read_text())


class EveryTransportPublishes(unittest.TestCase):
    def test_its_section_and_settings(self):
        sections = set()
        for name in source_plugin.plugin_names():
            plugin = source_plugin.load(name)
            with self.subTest(plugin=name):
                if getattr(plugin, "MANY", False):       # 1.8.33: a section per instance (url)
                    self.assertEqual(plugin.section_for("river"), "source.river")
                    sections.add(plugin.section_for("<name>"))
                else:
                    self.assertTrue(plugin.SECTION)
                    sections.add(plugin.SECTION)
                self.assertTrue(plugin.SETTINGS)
                self.assertTrue(all(isinstance(s, plugins.Setting) for s in plugin.SETTINGS))
                keys = [s.key for s in plugin.SETTINGS]
                self.assertEqual(len(keys), len(set(keys)))
        self.assertEqual(len(sections), len(source_plugin.plugin_names()))     # one section each

    def test_the_settings_it_publishes_are_ones_it_reads(self):
        elsewhere = (ROOT / "cc0ac" / "config.py").read_text()   # hub_ids, dongles read some for it
        elsewhere += (ROOT / "cc0ac" / "catalog.py").read_text()  # url's instances: catalog.own (1.8.33)
        for name in source_plugin.plugin_names():
            source = (ROOT / "cc0ac" / "source_plugins" / f"{name}.py").read_text()
            body = source.split("SETTINGS = ", 1)[0] + source.split("SETTINGS = ", 1)[1].split("\n\n", 1)[1]
            for s in source_plugin.load(name).SETTINGS:
                with self.subTest(plugin=name, key=s.key):
                    self.assertTrue(f'"{s.key}"' in body + elsewhere, f"{name} publishes {s.key} and never reads it")


class Folder(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.home = Path(self.dir.name)
        self.saved = [(list(m.FILES), set(m.FROM_CREDS)) for m in (source_plugin, subscriber)]

    def tearDown(self):
        for m, (files, creds) in zip((source_plugin, subscriber), self.saved):
            m.FILES[:] = files
            m.FROM_CREDS.clear()
            m.FROM_CREDS.update(creds)
        self.dir.cleanup()

    def write(self, name, text):
        (self.home / name).write_text(text)

    def radio_files(self, extra="", creds=f"token = {TOKEN}\n"):
        self.write("radio.source_plugin.ini", "[source_plugin]\nplugin = rtl_433\nfrequency = 915M\n" + extra)
        if creds is not None:
            self.write("radio.source_plugin.creds", creds)

    def settings(self):
        cfg = private.parser(self.home / "config.ini")      # the station's own kind of parser
        cfg["capture"] = {"enabled": "false", "frequency": "433.92M", "protocols": "40"}
        return cfg


class AFileOfItsOwn(Folder):
    def test_the_file_and_its_creds_are_read_over_the_plugins_section(self):
        self.radio_files()
        cfg = self.settings()
        found = source_plugin.overlay(cfg, self.home)
        self.assertEqual(cfg.get("capture", "frequency"), "915M")
        self.assertEqual(cfg.get("capture", "protocols"), "40")          # what the file doesn't say stays
        self.assertEqual(cfg.get("capture", "token"), TOKEN)
        self.assertTrue(cfg.getboolean("capture", "enabled"))
        self.assertEqual(found, [{"name": "radio", "file": "radio.source_plugin.ini", "creds": True,
                                  "plugin": "rtl_433", "section": "capture"}])
        self.assertEqual(source_plugin.FROM_CREDS, {("capture", "token")})
        self.assertFalse(cfg.has_section("rtl_433"))

    def test_the_transport_sees_it(self):
        from cc0ac.source_plugins import rtl_433
        self.radio_files()
        cfg = self.settings()
        self.assertFalse(rtl_433.enabled(cfg))
        source_plugin.overlay(cfg, self.home)
        self.assertTrue(rtl_433.enabled(cfg))

    def test_without_files_nothing_changes(self):
        cfg = self.settings()
        self.assertEqual(source_plugin.overlay(cfg, self.home), [])
        self.assertEqual(dict(cfg["capture"]), {"enabled": "false", "frequency": "433.92M", "protocols": "40"})

    def test_the_station_reads_them_with_its_settings(self):
        shutil.copy(ROOT / "config.ini.example", self.home / "config.ini")
        self.radio_files()
        for cfg in (config.load_config(self.home / "config.ini"), config.read_config(self.home / "config.ini")):
            self.assertEqual((cfg.get("capture", "frequency"), cfg.get("capture", "token")), ("915M", TOKEN))

    def test_a_subscriber_file_and_a_transport_file_side_by_side(self):
        self.radio_files()
        self.write("windy.output_plugin.ini", "[output_plugin]\nplugin = windy\nstation_id = w1\n")
        shutil.copy(ROOT / "config.ini.example", self.home / "config.ini")
        cfg = config.load_config(self.home / "config.ini")
        self.assertEqual((cfg.get("capture", "frequency"), cfg.get("windy", "station_id")), ("915M", "w1"))


class APluginByNameOnly(Folder):
    def test_only_a_shipped_transport_loads(self):
        self.assertEqual(source_plugin.load("rtl_433").NAME, "rtl_433")
        for name in ("../../etc/passwd", "os", "__init__", "RTL_433", "rtl_433.py", "", None,
                     "cc0ac.source_plugins.rtl_433", "windy"):
            with self.subTest(name=name), self.assertRaises(LookupError):
                source_plugin.load(name)

    def test_a_file_naming_a_path_is_left_out_whole_and_said(self):
        self.write("evil.source_plugin.ini", "[source_plugin]\nplugin = ../evil\nfrequency = 1M\n")
        self.write("evil.source_plugin.creds", f"token = {TOKEN}\n")
        cfg = self.settings()
        with self.assertLogs("acurite", "ERROR") as said:
            found = source_plugin.overlay(cfg, self.home)
        self.assertIn("no source plugin", found[0]["problem"])
        self.assertIn("evil.source_plugin.ini left out", said.output[0])
        self.assertEqual(cfg.get("capture", "frequency"), "433.92M")
        self.assertEqual(source_plugin.FROM_CREDS, set())

    def test_no_section_and_two_files_for_one_plugin(self):
        self.radio_files()
        self.write("zz.source_plugin.ini", "[source_plugin]\nplugin = rtl_433\nfrequency = 868M\n")
        self.write("bare.source_plugin.ini", "[online]\nplugin = online\n")
        cfg = self.settings()
        with self.assertLogs("acurite", "ERROR"):
            found = {f["name"]: f for f in source_plugin.overlay(cfg, self.home)}
        self.assertIn("radio.source_plugin.ini already uses the rtl_433 plugin", found["zz"]["problem"])
        self.assertIn("no [source_plugin] section", found["bare"]["problem"])
        self.assertEqual(cfg.get("capture", "frequency"), "915M")


class TheListing(Folder):
    def test_every_transport_where_its_settings_come_from(self):
        self.radio_files()
        self.write("bad.source_plugin.ini", "[source_plugin]\nplugin = nope\n")
        cfg = self.settings()
        cfg["hub"] = {"enabled": "true"}
        with self.assertLogs("acurite", "ERROR"):
            source_plugin.overlay(cfg, self.home)
        rows = {r["name"]: r for r in source_plugin.listing(cfg)}
        self.assertEqual(rows["radio"], {"name": "radio", "plugin": "rtl_433", "section": "capture", "on": True,
                                         "from": "radio.source_plugin.ini", "creds": True, "warning": ""})
        self.assertEqual((rows["acurite_access"]["section"], rows["acurite_access"]["on"],
                          rows["acurite_access"]["from"]), ("hub", True, "settings"))
        self.assertFalse(rows["online"]["on"])
        self.assertIn("no source plugin", rows["bad"]["problem"])
        self.assertNotIn(TOKEN, json.dumps(list(rows.values())))


class NeverServedNeverShown(Folder):
    def setUp(self):
        super().setUp()
        self.saved_dirs = (status.CONFIG_DIR, diagnostics.CONFIG_DIR, diagnostics.service_log)
        status.CONFIG_DIR = diagnostics.CONFIG_DIR = self.home
        (self.home / "out").mkdir()
        cfg = configparser.ConfigParser()
        cfg["device"] = {"write_path": str(self.home / "out")}
        cfg["storage"] = {"database": str(self.home / "weather.db")}
        cfg["web"] = {"pages": str(self.home)}
        with (self.home / "config.ini").open("w") as f:
            cfg.write(f)
        # A name no list of secrets knows: it is secret because it came from .creds.
        self.radio_files(creds=f"token = {TOKEN}\nzest = zest-7f30c1\n")
        self.cfg = config.read_config(self.home / "config.ini")
        handler = web._make_web_handler(self.home / "out", None, {}, own_dir=self.home,
                                        config_path=self.home / "config.ini", cfg=self.cfg)
        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    def tearDown(self):
        self.httpd.shutdown()
        self.httpd.server_close()
        status.CONFIG_DIR, diagnostics.CONFIG_DIR, diagnostics.service_log = self.saved_dirs
        super().tearDown()

    def get(self, path):
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{self.httpd.server_port}{path}", timeout=10) as r:
                return r.status, r.read()
        except urllib.error.HTTPError as e:
            return e.code, b""

    def test_a_creds_file_is_never_served(self):
        for path in ("/radio.source_plugin.creds", "/radio.source_plugin.ini", "/./radio.source_plugin.creds",
                     "/RADIO.TRANSPORT.CREDS"):
            with self.subTest(path=path):
                code, body = self.get(path)
                self.assertNotEqual(code, 200)
                self.assertNotIn(TOKEN.encode(), body)

    def test_the_status_page_lists_transports_without_values(self):
        code, body = self.get("/status.json")
        self.assertEqual(code, 200)
        radio = next(t for t in json.loads(body)["source_plugins"] if t["plugin"] == "rtl_433")
        self.assertEqual((radio["from"], radio["creds"], radio["section"]), ("radio.source_plugin.ini", True, "capture"))
        for secret in (TOKEN, "zest-7f30c1"):
            self.assertNotIn(secret.encode(), body)
        self.assertIn('id="source_plugins"', (ROOT / "status.html").read_text())

    def test_the_settings_page_does_not_show_them(self):
        code, body = self.get("/config.cgi")
        self.assertNotIn(TOKEN.encode(), body)
        self.assertNotIn(b"zest-7f30c1", body)

    def test_a_diagnostics_file_leaves_them_out(self):
        diagnostics.service_log = lambda: f"listening with {TOKEN} and zest-7f30c1\n"
        made = diagnostics.bundle(self.cfg, self.home)
        with tarfile.open(made) as tar:
            text = "".join(tar.extractfile(m).read().decode("utf-8", "replace")
                           for m in tar.getmembers() if m.isfile())
        self.assertIn("listening with", text)
        self.assertNotIn(TOKEN, text)
        self.assertNotIn("zest-7f30c1", text)


def http_error(url, code, retry_after=None):
    headers = email.message.Message()
    if retry_after is not None:
        headers["Retry-After"] = retry_after
    return urllib.error.HTTPError(url, code, "nope", headers, io.BytesIO(b""))


class Response(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.close()


class DownloadsWaitWhenAsked(unittest.TestCase):
    def setUp(self):
        self.saved = service.STATE_DIR
        service.STATE_DIR = None        # memory only: nothing written to the home folder
        service.forget()
        self.addCleanup(service.forget)
        self.calls = []

    def tearDown(self):
        service.STATE_DIR = self.saved

    def answering(self, *answers):
        answers = list(answers)

        def urlopen(req, timeout=None):
            self.calls.append(req)
            a = answers.pop(0)
            if isinstance(a, Exception):
                raise a
            return Response(a)
        return mock.patch("urllib.request.urlopen", urlopen)

    def test_a_download_is_the_body(self):
        with self.answering(b"hello"):
            self.assertEqual(service.fetch("https://api.example.test/x"), b"hello")
        self.assertEqual(self.calls[0].get_header("User-agent"), service.SOFTWARE)

    def test_its_own_user_agent_is_kept(self):
        req = urllib.request.Request("https://api.example.test/x", headers={"User-Agent": "(mine, me@example.test)"})
        with self.answering(b"ok"):
            service.fetch(req)
        self.assertEqual(self.calls[0].get_header("User-agent"), "(mine, me@example.test)")

    def test_a_429_holds_that_host_and_no_other(self):
        url = "https://api.example.test/x"
        with self.answering(http_error(url, 429, "120"), b"other"):
            with self.assertRaises(urllib.error.HTTPError):
                service.fetch(url)
            with self.assertRaises(service.Waiting) as waiting:
                service.fetch(url + "?again")
            self.assertIn("api.example.test asked us to wait", str(waiting.exception))
            self.assertIsInstance(waiting.exception, OSError)          # every fetch already handles OSError
            self.assertEqual(service.fetch("https://other.example.test/y"), b"other")
        self.assertEqual(len(self.calls), 2)                           # the held host wasn't asked again

    def test_retry_after_on_another_error_holds_too(self):
        url = "https://api.example.test/x"
        with self.answering(http_error(url, 503, "60")):
            with self.assertRaises(urllib.error.HTTPError):
                service.fetch(url)
            with self.assertRaises(service.Waiting):
                service.fetch(url)

    def test_a_plain_error_holds_nothing(self):
        url = "https://api.example.test/x"
        with self.answering(http_error(url, 500), b"fine"):
            with self.assertRaises(urllib.error.HTTPError):
                service.fetch(url)
            self.assertEqual(service.fetch(url), b"fine")

    def test_the_wait_ends(self):
        url = "https://api.example.test/x"
        with self.answering(http_error(url, 429, "1"), b"back"):
            with self.assertRaises(urllib.error.HTTPError):
                service.fetch(url)
            pace = service.pace_of("host-api.example.test")
            pace.not_before = 0.0                                       # as if the wait has passed
            self.assertEqual(service.fetch(url), b"back")

    def test_a_wait_outlasts_a_restart(self):
        url = "https://api.example.test/x"
        with tempfile.TemporaryDirectory() as folder:
            service.STATE_DIR = Path(folder)
            with self.answering(http_error(url, 429, "600")):
                with self.assertRaises(urllib.error.HTTPError):
                    service.fetch(url)
            self.assertEqual([p.name for p in Path(folder).iterdir()], ["host-api.example.test.json"])
            service.forget()                                            # the restart
            with self.answering(), self.assertRaises(service.Waiting):
                service.fetch(url)
        self.assertEqual(len(self.calls), 1)

    def test_the_downloads_go_through_it(self):
        for name in ("forecast", "air", "source_plugins/usgs_quakes", "catalog", "climate", "snow", "source_plugins/online"):
            with self.subTest(module=name):
                source = (ROOT / "cc0ac" / f"{name}.py").read_text()
                self.assertIn("service.fetch(", source)
                self.assertNotIn("urllib.request.urlopen(", source)


if __name__ == "__main__":
    unittest.main()
