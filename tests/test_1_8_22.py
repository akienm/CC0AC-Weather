"""1.8.22: the editor wrapped up (SPEC 3.10). The dashboard's panes are its slots, set in the
editor like any element's: moved, taken off, put back. A new pane is made there (a group,
pane_<name>), a new card in a pane made there (a card), and database names dragged into the
card become its rows. The dashboard draws a made pane like its own, and the setup page keeps
it in its list. The save holds the shape: the dashboard lists only panes that exist, and a
pane can't go while the dashboard still lists it."""
import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from cc0ac import config, display, render, wizard

HERE = Path(__file__).resolve().parent.parent
MAP = display.load()
CAME, FILES = MAP["units"], MAP["files"]
PANES = CAME["page_dashboard"]["panes"].split()
GARDEN = {"pane_garden": {"kind": "group", "title": "Garden", "children": "card_soil"},
          "card_soil": {"kind": "card", "title": "Soil", "children": "row.soil_temp"},
          "row.soil_temp": {"kind": "row", "label": "Soil temp", "value": "database.atlas.temperature", "format": "degrees"}}
VALUES = {"database.atlas.temperature": 47.3, "database.sensors.outdoor.count": 1, "database.sensors.outdoor.0": "atlas"}


def save(asked, text="", own=None):
    return wizard.elements_values(text, asked, CAME, own or {}, files=FILES)


def cfg_of(text):
    with TemporaryDirectory() as tmp:
        path = Path(tmp) / "config.ini"
        path.write_text(text)
        return config.load_config(path)


def units_of(text):
    return display.load(cfg=cfg_of(text))["units"]


def with_garden():
    return save({**GARDEN, "page_dashboard": {"panes": " ".join(PANES + ["garden"])}})


class PanesAreSlots(unittest.TestCase):
    def test_moved_and_taken_off(self):
        moved = [PANES[1], PANES[0]] + PANES[3:]
        self.assertEqual(units_of(save({"page_dashboard": {"panes": " ".join(moved)}}))["page_dashboard"]["panes"].split(), moved)

    def test_the_dashboard_lists_only_panes(self):
        with self.assertRaisesRegex(ValueError, "lists nosuch, which isn't a pane"):
            save({"page_dashboard": {"panes": "outdoor nosuch"}})

    def test_a_pane_cant_go_while_the_dashboard_lists_it(self):
        text = with_garden()
        own = display.editing(cfg=cfg_of(text))["own"]
        with self.assertRaisesRegex(ValueError, "pane_garden can't go while page_dashboard still shows it"):
            save({"pane_garden": {k: None for k in GARDEN["pane_garden"]}}, text, own)
        gone = save({"pane_garden": {k: None for k in GARDEN["pane_garden"]},
                     "card_soil": {k: None for k in GARDEN["card_soil"]},
                     "row.soil_temp": {k: None for k in GARDEN["row.soil_temp"]},
                     "page_dashboard": {"panes": None}}, text, own)
        self.assertNotIn("garden", gone)
        self.assertNotIn("soil", gone)


class MadeHere(unittest.TestCase):
    def test_saved_as_the_stations_own(self):
        units = units_of(with_garden())
        for u, props in GARDEN.items():
            self.assertEqual(units[u], props)
        self.assertEqual(units["page_dashboard"]["panes"].split()[-1], "garden")

    def test_the_pane_draws_its_card_and_rows(self):
        out = render.render({**MAP, "units": units_of(with_garden()), "values": VALUES, "root": "pane_garden",
                             "surface": "dashboard", "now": 0})
        self.assertEqual(out["errors"], [])
        html = out["html"]
        self.assertIn('<div class="card outdoor">', html)
        self.assertIn("<span>Soil</span>", html)
        self.assertIn("Soil temp", html)
        self.assertIn("47", html)

    def test_kinds_draw_only_what_has_no_filelet(self):
        # Every shipped group and card has its own filelet but the dashboard page, which nothing
        # draws: the new kind.group and kind.card change nothing that came.
        drawn_by_kind = [u for u, p in CAME.items() if p.get("kind") in ("group", "card") and u not in FILES]
        self.assertEqual(drawn_by_kind, ["page_dashboard"])
        self.assertIn("kind:group", FILES)
        self.assertIn("kind:card", FILES)


class TheSetupPage(unittest.TestCase):
    def test_lists_a_made_pane(self):
        laid = wizard.laid_out(cfg_of(with_garden()))
        self.assertEqual(laid["made"], {"garden": "Garden"})
        self.assertEqual(laid["dashboard"][-1], "garden")

    def test_saves_it_back(self):
        text = with_garden()
        made = wizard.made_panes(units_of(text))
        out = wizard.layout_values(text, {"dashboard": ["garden"] + PANES}, made=made)
        self.assertEqual(units_of(out)["page_dashboard"]["panes"].split(), ["garden"] + PANES)
        with self.assertRaisesRegex(ValueError, "no such name 'garden'"):
            wizard.layout_values(text, {"dashboard": ["garden"] + PANES})

    def test_a_shipped_pane_is_not_made(self):
        self.assertEqual(wizard.made_panes(CAME), {})

    def test_the_whole_setup_answer_keeps_it(self):
        text = with_garden()
        out = wizard.apply_setup(text, {"layout": {"dashboard": PANES[:2] + ["garden"], "outdoor_chart": ["temp"]}})
        self.assertEqual(units_of(out)["page_dashboard"]["panes"].split(), PANES[:2] + ["garden"])


class ThePages(unittest.TestCase):
    editor = (HERE / "editor.html").read_text()
    weather = (HERE / "weather.html").read_text()
    setup = (HERE / "setup.html").read_text()

    def test_the_editor(self):
        self.assertIn("const PANES_OF = 'page_dashboard';", self.editor)
        self.assertIn("return u === PANES_OF ? l.map(p => 'pane_' + p) : l;", self.editor)
        self.assertIn("function makeNew(container, title)", self.editor)
        self.assertIn('id="new" data-makes=', self.editor)
        self.assertIn("id=\"delete\"", self.editor)

    def test_the_dashboard_makes_room(self):
        self.assertIn("function madePanes(names)", self.weather)
        self.assertIn("madePanes(want);", self.weather)
        self.assertIn("drawUnit('pane_' + n)", self.weather)

    def test_the_setup_page(self):
        self.assertIn("madePanes = laid.made || {};", self.setup)


if __name__ == "__main__":
    unittest.main()
