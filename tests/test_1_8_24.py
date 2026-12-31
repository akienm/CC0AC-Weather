"""1.8.24: the renames round, stage 2: the settings files (NAMES.md §12).

The settings files are named as the namespace is now: wrangler.ini, database.ini,
source_plugin.ini, source.ini, process.ini, output_plugin.ini and display.ini. The
wrangler's folder is [wrangler] folder (was [device] write_path), its database
[database] file (was [storage] database). A station of 1.8.0-1.8.23 has its four files
moved on its first start, station.ini kept beside, marked as no longer read; every old
heading and key still reads, so nothing an owner wrote stops working.
python3 -m unittest tests/test_1_8_24.py"""

import configparser
import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "updates"))

from cc0ac import config, renames  # noqa: E402
import bootloader                  # noqa: E402

# A station of 1.8.23, as it left its files.
OLD = {
    "station": """; station.ini: what every part of the station reads (its name, place, units,
; folders, web server, updates). Moved here from config.ini by 1.8.

[station.device]
; Folder where current.json is written.
write_path = /srv/acurite

[station]
name = Hilltop
timezone = America/Los_Angeles

[station.units]
temperature = C

[station.storage]
; Where the database lives.
database = /srv/db/hilltop.db

[station.updates]
automatic = no
""",
    "source": """; source.ini: where readings come from (the hub, the radio, a console, online
; lookups, your own [source.<name>] fetches) and each sensor's own settings.

[source.hub]
port = 8443

[source.capture]
frequency = 915M

[source.forecast]
office = SEW

[source.climate]
since = 2020

[source.sensor.00001234]
title = Living Room

[source.river]
url = https://example.com/river.json
""",
    "process": """; process.ini: what works things out and sends them on: calibration, the
; sanity checks, alerts, reports, uploads, publishing and backups.

[process.calibration]
pressure_inhg = +0.02

[process.windy]
station = 3

[process.weather_underground]
station_id = KXX1
""",
    "display": """; display.ini: what the pages show and in what order.

[display.layout]
order = outdoor, sensors
""",
}


def folder_of(tmp):
    d = Path(tmp)
    for root, text in OLD.items():
        (d / f"{root}.ini").write_text(text)
        os.chmod(d / f"{root}.ini", 0o600)
    (d / "config.ini").write_text(config.MOVED_NOTE + "[device]\nwrite_path = /old\n")
    return d / "config.ini"


def heads(path):
    return [line for line in path.read_text().splitlines() if line.startswith("[")]


class TheMove(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = folder_of(self.tmp.name)
        self.d = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_every_setting_keeps_its_meaning(self):
        cfg = config.load_config(self.path)
        self.assertEqual(cfg.get("station", "name"), "Hilltop")
        self.assertEqual(cfg.get("station", "folder"), "/srv/acurite")
        self.assertEqual(cfg.get("database", "file"), "/srv/db/hilltop.db")
        self.assertEqual(cfg.get("units", "temperature"), "C")
        self.assertEqual(cfg.get("hub", "port"), "8443")
        self.assertEqual(cfg.get("capture", "frequency"), "915M")
        self.assertEqual(cfg.get("forecast", "office"), "SEW")
        self.assertEqual(cfg.get("climate", "since"), "2020")
        self.assertEqual(cfg.get("00001234", "title"), "Living Room")
        self.assertEqual(cfg.get("source.river", "url"), "https://example.com/river.json")
        self.assertEqual(cfg.get("windy", "station"), "3")
        self.assertEqual(cfg.get("layout", "order"), "outdoor, sensors")
        self.assertFalse(cfg.has_section("device"))
        self.assertFalse(cfg.has_section("storage"))
        self.assertEqual(config.database_path(cfg), Path("/srv/db/hilltop.db"))

    def test_each_file_holds_its_roots_headings(self):
        config.load_config(self.path)
        files = config.namespace_files(self.path)
        moved = {   # what the owner had; the settings a release added since come after, in their root
            "wrangler": ["[wrangler]", "[wrangler.units]", "[wrangler.updates]"],
            "database": ["[database]"],
            "source_plugin": ["[source_plugin.acurite_access]", "[source_plugin.rtl_433]",
                              "[source_plugin.weather_service]"],
            "source": ["[source.sensor.00001234]", "[source.river]"],
            "process": ["[process.climate]", "[process.calibration]"],
            "output_plugin": ["[output_plugin.windy]", "[output_plugin.weather_underground]"],
            "display": ["[display.layout]"],
        }
        for root, want in moved.items():
            got = heads(files[root])
            self.assertEqual(got[:len(want)], want, root)
            self.assertTrue(all(h == f"[{root}]" or h.startswith(f"[{root}.") for h in got), (root, got))
        for f in files.values():
            self.assertEqual(f.stat().st_mode & 0o777, 0o600)      # they may hold passwords

    def test_the_owners_comments_go_along(self):
        config.load_config(self.path)
        files = config.namespace_files(self.path)
        self.assertIn("; Where the database lives.", files["database"].read_text())
        self.assertIn(renames.FOLDER_NOTE, files["wrangler"].read_text())

    def test_station_ini_is_kept_beside_and_no_longer_read(self):
        config.load_config(self.path)
        kept = (self.d / "station.ini").read_text()
        self.assertTrue(kept.startswith(config.STATION_MOVED_NOTE))
        self.assertEqual(kept[len(config.STATION_MOVED_NOTE):], OLD["station"])
        (self.d / "station.ini").write_text(kept.replace("name = Hilltop", "name = Changed"))
        self.assertEqual(config.load_config(self.path).get("station", "name"), "Hilltop")

    def test_the_rewritten_files_keep_their_old_selves(self):
        config.load_config(self.path)
        for root in ("source", "process", "display"):
            self.assertEqual((self.d / f"{root}.ini.before-1.8.24").read_text(), OLD[root])

    def test_the_move_happens_once(self):
        config.load_config(self.path)
        wrangler = config.namespace_files(self.path)["wrangler"]
        wrangler.write_text(wrangler.read_text() + "\n; mine\n")
        config.load_config(self.path)
        self.assertIn("; mine", wrangler.read_text())
        self.assertEqual((self.d / "station.ini").read_text().count("Not read since 1.8.24"), 1)

    def test_a_save_before_the_move_moves_first(self):
        text = config.read_text(self.path).replace("name = Hilltop", "name = Den")
        config.save_config(self.path, text)
        self.assertTrue((self.d / "station.ini").read_text().startswith(config.STATION_MOVED_NOTE))
        self.assertEqual(config.read_config(self.path).get("station", "name"), "Den")
        self.assertIn("name = Den", config.namespace_files(self.path)["wrangler"].read_text())

    def test_saving_what_was_read_changes_no_byte(self):
        config.load_config(self.path)
        files = config.namespace_files(self.path)
        before = {r: f.read_text() for r, f in files.items()}
        config.save_config(self.path, config.read_text(self.path))
        self.assertEqual({r: f.read_text() for r, f in files.items()}, before)


class OldNamesStillRead(unittest.TestCase):
    def test_old_headings_read_as_they_did(self):
        for old, code in (("station", "station"), ("station.units", "units"), ("station.device", "device"),
                          ("source.hub", "hub"), ("source.capture", "capture"), ("source.climate", "climate"),
                          ("process.windy", "windy"), ("process.backup", "backup"),
                          ("display.layout", "layout"), ("source.sensor.00001234", "00001234")):
            self.assertEqual(config.internal_name(old), code, old)

    def test_new_headings_read(self):
        for new, code in (("wrangler", "station"), ("wrangler.units", "units"), ("database", "database"),
                          ("source_plugin.acurite_access", "hub"), ("source_plugin.rtl_433", "capture"),
                          ("source_plugin.weather_service", "forecast"), ("process.climate", "climate"),
                          ("output_plugin.windy", "windy"), ("source.river", "source.river")):
            self.assertEqual(config.internal_name(new), code, new)
            self.assertEqual(config.namespace_name(code), new, code)

    def test_an_old_heading_pasted_into_the_editor_is_taken(self):
        code = config.from_namespace("[station.units]\ntemperature = C\n[process.windy]\nstation = 3\n"
                                     "[station.device]\nwrite_path = /srv\n")
        cfg = configparser.ConfigParser(interpolation=None)
        cfg.read_string(code)
        self.assertEqual(cfg.get("units", "temperature"), "C")
        self.assertEqual(cfg.get("windy", "station"), "3")
        self.assertEqual(cfg.get("station", "folder"), "/srv")

    def test_the_old_keys_still_find_the_folder_and_database(self):
        cfg = configparser.ConfigParser(interpolation=None)
        cfg.read_string("[device]\nwrite_path = /a\n[storage]\ndatabase = /a/b.db\n")
        self.assertEqual(renames.folder(cfg), "/a")
        self.assertEqual(renames.database_file(cfg), "/a/b.db")
        cfg.read_string("[station]\nfolder = /n\n[database]\nfile = /n/w.db\n")
        self.assertEqual(renames.folder(cfg), "/n")
        self.assertEqual(renames.database_file(cfg), "/n/w.db")

    def test_no_folder_is_said_as_the_new_name(self):
        cfg = configparser.ConfigParser(interpolation=None)
        with self.assertRaises(configparser.NoOptionError) as e:
            renames.folder(cfg)
        self.assertIn("folder", str(e.exception))
        self.assertEqual(renames.folder(cfg, "~/AcuRite"), "~/AcuRite")

    def test_a_database_section_already_there_wins(self):
        text = "[storage]\ndatabase = /old.db\n[database]\nfile = /new.db\n"
        cfg = configparser.ConfigParser(interpolation=None)
        cfg.read_string(renames.settings(text))
        self.assertEqual(renames.database_file(cfg), "/new.db")

    def test_settings_moves_once(self):
        text = "[station]\nname = X\n\n[device]\nwrite_path = /a\nraw = 1\n\n[storage]\n; database = /x.db\n"
        once = renames.settings(text)
        self.assertEqual(renames.settings(once), once)
        cfg = configparser.ConfigParser(interpolation=None)
        cfg.read_string(once)
        self.assertEqual(cfg.get("station", "folder"), "/a")
        self.assertEqual(cfg.get("device", "raw"), "1")                 # what isn't the folder stays
        self.assertFalse(cfg.has_option("device", "write_path"))
        self.assertIn("; file = /x.db", once)


class TheBootLoader(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = folder_of(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def boot(self):
        b = bootloader.Boot.__new__(bootloader.Boot)
        b.settings = {"config": str(self.path), "home": self.tmp.name}
        return b

    def test_it_reads_the_files_of_before(self):
        b = self.boot()
        self.assertFalse(b.cfg().getboolean("updates", "automatic"))
        self.assertEqual(b.folder(b.cfg()), Path("/srv/acurite"))

    def test_it_reads_the_new_files(self):
        config.load_config(self.path)
        (Path(self.tmp.name) / "station.ini").write_text("[station.updates]\nautomatic = yes\n")   # not read
        b = self.boot()
        c = b.cfg()
        self.assertFalse(c.getboolean("updates", "automatic"))
        self.assertEqual(c.get("station", "timezone"), "America/Los_Angeles")
        self.assertEqual(b.folder(c), Path("/srv/acurite"))


if __name__ == "__main__":
    unittest.main()
