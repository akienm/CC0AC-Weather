"""1.8.10: the editor, step 4 (SPEC 3.10): the wiring. Sources, the database and the displays as
boxes and arrows, from the station's own word on both sides: what each source says it writes,
and what the renderer says each display read. Two kinds of arrow and only two, a source to a
database group and a database group to a display: a display never meets a source (SPEC 3.4.5)."""
import unittest
from pathlib import Path

from cc0ac import render

HERE = Path(__file__).resolve().parent.parent

VALUES = {
    "database.sensors.all.count": 2, "database.sensors.all.0": "yard", "database.sensors.all.1": "den",
    "database.yard.temperature": 50, "database.yard.dew_point": 40, "database.den.temperature": 70,
    "database.air.pm25": 4, "database.source_plugin.acurite_access.about": "the hub", "database.forecast.today.high": 60,
    "database.source_plugin.acurite_access.type": "triggered", "database.source_plugin.acurite_access.enabled": True,
    "database.source_plugin.acurite_access.writes.count": 1, "database.source_plugin.acurite_access.writes.0": "<sensor>.*",
    "database.process.derived.type": "programmed", "database.process.derived.enabled": True,
    "database.process.derived.writes.count": 2, "database.process.derived.writes.0": "<sensor>.dew_point",
    "database.process.derived.writes.1": "outlook.*",
    "database.source_plugin.open_meteo_air.type": "fetched", "database.source_plugin.open_meteo_air.enabled": False,
    "database.source_plugin.open_meteo_air.writes.count": 1, "database.source_plugin.open_meteo_air.writes.0": "air.*",
}
DISPLAYS = [
    {"surface": "dashboard", "name": "Dashboard", "root": "pane_outdoor", "label": "Outdoor",
     "reads": ["database.yard.temperature", "database.yard.dew_point", "database.forecast.today.high", "display.high_low"]},
    {"surface": "charts", "name": "Charts", "root": "chart.outdoor", "history": True},
]


def wire(values=VALUES, displays=DISPLAYS):
    return render.render({"wiring": {"values": values, "displays": displays}})


def arrows(w):
    return {(e["from"], e["to"]) for e in w["edges"]}


class TheWiring(unittest.TestCase):
    def test_a_source_writes_what_it_says(self):
        w = wire()
        self.assertIn(("source_plugin.open_meteo_air", "database.air"), arrows(w))
        # "<sensor>.*" is every sensor's group; a dew point is worked out for each.
        for s in ("yard", "den"):
            self.assertIn(("source_plugin.acurite_access", "database." + s), arrows(w))
            self.assertIn(("process.derived", "database." + s), arrows(w))
        self.assertEqual({e["what"] for e in w["edges"] if e["from"] == "process.derived"}, {"dew_point"})

    def test_no_arrow_to_a_group_with_nothing_in_it(self):
        self.assertFalse([e for e in wire()["edges"] if e["to"] == "database.outlook"])

    def test_a_source_turned_off_says_so(self):
        w = wire()
        self.assertFalse(next(s for s in w["sources"] if s["name"] == "open_meteo_air")["on"])
        self.assertEqual({e["on"] for e in w["edges"] if e["from"] == "source_plugin.open_meteo_air"}, {False})

    def test_a_display_reads_what_the_renderer_said(self):
        e = {x["from"]: x for x in wire()["edges"] if x["to"] == "display.dashboard.pane_outdoor"}
        self.assertEqual(sorted(e), ["database.forecast", "database.yard"])
        self.assertEqual(e["database.yard"]["names"], ["database.yard.dew_point", "database.yard.temperature"])

    def test_a_chart_reads_every_sensors_history(self):
        into = {x["from"] for x in wire()["edges"] if x["to"] == "display.charts.chart.outdoor"}
        self.assertEqual(into, {"database.yard", "database.den"})

    def test_two_kinds_of_arrow_and_only_two(self):
        for f, t in arrows(wire()):
            self.assertTrue((f.split(".")[0] in ("source_plugin", "source", "process") and t.startswith("database.")) or
                            (f.startswith("database.") and t.startswith("display.")), (f, t))

    def test_the_writers_and_readers_of_a_group(self):
        g = {x["name"]: x for x in wire()["groups"]}
        self.assertEqual(sorted(g["yard"]["writers"]), ["acurite_access", "derived"])
        self.assertTrue(g["yard"]["sensor"])
        self.assertEqual(g["forecast"]["writers"], [])     # nobody here says they write it: shown as such
        self.assertTrue(g["source_plugin"]["itself"])        # the wiring: each part describes itself

    def test_display_names_are_where_they_are_drawn(self):
        self.assertEqual([d["id"] for d in wire()["displays"]], ["display.dashboard.pane_outdoor", "display.charts.chart.outdoor"])


class TheEditor(unittest.TestCase):
    page = (HERE / "editor.html").read_text()

    def test_a_view_of_its_own(self):
        self.assertIn('<button data-view="wiring">Wiring</button>', self.page)
        self.assertIn("CC0AC.wiring({values:", self.page)
        self.assertIn("'#wire=' + w.dataset.wid", self.page)

    def test_hidden_means_hidden(self):
        # .cols is a grid: without this the layout shows under the wiring.
        self.assertIn("[hidden] { display: none !important; }", self.page)

    def test_from_a_display_to_its_layout(self):
        self.assertIn('data-layout="${esc(dsp.root)}"', self.page)


if __name__ == "__main__":
    unittest.main()
