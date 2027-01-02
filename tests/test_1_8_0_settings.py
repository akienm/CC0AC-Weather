"""1.8.0: config.ini moves into the namespace (SPEC.md 3.9). Its settings live in station.ini,
source.ini, process.ini and display.ini, each section headed by its namespace name; every key
means what it meant. The station moves an existing config.ini across on its first start and
keeps it beside, no longer read. Until then config.ini is read; after, only the files. (Since
1.8.24 the files are named as NAMES.md has them: wrangler.ini, source_plugin.ini, ...)"""

import configparser
import os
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

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE / "updates"))

from cc0ac import config, private, sensor_config, upkeep, web   # noqa: E402
import bootloader                                                 # noqa: E402

EXAMPLE = (HERE / "config.ini.example").read_text()

OWNERS = EXAMPLE + """
[00001234]
title = Living Room
calibration = temp_f +1.5

[00009abc]
title = Atlas
outdoor = yes

[source.river]
url = https://example.com/river.json
every = 15m
"""


def values(cfg):
    return {s: dict(cfg.items(s, raw=True)) for s in cfg.sections()}


def plain(text, path):
    cfg = private.parser(path)
    cfg.read_string(text)
    return values(cfg)


class Move(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "config.ini"
        self.path.write_text(OWNERS)
        os.chmod(self.path, 0o600)

    def tearDown(self):
        self.tmp.cleanup()

    def test_every_setting_keeps_its_meaning(self):
        cfg = config.load_config(self.path)
        self.assertEqual(values(cfg), plain(OWNERS, self.path))

    def test_the_four_files_carry_namespace_headings(self):
        config.load_config(self.path)
        files = config.namespace_files(self.path)
        heads = {root: [line for line in files[root].read_text().splitlines() if line.startswith("[")]
                 for root in files}
        self.assertIn("[wrangler]", heads["wrangler"])
        self.assertIn("[wrangler.units]", heads["wrangler"])
        self.assertIn("[database]", heads["database"])
        self.assertIn("[source_plugin.acurite_access]", heads["source_plugin"])
        self.assertIn("[source.sensor.00001234]", heads["source"])
        self.assertIn("[source.river]", heads["source"])
        self.assertIn("[process.alerts]", heads["process"])
        self.assertIn("[output_plugin.windy]", heads["output_plugin"])
        self.assertIn("[display.layout]", heads["display"])
        for root, lines in heads.items():
            for line in lines:
                self.assertTrue(line == f"[{root}]" or line.startswith(f"[{root}."), (root, line))
        for f in files.values():
            self.assertEqual(f.stat().st_mode & 0o777, 0o600)      # they may hold passwords

    def test_its_opening_words_go_to_wrangler_ini(self):
        config.load_config(self.path)
        lead = OWNERS[:OWNERS.index("\n[")].rstrip()
        self.assertTrue(config.namespace_files(self.path)["wrangler"].read_text().startswith(lead))

    def test_config_ini_is_kept_beside_and_no_longer_read(self):
        config.load_config(self.path)
        kept = self.path.read_text()
        self.assertTrue(kept.startswith(config.MOVED_NOTE))
        self.assertEqual(kept[len(config.MOVED_NOTE):], OWNERS)           # as it was, for a 1.7 that comes back
        self.path.write_text(OWNERS.replace("title = Living Room", "title = Changed"))
        self.assertEqual(config.load_config(self.path).get("00001234", "title"), "Living Room")

    def test_before_the_move_config_ini_is_read(self):
        self.assertFalse(config.migrated(self.path))
        self.assertEqual(config.read_config(self.path).get("00001234", "title"), "Living Room")

    def test_the_move_happens_once(self):
        config.load_config(self.path)
        station = config.namespace_files(self.path)["wrangler"]
        station.write_text(station.read_text() + "\n; mine\n")
        config.load_config(self.path)
        self.assertIn("; mine", station.read_text())
        self.assertEqual(self.path.read_text().count("Not read since 1.8"), 1)

    def test_a_save_before_the_move_moves_first(self):
        config.save_config(self.path, OWNERS.replace("title = Living Room", "title = Den"))
        self.assertTrue(self.path.read_text().startswith(config.MOVED_NOTE))
        self.assertEqual(config.read_config(self.path).get("00001234", "title"), "Den")

    def test_saving_what_was_read_changes_no_byte(self):
        config.load_config(self.path)
        files = config.namespace_files(self.path)
        before = {r: f.read_text() for r, f in files.items()}
        config.save_config(self.path, config.read_text(self.path))
        self.assertEqual({r: f.read_text() for r, f in files.items()}, before)
        # Nothing changed, so nothing was copied into archive/ (SPEC 3.12; .previous before 1.8.37).
        self.assertEqual(list((self.path.parent / "archive").glob("*")), [])

    def test_a_new_setting_lands_in_its_roots_file(self):
        config.load_config(self.path)
        files = config.namespace_files(self.path)
        text = files["source_plugin"].read_text()
        start = text.index("[source_plugin.usgs_quakes]")
        end = text.index("\n[", start + 1)
        files["source_plugin"].write_text(text[:start] + text[end + 1:])
        cfg = config.load_config(self.path)
        self.assertIn("quakes", cfg.sections())
        self.assertIn("[source_plugin.usgs_quakes]", files["source_plugin"].read_text())
        self.assertNotIn("quakes]", files["wrangler"].read_text())

    def test_a_sensor_heard_for_the_first_time_lands_in_source_ini(self):
        config.load_config(self.path)
        config.add_heard_sensor(self.path, "0000beef", "tower")
        self.assertIn("[source.sensor.0000beef]", config.namespace_files(self.path)["source"].read_text())
        self.assertIn("0000beef", config.load_config(self.path).sections())

    def test_every_settings_section_has_a_root(self):
        self.assertEqual(sorted(sensor_config.SETTINGS - set(config.HEADING)), [])
        cfg = configparser.ConfigParser(interpolation=None)
        cfg.read_string(EXAMPLE)
        for section in cfg.sections():
            self.assertIn(section, config.HEADING, section)
            self.assertEqual(config.internal_name(config.namespace_name(section)), section)


class Editor(unittest.TestCase):
    """/config.cgi shows the four files as one text, by namespace names, and saves it back."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        home = Path(self.tmp.name)
        self.path = home / "config.ini"
        self.path.write_text(OWNERS)
        cfg = config.load_config(self.path)
        # Held for the whole test: the server restarts after its answer, past any `with` here.
        self.restart = mock.patch.object(web, "restart_soon").start()
        mock.patch.object(web.alerts, "mark_restart").start()
        self.addCleanup(mock.patch.stopall)
        handler = web._make_web_handler(home / "out", home / "w.db", {}, config_path=self.path, cfg=cfg, mcp=False)
        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        self.url = f"http://127.0.0.1:{self.httpd.server_port}"

    def tearDown(self):
        self.httpd.shutdown()
        self.httpd.server_close()
        self.tmp.cleanup()

    def call(self, path, body=None):
        req = urllib.request.Request(self.url + path, data=body, method="POST" if body is not None else "GET",
                                     headers={"X-CC0AC-Config": "save"})
        try:
            with urllib.request.urlopen(req, timeout=10) as r:
                return r.status, r.read().decode()
        except urllib.error.HTTPError as e:
            return e.code, e.read().decode()

    def test_it_shows_namespace_names(self):
        code, text = self.call("/config.cgi?raw=1")
        self.assertEqual(code, 200)
        self.assertIn("[wrangler.units]", text)
        self.assertIn("[source.sensor.00001234]", text)
        self.assertNotIn("\n[units]", text)

    def test_a_save_goes_back_into_the_files(self):
        text = self.call("/config.cgi?raw=1")[1].replace("title = Living Room", "title = Den")
        code, said = self.call("/config.cgi", text.encode())
        self.assertEqual(code, 200, said)
        self.assertIn("title = Den", config.namespace_files(self.path)["source"].read_text())
        self.assertEqual(config.read_config(self.path).get("00001234", "title"), "Den")

    def test_a_heading_under_no_root_is_refused(self):
        text = self.call("/config.cgi?raw=1")[1] + "\n[stray]\nx = 1\n"
        code, said = self.call("/config.cgi", text.encode())
        self.assertEqual(code, 400)
        self.assertIn("[stray]", said)
        self.restart.assert_not_called()


class Others(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "config.ini"
        self.path.write_text(OWNERS.replace("automatic = yes", "automatic = no"))
        config.load_config(self.path)

    def tearDown(self):
        self.tmp.cleanup()

    def test_the_boot_loader_reads_the_files(self):
        boot = bootloader.Boot.__new__(bootloader.Boot)
        boot.settings = {"config": str(self.path)}
        c = boot.cfg()
        self.assertFalse(c.getboolean("updates", "automatic"))
        self.path.write_text("[updates]\nautomatic = yes\n")     # the kept config.ini isn't read
        self.assertFalse(boot.cfg().getboolean("updates", "automatic"))

    def test_a_backup_carries_the_files(self):
        cfg = config.read_config(self.path)
        cfg.set("station", "folder", self.tmp.name)
        out = upkeep.snapshot(cfg, self.path, Path(self.tmp.name))
        with tarfile.open(out) as tar:
            names = {Path(n).name for n in tar.getnames()}
        self.assertTrue({"wrangler.ini", "database.ini", "source_plugin.ini", "source.ini", "process.ini",
                         "output_plugin.ini", "display.ini", "config.ini"} <= names, names)

    def test_a_backup_carries_each_things_own_files(self):
        # 1.8.29: what /things writes (a plugin's file and its keys, a sensor's file) is settings
        # like any other; a restore without them loses them.
        folder = self.path.parent
        own = {"windy.output_plugin.ini": "[output_plugin]\nplugin = windy\n",
               "windy.output_plugin.creds": "key = abc\n",
               "rtl_433.source_plugin.ini": "[source_plugin]\nplugin = rtl_433\n",
               "nws.source_plugin.creds": "key = def\n",
               "atlas.source.ini": "[source]\nid = 00001234\n"}
        for name, text in own.items():
            (folder / name).write_text(text)
        cfg = config.read_config(self.path)
        cfg.set("station", "folder", self.tmp.name)
        out = upkeep.snapshot(cfg, self.path, Path(self.tmp.name))
        with tarfile.open(out) as tar:
            names = {Path(n).name for n in tar.getnames()}
        self.assertTrue(set(own) <= names, set(own) - names)


if __name__ == "__main__":
    unittest.main()
