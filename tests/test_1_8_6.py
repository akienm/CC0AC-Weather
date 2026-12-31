"""1.8.6: a display setting is a property of a display element (SPEC 3.4.5). The panes on the
dashboard, the outdoor chart's lines, the outdoor card's high/low and the cards' row order are
kept on their units, set in display.ini ([display.<unit>], or the older [layout], [outdoor_rows],
[sensor_rows]); the database carries none of them."""
import configparser
import json
import tempfile
import unittest
from pathlib import Path

from cc0ac import display, names, render, sensor_config, wizard

HERE = Path(__file__).resolve().parent.parent
NOW = 1798489200000


def cfg(text=""):
    c = configparser.ConfigParser(interpolation=None)
    c.read_string(text)
    return c


def units(text=""):
    return display.load(cfg=cfg(text))["units"]


class TheShippedProperties(unittest.TestCase):
    def test_each_setting_is_on_its_element(self):
        u = units()
        self.assertEqual(u["page_dashboard"]["panes"].split(),
                         ["outdoor", "hourly", "daily", "sky", "rooms", "climate", "air", "quakes", "maps"])
        self.assertEqual(u["chart_outdoor"]["lines"].split(), ["temp", "low", "high", "dew_point", "feels_like", "sensors"])
        self.assertEqual(u["card_outdoor"]["high_low"], "false")

    def test_no_unit_reorders_from_the_database(self):
        for name, unit in display.load()["units"].items():
            with self.subTest(unit=name):
                self.assertNotIn("order", unit)
                self.assertFalse(any("station.outdoor_rows" in str(v) or "station.high_low" in str(v)
                                     for v in unit.values()))


class TheOlderSettingsStillCount(unittest.TestCase):
    def test_layout(self):
        u = units("[layout]\ndashboard = rooms, outdoor\noutdoor_chart = temp, feels_like\nhigh_low = yes\n")
        self.assertEqual(u["page_dashboard"]["panes"], "rooms outdoor")
        self.assertEqual(u["chart_outdoor"]["lines"], "temp feels_like")
        self.assertEqual(u["card_outdoor"]["high_low"], "true")

    def test_rows_come_first_in_the_owners_order(self):
        kids = units("[outdoor_rows]\n1 = pressure\n2 = last_strike\n")["card_outdoor"]["children"].split()
        self.assertEqual(kids[:2], ["row_pressure", "row_last_strike"])
        self.assertEqual(len(kids), len(set(kids)))
        self.assertEqual(sorted(kids), sorted(units()["card_outdoor"]["children"].split()))

    def test_unset_leaves_the_shipped(self):
        self.assertEqual(units(), display.load()["units"])


class TheOwnersOwnSections(unittest.TestCase):
    def test_merge_one_property_at_a_time(self):
        u = units("[display.card_outdoor]\nhigh_low = true\n")
        self.assertEqual(u["card_outdoor"]["high_low"], "true")
        self.assertEqual(u["card_outdoor"]["kind"], display.load()["units"]["card_outdoor"]["kind"])

    def test_they_win_over_the_older_settings(self):
        u = units("[layout]\nhigh_low = yes\n\n[display.card_outdoor]\nhigh_low = false\n")
        self.assertEqual(u["card_outdoor"]["high_low"], "false")

    def test_a_dotted_unit_name(self):
        self.assertEqual(units("[display.chart_outdoor]\nlines = temp\n")["chart_outdoor"]["lines"], "temp")

    def test_a_display_section_is_not_a_sensor(self):
        self.assertFalse(sensor_config.is_sensor("display.card_outdoor"))
        self.assertTrue(sensor_config.is_sensor("00001234"))
        self.assertEqual(sensor_config.table(cfg("[display.card_outdoor]\nhigh_low = true\n")), {})


class AnOwnSettingInATest(unittest.TestCase):
    """{{if @name}} reads the unit's own property: "false", "no", "off", "0" and "" are off."""
    def draw(self, value):
        files = {"t": "{{if @flag}}on{{else}}off{{end}}"}
        u = {"t": {"kind": "group", "flag": value}}
        return render.render({"files": files, "units": u, "root": "t", "surface": "dashboard",
                              "values": {}, "now": NOW})

    def test_truth(self):
        for value, want in (("true", "on"), ("yes", "on"), ("radar", "on"), ("false", "off"), ("No", "off"),
                            ("off", "off"), ("0", "off"), ("", "off")):
            with self.subTest(value=value):
                out = self.draw(value)
                self.assertEqual(out["errors"], [])
                self.assertEqual(out["html"].strip(), want)


class TheDatabaseCarriesNone(unittest.TestCase):
    def test_values_have_no_display_settings(self):
        folder = Path(tempfile.mkdtemp())
        (folder / "current.json").write_text(json.dumps({
            "title": "T", "sensors": [], "outdoor_rows": ["pressure"], "sensor_rows": ["humidity"],
            "layout": {"dashboard": ["rooms"]}, "high_low": True}))      # an older station's file
        values = names.gather(folder)
        for key in values:
            with self.subTest(key=key):
                self.assertFalse(key.startswith(("station.outdoor_rows", "station.sensor_rows", "station.high_low",
                                                 "station.layout")))

    def test_the_station_writes_none_into_current_json(self):
        src = (HERE / "cc0ac/capture.py").read_text()
        for key in ('"outdoor_rows"', '"sensor_rows"', '"high_low"', '"layout"'):
            with self.subTest(key=key):
                self.assertNotIn(key, src)


class TheSetupPageWritesTheElements(unittest.TestCase):
    def test_into_display_sections_and_the_older_keys_go(self):
        text = wizard.layout_values("[layout]\ndashboard = rooms\nhigh_low = true\n",
                                    {"dashboard": ["outdoor", "maps"], "high_low": True})
        self.assertNotIn("[layout]\ndashboard", text)
        self.assertIn("[display.page_dashboard]\npanes = outdoor maps", text)
        self.assertIn("[display.card_outdoor]\nhigh_low = true", text)
        got = wizard.laid_out(cfg(text))
        self.assertEqual(got["dashboard"], ["outdoor", "maps"])
        self.assertIs(got["high_low"], True)

    def test_off_and_usual_remove_their_lines(self):
        on = wizard.layout_values("", {"dashboard": ["rooms"], "high_low": True})
        off = wizard.layout_values(on, {"dashboard": list(wizard.LAYOUT["dashboard"]), "high_low": False})
        self.assertNotIn("panes =", off)
        self.assertNotIn("high_low =", off)
        self.assertIs(wizard.laid_out(cfg(off))["high_low"], False)

    def test_an_own_section_shows_on_the_setup_page(self):
        got = wizard.laid_out(cfg("[display.page_dashboard]\npanes = maps rooms\n"))
        self.assertEqual(got["dashboard"], ["maps", "rooms"])


class ThePagesReadTheElements(unittest.TestCase):
    def test_weather_and_charts(self):
        self.assertIn("displayList('page_dashboard', 'panes')", (HERE / "weather.html").read_text())
        charts = (HERE / "charts.html").read_text()
        self.assertIn('"chart_outdoor"', charts)
        self.assertNotIn("d.layout", charts)
        self.assertIn("{{if @high_low and .high_today}}", (HERE / "display/card_outdoor.html").read_text())


if __name__ == "__main__":
    unittest.main()
