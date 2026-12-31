"""1.7.16: the dashboard's buttons are set on the setup page (Akien 2026-12-16: "we should add
the buttons at the bottom on the setup page"), and a network's first upload after a start
waits for a temperature (Windy read KNMSILVE90 as a station that reports none, its one
upload having been the Atlas's wind-only message)."""
import configparser
import sys
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))
from cc0ac import place, wizard   # noqa: E402
from cc0ac.config import button_list   # noqa: E402
from cc0ac.output_plugins import _station   # noqa: E402
from cc0ac.source_plugins import Reading   # noqa: E402

SILVER_CITY = (32.7701, -108.2803)


def cfg(text):
    c = configparser.ConfigParser(interpolation=None)
    c.read_string(text)
    return c


def ours():
    return "[station]\nlatitude = 32.7701\nlongitude = -108.2803\n[buttons]\n" + "".join(
        f"button{n} = {b}\n" for n, b in enumerate(place.buttons_for(True), 1))


def page_saves(text, answers, covers=lambda la, lo: True):
    """What web.py's setup save does: the answers, then the place's buttons."""
    after = wizard.apply_setup(text, answers)
    values = place.buttons_after(cfg(text), cfg(after), covers)
    return wizard.set_values(after, "buttons", values) if values else after


class TheSetupPageShowsTheButtons(unittest.TestCase):
    def test_as_written_in_order_with_their_windows(self):
        text = "[buttons]\nbutton2 = Windy | https://www.windy.com/?{lat},{lon},9 | Target=windy\nbutton1 = Cam | https://example.com/cam\nbutton3 =\n"
        rows = wizard.setup_state(cfg(text), leases=Path("/nonexistent"))["current"]["buttons"]
        self.assertEqual(rows, [{"label": "Cam", "url": "https://example.com/cam", "target": ""},
                                {"label": "Windy", "url": "https://www.windy.com/?{lat},{lon},9", "target": "windy"}])

    def test_says_when_they_follow_the_place(self):
        state = wizard.setup_state(cfg(ours()), leases=Path("/nonexistent"))["current"]
        self.assertTrue(state["buttons_follow_place"])
        mine = wizard.setup_state(cfg("[buttons]\nbutton1 = Cam | https://example.com/cam\n"), leases=Path("/nonexistent"))
        self.assertFalse(mine["current"]["buttons_follow_place"])

    def test_the_page_has_the_section_and_sends_it(self):
        page = (HERE / "setup.html").read_text(encoding="utf-8")
        self.assertIn('id="buttons"', page)
        self.assertIn("buttons: buttons.map(", page)
        self.assertLess(page.index("Buttons on the dashboard"), page.index('id="save"'))


class SavingThem(unittest.TestCase):
    def test_writes_them_in_page_order_and_drops_the_rest(self):
        text = "[buttons]\nbutton1 = A | https://a.example\nbutton2 = B | https://b.example\nbutton3 =\nbutton4 = D | https://d.example\n"
        saved = wizard.apply_setup(text, {"buttons": [{"label": "D", "url": "https://d.example", "target": "dee"},
                                                      {"label": "", "url": "", "target": ""},
                                                      {"label": "A", "url": "https://a.example"}]})
        self.assertEqual([(b["label"], b.get("target")) for b in button_list(cfg(saved))], [("D", "dee"), ("A", None)])
        self.assertNotIn("button3", saved)
        self.assertNotIn("button4", saved)
        self.assertIn("button1 = D | https://d.example | Target=dee\n", saved)

    def test_none_means_no_row(self):
        saved = wizard.apply_setup("[buttons]\nbutton1 = A | https://a.example\n", {"buttons": []})
        self.assertEqual(button_list(cfg(saved)), [])

    def test_left_out_leaves_them_alone(self):
        text = "[buttons]\nbutton1 = A | https://a.example\n"
        self.assertIn("button1 = A | https://a.example", wizard.apply_setup(text, {}))

    def test_bad_ones_are_refused_with_the_reason(self):
        for bad, says in (({"label": "", "url": "https://x.example"}, "needs a label"),
                          ({"label": "X", "url": "x.example"}, "http"),
                          ({"label": "X | Y", "url": "https://x.example"}, "|"),
                          ({"label": "X", "url": "https://x.example", "target": "two words"}, "one word")):
            with self.assertRaisesRegex(ValueError, says.replace("|", r"\|")):
                wizard.apply_setup("[buttons]\n", {"buttons": [bad]})

    def test_saving_ours_unchanged_keeps_them_following_the_place(self):
        rows = wizard.button_rows(cfg(ours()))
        moved = page_saves(ours(), {"station": {"latitude": 51.5, "longitude": -0.12}, "buttons": rows},
                           covers=lambda la, lo: False)
        self.assertEqual([b["label"] for b in button_list(cfg(moved))], ["Weather.com", "Weather Underground", "Windy"])

    def test_an_edit_in_the_same_save_as_a_move_is_kept(self):
        rows = wizard.button_rows(cfg(ours())) + [{"label": "Cam", "url": "https://example.com/cam", "target": ""}]
        moved = page_saves(ours(), {"station": {"latitude": 51.5, "longitude": -0.12}, "buttons": rows},
                           covers=lambda la, lo: False)
        self.assertEqual(button_list(cfg(moved))[-1]["label"], "Cam")
        self.assertEqual(len(button_list(cfg(moved))), 5)


def reading(**fields):
    return Reading(source_plugin="rtl_433", sensor_id="00001234", type="Atlas",
                   received_utc="2026-12-16T23:28:00Z", raw="", fields=fields)


class TheFirstUploadHasATemperature(unittest.TestCase):
    def test_a_wind_only_first_message_waits(self):
        s, c = _station.Station("windy", 5), cfg("[windy]\n")
        self.assertIsNone(s.take(c, reading(wind_mph=3.0, rain_day_in=0.0)))
        fields, _ = s.take(c, reading(temp_f=50.6, humidity_pct=32, wind_mph=2.0))
        self.assertEqual((fields["temp_f"], fields["rain_day_in"]), (50.6, 0.0))

    def test_a_station_with_no_temperature_still_uploads_after_one_interval(self):
        s, c = _station.Station("windy", 5), cfg("[windy]\n")
        self.assertIsNone(s.take(c, reading(wind_mph=3.0)))
        with mock.patch.object(_station.time, "monotonic", return_value=s.first_heard + 301):
            self.assertIsNotNone(s.take(c, reading(wind_mph=4.0)))


if __name__ == "__main__":
    unittest.main()
