"""1.8.0: the namespace (SPEC.md 3.4) and the renderer (3.5)."""

import json
import tempfile
import unittest
from pathlib import Path

import shutil
import subprocess

from cc0ac import names, render, units


def station(folder: Path, sensors: list[dict], **docs) -> Path:
    (folder / "current.json").write_text(json.dumps({
        "title": "Test station", "version": "1.8.0/1", "station": {"latitude": 32.8},
        "units": {"temperature": "f"}, "zambretti": "Fine weather", "advisories": [],
        "sensor_cards": {"1": {"icon": "sky"}}, "sensors": sensors}))
    for name, doc in docs.items():
        (folder / f"{name}.json").write_text(json.dumps(doc))
    return folder


ATLAS = {"sensor_id": "1", "type": "Atlas", "name": "Atlas", "fields": {"temp_f": 50.5, "wind_gust_mph": 12}}
PORCH = {"sensor_id": "2", "type": "tower", "name": "Front Porch!", "fields": {"temp_f": 40.0}}


class Keys(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        self.keys = names.Keys(self.dir / "names.json")

    def test_a_key_is_made_from_the_name(self):
        self.assertEqual(names.key_from("Front Porch!"), "front_porch")
        self.assertEqual(names.key_from("2nd floor"), "s_2nd_floor")
        self.assertEqual(names.key_from("🛋️"), "sensor")

    def test_a_key_is_kept_when_the_sensor_is_renamed(self):
        self.assertEqual(self.keys.key("2", "Front Porch"), "front_porch")
        self.assertEqual(names.Keys(self.dir / "names.json").key("2", "Back yard"), "front_porch")

    def test_a_clash_gets_the_next_number(self):
        self.assertEqual(self.keys.key("1", "Living room"), "living_room")
        self.assertEqual(self.keys.key("2", "Living Room"), "living_room2")
        self.assertEqual(self.keys.key("3", "living room"), "living_room3")

    def test_a_retired_key_is_never_given_again(self):
        self.keys.key("1", "Garage")
        self.keys.retire("1")
        again = names.Keys(self.dir / "names.json")
        self.assertEqual(again.key("9", "Garage"), "garage2")

    def test_a_root_or_document_name_is_never_a_key(self):
        self.assertEqual(self.keys.key("1", "Station"), "station2")
        self.assertEqual(self.keys.key("2", "Forecast"), "forecast2")


class Gather(unittest.TestCase):
    def setUp(self):
        self.dir = station(Path(tempfile.mkdtemp()), [ATLAS, PORCH], air={"aqi": 29, "band": {"name": "Good"}},
                           quakes={"felt": [{"mag": 3.1}, {"mag": 2.6}]})
        self.v = names.gather(self.dir)

    def test_sensor_channels_have_names(self):
        self.assertEqual(self.v["atlas.temperature"], 50.5)
        self.assertEqual(self.v["atlas.gust"], 12)
        self.assertEqual(self.v["front_porch.temperature"], 40.0)
        self.assertEqual(self.v["front_porch.display_name"], "Front Porch!")
        self.assertEqual(self.v["atlas.icon"], "sky")

    def test_station_facts_are_under_station(self):
        self.assertEqual(self.v["station.name"], "Test station")
        self.assertEqual(self.v["station.latitude"], 32.8)
        self.assertEqual(self.v["station.units.temperature"], "f")

    def test_documents_are_under_their_names_and_lists_are_numbered(self):
        self.assertEqual(self.v["air.aqi"], 29)
        self.assertEqual(self.v["air.band.name"], "Good")
        self.assertEqual(self.v["quakes.felt.count"], 2)
        self.assertEqual(self.v["quakes.felt.1.mag"], 2.6)
        self.assertEqual(self.v["advisories.count"], 0)

    def test_where_a_channel_is_stored(self):
        self.assertEqual(names.where("atlas.temperature", self.v), ("readings", "temp_f", "1"))
        self.assertEqual(self.v["database.atlas.temperature.kind"], "temperature")
        self.assertIsNone(names.where("atlas.nothing", self.v))

    def test_every_name_is_well_formed(self):
        self.assertEqual([k for k in self.v if not names.valid(k)], [])

    def test_a_missing_file_is_no_names_not_an_error(self):
        self.assertEqual(names.gather(Path(tempfile.mkdtemp())).get("atlas.temperature"), None)


class Renderer(unittest.TestCase):
    """render.js run by the qjs we carry. The cases are the renderer's contract: the browser
    runs the same file and gave the same HTML for every one (headless Chrome, Dec 28)."""

    def test_every_case(self):
        cases = json.loads((Path(__file__).parent / "render_cases.json").read_text())
        self.assertGreaterEqual(len(cases), 20)
        for case in cases:
            with self.subTest(case["case"]):
                out = render.render(case["input"])
                self.assertEqual(out["html"], case["html"])
                self.assertEqual(out["errors"], case["errors"])

    def test_the_used_names_are_listed_so_the_station_can_gather_them(self):
        out = render.render({"files": {"p": "{{a.b}} {{include q}}", "q": "{{c.d|degrees}}"}, "root": "p"})
        self.assertEqual(out["used"], ["a.b", "c.d"])

    def test_units_are_the_same_table_as_the_station_uses(self):
        run = subprocess.run(render.command() + ["--std", "-I", str(render.RENDER_JS), "-e",
                                                 "print(JSON.stringify(CC0AC.KINDS))"],
                             input='{"root": "x"}', capture_output=True, text=True, encoding="utf-8")
        js = json.loads(run.stdout.strip().splitlines()[-1])
        for kind, choices in units.KINDS.items():
            for choice, (factor, offset, label, places) in choices.items():
                f, o, lab, pl = js[kind][choice]
                self.assertAlmostEqual(f, factor, places=9, msg=f"{kind} {choice}")
                self.assertAlmostEqual(o, offset, places=9, msg=f"{kind} {choice}")
                self.assertEqual((lab, pl), (label, places), f"{kind} {choice}")
        self.assertEqual(set(js), set(units.KINDS))

    def test_a_changed_qjs_is_refused(self):
        bad = Path(tempfile.mkdtemp()) / "qjs.com"
        shutil.copy(render.QJS, bad)
        with open(bad, "ab") as f:
            f.write(b"\0")
        with self.assertRaisesRegex(render.RenderError, "isn't the qjs"):
            render.render({"files": {"p": "x"}, "root": "p"}, qjs=bad)

    def test_the_carried_qjs_is_the_pinned_release(self):
        import hashlib
        self.assertEqual(hashlib.sha256(render.QJS.read_bytes()).hexdigest(), render.QJS_SHA256)


if __name__ == "__main__":
    unittest.main()
