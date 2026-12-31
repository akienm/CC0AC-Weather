"""1.8.0: the setup page's fields bound to names (SPEC.md 3.8, step 5). A field carries its name; the
page sends {name: value}; the station writes each where config.ini keeps it, and refuses a name it
doesn't know. A sensor's <key>.display_name is its title; its key never changes."""

import configparser
import json
import re
import tempfile
import unittest
from pathlib import Path

from cc0ac import wizard

HERE = Path(__file__).resolve().parent.parent
PAGE = (HERE / "setup.html").read_text(encoding="utf-8")
KEYS = {"00001111": "kitchen", "00004321": "outside"}


def read(text):
    cfg = configparser.ConfigParser(interpolation=None)
    cfg.read_string(text)
    return cfg


class BoundFields(unittest.TestCase):
    def setUp(self):
        self.text = (HERE / "config.ini.example").read_text()

    def answers(self, names, **kw):
        a = {"sensors": [{"id": "00001111", "name": "Kitchen"}, {"id": "00004321", "name": "Outside"}],
             "station": {"name": "Test", "latitude": "32.5", "longitude": "-108.25"}, "names": names}
        a.update(kw)
        return a

    def test_a_display_name_writes_its_sensors_title(self):
        out = read(wizard.apply_setup(self.text, self.answers({"kitchen.display_name": "Galley"}), KEYS))
        self.assertEqual(out.get("00001111", "title"), "Galley")
        self.assertEqual(out.get("00004321", "title"), "Outside")

    def test_an_empty_display_name_leaves_the_rows_default(self):
        out = read(wizard.apply_setup(self.text, self.answers({"outside.display_name": ""}), KEYS))
        self.assertEqual(out.get("00004321", "title"), "Outside")

    def test_the_clock_is_set_and_cleared(self):
        out = wizard.apply_setup(self.text, self.answers({"wrangler.units.clock": "24"}), KEYS)
        self.assertEqual(read(out).get("units", "clock"), "24")
        out = wizard.apply_setup(out, self.answers({"wrangler.units.clock": ""}), KEYS)
        self.assertFalse(read(out).has_option("units", "clock"))

    def test_a_name_the_page_cant_set_is_refused(self):
        for bad in ({"wrangler.units.clock": "25"}, {"station.secret": "x"}, {"nobody.display_name": "X"}):
            with self.assertRaises(ValueError, msg=bad):
                wizard.apply_setup(self.text, self.answers(bad), KEYS)

    def test_the_page_is_shown_what_each_name_holds(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "names.json").write_text(json.dumps({"sensors": {"00001111": "kitchen"}, "retired": []}))
            text = wizard.apply_setup(self.text, self.answers({"wrangler.units.clock": "24"}), {})
            cfg = read(text)
            cfg.set("station", "folder", d)
            cur = wizard.setup_state(cfg, leases=Path("/nonexistent"))["current"]
            self.assertEqual(cur["keys"], {"00001111": "kitchen"})
            self.assertEqual(cur["names"], {"wrangler.units.clock": "24", "kitchen.display_name": "Kitchen"})

    def test_the_page_binds_its_fields_by_name(self):
        self.assertIn('data-name="wrangler.units.clock"', PAGE)
        self.assertIn('data-name="${esc(r.key)}.display_name"', PAGE)
        self.assertRegex(PAGE, r'for \(const el of document\.querySelectorAll\("\[data-name\]"\)\) names\[el\.dataset\.name\]')
        self.assertIn("    names,\n    sensors:", PAGE)


if __name__ == "__main__":
    unittest.main()
