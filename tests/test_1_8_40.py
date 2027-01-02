"""
1.8.40: the boot loader puts the settings back when it rolls back (SPEC 3.13 step 3).

"That also gives the bootloader a way to back up if something goes catastrophically wrong"
(Akien, Jan 1). Before any change of version the settings are set aside; a version that
fails its health check is rolled back with the settings as they were, and what it changed
is kept in archive/ like any save's copy.
"""

import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from datetime import datetime, timedelta

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import test_bootloader as tb  # noqa: E402
from test_bootloader import bl, release  # noqa: E402
from cc0ac import archive  # noqa: E402

REWRITES = '''PLATFORMS = ("docker",)
def apply(ctx):
    p = ctx.home / "config.ini"
    p.write_text(p.read_text() + "\\n[rewritten]\\nby = the new version\\n")
    (ctx.home / "new.ini").write_text("[new]\\n")
    (ctx.home / "old.creds").unlink()
'''


class Install(unittest.TestCase):
    setUp, tearDown, install, start = tb.Install.setUp, tb.Install.tearDown, tb.Install.install, tb.Install.start

    def ready(self):
        release(self.releases, "v1.2.0", "1.2.0/1")
        boot = self.install()
        (self.home / "old.creds").write_text("key = k1\n")
        (self.home / "old.creds").chmod(0o600)
        (self.home / "notes.txt").write_text("the owner's own\n")
        (self.home / "display.ini").write_text("[display]\n")      # one the new version leaves alone
        self.start(boot)
        self.was = {p.name: p.read_bytes() for p in self.home.iterdir() if p.is_file()}
        return boot

    def copies(self):
        a = self.home / "archive"
        return sorted(archive.NAMED.match(p.name).group(2) for p in a.iterdir() if archive.NAMED.match(p.name)) \
            if a.is_dir() else []


class PuttingBack(Install):
    def test_a_rollback_puts_the_settings_back_and_keeps_what_the_failed_version_wrote(self):
        boot = self.ready()
        release(self.releases, "v1.2.1", "1.2.1/1", behavior="silent", migrations={"0002_rewrites.py": REWRITES})
        self.assertEqual(bl.check_for_updates(boot, self.station, "all", wait_s=3), "v1.2.1: rolled back")
        now = {p.name: p.read_bytes() for p in self.home.iterdir() if p.is_file()}
        self.assertEqual(now, self.was, "every settings file as it was, and nothing added")
        self.assertEqual(oct((self.home / "old.creds").stat().st_mode & 0o777), "0o600")
        self.assertEqual(self.copies(), ["config.ini", "new.ini"], "what the failed version changed, kept")
        kept = next((self.home / "archive").glob("*.config.ini")).read_text()
        self.assertIn("by = the new version", kept)
        self.assertFalse((self.home / bl.BEFORE).exists())
        self.assertTrue(self.station.alive())

    def test_a_healthy_update_keeps_what_it_wrote_and_drops_the_copy_aside(self):
        boot = self.ready()
        release(self.releases, "v1.2.1", "1.2.1/1", migrations={"0002_rewrites.py": REWRITES})
        self.assertEqual(bl.check_for_updates(boot, self.station, "all", wait_s=20), "v1.2.1: installed")
        self.assertIn("by = the new version", (self.home / "config.ini").read_text())
        self.assertTrue((self.home / "new.ini").exists())
        self.assertFalse((self.home / bl.BEFORE).exists())
        self.assertEqual(self.copies(), [])

    def test_a_security_fix_and_a_load_set_the_settings_aside_too(self):
        boot = self.ready()
        release(self.releases, "s2", "1.2.0/2", security={"0002_x.py": "def apply(ctx):\n    pass\n"})
        bl.check_for_updates(boot, None, "security", wait_s=1)
        self.assertEqual(sorted(boot.state["trial"]["settings"]),
                         ["config.ini", "display.ini", "old.creds"])
        self.assertEqual(sorted(p.name for p in (self.home / bl.BEFORE).iterdir()), ["config.ini", "display.ini", "old.creds"])

    def test_a_load_sets_them_aside(self):
        boot = self.ready()
        (self.releases / "v1.2.0" / "updates" / "settings_since").write_text("1.2.0\n")
        release(self.releases, "v1.2.1", "1.2.1/1")
        release(self.releases, "v1.2.2", "1.2.2/1")
        (self.releases / "v1.2.2" / "updates" / "settings_since").write_text("1.2.0\n")
        bl.check_for_updates(boot, self.station, "all", wait_s=20)
        bl.check_for_updates(boot, None, "load 1.2.1", by_hand=True)
        self.assertEqual(sorted(boot.state["trial"]["settings"]), ["config.ini", "display.ini", "old.creds"])

    def test_no_rollback_past_a_one_way_migration_leaves_the_settings_as_written(self):
        boot = self.ready()
        step = "NO_ROLLBACK = True\n" + REWRITES
        release(self.releases, "v1.2.1", "1.2.1/1", behavior="silent", migrations={"0002_one_way.py": step})
        bl.check_for_updates(boot, self.station, "all", wait_s=2)
        self.assertEqual(boot.state["current"], "1.2.1")
        self.assertIn("by = the new version", (self.home / "config.ini").read_text())
        self.assertFalse((self.home / bl.BEFORE).exists())


class TheStationLeavesItAlone(unittest.TestCase):
    def test_not_pruned_and_not_listed(self):
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            (folder / "wrangler.ini").write_text("[wrangler]\n")
            aside = folder / bl.BEFORE
            aside.mkdir(parents=True)
            (aside / "wrangler.ini").write_text("[wrangler]\nname = before\n")
            archive.prune(folder, 0, now=datetime.now() + timedelta(days=400))
            self.assertTrue((aside / "wrangler.ini").exists(), "keep 0 days must not take the rollback's copy")
            self.assertEqual([e["copies"] for e in archive.listing(folder)], [[]])


if __name__ == "__main__":
    unittest.main()
