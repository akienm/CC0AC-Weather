"""1.7.6: the setup page installs the radio software on a Pi or Debian (Akien 2026-12-15:
"we need to do that for them on the linux side ... part of 'hide all the guts'"). The page
asks the boot loader, which runs as root, so nobody is asked for sudo."""
import json
import sys
import tempfile
import threading
import types
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE / "updates"))
from cc0ac import release, web, wizard   # noqa: E402
import bootloader as bl   # noqa: E402


class TheButton(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        config = Path(self.tmp.name) / "config.ini"
        config.write_text("[device]\n")
        self.ask = Path(self.tmp.name) / "update-now"
        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0),
                                         web._make_web_handler(Path(self.tmp.name), config_path=config))
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        self.url = f"http://127.0.0.1:{self.httpd.server_port}/radio.cgi"

    def tearDown(self):
        self.httpd.shutdown()
        self.httpd.server_close()
        self.tmp.cleanup()

    def post(self, header=True):
        req = urllib.request.Request(self.url, data=b"", method="POST",
                                     headers={"X-CC0AC-Config": "save"} if header else {})
        try:
            with urllib.request.urlopen(req, timeout=10) as r:
                return r.status
        except urllib.error.HTTPError as e:
            return e.code

    def test_asks_the_boot_loader_for_the_radio(self):
        with mock.patch.object(wizard, "radio_can_install", return_value=True), \
             mock.patch.object(release, "ASK_FILE", self.ask), \
             mock.patch.object(release.ask, "__defaults__", ("all", self.ask)):
            self.assertEqual(self.post(header=False), 403)
            self.assertFalse(self.ask.exists())
            self.assertEqual(self.post(), 200)
        self.assertEqual(self.ask.read_text(), "radio")

    def test_says_no_where_it_cant(self):
        with mock.patch.object(wizard, "radio_can_install", return_value=False):
            self.assertEqual(self.post(), 409)
        self.assertFalse(self.ask.exists())

    def test_only_linux_under_the_boot_loader_can(self):
        with mock.patch.object(release, "boot_loader_running", return_value=True):
            with mock.patch.object(wizard.sys, "platform", "linux"):
                self.assertTrue(wizard.radio_can_install())
            with mock.patch.object(wizard.sys, "platform", "win32"):
                self.assertFalse(wizard.radio_can_install())
        with mock.patch.object(release, "boot_loader_running", return_value=False), \
             mock.patch.object(wizard.sys, "platform", "linux"):
            self.assertFalse(wizard.radio_can_install())

    def test_the_page_has_the_button_and_no_apt_line_on_windows(self):
        page = (HERE / "setup.html").read_text(encoding="utf-8")
        for bit in ('id="radioinstall"', "radio.cgi", 'radio.system === "windows"', "brew install rtl_433"):
            self.assertIn(bit, page)


class TheBootLoader(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        home = self.root / "home"
        (home / ".cc0ac-weather").mkdir(parents=True)
        self.asked = home / ".cc0ac-weather" / bl.ASKED
        self.boot = types.SimpleNamespace(root=self.root, settings={"home": str(home)}, platform="pi",
                                          lock=threading.Lock(), version_dir=lambda: self.root / "v",
                                          ctx=lambda v, image=False: "ctx")

    def tearDown(self):
        self.tmp.cleanup()

    def test_takes_a_radio_request_from_the_station(self):
        self.asked.write_text("radio")
        self.assertEqual(bl.asked_by_hand(self.boot), "radio")
        self.assertFalse(self.asked.exists())

    def test_runs_the_radio_step_and_restarts_the_station(self):
        step = mock.Mock()
        station = mock.Mock()
        with mock.patch.object(bl, "steps", return_value=[Path("0006_hub_on.py"), Path("0007_radio.py")]), \
             mock.patch.object(bl, "_load", return_value=step) as load, \
             mock.patch.object(bl.shutil, "which", return_value="/usr/bin/rtl_433"):
            self.assertEqual(bl.install_radio(self.boot, station), "installed")
        load.assert_called_once_with(Path("0007_radio.py"))
        step.apply.assert_called_once_with("ctx")
        station.stop.assert_called_once()

    def test_does_nothing_on_windows(self):
        self.boot.platform = "windows"
        with mock.patch.object(bl, "_load") as load:
            self.assertIn("nothing done", bl.install_radio(self.boot, None))
        load.assert_not_called()


if __name__ == "__main__":
    unittest.main()
