"""1.7.15: the dashboard's buttons open their own windows, no pane (Akien 2026-12-15: "no inner
pane anymore, just target= them off to new windows"), and setup fills them in for the place:
the Weather Service, weather.com, Weather Underground and Windy."""
import configparser
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))
from cc0ac import place, wizard   # noqa: E402
from cc0ac.config import button_list   # noqa: E402

SILVER_CITY = (32.7701, -108.2803)


def cfg(text):
    c = configparser.ConfigParser(interpolation=None)
    c.read_string(text)
    return c


def at(lat, lon, buttons=""):
    return f"[station]\nlatitude = {lat}\nlongitude = {lon}\n[buttons]\n{buttons}"


def saved(before_text, lat, lon, covers=lambda la, lo: True):
    after_text = wizard.set_values(before_text, "station", {"latitude": str(lat), "longitude": str(lon)})
    values = place.buttons_after(cfg(before_text), cfg(after_text), covers)
    return wizard.set_values(after_text, "buttons", values) if values else after_text


class TheButtonsForThePlace(unittest.TestCase):
    def test_a_new_install_gets_the_four(self):
        text = saved("[station]\n[buttons]\nbutton1 =\nbutton2 =\nbutton3 =\n", *SILVER_CITY)
        got = button_list(cfg(text))
        self.assertEqual([b["label"] for b in got], ["Weather Service", "Weather.com", "Weather Underground", "Windy"])
        self.assertTrue(all(b.get("target") for b in got))
        self.assertTrue(all("32.7701" in b["url"] and "-108.2803" in b["url"] for b in got))

    def test_the_old_shipped_radar_is_replaced(self):
        text = saved(f"[station]\n[buttons]\nbutton1 = {place.OLD_DEFAULT}\nbutton2 =\n", *SILVER_CITY)
        self.assertNotIn("<lat>", text)
        self.assertEqual(len(button_list(cfg(text))), 4)

    def test_outside_the_us_there_is_no_weather_service(self):
        text = saved("[station]\n[buttons]\n", 51.5, -0.12, covers=lambda la, lo: False)
        self.assertEqual([b["label"] for b in button_list(cfg(text))], ["Weather.com", "Weather Underground", "Windy"])

    def test_config_ini_keeps_no_place_and_the_buttons_follow_it(self):
        first = saved("[station]\n[buttons]\n", *SILVER_CITY)
        self.assertNotIn("32.77", first.split("[buttons]")[1])
        moved = saved(first, 35.0844, -106.6504)
        self.assertTrue(all("35.0844,-106.6504" in b["url"] or "lat=35.0844&lon=-106.6504" in b["url"]
                            for b in button_list(cfg(moved))))

    def test_moving_out_of_the_us_takes_the_weather_service_off(self):
        first = saved("[station]\n[buttons]\n", *SILVER_CITY)
        moved = saved(first, 51.5, -0.12, covers=lambda la, lo: False)
        self.assertEqual(len(button_list(cfg(moved))), 3)

    def test_a_button_needing_the_place_waits_for_one(self):
        self.assertEqual(button_list(cfg("[buttons]\nbutton1 = " + place.buttons_for(False)[0])), [])

    def test_one_changed_by_hand_makes_them_all_yours(self):
        first = saved("[station]\n[buttons]\n", *SILVER_CITY)
        mine = wizard.set_values(first, "buttons", {"button5": "Webcam | https://example.com/cam"})
        self.assertEqual(saved(mine, 51.5, -0.12, covers=lambda la, lo: False), wizard.set_values(
            mine, "station", {"latitude": "51.5", "longitude": "-0.12"}))

    def test_unknown_coverage_keeps_what_was_there(self):
        first = saved("[station]\n[buttons]\n", *SILVER_CITY)
        again = saved(first, *SILVER_CITY, covers=lambda la, lo: None)
        self.assertIn("Weather Service", again)

    def test_no_place_no_buttons(self):
        self.assertIsNone(place.buttons_after(cfg("[station]\n"), cfg("[station]\n")))


class TheDashboard(unittest.TestCase):
    def test_has_no_pane_and_every_button_opens_a_window(self):
        page = (HERE / "weather.html").read_text(encoding="utf-8")
        for gone in ("lower-frame", "<iframe id=\"lower", "chooseLower", "third-party cookie"):
            self.assertNotIn(gone, page)
        self.assertIn("a.target = windowName(b)", page)

    def test_new_installs_start_with_no_broken_button(self):
        example = (HERE / "config.ini.example").read_text(encoding="utf-8")
        self.assertNotIn("<lat>", example)
        self.assertEqual(button_list(cfg(example.split("[buttons]")[0].split("\n[")[0] + "\n[buttons]\n" +
                                         example.split("[buttons]\n")[1].split("\n[")[0])), [])



class ThePlaceIsSavedWhole(unittest.TestCase):
    def test_a_longitude_past_100_keeps_its_decimals(self):
        text = wizard.apply_setup("[station]\n", {"station": {"latitude": 32.77012, "longitude": -108.28031, "elevation_ft": 5935}})
        self.assertIn("latitude = 32.77012", text)
        self.assertIn("longitude = -108.28031", text)
        self.assertIn("elevation_ft = 5935\n", text)


if __name__ == "__main__":
    unittest.main()
