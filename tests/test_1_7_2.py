"""1.7.2: the setup page finds the AcuRite Access hub on the house network and points it at
this computer (and back), so a Windows or Mac station needs no router, port forward or curl.
python3 -m unittest tests/test_1_7_2.py

Born of a Reddit asker, "NOT TECH SAVVY": the install had to become grandma-grade (Akien,
2026-12-14), "detecting their radios on the network and setting the acurite hub to talk to us".
The fake hub below serves the page layout of a real one (firmware 051, read 2026-12-14),
values made up.
"""
import json
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE / "updates"))
from cc0ac import hub_point, web   # noqa: E402
import bootloader as bl   # noqa: E402

PAGE = ("<!DOCTYPE html><html><head><title>AcuRite Access </title></head><body>"
        "<form id='frmSetting' method='POST' action='config.cgi'></form>"
        "<table><tbody><tr><td># </td><td>Type</td><td>Id</td></tr>"
        "<tr><td>0</td><td>Atlas</td><td>00000123</td></tr>"
        "<tr><td>1</td><td>tower</td><td>00004567</td></tr></tbody></table>"
        "<script>$('txtVer').value = '051'; $('txtMac').value = '24C86E000001'; "
        "$('txtSer').value = '{ser}'; $('txtID').value = '{id}'; $('txtPS').value = '{ps}'; "
        "$('txtDev').value = '{dev1}'; $('txtEle').value = '{ele}';</script></body></html>")


class FakeHub:
    """A hub's page and config.cgi on 127.0.0.1. `blank_password` copies the old firmware
    trap: a POST missing a field blanks it."""

    def __init__(self):
        self.values = {"ser": hub_point.ACURITE_SERVER, "id": "KXXSOMEWHERE1", "ps": "not-a-real-pw",
                       "dev1": "00000123", "ele": "1234"}
        self.posts = []
        self.drop_ps = False
        self.is_hub = True
        hub = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                body = (PAGE.format(**hub.values) if hub.is_hub else "<html>a router</html>").encode()
                self.send_response(200)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def do_POST(self):
                form = dict(urllib.parse.parse_qsl(self.rfile.read(int(self.headers["Content-Length"])).decode(),
                                                   keep_blank_values=True))
                hub.posts.append(form)
                for k in hub.values:
                    hub.values[k] = form.get(k, "")
                if hub.drop_ps:
                    hub.values["ps"] = ""
                self.send_response(200)
                self.send_header("Content-Length", "0")
                self.end_headers()

        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    def close(self):
        self.httpd.shutdown()
        self.httpd.server_close()


class HubCase(unittest.TestCase):
    def setUp(self):
        self.hub = FakeHub()
        self.tmp = tempfile.TemporaryDirectory()
        for name, value in {"HUB_PORT": self.hub.httpd.server_port, "POLL_S": 0.05,
                            "STATE": Path(self.tmp.name) / "hub-pointed.json"}.items():
            p = mock.patch.object(hub_point, name, value)
            p.start()
            self.addCleanup(p.stop)

    def tearDown(self):
        self.hub.close()
        self.tmp.cleanup()


class ReadsTheHub(HubCase):
    def test_reads_its_page_and_never_lets_the_password_out(self):
        got = hub_point.read("127.0.0.1")
        self.assertEqual((got["hub_id"], got["server"], got["sensors"]), ("24C86E000001", hub_point.ACURITE_SERVER, 2))
        self.assertEqual(got["_form"]["ps"], "not-a-real-pw")
        self.assertNotIn("not-a-real-pw", json.dumps(hub_point.public(got)))

    def test_anything_else_on_port_80_is_not_a_hub(self):
        self.hub.is_hub = False
        self.assertIsNone(hub_point.read("127.0.0.1"))
        self.assertIsNone(hub_point.read("127.0.0.2", timeout=0.3))      # nothing there

    def test_finds_it_on_the_network(self):
        with mock.patch.object(hub_point, "_arp_hubs", return_value=["127.0.0.1"]):
            found = hub_point.find(addresses=[])
        self.assertEqual([h["hub_id"] for h in found], ["24C86E000001"])

    def test_the_name_spells_the_address(self):
        self.assertEqual(hub_point.name_for("10.0.0.99"), "10-0-0-99.sslip.io")
        self.assertEqual(hub_point.address_in("10-0-0-99.sslip.io"), "10.0.0.99")
        self.assertIsNone(hub_point.address_in(hub_point.ACURITE_SERVER))


class PointsTheHub(HubCase):
    def test_points_it_here_keeping_its_weather_underground_settings(self):
        with mock.patch.object(hub_point, "facing", return_value="10.0.0.99"), \
             mock.patch.object(hub_point, "resolves_to", return_value=True):
            done = hub_point.point_here("127.0.0.1")
        self.assertTrue(done["ok"], done)
        self.assertEqual(self.hub.values["ser"], "10-0-0-99.sslip.io")
        self.assertEqual(set(self.hub.posts[0]), {"ser", "id", "ps", "dev1", "ele"})   # all five, or it blanks them
        self.assertEqual(self.hub.values["ps"], "not-a-real-pw")
        self.assertEqual(hub_point.pointed_names(), {"10-0-0-99.sslip.io"})
        self.assertNotIn("not-a-real-pw", hub_point.STATE.read_text())

    def test_and_back_to_acurite(self):
        self.hub.values["ser"] = "10-0-0-99.sslip.io"
        hub_point._save({"24C86E000001": {"name": "10-0-0-99.sslip.io", "ip": "127.0.0.1"}})
        self.assertTrue(hub_point.point_back("127.0.0.1")["ok"])
        self.assertEqual(self.hub.values["ser"], hub_point.ACURITE_SERVER)
        self.assertEqual(hub_point.pointed_names(), set())

    def test_a_router_that_refuses_the_name_is_said_and_the_hub_left_alone(self):
        with mock.patch.object(hub_point, "facing", return_value="10.0.0.99"), \
             mock.patch.object(hub_point, "resolves_to", return_value=False):
            done = hub_point.point_here("127.0.0.1")
        self.assertFalse(done["ok"])
        self.assertIn("rebinding", done["why"])
        self.assertEqual(self.hub.posts, [])

    def test_a_hub_that_lost_a_setting_is_said(self):
        self.hub.drop_ps = True
        done = hub_point.point("127.0.0.1", "10-0-0-99.sslip.io")
        self.assertFalse(done["ok"])
        self.assertIn("password", done["why"])
        self.assertNotIn("not-a-real-pw", done["why"])


class KeepsItPointed(HubCase):
    def test_a_new_address_re_points_it(self):
        self.hub.values["ser"] = "10-0-0-99.sslip.io"
        hub_point._save({"24C86E000001": {"name": "10-0-0-99.sslip.io", "ip": "127.0.0.1"}})
        with mock.patch.object(hub_point, "facing", return_value="10.0.0.150"):
            said = hub_point.keep_pointed()
        self.assertEqual(self.hub.values["ser"], "10-0-0-150.sslip.io")
        self.assertIn("re-pointed", said[0])
        self.assertEqual(hub_point.pointed_names(), {"10-0-0-150.sslip.io"})

    def test_a_hub_pointed_elsewhere_since_is_let_go(self):
        hub_point._save({"24C86E000001": {"name": "10-0-0-99.sslip.io", "ip": "127.0.0.1"}})
        with mock.patch.object(hub_point, "facing", return_value="10.0.0.150"):
            hub_point.keep_pointed()
        self.assertEqual(self.hub.values["ser"], hub_point.ACURITE_SERVER)
        self.assertEqual(self.hub.posts, [])
        self.assertEqual(hub_point.pointed_names(), set())

    def test_the_same_address_changes_nothing(self):
        self.hub.values["ser"] = "10-0-0-99.sslip.io"
        hub_point._save({"24C86E000001": {"name": "10-0-0-99.sslip.io", "ip": "127.0.0.1"}})
        with mock.patch.object(hub_point, "facing", return_value="10.0.0.99"):
            self.assertEqual(hub_point.keep_pointed(), [])
        self.assertEqual(self.hub.posts, [])


class TheSetupPage(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        config = Path(self.tmp.name) / "config.ini"
        config.write_text("[device]\n")
        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0),
                                         web._make_web_handler(Path(self.tmp.name), config_path=config))
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        self.base = f"http://127.0.0.1:{self.httpd.server_port}"

    def tearDown(self):
        self.httpd.shutdown()
        self.httpd.server_close()
        self.tmp.cleanup()

    def post(self, body, header=True):
        headers = {"Content-Type": "application/json", **({"X-CC0AC-Config": "save"} if header else {})}
        req = urllib.request.Request(self.base + "/hub.cgi", data=json.dumps(body).encode(), headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=10) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, None

    def test_lists_the_hubs_without_their_passwords(self):
        hub = {"ip": "10.0.0.50", "hub_id": "24C86E000001", "server": hub_point.ACURITE_SERVER,
               "sensors": 2, "firmware": "051", "_form": {"ps": "not-a-real-pw"}}
        with mock.patch.object(hub_point, "find", return_value=[hub]):
            with urllib.request.urlopen(self.base + "/hubs.json", timeout=10) as r:
                text = r.read().decode()
        self.assertNotIn("not-a-real-pw", text)
        self.assertEqual(json.loads(text)["hubs"][0]["here"], False)

    def test_points_only_with_the_pages_own_header_and_a_house_address(self):
        with mock.patch.object(hub_point, "point_here", return_value={"ok": True, "hub": {}}) as here:
            self.assertEqual(self.post({"ip": "10.0.0.50", "to": "here"}, header=False)[0], 403)
            self.assertEqual(self.post({"ip": "8.8.8.8", "to": "here"})[0], 400)
            self.assertEqual(self.post({"ip": "10.0.0.50", "to": "elsewhere"})[0], 400)
            self.assertEqual(self.post({"ip": "10.0.0.50", "to": "here"}), (200, {"ok": True, "hub": {}}))
        here.assert_called_once_with("10.0.0.50")

    def test_the_page_has_the_button(self):
        page = (HERE / "setup.html").read_text()
        for bit in ('id="findhubs"', "hubs.json", "hub.cgi", "Your hub is talking to us", "Undo"):
            self.assertIn(bit, page)


class TheInstaller(unittest.TestCase):
    def test_adds_the_firewall_rule_and_opens_the_setup_page(self):
        ps1 = (HERE / "setup" / "install.ps1").read_text()
        self.assertIn("New-NetFirewallRule", ps1)
        self.assertIn("-LocalPort 443,12345 -RemoteAddress LocalSubnet", ps1)
        self.assertIn("-Verb RunAs", ps1)
        self.assertIn('Start-Process "http://localhost:12345/setup"', ps1)


class WindowsTextIsUtf8(unittest.TestCase):
    """A fresh Windows install died reading config.ini.example (its icons) in cp1252."""

    def test_on_windows_the_boot_loader_runs_itself_again_in_utf8_mode(self):
        flags = mock.Mock(utf8_mode=0)
        with mock.patch.object(bl.sys, "platform", "win32"), mock.patch.object(bl.sys, "flags", flags), \
             mock.patch.object(bl.subprocess, "call", return_value=7) as call, \
             mock.patch.dict(bl.os.environ, {}, clear=False):
            self.assertEqual(bl.utf8_mode(), 7)
            self.assertEqual(bl.os.environ["PYTHONUTF8"], "1")     # the station it starts inherits it
        self.assertEqual(call.call_args[0][0][1:3], ["-X", "utf8"])

    def test_already_utf8_or_not_windows_carries_on(self):
        with mock.patch.object(bl.sys, "platform", "win32"), mock.patch.object(bl.sys, "flags", mock.Mock(utf8_mode=1)):
            self.assertIsNone(bl.utf8_mode())
        with mock.patch.object(bl.sys, "platform", "linux"):
            self.assertIsNone(bl.utf8_mode())

    def test_the_example_settings_are_not_cp1252(self):
        # Why the fix is needed at all; if this ever fails, the reason has gone, not the fix.
        with self.assertRaises(UnicodeDecodeError):
            (HERE / "config.ini.example").read_bytes().decode("cp1252")


if __name__ == "__main__":
    unittest.main()
