"""1.8.8: the editor, step 2 (SPEC 3.10): an element's properties, changed in /editor with a live
preview, saved into its [display.<unit>] section. A value back to how the element came takes the
station's own setting away. And the renderer says what it used to pass over: an {{if}} left open,
an {{end}} or {{else}} with no {{if}}, a format that doesn't exist."""
import configparser
import http.server
import json
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import mock

from cc0ac import config, display, render, web, wizard

HERE = Path(__file__).resolve().parent.parent
CAME = display.load()["units"]


class Saving(unittest.TestCase):
    def test_a_property_goes_into_its_elements_section(self):
        text = wizard.element_values("[station]\nname = Home\n", "widget.name", {"text": "Hi {{=.display_name}}"}, CAME)
        cp = configparser.ConfigParser(interpolation=None)
        cp.read_string(text)
        self.assertEqual(cp.get("display.widget.name", "text"), "Hi {{=.display_name}}")
        self.assertEqual(cp.get("station", "name"), "Home")

    def test_back_to_how_it_came_takes_the_setting_away(self):
        text = wizard.element_values("[station]\nname = Home\n", "outdoor_card", {"high_low": "true"}, CAME)
        self.assertIn("[display.outdoor_card]", text)
        for back in ("false", None):     # the value it came with, or null
            with self.subTest(back=back):
                again = wizard.element_values(text, "outdoor_card", {"high_low": back}, CAME)
                self.assertNotIn("display.outdoor_card", again)
                self.assertIn("name = Home", again)

    def test_the_older_home_of_a_setting_goes_too(self):
        text = wizard.element_values("[layout]\nhigh_low = true\n", "outdoor_card", {"high_low": "false"}, CAME)
        cp = configparser.ConfigParser(interpolation=None)
        cp.read_string(text)
        self.assertFalse(cp.has_option("layout", "high_low"))

    def test_refusals(self):
        for unit, props in (("no_such_unit", {"title": "x"}), ("outdoor_card", {"kind": "row"}),
                            ("outdoor_card", {"children": "row.wind"}), ("outdoor_card", {"Title": "x"}),
                            ("outdoor_card", {"title": "a\nb"}), ("outdoor_card", {"title": "x" * 5000}),
                            ("outdoor_card", {}), ("outdoor_card", {"title": 3})):
            with self.subTest(unit=unit, props=props):
                with self.assertRaises(ValueError):
                    wizard.element_values("", unit, props, CAME)

    def test_saved_it_is_drawn(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "config.ini"
            path.write_text("[station]\nname = Home\n")
            config.save_config(path, wizard.element_values(config.read_text(path), "widget.name", {"text": "Hi"}, CAME))
            cfg = config.load_config(path)
            self.assertEqual(display.load(cfg=cfg)["units"]["widget.name"]["text"], "Hi")
            self.assertEqual(display.editing(cfg=cfg)["own"], {"widget.name": {"text": "Hi"}})
            self.assertNotEqual(display.editing(cfg=cfg)["came"]["widget.name"].get("text"), "Hi")


class ThePreview(unittest.TestCase):
    def test_the_renderer_takes_the_editors_properties_inside_the_editor_only(self):
        js = (HERE / "render.js").read_text()
        self.assertIn("window.parent !== window && window.parent.CC0AC_PREVIEW", js)
        self.assertIn("units = previewed(input.units", js)
        self.assertIn("catch (e) { return units; }", js)   # framed by another site: drawn as saved

    def test_display_js_stays_data(self):
        js = display.display_js().decode()
        self.assertNotIn("CC0AC_PREVIEW", js)
        json.loads(js[js.index("=") + 1:].strip().rstrip(";"))

    def test_the_editor_saves_through_the_door(self):
        page = (HERE / "editor.html").read_text()
        self.assertIn("'/editor.cgi'", page)
        self.assertIn("'X-CC0AC-Config': 'save'", page)
        self.assertIn("fetch('/editor.json')", page)
        self.assertIn("window.CC0AC_PREVIEW", page)


class TheDoor(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.config = self.dir / "config.ini"
        self.config.write_text("[station]\nname = Home\n\n[web]\nenabled = true\n")
        cfg = config.load_config(self.config)
        handler = web._make_web_handler(self.dir, config_path=self.config, mcp=False, cfg=cfg)
        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

    def ask(self, path, body=None, host="localhost", header=True):
        headers = {"Host": host}
        if header:
            headers["X-CC0AC-Config"] = "save"
        req = urllib.request.Request(f"http://127.0.0.1:{self.server.server_port}{path}", headers=headers,
                                     data=None if body is None else json.dumps(body).encode(),
                                     method="GET" if body is None else "POST")
        try:
            with urllib.request.urlopen(req, timeout=10) as r:
                return r.status, r.read().decode()
        except urllib.error.HTTPError as e:
            return e.code, e.read().decode()

    def test_editor_json_at_home_only(self):
        status, body = self.ask("/editor.json")
        self.assertEqual(status, 200)
        self.assertIn("widget.name", json.loads(body)["came"])
        self.assertEqual(self.ask("/editor.json", host="weather.example.com")[0], 404)

    def test_a_save_restarts_once_with_every_element(self):
        with mock.patch.object(web, "restart_soon") as restart, mock.patch.object(web.alerts, "mark_restart"):
            status, _ = self.ask("/editor.cgi", {"units": {"widget.name": {"text": "Hi"},
                                                           "outdoor_card": {"high_low": "true"}}})
        self.assertEqual(status, 200)
        restart.assert_called_once()
        cfg = config.load_config(self.config)
        self.assertEqual(cfg.get("display.widget.name", "text"), "Hi")
        self.assertEqual(cfg.get("display.outdoor_card", "high_low"), "true")

    def test_refused_saves_change_nothing(self):
        before = config.read_text(self.config)
        with mock.patch.object(web, "restart_soon") as restart, mock.patch.object(web.alerts, "mark_restart"):
            self.assertEqual(self.ask("/editor.cgi", {"units": {"no_such": {"title": "x"}}})[0], 400)
            self.assertEqual(self.ask("/editor.cgi", {"units": {"widget.name": {"kind": "x"}}})[0], 400)
            self.assertEqual(self.ask("/editor.cgi", {"unit": "widget.name"})[0], 400)
            self.assertEqual(self.ask("/editor.cgi", {"units": {"widget.name": {"text": "x"}}}, header=False)[0], 403)
            self.assertEqual(self.ask("/editor.cgi", {"units": {"widget.name": {"text": "x"}}},
                                      host="weather.example.com")[0], 404)
        restart.assert_not_called()
        self.assertEqual(config.read_text(self.config), before)


class LoudTemplates(unittest.TestCase):
    def errors(self, text):
        return render.render({"files": {"t": text}, "units": {"t": {"kind": "line"}}, "root": "t",
                              "surface": "widget", "values": {"database.a": 1}, "now": 0})["errors"]

    def test_an_if_left_open_is_said_whichever_way_it_goes(self):
        self.assertEqual(self.errors("x {{if database.nope}}y"), ["an {{if database.nope}} has no {{end}}"])
        self.assertEqual(self.errors("x {{if database.a}}y"), ["an {{if database.a}} has no {{end}}"])

    def test_an_end_or_else_with_no_if(self):
        self.assertEqual(self.errors("{{if database.a}}x{{end}}{{end}}"), ["an {{end}} with no {{if}} before it"])
        self.assertEqual(self.errors("{{else}}"), ["an {{else}} with no {{if}} before it"])

    def test_a_format_that_doesnt_exist(self):
        self.assertEqual(self.errors("{{=database.a|nosuch}}"), ["no format named nosuch"])
        self.assertEqual(self.errors("{{database.a|nosuch:1}}"), ["no format named nosuch"])
        self.assertEqual(self.errors("{{=database.a|number:temperature:0}}"), [])

    def test_every_shipped_filelet_still_draws_cleanly(self):
        m = display.load()
        for root in [u for u in m["units"] if u.startswith(("top_", "pane_", "status_"))] + ["widget"]:
            with self.subTest(root=root):
                out = render.render({**m, "values": {}, "root": root, "now": 0, "cells": root == "widget",
                                     "prefix": "database.atlas" if root == "widget" else None,
                                     "surface": "status" if root.startswith("status_") else "dashboard"})
                self.assertEqual(out["errors"], [])


if __name__ == "__main__":
    unittest.main()
