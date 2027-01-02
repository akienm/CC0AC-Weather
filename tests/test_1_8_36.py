"""1.8.36 (SPEC 3.11 step 4): one home for each setting.

- The dashboard's panes, the Outdoor chart's lines and the high and low are display elements'
  properties, set in the editor alone: the setup page leads there and no longer writes them.
- A setting the setup page shows whose plugin has its own file from /things is saved into that
  file, which the station reads over the settings. Saved into the settings it changed nothing
  (measured Jan 1: setup said the hub was off, the station kept it on)."""
import http.client
import http.server
import json
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

from cc0ac import config, things, web, wizard

ROOT = Path(__file__).resolve().parent.parent


def station(tmp: Path) -> Path:
    cp = tmp / "config.ini"
    cp.write_text(f"[station]\nname = T\nfolder = {tmp / 'data'}\n[hub]\nenabled = true\n"
                  "[capture]\nenabled = false\n")
    config.save_config(cp, cp.read_text())
    return cp


class TheSetupPageLeadsToTheEditor(unittest.TestCase):
    page = (ROOT / "setup.html").read_text()

    def test_step_10_links_each_one(self):
        for unit in ("page_dashboard", "chart_outdoor", "card_outdoor"):
            with self.subTest(unit=unit):
                self.assertIn(f'href="/editor#unit={unit}"', self.page)

    def test_it_no_longer_sends_a_layout(self):
        for gone in ("layoutAnswer", "readLayout", 'id="panes"', 'id="outdoorlines"', 'id="highlow"'):
            with self.subTest(gone=gone):
                self.assertNotIn(gone, self.page)

    def test_the_station_no_longer_takes_one(self):
        with self.assertRaisesRegex(ValueError, "editor"):
            wizard.apply_setup("", {"layout": {"dashboard": ["rooms"]}})

    def test_nor_shows_one(self):
        with tempfile.TemporaryDirectory() as d:
            cfg = config.load_config(station(Path(d)))
            self.assertNotIn("layout", wizard.setup_state(cfg)["current"])

    def test_the_editor_opens_at_each_link(self):
        editor = (ROOT / "editor.html").read_text()
        self.assertIn("/^#(unit|name)=(.+)$/", editor)


class ASettingWithItsOwnFile(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.cp = station(self.dir)

    def tearDown(self):
        self.tmp.cleanup()

    def setup_saves(self, answers):
        old = config.read_text(self.cp)
        text, own = things.own_files_take(self.dir, old, wizard.apply_setup(old, answers))
        things.write_own_files(own)
        config.save_config(self.cp, text)
        return own

    def test_setup_turning_the_hub_off_reaches_its_own_file(self):
        things.save_pagelet(self.dir, "source_plugin", "acurite_access", {"enabled": "true", "port": "8080"}, {})
        self.assertEqual(config.load_config(self.cp).get("hub", "enabled"), "true")
        self.setup_saves({"hub": False})
        self.assertEqual(config.load_config(self.cp).get("hub", "enabled"), "false")
        own = (self.dir / "acurite_access.source_plugin.ini").read_text()
        self.assertIn("enabled = false", own)
        self.assertIn("port = 8080", own)          # the rest of its own file stands

    def test_even_when_the_settings_already_say_so(self):
        # Measured in the browser, Jan 1: the settings said off, the own file on; setup's
        # "off" matched the settings and was dropped, and the hub stayed on.
        config.save_config(self.cp, wizard.apply_setup(config.read_text(self.cp), {"hub": False}))
        things.save_pagelet(self.dir, "source_plugin", "acurite_access", {"enabled": "true"}, {})
        self.assertEqual(config.load_config(self.cp).get("hub", "enabled"), "true")
        self.setup_saves({"hub": False})
        self.assertEqual(config.load_config(self.cp).get("hub", "enabled"), "false")

    def test_the_settings_keep_what_they_had(self):
        things.save_pagelet(self.dir, "source_plugin", "acurite_access", {"enabled": "true"}, {})
        before = (self.dir / "source_plugin.ini").read_text()
        self.setup_saves({"hub": False})
        self.assertEqual((self.dir / "source_plugin.ini").read_text(), before)

    def test_no_own_file_no_change_there(self):
        self.assertEqual(self.setup_saves({"hub": False}), {})
        self.assertEqual(config.load_config(self.cp).get("hub", "enabled"), "false")
        self.assertEqual(list(self.dir.glob("*.source_plugin.ini")), [])

    def test_an_unchanged_setting_writes_nothing(self):
        things.save_pagelet(self.dir, "source_plugin", "acurite_access", {"enabled": "true"}, {})
        self.assertEqual(self.setup_saves({"hub": True}), {})

    def test_an_output_plugin_too(self):
        things.save_pagelet(self.dir, "output_plugin", "acurite", {"enabled": "true"}, {})
        self.setup_saves({"acurite": False})
        self.assertIn("enabled = false", (self.dir / "acurite.output_plugin.ini").read_text())
        self.assertFalse(config.load_config(self.cp).getboolean("acurite", "enabled"))


class TheSetupSaveOverTheWeb(unittest.TestCase):
    """The page's own door: POST /setup.cgi with the hub off, a /things file for the hub beside."""

    def test_it_lands_in_the_own_file(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            cp = station(d)
            things.save_pagelet(d, "source_plugin", "acurite_access", {"enabled": "true"}, {})
            (d / "data").mkdir(exist_ok=True)
            handler = web._make_web_handler(d / "data", config_path=cp, mcp=False, cfg=config.load_config(cp))
            server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
            threading.Thread(target=server.serve_forever, daemon=True).start()
            try:
                with mock.patch.object(web, "restart_soon"), mock.patch.object(web.alerts, "mark_restart"):
                    c = http.client.HTTPConnection("127.0.0.1", server.server_address[1], timeout=10)
                    c.request("POST", "/setup.cgi", json.dumps({"hub": False}),
                              {"X-CC0AC-Config": "save", "Content-Type": "application/json"})
                    r = c.getresponse()
                    body = r.read().decode()
            finally:
                server.shutdown()
                server.server_close()
            self.assertEqual(r.status, 200, body)
            self.assertIn("enabled = false", (d / "acurite_access.source_plugin.ini").read_text())
            self.assertFalse(config.load_config(cp).getboolean("hub", "enabled"))


if __name__ == "__main__":
    unittest.main()
