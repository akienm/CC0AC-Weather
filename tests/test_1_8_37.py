"""1.8.37 (SPEC 3.12): earlier copies of the settings.

Before a save replaces or removes a settings file, its old self is copied into archive/ beside
it as <datetime>.<name>.<extension> ("then it's easy to toss versions older than x. or to find
the thing i did last week", Akien, Jan 1, 2027). A month is kept unless setup says otherwise.
Before, each save kept one .previous, which the next save overwrote."""
import io
import os
import tarfile
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path

from cc0ac import archive, config, private, things, upkeep, wizard

ROOT = Path(__file__).resolve().parent.parent


def station(tmp: Path) -> Path:
    cp = tmp / "config.ini"
    # No name: an answer without one takes it away, which would change wrangler.ini too.
    cp.write_text(f"[station]\nfolder = {tmp / 'data'}\n[hub]\nenabled = true\n"
                  "[capture]\nenabled = false\n")
    config.save_config(cp, cp.read_text())
    return cp


class Saves(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.cp = station(self.dir)
        for f in (self.dir / "archive").glob("*"):     # the first save's copies of config.ini's move
            f.unlink()

    def tearDown(self):
        self.tmp.cleanup()

    def copies(self):
        return sorted(f.name for f in (self.dir / "archive").glob("*"))

    def save(self, answers):
        config.save_config(self.cp, wizard.apply_setup(config.read_text(self.cp), answers))

    def test_a_save_keeps_the_file_it_changed_named_by_time(self):
        before = (self.dir / "source_plugin.ini").read_text()
        self.save({"hub": False})
        copies = self.copies()
        self.assertEqual(len(copies), 1, copies)
        self.assertRegex(copies[0], r"^\d{4}-\d{2}-\d{2}_\d{2}-\d{2}-\d{2}\.source_plugin\.ini$")
        self.assertEqual((self.dir / "archive" / copies[0]).read_text(), before)

    def test_every_save_is_kept_not_just_the_last(self):
        self.save({"hub": False})
        self.save({"hub": True})
        self.save({"hub": False})
        self.assertEqual(len(self.copies()), 3)

    def test_the_files_one_save_changed_share_its_time(self):
        self.save({"hub": False, "archive": {"keep_days": "12"}})
        copies = self.copies()
        self.assertEqual({c.split(".", 1)[1] for c in copies}, {"source_plugin.ini", "wrangler.ini"})
        self.assertEqual(len({c.split(".", 1)[0] for c in copies}), 1)

    def test_a_copy_keeps_the_files_permissions(self):
        (self.dir / "source_plugin.ini").chmod(0o600)
        self.save({"hub": False})
        self.assertEqual((self.dir / "archive" / self.copies()[0]).stat().st_mode & 0o777, 0o600)
        self.assertEqual((self.dir / "archive").stat().st_mode & 0o777, 0o700)

    def test_things_keeps_its_own_files_and_keys(self):
        things.save_pagelet(self.dir, "output_plugin", "windy", {"station_id": "s"}, {"password": "k1"})
        self.assertEqual(self.copies(), [])                  # new files: nothing was there before
        things.save_pagelet(self.dir, "output_plugin", "windy", {"station_id": "t"}, {"password": "k2"})
        names = self.copies()
        self.assertEqual({n.split(".", 1)[1] for n in names}, {"windy.output_plugin.ini", "windy.output_plugin.creds"})
        creds = next(self.dir / "archive" / n for n in names if n.endswith(".creds"))
        self.assertEqual(creds.stat().st_mode & 0o777, 0o600)

    def test_the_secrets_file_is_kept_too(self):
        path = self.dir / "secrets.env"
        path.write_text("windy_key=old\n")
        os.chmod(path, 0o600)
        private.write_values(path, {"windy_key": "new"})
        (copy,) = [self.dir / "archive" / n for n in self.copies()]
        self.assertEqual(copy.read_text(), "windy_key=old\n")
        self.assertEqual(copy.stat().st_mode & 0o777, 0o600)


class HowLong(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        (self.dir / "archive").mkdir()
        self.now = datetime(2027, 3, 1, 12, 0, 0)

    def tearDown(self):
        self.tmp.cleanup()

    def put(self, days_ago, name="wrangler.ini"):
        f = self.dir / "archive" / f"{archive.stamp(self.now - timedelta(days=days_ago))}.{name}"
        f.write_text("x")
        return f

    def test_older_than_the_days_go(self):
        old, new = self.put(31), self.put(29)
        archive.prune(self.dir, 30, self.now)
        self.assertFalse(old.exists())
        self.assertTrue(new.exists())

    def test_zero_keeps_none(self):
        f = self.put(0)
        archive.prune(self.dir, 0, self.now)
        self.assertFalse(f.exists())

    def test_a_file_not_named_by_time_is_left(self):
        mine = self.dir / "archive" / "my notes.txt"
        mine.write_text("x")
        archive.prune(self.dir, 0, self.now)
        self.assertTrue(mine.exists())

    def test_a_month_unless_setup_says(self):
        cfg = config.configparser.ConfigParser()
        self.assertEqual(archive.days(cfg), 30)
        cfg.read_string("[archive]\nkeep_days = 7\n")
        self.assertEqual(archive.days(cfg), 7)
        cfg.read_string("[archive]\nkeep_days = lots\n")
        self.assertEqual(archive.days(cfg), 30)

    def test_a_save_prunes_by_the_days_it_saves(self):
        self.now = datetime.now()
        cp = station(self.dir)
        old = self.put(8)
        young = self.put(6)
        config.save_config(cp, wizard.apply_setup(config.read_text(cp), {"archive": {"keep_days": "7"}}))
        self.assertFalse(old.exists())
        self.assertTrue(young.exists())


class TheSetupPage(unittest.TestCase):
    page = (ROOT / "setup.html").read_text()

    def test_it_asks_how_many_days(self):
        self.assertIn('id="ar_days"', self.page)
        self.assertIn('archive: {keep_days: $("ar_days")', self.page)

    def test_the_answer_is_saved_as_wrangler_archive(self):
        with tempfile.TemporaryDirectory() as d:
            cp = station(Path(d))
            config.save_config(cp, wizard.apply_setup(config.read_text(cp), {"archive": {"keep_days": "14"}}))
            self.assertIn("[wrangler.archive]\nkeep_days = 14", (Path(d) / "wrangler.ini").read_text())
            self.assertEqual(wizard.setup_state(config.load_config(cp))["current"]["archive"], {"keep_days": "14"})

    def test_not_a_number_is_refused(self):
        with self.assertRaisesRegex(ValueError, "days"):
            wizard.apply_setup("", {"archive": {"keep_days": "a month"}})


class TheBackup(unittest.TestCase):
    def test_it_carries_the_copies(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            cp = station(d)
            config.save_config(cp, wizard.apply_setup(config.read_text(cp), {"hub": False}))
            out = d / "out"
            out.mkdir()
            made = upkeep.snapshot(config.load_config(cp), cp, out)
            with tarfile.open(made) as tar:
                names = tar.getnames()
            self.assertTrue(any(n.startswith("cc0ac-weather-backup/archive/") and n.endswith(".source_plugin.ini")
                                for n in names), names)


if __name__ == "__main__":
    unittest.main()
