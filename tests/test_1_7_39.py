"""1.7.39: [layout], what the dashboard shows and in what order, and the Outdoor temperature chart's lines (#11, SPEC.md section 2).

  - config.layout reads [layout] dashboard / outdoor_chart: listed shows, in order; unset or
    blank is everything in the usual order; an unknown name is skipped and logged.
  - The setup page writes it (wizard.layout_values): the usual list is removed, not written.
  - The dashboard reads it from current.json and the charts from /history.json and the
    published history files.
  - The pages: weather.html orders and hides its panes (?panes= wins); charts.html starts a
    left-out line hidden, still in the legend.
python3 -m unittest tests/test_1_7_39.py"""

import configparser
import http.server
import json
import sys
import tempfile
import threading
import unittest
import urllib.request
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))
from cc0ac import config, publish, store, web, wizard   # noqa: E402


def cfg_of(text):
    cfg = configparser.ConfigParser(interpolation=None)
    cfg.read_string(text)
    return cfg


ALL_PANES = ["outdoor", "hourly", "daily", "sky", "rooms", "climate", "air", "quakes", "maps"]   # maps: 1.8.3
ALL_LINES = ["temp", "low", "high", "dew_point", "feels_like", "sensors"]


class ReadLayout(unittest.TestCase):
    def test_unset_is_everything_in_the_usual_order(self):
        self.assertEqual(config.layout(cfg_of("")), {"dashboard": ALL_PANES, "outdoor_chart": ALL_LINES})

    def test_blank_is_unset(self):
        self.assertEqual(config.layout(cfg_of("[layout]\ndashboard =\n"))["dashboard"], ALL_PANES)

    def test_listed_in_that_order_the_rest_left_out(self):
        got = config.layout(cfg_of("[layout]\ndashboard = Rooms, outdoor ,hourly\noutdoor_chart = temp, low, high\n"))
        self.assertEqual(got, {"dashboard": ["rooms", "outdoor", "hourly"], "outdoor_chart": ["temp", "low", "high"]})

    def test_an_unknown_name_is_skipped_and_logged(self):
        with self.assertLogs("cc0ac.layout", "WARNING") as said:
            got = config.layout(cfg_of("[layout]\ndashboard = rooms, radar, rooms, daily\n"))
        self.assertEqual(got["dashboard"], ["rooms", "daily"])
        self.assertIn("radar", said.output[0])

    def test_only_unknown_names_is_the_usual_layout(self):
        with self.assertLogs("cc0ac.layout", "WARNING"):
            self.assertEqual(config.layout(cfg_of("[layout]\ndashboard = radar\n"))["dashboard"], ALL_PANES)


class WriteLayout(unittest.TestCase):
    def test_a_layout_is_written(self):
        text = wizard.layout_values("[station]\nname = x\n", {"dashboard": ["rooms", "outdoor"],
                                                                "outdoor_chart": ["temp", "feels_like"]})
        # 1.8.6: kept as the display elements' properties, not in [layout] (SPEC 3.4.5).
        self.assertIn("[display.page_dashboard]\npanes = rooms outdoor", text)
        self.assertIn("[display.chart.outdoor]\nlines = temp feels_like", text)
        got = wizard.laid_out(cfg_of(text))
        self.assertEqual((got["dashboard"], got["outdoor_chart"]), (["rooms", "outdoor"], ["temp", "feels_like"]))

    def test_the_usual_layout_adds_no_section(self):
        text = "[station]\nname = x\n"
        self.assertEqual(wizard.layout_values(text, {"dashboard": ALL_PANES, "outdoor_chart": ALL_LINES}), text)

    def test_the_usual_layout_removes_an_old_one(self):
        text = wizard.layout_values("[layout]\ndashboard = rooms\n", {"dashboard": ALL_PANES})
        self.assertNotIn("dashboard =", text)
        self.assertEqual(config.layout(cfg_of(text))["dashboard"], ALL_PANES)

    def test_refused(self):
        for bad in ({"dashboard": []}, {"dashboard": ["radar"]}, {"dashboard": ["rooms", "rooms"]},
                    {"dashboard": "rooms"}, {"outdoor_chart": [3]}, ["rooms"]):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                wizard.layout_values("", bad)

    def test_apply_setup_writes_it_and_setup_state_reads_it(self):
        text = wizard.apply_setup("", {"layout": {"dashboard": ["rooms", "outdoor", "daily"],
                                                  "outdoor_chart": ["temp", "low", "high", "feels_like", "sensors"]}})
        state = wizard.setup_state(cfg_of(text), leases=Path("/nonexistent"))
        self.assertEqual(state["current"]["layout"]["dashboard"], ["rooms", "outdoor", "daily"])
        self.assertNotIn("dew_point", state["current"]["layout"]["outdoor_chart"])

    def test_layout_is_not_read_as_a_sensor(self):
        # Any section the station doesn't know is a sensor's; a setup save removes a sensor not on the page.
        self.assertIn("dashboard = rooms", wizard.apply_setup("[station]\nname = x\n\n[layout]\ndashboard = rooms\n",
                                                               {"sensors": []}))

    def test_an_older_page_leaves_it_alone(self):
        text = "[layout]\ndashboard = rooms\n"
        self.assertIn("dashboard = rooms", wizard.apply_setup(text, {}))


class Served(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.db = self.root / "w.db"
        store.open_db(self.db).close()
        self.cfg = cfg_of("[layout]\noutdoor_chart = temp, feels_like\ndashboard = rooms, outdoor\n")

    # 1.8.6: the chart lines and the panes are the display elements' properties, so they come in
    # display.js with every other one; the chart's data and current.json carry none of them.
    def served(self, path):
        handler = web._make_web_handler(self.root, self.db, {}, cfg=self.cfg, mcp=False)
        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        with urllib.request.urlopen(f"http://127.0.0.1:{server.server_port}{path}", timeout=10) as r:
            return r.read().decode()

    def units_of(self, js):
        return json.loads(js[js.index("=") + 1:].strip().rstrip(";"))["units"]

    def test_display_js_carries_the_lines_and_panes(self):
        units = self.units_of(self.served("/display.js"))
        self.assertEqual(units["chart.outdoor"]["lines"], "temp feels_like")
        self.assertEqual(units["page_dashboard"]["panes"], "rooms outdoor")

    def test_the_chart_data_carries_none(self):
        self.assertNotIn("layout", json.loads(self.served("/history.json?period=24h")))

    def test_the_published_copy_carries_it_in_display_js(self):
        out = self.root / "out"
        out.mkdir()
        cfg = cfg_of(f"[device]\nwrite_path = {self.root}\ndatabase = {self.db}\n"
                     "[layout]\noutdoor_chart = temp, feels_like\n")
        with mock.patch.object(publish, "database_path", return_value=self.db):
            publish.compose(cfg, self.root, out, "both")
        self.assertNotIn("layout", json.loads((out / "history-24h.json").read_text()))
        self.assertEqual(self.units_of((out / "display.js").read_text())["chart.outdoor"]["lines"], "temp feels_like")

    def test_the_dashboard_settings_carry_none(self):
        src = (HERE / "cc0ac/capture.py").read_text()
        self.assertNotIn('"layout": layout(cfg)', src)
        self.assertNotIn('"high_low"', src)


class Pages(unittest.TestCase):
    def test_the_dashboard_lays_out_its_panes(self):
        page = (HERE / "weather.html").read_text()
        self.assertIn("applyLayout(displayList('page_dashboard', 'panes'))", page)
        self.assertIn("QUERY.get('panes')", page)

    def test_the_chart_starts_a_left_out_line_hidden(self):
        page = (HERE / "charts.html").read_text()
        self.assertIn('line("Dew point", COLORS[2], on("dew_point"))', page)

    def test_the_setup_page_sends_it(self):
        page = (HERE / "setup.html").read_text()
        self.assertIn("layout: layoutAnswer()", page)
        self.assertIn("readLayout(state.current.layout)", page)


if __name__ == "__main__":
    unittest.main()
