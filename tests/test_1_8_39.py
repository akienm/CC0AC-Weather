"""
1.8.39: the boot loader loads an earlier version asked for by hand, and holds it (SPEC 3.13 step 2).

"Why can't we just have something like a menu option for load older version?" (Akien, Jan 1).
The version is fetched, switched to and proved like an update; if it doesn't prove itself the
station goes back. Automatic updates then wait at it until Update now. Nothing older than the
running version's updates/settings_since is loaded: an older one can't read the settings.
"""

import json
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import test_bootloader as tb  # noqa: E402
from test_bootloader import bl, release  # noqa: E402
from cc0ac import release as station_release  # noqa: E402


def with_floor(tree: Path, since: str) -> Path:
    (tree / "updates" / "settings_since").write_text(since + "\n")
    return tree


class Install(unittest.TestCase):
    """test_bootloader.Install's stand-in station and releases, without its tests."""
    setUp, tearDown, install, start = tb.Install.setUp, tb.Install.tearDown, tb.Install.install, tb.Install.start


class Loading(Install):
    def on_1_2_2(self):
        for tag in ("v1.2.0", "v1.2.1"):
            with_floor(release(self.releases, tag, tag[1:] + "/1"), "1.2.0")
        boot = self.install(tag="v1.2.1")
        self.start(boot)
        with_floor(release(self.releases, "v1.2.2", "1.2.2/1"), "1.2.1")
        self.assertEqual(bl.check_for_updates(boot, self.station, "all", wait_s=20), "v1.2.2: installed")
        return boot

    def test_an_earlier_version_is_loaded_proved_and_held(self):
        boot = self.on_1_2_2()
        self.assertEqual(bl.check_for_updates(boot, self.station, "load 1.2.1", wait_s=20, by_hand=True),
                         "v1.2.1: loaded; automatic updates held at it")
        self.assertEqual((boot.state["current"], boot.state["previous"], boot.state["held"]), ("1.2.1", "1.2.2", "1.2.1"))
        self.assertTrue(self.station.alive())
        self.assertEqual(boot.state["migrations"], ["0001_settings"], "an earlier version runs no migration")
        self.assertEqual(json.loads((self.root / "state.json").read_text())["held"], "1.2.1")

    def test_a_held_version_waits_for_update_now(self):
        boot = self.on_1_2_2()
        bl.check_for_updates(boot, self.station, "load 1.2.1", wait_s=20, by_hand=True)
        said = bl.check_for_updates(boot, self.station, "all", wait_s=20)             # the weekly check
        self.assertIn("held at 1.2.1", said)
        self.assertEqual(boot.state["current"], "1.2.1")
        said = bl.check_for_updates(boot, self.station, "all", wait_s=20, by_hand=True)   # Update now
        self.assertEqual(said, "v1.2.2: installed")
        self.assertEqual((boot.state["current"], boot.state.get("held")), ("1.2.2", None))

    def test_nothing_older_than_the_settings_can_be_read_by(self):
        boot = self.on_1_2_2()
        said = bl.check_for_updates(boot, self.station, "load 1.2.0", wait_s=20, by_hand=True)
        self.assertIn("not loaded", said)
        self.assertIn("1.2.1", said)
        self.assertEqual((boot.state["current"], boot.state.get("held")), ("1.2.2", None))

    def test_a_version_that_doesnt_say_loads_nothing_older(self):
        release(self.releases, "v1.2.0", "1.2.0/1")
        release(self.releases, "v1.2.1", "1.2.1/1")
        boot = self.install(tag="v1.2.1")
        self.start(boot)
        self.assertIn("not known", bl.check_for_updates(boot, self.station, "load 1.2.0", wait_s=5, by_hand=True))
        self.assertEqual(boot.state["current"], "1.2.1")

    def test_no_such_release_and_the_running_one(self):
        boot = self.on_1_2_2()
        self.assertIn("no such release", bl.check_for_updates(boot, self.station, "load 1.2.9", wait_s=5))
        self.assertEqual(bl.check_for_updates(boot, self.station, "load 1.2.2", wait_s=5), "1.2.2: already running")
        self.assertEqual(boot.state["current"], "1.2.2")

    def test_a_loaded_version_that_fails_goes_back_and_holds_nothing(self):
        for tag in ("v1.2.0", "v1.2.1"):
            with_floor(release(self.releases, tag, tag[1:] + "/1"), "1.2.0")
        boot = self.install(tag="v1.2.1")
        self.start(boot)
        (self.releases / "v1.2.0" / "BEHAVIOR").write_text("silent")
        self.assertEqual(bl.check_for_updates(boot, self.station, "load 1.2.0", wait_s=3, by_hand=True),
                         "v1.2.0: rolled back")
        self.assertEqual((boot.state["current"], boot.state.get("held")), ("1.2.1", None))
        self.assertTrue(self.station.alive())

    def test_never_back_past_a_migration_that_cant_be_undone(self):
        for tag in ("v1.2.0", "v1.2.1"):
            with_floor(release(self.releases, tag, tag[1:] + "/1"), "1.2.0")
        boot = self.install(tag="v1.2.1")
        self.start(boot)
        step = "NO_ROLLBACK = True\nPLATFORMS = ('pi',)\ndef apply(ctx):\n    pass\n"
        with_floor(release(self.releases, "v1.2.2", "1.2.2/1", migrations={"0002_one_way.py": step}), "1.2.0")
        bl.check_for_updates(boot, self.station, "all", wait_s=20)
        said = bl.check_for_updates(boot, self.station, "load 1.2.1", wait_s=5, by_hand=True)
        self.assertEqual(said, "v1.2.1: not loaded; migration 0002_one_way can't be undone")
        self.assertEqual((boot.state["current"], boot.state.get("held")), ("1.2.2", None))
        self.assertEqual(sorted(p.name for p in (self.root / "versions").iterdir()), ["1.2.1", "1.2.2"])

    def test_the_boot_loader_stays_itself(self):
        boot = self.on_1_2_2()
        mine = (self.root / "bootloader.py").read_bytes()
        (self.releases / "v1.2.1" / "updates" / "bootloader.py").write_text("# an older boot loader\n")
        bl.check_for_updates(boot, self.station, "load 1.2.1", wait_s=20, by_hand=True)
        self.assertEqual((self.root / "bootloader.py").read_bytes(), mine)


class Asking(Install):
    def test_the_page_asks_and_the_loop_reads_it(self):
        release(self.releases, "v1.2.0", "1.2.0/1")
        boot = self.install()
        asked = Path(boot.settings["home"]) / ".cc0ac-weather" / bl.ASKED
        asked.parent.mkdir(parents=True, exist_ok=True)
        for text, want in (("load 1.8.30", "load 1.8.30"), ("all", "all"), ("load ../x", "all"),
                           ("load 1.8", "all"), ("load 1.8.30 && rm", "all")):
            asked.write_text(text)
            self.assertEqual(bl.asked_by_hand(boot), want, text)
            self.assertFalse(asked.exists())


class TheStationsSide(unittest.TestCase):
    """What the station reads from the boot loader's state.json, and what it asks."""

    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        (self.root / "running").write_text("1")
        (self.root / "bootloader.json").write_text(json.dumps({"releases": "github:x/y"}))
        self.ask = self.root / "home-update-now"
        station_release._cache["github:x/y"] = (9e18, ["v1.8.40", "v1.8.39", "v1.8.30", "v1.8.23", "s3"])
        self.addCleanup(station_release._cache.pop, "github:x/y", None)

    def state(self, **kw):
        (self.root / "state.json").write_text(json.dumps(kw))

    def test_offered_once_the_boot_loader_says_it_can(self):
        self.state(current="1.8.39")
        self.assertFalse(station_release.earlier(self.root, "1.8.39/1", now=0)["offered"])
        self.state(current="1.8.39", can=["load"])
        got = station_release.earlier(self.root, "1.8.39/1", now=0)
        self.assertTrue(got["offered"])
        self.assertEqual(got["versions"], ["1.8.40", "1.8.39", "1.8.30"], "nothing older than settings_since")

    def test_asking_writes_the_load_for_the_boot_loader(self):
        self.state(current="1.8.39", can=["load"])
        said = station_release.load("1.8.30", self.root, self.ask, "1.8.39/1")
        self.assertEqual(self.ask.read_text(), "load 1.8.30")
        self.assertIn("held", said)

    def test_refused_without_asking(self):
        self.state(current="1.8.39", can=["load"])
        for v in ("1.8.23", "1.8.39", "1.8.31", "x"):
            with self.assertRaises(ValueError, msg=v):
                station_release.load(v, self.root, self.ask, "1.8.39/1")
        with self.assertRaisesRegex(ValueError, "older than 1.8.24"):
            station_release.load("1.8.23", self.root, self.ask, "1.8.39/1")
        self.assertFalse(self.ask.exists())

    def test_the_setup_page_hears_of_the_hold(self):
        self.state(current="1.8.30", can=["load"], held="1.8.30")
        self.assertEqual(station_release.newest(self.root, "1.8.30/1", now=0)["held"], "1.8.30")
        self.assertTrue(station_release.newest(self.root, "1.8.30/1", now=0)["available"])


if __name__ == "__main__":
    unittest.main()
