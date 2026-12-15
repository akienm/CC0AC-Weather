"""1.7.9: the Windows task's description said the boot loader "keeps it patched" beside
Task Scheduler's "At log on", which read as an update at sign-in (Akien 2026-12-15)."""
import importlib.util
import types
import unittest
from pathlib import Path
from unittest import mock

REPO = Path(__file__).resolve().parent.parent


def load(name):
    spec = importlib.util.spec_from_file_location(name, REPO / "updates" / "migrations" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class TheTaskSaysWhatItDoes(unittest.TestCase):
    def test_the_description_says_sign_in_starts_it_and_updates_come_at_the_set_time(self):
        xml = load("0012_windows_task").task_xml("pythonw.exe", '"b.py" run', "S-1-5-21-1")
        self.assertIn("Starts the CC0AC-Weather station when you sign in", xml)
        self.assertIn("not when you sign in", xml)
        self.assertNotIn("keeps it patched", xml)

    def test_installs_already_made_get_the_new_words(self):
        step = load("0013_windows_task_words")
        self.assertEqual(step.PLATFORMS, ("windows",))
        ran = []
        ctx = types.SimpleNamespace(bootloader_cmd=["python.exe", "b.py"], image=True,
                                    run=lambda cmd, **kw: ran.append(cmd))
        with mock.patch("subprocess.run"):
            step.apply(ctx)
        self.assertEqual(ran[0][:6], ["schtasks", "/Create", "/F", "/TN", "CC0AC-Weather", "/XML"])


    def test_windows_saying_no_never_stops_the_update(self):
        import logging
        import subprocess
        step = load("0013_windows_task_words")

        def refuse(cmd, **kw):
            raise subprocess.CalledProcessError(1, cmd)

        ctx = types.SimpleNamespace(bootloader_cmd=["python.exe", "b.py"], image=True, run=refuse,
                                    log=logging.getLogger("t"))
        with mock.patch("subprocess.run"), self.assertLogs("t", "WARNING"):
            step.apply(ctx)

if __name__ == "__main__":
    unittest.main()
