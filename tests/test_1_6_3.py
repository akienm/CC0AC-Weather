"""1.6.3: a station that isn't running is started, and says so (issue #7)."""
import configparser
import importlib.util
import os
import socket
import sys
import tempfile
import time
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "updates"))
import bootloader as bl   # noqa: E402

spec = importlib.util.spec_from_file_location("windows_task", REPO / "updates/migrations/0012_windows_task.py")
wt = importlib.util.module_from_spec(spec)
spec.loader.exec_module(wt)
NS = {"t": "http://schemas.microsoft.com/windows/2004/02/mit/task"}


class FakeBoot:
    def __init__(self, root: Path, platform="windows", port="12345"):
        self.root, self.platform = root, platform
        c = configparser.ConfigParser()
        c["web"] = {"port": port}
        self._cfg = c

    def cfg(self):
        return self._cfg


class Starting(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_a_running_boot_loader_is_left_alone(self):
        (self.root / bl.ALIVE).write_text("1")
        with mock.patch.object(bl.subprocess, "run") as run:
            self.assertEqual(bl.start_service(FakeBoot(self.root)), "The boot loader is running.")
        run.assert_not_called()

    def test_a_stopped_one_is_started_through_its_task(self):
        def started(cmd, **_):
            (self.root / bl.ALIVE).write_text("2")   # what the boot loader's `run` does
            return SimpleNamespace(returncode=0, stdout="SUCCESS", stderr="")
        with mock.patch.object(bl.subprocess, "run", side_effect=started) as run:
            self.assertEqual(bl.start_service(FakeBoot(self.root), wait_s=5), "Started the station.")
        self.assertEqual(run.call_args[0][0], ["schtasks", "/Run", "/TN", "CC0AC-Weather"])

    def test_a_stale_alive_file_is_not_running(self):
        alive = self.root / bl.ALIVE
        alive.write_text("1")
        old = time.time() - 3 * 86400   # the boot loader stopped 3 days ago
        os.utime(alive, (old, old))
        self.assertFalse(bl.loader_running(FakeBoot(self.root)))
        self.assertIn("running: NO", bl.running_line(FakeBoot(self.root)))
        self.assertIn("schtasks /Run /TN CC0AC-Weather", bl.running_line(FakeBoot(self.root)))

    def test_it_says_so_when_nothing_answers(self):
        with mock.patch.object(bl.subprocess, "run", return_value=SimpleNamespace(returncode=0, stdout="", stderr="")):
            said = bl.start_service(FakeBoot(self.root), wait_s=1)
        self.assertIn("no boot loader answered", said)
        with mock.patch.object(bl.subprocess, "run",
                               return_value=SimpleNamespace(returncode=1, stdout="", stderr="ERROR: no such task")):
            self.assertIn("ERROR: no such task", bl.start_service(FakeBoot(self.root), wait_s=1))

    def test_status_says_whether_the_web_server_answers(self):
        (self.root / bl.ALIVE).write_text("1")
        s = socket.socket()
        s.bind(("127.0.0.1", 0))
        s.listen()
        port = str(s.getsockname()[1])
        try:
            self.assertIn(f"web server answering on port(s) {port}", bl.running_line(FakeBoot(self.root, port=port)))
        finally:
            s.close()
        self.assertIn("web server NOT answering", bl.running_line(FakeBoot(self.root, port=port)))


class WindowsTask(unittest.TestCase):
    def test_the_task_has_none_of_task_schedulers_laptop_defaults(self):
        root = ET.fromstring(wt.task_xml(r"D:\Python\pythonw.exe", r'"C:\x & y\bootloader.py" run', "S-1-5-21-1"))
        st = root.find("t:Settings", NS)
        self.assertEqual(st.find("t:DisallowStartIfOnBatteries", NS).text, "false")
        self.assertEqual(st.find("t:StopIfGoingOnBatteries", NS).text, "false")
        self.assertEqual(st.find("t:ExecutionTimeLimit", NS).text, "PT0S")   # never ended (the default is 72 h)
        self.assertIsNotNone(st.find("t:RestartOnFailure", NS))
        self.assertEqual(root.find("t:Triggers/t:LogonTrigger/t:UserId", NS).text, "S-1-5-21-1")
        ex = root.find("t:Actions/t:Exec", NS)
        self.assertEqual(ex.find("t:Arguments", NS).text, r'"C:\x & y\bootloader.py" run')

    def test_it_replaces_the_task_and_starts_it(self):
        calls = []
        with tempfile.TemporaryDirectory() as tmp:
            py = Path(tmp) / "python.exe"
            py.write_text("")

            def run(cmd, **_):
                if "/XML" in cmd:
                    text = Path(cmd[cmd.index("/XML") + 1]).read_bytes().decode("utf-16")
                    ET.fromstring(text.split("?>", 1)[1])
                calls.append(cmd)
                return SimpleNamespace(returncode=0)
            ctx = SimpleNamespace(bootloader_cmd=[str(py), r"C:\root\bootloader.py", "run"], image=False, run=run)
            with mock.patch.object(wt.subprocess, "run", side_effect=run), \
                    mock.patch.object(wt, "user", return_value="S-1-5-21-1"):
                wt.apply(ctx)
        self.assertEqual(calls[0][:5], ["schtasks", "/Create", "/F", "/TN", "CC0AC-Weather"])
        self.assertEqual(calls[1], ["schtasks", "/Run", "/TN", "CC0AC-Weather"])
        self.assertEqual(wt.PLATFORMS, ("windows",))


if __name__ == "__main__":
    unittest.main()
