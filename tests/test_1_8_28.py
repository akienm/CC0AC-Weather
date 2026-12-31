"""1.8.28: a station started by hand from a desktop's terminal restarts itself on a settings
save, instead of exiting and staying down; and a [station] section with no folder means the
default folder, instead of a traceback at start.

Measured Dec 31 on a KDE desktop: Konsole is started by systemd and passes INVOCATION_ID,
JOURNAL_STREAM and SYSTEMD_EXEC_PID (Konsole's own pid) down to every shell. 1.8.27 read
INVOCATION_ID alone as "a service will start me again", so a hand-started station saved,
answered "Saved; restarting.", exited, and nothing started it.
python3 -m unittest tests/test_1_8_28.py"""

import configparser
import os
import unittest
from pathlib import Path
from unittest import mock

from cc0ac import config, renames

KONSOLE = {"INVOCATION_ID": "304daaac9548476883200a471305661f", "JOURNAL_STREAM": "10:27616",
           "SYSTEMD_EXEC_PID": "3227"}


def env(**kv):
    clean = {k: v for k, v in os.environ.items()
             if k not in ("INVOCATION_ID", "JOURNAL_STREAM", "SYSTEMD_EXEC_PID", "CC0AC_BOOTLOADER_ROOT")}
    return mock.patch.dict(os.environ, {**clean, **kv}, clear=True)


class WhoStartsItAgain(unittest.TestCase):
    def test_a_shell_from_a_desktop_terminal_is_not_a_service(self):
        with env(**KONSOLE), mock.patch("os.getpid", return_value=458059), mock.patch("os.getppid", return_value=3742):
            self.assertFalse(config.supervised())

    def test_a_systemd_service_is(self):
        with env(INVOCATION_ID="abc", JOURNAL_STREAM="8:1", SYSTEMD_EXEC_PID="4242"), \
                mock.patch("os.getpid", return_value=4242):
            self.assertTrue(config.supervised())

    def test_an_older_systemd_is_told_by_the_parent(self):
        with env(INVOCATION_ID="abc"), mock.patch("os.getppid", return_value=1):
            self.assertTrue(config.supervised())
        with env(INVOCATION_ID="abc"), mock.patch("os.getppid", return_value=3742):
            self.assertFalse(config.supervised())

    def test_the_boot_loader_is(self):
        with env(CC0AC_BOOTLOADER_ROOT="/opt/cc0ac-weather", **KONSOLE):
            self.assertTrue(config.supervised())

    def test_a_plain_terminal_is_not(self):
        with env():
            self.assertFalse(config.supervised())


class TheRestartItself(unittest.TestCase):
    def run_restart(self, **kv):
        done = []

        class Exited(Exception):
            pass

        def exit_(code):            # the real one never returns
            done.append(("exit", code))
            raise Exited
        with env(**kv), mock.patch("os.getpid", return_value=458059), mock.patch("os.getppid", return_value=3742), \
                mock.patch("os._exit", side_effect=exit_), \
                mock.patch("os.execv", side_effect=lambda *a: done.append(("execv",))), \
                mock.patch("threading.Thread") as thread:
            config.restart_soon(0)
            try:
                thread.call_args.kwargs["target"]()     # run it here, not on a thread of its own
            except Exited:
                pass
        return done

    def test_by_hand_from_konsole_it_starts_over_in_place(self):
        self.assertEqual(self.run_restart(**KONSOLE), [("execv",)])

    def test_under_the_boot_loader_it_exits(self):
        self.assertEqual(self.run_restart(CC0AC_BOOTLOADER_ROOT="/opt/cc0ac-weather"), [("exit", 0)])


class TheFolder(unittest.TestCase):
    def test_a_station_section_without_a_folder_means_the_default(self):
        cfg = configparser.ConfigParser()
        cfg.read_string("[station]\nlatitude = 40\n")
        self.assertEqual(renames.folder(cfg, renames.DEFAULT_FOLDER), "~/AcuRite")
        self.assertEqual(config.database_path(cfg), Path("~/AcuRite/weather.db").expanduser())

    def test_the_default_is_the_examples(self):
        example = configparser.ConfigParser(inline_comment_prefixes=None)
        example.read(Path(__file__).resolve().parent.parent / "config.ini.example")
        self.assertEqual(example.get("station", "folder"), renames.DEFAULT_FOLDER)

    def test_no_start_path_asks_for_a_folder_without_one(self):
        root = Path(__file__).resolve().parent.parent / "cc0ac"
        for f in ("capture.py", "upkeep.py", "config.py"):
            with self.subTest(file=f):
                self.assertNotIn("renames.folder(cfg))", (root / f).read_text())


if __name__ == "__main__":
    unittest.main()
