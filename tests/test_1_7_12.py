"""1.7.12: the setup page's save messages name the right step (Akien 2026-12-15: "that's not
step 3 anymore"), and a radio alone is something to record."""
import re
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))
PAGE = (HERE / "setup.html").read_text(encoding="utf-8")


def step_of(field: str) -> str:
    """What the page's stepOf() finds: the number of the last heading before the field."""
    n = "?"
    for m in re.finditer(rf'<h2>\s*<span class="n">(\d+)</span>|id="{field}"', PAGE):
        if m.group(1) is None:
            return n
        n = m.group(1)
    return n


class TheStepNumbers(unittest.TestCase):
    def test_each_field_is_under_the_step_a_reader_would_look_in(self):
        self.assertEqual(step_of("hubon"), "1")
        self.assertEqual(step_of("radioon"), "2")
        self.assertEqual(step_of("online"), step_of("where"))   # both under "Where is the station?"
        self.assertNotEqual(step_of("online"), "?")

    def test_no_message_names_a_step_by_a_fixed_number(self):
        self.assertEqual(re.findall(r"\(step \d+\)", PAGE), [])

    def test_a_radio_alone_is_enough_to_save(self):
        self.assertIn("!a.radio.enabled", PAGE)


if __name__ == "__main__":
    unittest.main()
