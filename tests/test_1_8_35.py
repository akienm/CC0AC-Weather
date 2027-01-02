"""1.8.35 (SPEC 3.11 step 3): from a new source to the dashboard. Its values are in the
editor's palette and its box is on the wiring map; this release adds the links between them
(a box leads to its /things card, a card to its names in the editor), and makes an element
from any name a source hands in, whatever its shape (USGS's timeSeries)."""
import json
import re
import subprocess
import unittest
from pathlib import Path

from cc0ac import render, wizard

ROOT = Path(__file__).resolve().parent.parent
EDITOR = (ROOT / "editor.html").read_text()
THINGS = (ROOT / "things.html").read_text()


def wire(values):
    return render.render({"wiring": {"values": values, "displays": []}})


class TheMapLeadsToTheCard(unittest.TestCase):
    VALUES = {
        "database.gauge.value.x": 1, "database.air.pm25": 4, "database.climate.x": 1,
        "database.source.gauge.type": "fetched", "database.source.gauge.own": True,
        "database.source.gauge.writes.count": 1, "database.source.gauge.writes.0": "gauge.*",
        "database.source_plugin.open_meteo_air.type": "fetched",
        "database.source_plugin.open_meteo_air.writes.count": 1, "database.source_plugin.open_meteo_air.writes.0": "air.*",
        "database.process.climate.type": "programmed",
        "database.process.climate.writes.count": 1, "database.process.climate.writes.0": "climate.*",
    }

    def test_each_source_names_its_card(self):
        cards = {s["id"]: s["card"] for s in wire(self.VALUES)["sources"]}
        self.assertEqual(cards, {"source.gauge": "/things#source_plugin=gauge",             # your own: a url instance
                                 "source_plugin.open_meteo_air": "/things#source_plugin=open_meteo_air",
                                 "process.climate": ""})                                   # worked out here: no card

    def test_the_editor_draws_the_link(self):
        self.assertIn("Its card on the Things page", EDITOR)
        self.assertIn('href="/things#source=${esc(grp.name)}"', EDITOR)     # a sensor's group, to its card


class TheCardLeadsToItsNames(unittest.TestCase):
    def test_a_card_links_to_its_names(self):
        self.assertIn("/editor#find=${encodeURIComponent('database.' + n + '.')}", THINGS)
        self.assertEqual(THINGS.count("${names(s."), 2)        # your own sources' cards, and the sensors'

    def test_things_goes_to_the_card_asked_for(self):
        self.assertIn(".split('=')", THINGS)
        self.assertIn("card.classList.add('goto')", THINGS)

    def test_the_editor_finds_by_the_link(self):
        self.assertRegex(EDITOR, r"/\^#find=\(\.\+\)\$/\.exec\(h\)")


class AnyNameBecomesAnElement(unittest.TestCase):
    def stem(self, name, kind="row"):
        lines = re.search(r"(  const tail = .*?\n.*?\n  const stem = .*?\n)", EDITOR, re.S).group(1)
        js = (f"const ref = {json.dumps(name)}, parts = ref.replace(/^database\\./, '').split('.'), textual = false, "
              f"container = 'card_x', nb = {{kind: {json.dumps(kind)}}};\n{lines}print(stem);")
        run = subprocess.run(render.command() + ["--std", "-e", js], capture_output=True, text=True, timeout=30)
        self.assertEqual(run.returncode, 0, run.stderr)
        return run.stdout.strip()

    def test_the_names_a_source_hands_in_make_element_names(self):
        for name, want in (("database.atlas.temperature", "row_atlas_temperature"),
                           ("database.gauge.value.timeSeries.0.values.0.value.0.value",
                            "row_gauge_value_time_series_0_values_0_value_0_value"),
                           ("database.x.Some-Thing.ABC", "row_x_some_thing_abc")):
            with self.subTest(name=name):
                got = self.stem(name)
                self.assertEqual(got, want)
                self.assertRegex(got, wizard.ELEMENT_NAME)

    def test_a_long_name_leaves_room_for_a_second(self):
        got = self.stem("database." + ".".join(["segment"] * 20))
        self.assertLessEqual(len(got + "_99"), wizard.ELEMENT_NAME_MAX)
        self.assertRegex(got, wizard.ELEMENT_NAME)


if __name__ == "__main__":
    unittest.main()
