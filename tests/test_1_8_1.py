"""1.8.1: a first Windows install made its start-up task with `schtasks /SC ONLOGON`, which
Windows refuses outside an administrator window ("Access is denied", issue #9). It now makes
0012's task, tied to this user's own sign-in."""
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


class AFirstInstallNeedsNoAdministrator(unittest.TestCase):
    def test_the_task_is_this_users_own_sign_in_from_a_task_file(self):
        ran = []
        ctx = types.SimpleNamespace(bootloader_cmd=["python.exe", "b.py"], image=True,
                                    run=lambda cmd, **kw: ran.append(cmd))
        with mock.patch("subprocess.run"):
            load("0002_service").scheduled_task(ctx)
        self.assertEqual(ran[0][:6], ["schtasks", "/Create", "/F", "/TN", "CC0AC-Weather", "/XML"])
        self.assertFalse(any("/SC" in cmd or "ONLOGON" in cmd for cmd in ran))


class AStartUpTaskTheUserCantSeeIsReplaced(unittest.TestCase):
    """Measured on Windows 11 as a standard user (2026-12-28): another account's task answers
    0x80070005, a missing one 0x80070002, and schtasks' text for both is in the system's language."""

    def test_the_installer_tells_hidden_from_none_by_code(self):
        ps = (REPO / "setup/install.ps1").read_text()
        self.assertIn('if ($code -eq -2147024891) { return "hidden" }', ps)
        self.assertEqual(-2147024891 & 0xFFFFFFFF, 0x80070005)
        self.assertIn('$replace = $taskState -eq "hidden"', ps)
        block = ps[ps.index("if ($replace) {"):]
        self.assertIn("schtasks /Delete /TN CC0AC-Weather /F", block[:1200])


if __name__ == "__main__":
    unittest.main()
