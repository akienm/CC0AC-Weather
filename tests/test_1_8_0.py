"""1.8.0: the namespace (SPEC.md 3.4) and the renderer (3.5)."""

import json
import tempfile
import unittest
from pathlib import Path

from cc0ac import names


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


class Resolve(unittest.TestCase):
    V = {"atlas.temperature.color": "white", "display.dashboard.atlas.temperature.color": "orange",
         "display.kiosk.atlas.temperature.color": "grey"}

    def test_the_most_specific_name_wins(self):
        self.assertEqual(names.resolve("atlas.temperature.color", self.V, "dashboard"), "orange")
        self.assertEqual(names.resolve("atlas.temperature.color", self.V, "charts"), "white")
        self.assertEqual(names.resolve("atlas.temperature.color", self.V), "white")

    def test_a_surface_falls_back_through_its_parents(self):
        self.assertEqual(names.resolve("atlas.temperature.color", self.V, "kiosk.bedroom"), "grey")


if __name__ == "__main__":
    unittest.main()
