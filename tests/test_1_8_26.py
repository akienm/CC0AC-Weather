"""1.8.26: the renames round, stage 4: the display elements (NAMES.md section 10).

Every shipped element is named one way: a whole element `<kind>_<name>` (card_outdoor,
row_wind, chart_outdoor), one item of a list `item_<name>` (item_day), what a page draws
above everything `notice_<name>`; a dot only for a part of something (widget.days). What an
owner made under the old names still works: their own file or unit, an old name inside their
filelets and units, and a [display.<old name>] section.
python3 -m unittest tests/test_1_8_26.py"""

import configparser
import re
import tempfile
import unittest
from pathlib import Path

from cc0ac import display, render, wizard

HERE = Path(__file__).resolve().parent.parent
NOW = 1798489200000
PATTERN = re.compile(r"^(kind:[a-z]+|(page|pane|card|row|item|notice|chart)_[a-z0-9_]+|widget(\.[a-z0-9_]+)?)$")


def cfg_of(text=""):
    c = configparser.ConfigParser(interpolation=None)
    c.read_string(text)
    return c


def owner(files: dict[str, str]) -> Path:
    home = Path(tempfile.mkdtemp())
    (home / "display").mkdir()
    for name, text in files.items():
        (home / "display" / name).write_text(text)
    return home


class OnePattern(unittest.TestCase):
    def test_every_shipped_element_and_filelet(self):
        shipped = display.load()
        for name in list(shipped["units"]) + list(shipped["files"]):
            with self.subTest(name=name):
                self.assertRegex(name, PATTERN)

    def test_no_old_name_is_shipped_or_referenced(self):
        old = re.compile(r"(?<![A-Za-z0-9_.|:])(" + "|".join(re.escape(k) for k in display.OLD_ELEMENT)
                         + r")(?![A-Za-z0-9_])")
        for f in sorted((HERE / "display").iterdir()) + [HERE / p for p in
                                                         ("weather.html", "status.html", "charts.html", "editor.html")]:
            with self.subTest(file=f.name):
                text = f.read_text()
                self.assertEqual(old.findall(text) if f.suffix != ".html" or f.parent.name == "display"
                                 else old.findall(" ".join(re.findall(r"['\"]([a-z_.]+)['\"]", text))), [])


class OldNamesStillWork(unittest.TestCase):
    def test_an_owners_file_under_an_old_name_replaces_the_new(self):
        files = display.load(owner({"outdoor_card.html": "MINE"}))["files"]
        self.assertEqual(files["card_outdoor"], "MINE")
        self.assertNotIn("outdoor_card", files)

    def test_an_old_include_in_an_owners_filelet(self):
        files = display.load(owner({"pane_garden.html": "{{include room_card}} {{each x in y}}{{include day_row}}{{end}}"}))["files"]
        self.assertEqual(files["pane_garden"], "{{include card_room}} {{each x in y}}{{include item_day}}{{end}}")

    def test_a_filter_of_the_same_spelling_is_left_alone(self):
        files = display.load(owner({"pane_garden.html": "{{=quakes.felt|quake_line}}"}))["files"]
        self.assertEqual(files["pane_garden"], "{{=quakes.felt|quake_line}}")

    def test_an_owners_unit_with_old_children(self):
        units = display.load(owner({"mine.ini": "[pane_garden]\nkind = group\nchildren = outdoor_card row.wind\n"}))["units"]
        self.assertEqual(units["pane_garden"]["children"], "card_outdoor row_wind")

    def test_an_old_display_section(self):
        units = display.load(cfg=cfg_of("[display.outdoor_card]\nhigh_low = true\n"
                                        "[display.chart.outdoor]\nlines = rain\n"))["units"]
        self.assertEqual(units["card_outdoor"]["high_low"], "true")
        self.assertEqual(units["chart_outdoor"]["lines"], "rain")
        self.assertNotIn("outdoor_card", units)

    def test_older_row_order_still_moves_rows_first(self):
        units = display.load(cfg=cfg_of("[outdoor_rows]\n1 = pressure\n2 = wind\n"))["units"]
        self.assertEqual(units["card_outdoor"]["children"].split()[:2], ["row_pressure", "row_wind"])

    def test_an_old_pane_draws(self):
        loaded = display.load(owner({"pane_garden.html": "<b>{{include row.wind}}</b>"}))
        self.assertEqual(loaded["files"]["pane_garden"], "<b>{{include row_wind}}</b>")


class TheNewNamesInUse(unittest.TestCase):
    def test_the_dashboard_names_its_top(self):
        top = display.load()["units"]["page_dashboard"]["top"].split()
        self.assertEqual(top, ["notice_station_alerts", "notice_system_advisories",
                               "notice_weather_alerts", "row_updated"])
        files = display.load()["files"]
        for name in top:
            self.assertIn(name, files)

    def test_the_setup_page_writes_the_new_sections(self):
        self.assertEqual(wizard.LAYOUT_HOMES["high_low"], ("display.card_outdoor", "high_low"))
        self.assertEqual(wizard.LAYOUT_HOMES["outdoor_chart"], ("display.chart_outdoor", "lines"))

    def test_the_editor_names_a_new_row_by_the_pattern(self):
        text = (HERE / "editor.html").read_text()
        self.assertIn("nb.kind + '_'", text)
        self.assertIn("listOf(dash.top)", text)
        self.assertNotIn("startsWith('top_')", text)
        self.assertNotIn("startsWith('status_')", text)

    def test_the_outdoor_card_draws(self):
        loaded = display.load()
        out = render.render({"files": loaded["files"], "units": loaded["units"], "root": "row_updated",
                             "surface": "dashboard", "values": {}, "now": NOW})
        self.assertNotIn("not found", " ".join(out["errors"]))


if __name__ == "__main__":
    unittest.main()
