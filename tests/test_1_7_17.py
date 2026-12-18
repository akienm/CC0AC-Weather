"""1.7.17: issue #8 — "Update now" on Windows 10 stayed on 1.6.2.

Every update stopped at migration 0012: the logon task couldn't be registered again
(`schtasks /Create /F` exit 1), most likely because an earlier install from an administrator
window registered it (akiendell 2026-12-15 failed the same way). The log kept only "exit status 1"."""
import importlib.util
import json
import logging
import shutil
import subprocess
import sys
import tempfile
import types
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "updates"))
sys.path.insert(0, str(REPO / "tests"))
import bootloader as bl   # noqa: E402
from test_bootloader import release   # noqa: E402


def load(name):
    spec = importlib.util.spec_from_file_location(name, REPO / "updates" / "migrations" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def refuse(cmd, **kw):
    raise subprocess.CalledProcessError(1, cmd, stderr=b"ERROR: Access is denied.\r\n")


class ARefusedTaskNeverStopsTheUpdate(unittest.TestCase):
    def ctx(self):
        return types.SimpleNamespace(bootloader_cmd=["python.exe", "b.py"], image=True, run=refuse,
                                     log=logging.getLogger("t"))

    def test_the_old_task_still_there_means_the_update_goes_on(self):
        step = load("0012_windows_task")
        with mock.patch.object(step, "exists", return_value=True), mock.patch("subprocess.run"), \
                self.assertLogs("t", "WARNING") as said:
            step.apply(self.ctx())
        self.assertIn("Running the installer again replaces it", said.output[0])

    def test_no_task_at_all_is_still_an_error(self):
        step = load("0012_windows_task")
        with mock.patch.object(step, "exists", return_value=False), mock.patch("subprocess.run"), \
                self.assertRaises(subprocess.CalledProcessError):
            step.apply(self.ctx())


class WhatWindowsSaidIsLogged(unittest.TestCase):
    def test_a_failed_command_logs_its_error_message(self):
        cmd = [sys.executable, "-c", "import sys; sys.stderr.write('ERROR: Access is denied.'); sys.exit(1)"]
        with self.assertLogs(bl.log, "ERROR") as said, self.assertRaises(subprocess.CalledProcessError):
            bl._run(cmd, capture_output=True)
        self.assertIn("Access is denied.", said.output[-1])


TASK_STEP = '''PLATFORMS = ("windows",)
def apply(ctx):
    with open(ctx.home / "task-made", "a") as f:
        f.write("x")
'''


class TheInstallerMakesTheTaskAgain(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="cc0ac-1717-"))
        self.home, self.root, self.releases = self.tmp / "home", self.tmp / "root", self.tmp / "releases"

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def install(self):
        args = SimpleNamespace(platform="windows", root=str(self.root), config=str(self.home / "config.ini"),
                               home=str(self.home), user=None, python=sys.executable, source=None, tag=None,
                               releases=str(self.releases), hub_network=False, image=False, hub_interface=None)
        with mock.patch.object(bl, "reset_permissions"), mock.patch.object(bl, "ask_for_update", return_value="up to date"):
            return bl.install(args)

    def test_each_run_of_the_installer_registers_the_task_once(self):
        release(self.releases, "v1.2.0", "1.2.0/1", migrations={"0012_windows_task.py": TASK_STEP})
        self.install()
        self.assertEqual((self.home / "task-made").read_text(), "x")        # the migration, once
        self.install()
        self.assertEqual((self.home / "task-made").read_text(), "xx")       # and again: it may be gone
        self.assertIn("0012_windows_task", json.loads((self.root / "state.json").read_text())["migrations"])


class TheInstallerClearsAnAdminTask(unittest.TestCase):
    def test_install_ps1_enables_the_task_or_asks_to_remove_it(self):
        ps1 = (REPO / "setup" / "install.ps1").read_text(encoding="utf-8")
        self.assertIn('cmd /c "schtasks /Change /TN CC0AC-Weather /ENABLE >nul 2>&1"', ps1)
        self.assertNotIn("2>$null", ps1)   # stops the script under $ErrorActionPreference = "Stop"
        self.assertIn("schtasks /End /TN CC0AC-Weather & schtasks /Delete /TN CC0AC-Weather /F", ps1)
        self.assertLess(ps1.index("/ENABLE"), ps1.index('Write-Host "`n== The boot loader"'))


if __name__ == "__main__":
    unittest.main()
