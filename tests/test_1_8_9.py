"""1.8.9: the editor, step 3 (SPEC 3.10): slots. An element's children are its slots, changed in
/editor by dragging or from a list: moved, taken out, or put in. A database name put in a slot
becomes an element the station makes itself, made like its neighbours; one nothing shows any
more is gone. The save holds the shape together: a slot names an element that exists, and
nothing ends up inside itself."""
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
MAP = display.load()
CAME, FILES = MAP["units"], MAP["files"]
CARD = CAME["outdoor_card"]["children"].split()
UV = {"kind": "row", "label": "UV", "value": ".uv_index"}


def save(asked, text="", own=None):
    return wizard.elements_values(text, asked, CAME, own or {}, files=FILES)


def units_of(text):
    with TemporaryDirectory() as tmp:
        path = Path(tmp) / "config.ini"
        path.write_text(text)
        return display.load(cfg=config.load_config(path))["units"]


class Slots(unittest.TestCase):
    def test_a_new_element_in_a_slot(self):
        text = save({"row.uv_index": UV, "outdoor_card": {"children": " ".join(CARD + ["row.uv_index"])}})
        units = units_of(text)
        self.assertEqual(units["row.uv_index"], UV)
        self.assertEqual(units["outdoor_card"]["children"].split()[-1], "row.uv_index")

    def test_moved_and_taken_out(self):
        moved = [CARD[1], CARD[0]] + CARD[3:]
        units = units_of(save({"outdoor_card": {"children": " ".join(moved)}}))
        self.assertEqual(units["outdoor_card"]["children"].split(), moved)

    def test_back_to_how_they_came_however_spaced(self):
        # The shipped file puts its children on many lines; the same names in order are no change.
        self.assertNotIn("display.outdoor_card", save({"outdoor_card": {"children": "  ".join(CARD)}}))

    def test_a_slot_names_an_element_that_exists(self):
        with self.assertRaisesRegex(ValueError, "row.nosuch, which isn't a display element"):
            save({"outdoor_card": {"children": "row.wind row.nosuch"}})

    def test_nothing_inside_itself(self):
        with self.assertRaisesRegex(ValueError, "inside itself"):
            save({"outdoor_card": {"children": "row.wind outdoor_card"}})
        with self.assertRaisesRegex(ValueError, "inside itself"):
            save({"box.a": {"kind": "group", "children": "box.b"}, "box.b": {"kind": "group", "children": "box.a"}})

    def test_a_new_element_needs_its_kind(self):
        with self.assertRaisesRegex(ValueError, "needs its kind"):
            save({"row.uv_index": {"label": "UV"}})

    def test_what_a_shipped_element_is_stays(self):
        with self.assertRaisesRegex(ValueError, "kind can't be changed"):
            save({"outdoor_card": {"kind": "row"}})
        self.assertNotIn("display.outdoor_card", save({"outdoor_card": {"kind": "card"}}))

    def test_a_made_element_goes_when_nothing_shows_it(self):
        text = save({"row.uv_index": UV, "outdoor_card": {"children": " ".join(CARD + ["row.uv_index"])}})
        own = display.editing(cfg=_cfg(text))["own"]
        with self.assertRaisesRegex(ValueError, "can't go while outdoor_card still shows it"):
            save({"row.uv_index": {k: None for k in UV}}, text, own)
        gone = save({"row.uv_index": {k: None for k in UV}, "outdoor_card": {"children": None}}, text, own)
        self.assertNotIn("row.uv_index", gone)
        self.assertNotIn("display.outdoor_card", gone)

    def test_a_made_element_is_changed_again_later(self):
        text = save({"row.uv_index": UV, "outdoor_card": {"children": " ".join(CARD + ["row.uv_index"])}})
        own = display.editing(cfg=_cfg(text))["own"]
        self.assertEqual(units_of(save({"row.uv_index": {"label": "UV now"}}, text, own))["row.uv_index"]["label"], "UV now")

    def test_it_draws(self):
        text = save({"row.uv_index": {"kind": "row", "label": "UV here", "value": "database.atlas.uv"},
                     "outdoor_card": {"children": "row.uv_index row.wind"}})
        out = render.render({**MAP, "units": units_of(text), "values": {"database.atlas.uv": 3, "database.sensors.outdoor.count": 1,
                             "database.sensors.outdoor.0": "atlas"}, "root": "outdoor_card", "surface": "dashboard", "now": 0})
        self.assertIn("UV here", out["html"])


def _cfg(text):
    tmp = TemporaryDirectory()
    path = Path(tmp.name) / "config.ini"
    path.write_text(text)
    cfg = config.load_config(path)
    tmp.cleanup()
    return cfg


class TheDoor(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.config = self.dir / "config.ini"
        self.config.write_text("[station]\nname = Home\n\n[web]\nenabled = true\n")
        handler = web._make_web_handler(self.dir, config_path=self.config, mcp=False, cfg=config.load_config(self.config))
        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

    def post(self, units):
        req = urllib.request.Request(f"http://127.0.0.1:{self.server.server_port}/editor.cgi", method="POST",
                                     data=json.dumps({"units": units}).encode(),
                                     headers={"Host": "localhost", "X-CC0AC-Config": "save"})
        with mock.patch.object(web, "restart_soon"), mock.patch.object(web.alerts, "mark_restart"):
            try:
                with urllib.request.urlopen(req, timeout=10) as r:
                    return r.status, r.read().decode()
            except urllib.error.HTTPError as e:
                return e.code, e.read().decode()

    def test_made_then_changed_then_gone_through_the_door(self):
        self.assertEqual(self.post({"row.uv_index": UV, "outdoor_card": {"children": " ".join(CARD + ["row.uv_index"])}})[0], 200)
        self.assertEqual(self.post({"row.uv_index": {"label": "UV now"}})[0], 200)   # known now: the station's own
        self.assertEqual(config.load_config(self.config).get("display.row.uv_index", "label"), "UV now")
        status, said = self.post({"row.uv_index": {"kind": None, "label": None, "value": None}})
        self.assertEqual(status, 400)
        self.assertIn("still shows it", said)
        self.assertEqual(self.post({"row.uv_index": {"kind": None, "label": None, "value": None},
                                    "outdoor_card": {"children": None}})[0], 200)
        self.assertFalse(config.load_config(self.config).has_section("display.row.uv_index"))


class TheEditor(unittest.TestCase):
    page = (HERE / "editor.html").read_text()

    def test_names_and_slotted_elements_drag(self):
        self.assertIn('data-name="${esc(n)}" title="${esc(n)}" draggable="true"', self.page)
        self.assertIn('data-parent="${esc(parent)}" draggable="true"', self.page)
        for event in ("dragstart", "dragover", "drop"):
            self.assertIn(f"addEventListener('{event}'", self.page)

    def test_slots_without_dragging(self):
        for hook in ('data-up="', 'data-down="', 'data-out="', 'id="put-name"', 'id="take-out"'):
            self.assertIn(hook, self.page)

    def test_a_new_element_is_made_like_its_neighbours(self):
        self.assertIn("function neighbours(container)", self.page)
        self.assertIn("const nb = neighbours(container)", self.page)

    def test_a_made_element_nothing_shows_goes(self):
        self.assertIn("function tidy()", self.page)
        self.assertIn("  tidy();\n", self.page)


if __name__ == "__main__":
    unittest.main()
