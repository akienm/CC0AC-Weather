"""1.8.3 (issue #14): a Maps pane, the Weather Service's radar, satellite and forecast maps by
default where it forecasts ([maps] for your own), and today's high and low beside the Outdoor
card's temperature ([layout] high_low)."""
import configparser
import json
import re
import tempfile
import unittest
from datetime import date
from pathlib import Path

from cc0ac import display, names, render, wizard
from cc0ac.config import DEFAULT_MAPS, map_list, map_radar
from cc0ac.layout import LAYOUT, high_low

NOW = 1798489200000     # 2026-12-28T20:20:00Z


def cfg(text=""):
    c = configparser.ConfigParser(interpolation=None)
    c.read_string(text)
    return c


def text(html):
    """The markup without the renderer's live-number spans."""
    return re.sub(r"<span data-n=[^>]*>([^<]*)</span>", r"\1", html)


def draw(root, current=None, settings="", **docs):
    """settings: the station's config text, its display settings ([display.card_outdoor] high_low ...)."""
    folder = Path(tempfile.mkdtemp())
    doc = {"title": "T", "version": "1.8.3/1", "station": {"latitude": 40.44, "longitude": -80.0},
           "units": {"temperature": "f"}, "sensor_cards": {},
           "sensors": [{"sensor_id": "1", "type": "Atlas", "name": "Atlas", "updated": "2026-12-28T20:17:00Z",
                        "fields": {"temp_f": 50.0}}]}
    doc.update(current or {})
    (folder / "current.json").write_text(json.dumps(doc))
    for name, d in docs.items():
        (folder / f"{name}.json").write_text(json.dumps(d))
    values = names.gather(folder)
    mp = display.load(cfg=cfg(settings))
    return render.render({"files": mp["files"], "units": mp["units"], "root": root,
                          "surface": "dashboard", "values": names.as_database(values), "now": NOW})


class MapsSettings(unittest.TestCase):
    def test_none_set_is_the_shipped_set(self):
        self.assertEqual(map_list(cfg()), DEFAULT_MAPS)
        self.assertEqual([m["label"] for m in DEFAULT_MAPS],
                         ["Radar", "Satellite", "12 hours", "24 hours", "36 hours", "48 hours",
                          "Day 1", "Day 2", "Day 3"])
        self.assertTrue(all(m["us"] for m in DEFAULT_MAPS))

    def test_your_own_in_number_order_with_links(self):
        got = map_list(cfg("[maps]\nmap10 = Ten | https://t/10.png\nmap2 = Two | https://t/2.gif | Link=https://t/page\n"
                           "map3 =\nmap4 = no picture\nradar = kdix\n"))
        self.assertEqual(got, [{"label": "Two", "url": "https://t/2.gif", "link": "https://t/page"},
                               {"label": "Ten", "url": "https://t/10.png"}])
        self.assertEqual(map_radar(cfg("[maps]\nradar = kdix\n")), "KDIX")
        self.assertEqual(map_radar(cfg("[maps]\nradar = nope!\n")), "")

    def test_map1_none_is_no_maps(self):
        self.assertEqual(map_list(cfg("[maps]\nmap1 = none\n")), [])

    def test_maps_is_on_the_dashboard_by_default_and_high_low_off(self):
        self.assertEqual(LAYOUT["dashboard"][-1], "maps")
        self.assertIs(high_low(cfg()), False)
        self.assertIs(high_low(cfg("[layout]\nhigh_low = yes\n")), True)
        self.assertIs(high_low(cfg("[layout]\nhigh_low = maybe\n")), False)

    def test_the_setup_page_saves_high_low_only_when_on(self):
        on = wizard.layout_values("[layout]\n", {"high_low": True})
        self.assertIn("high_low = true", on)
        self.assertNotIn("high_low", wizard.layout_values(on, {"high_low": False}))
        with self.assertRaises(ValueError):
            wizard.layout_values("", {"high_low": "yes"})


class MapsPane(unittest.TestCase):
    def test_in_the_us_the_shipped_maps_with_the_nearest_radar(self):
        out = draw("pane_maps", {"maps": DEFAULT_MAPS}, forecast={"radar": "KPBZ"})
        self.assertEqual(out["errors"], [])
        html = out["html"]
        self.assertIn('<div class="card outdoor maps">', html)
        self.assertEqual(html.count("<button"), 9)
        self.assertEqual(html.count("<figure"), 9)
        self.assertEqual(html.count(" hidden"), 8)          # one at a time
        bucket = NOW // 600000
        self.assertIn(f'src="https://radar.weather.gov/ridge/standard/KPBZ_loop.gif?t={bucket}"', html)
        self.assertIn('href="https://radar.weather.gov/station/KPBZ/standard"', html)
        self.assertNotIn("{radar}", html)

    def test_your_radar_wins(self):
        html = draw("pane_maps", {"maps": DEFAULT_MAPS[:1], "map_radar": "KDIX"}, forecast={"radar": "KPBZ"})["html"]
        self.assertIn("KDIX_loop.gif", html)

    def test_outside_the_us_the_shipped_maps_show_nothing(self):
        out = draw("pane_maps", {"maps": DEFAULT_MAPS}, forecast={})
        self.assertEqual(out["errors"], [])
        self.assertNotIn("<figure", out["html"])

    def test_your_own_show_anywhere_with_the_place_filled_in(self):
        maps = [{"label": "Here & now", "url": "https://m.test/{lat},{lon}.png?a=1"}, {"label": "R", "url": "https://m.test/{radar}.gif"}]
        html = draw("pane_maps", {"maps": maps}, forecast={})["html"]
        self.assertIn(f'src="https://m.test/40.4400,-80.0000.png?a=1&amp;t={NOW // 600000}"', html)
        self.assertIn("Here &amp; now", html)
        self.assertNotIn("m.test/{radar}", html)            # no radar known: left out
        self.assertEqual(html.count("<figure"), 1)

    def test_the_page_draws_and_lays_it_out(self):
        page = (Path(__file__).resolve().parent.parent / "weather.html").read_text()
        self.assertIn('<div class="pane" id="p-maps"></div>', page)
        self.assertIn("drawUnit('pane_maps')", page)


class HighLow(unittest.TestCase):
    CLIMATE = {"today": date.today().isoformat(), "sensors": [{"id": "1", "name": "Atlas", "high": 61.4, "low": 38.6}]}

    def test_off_by_default(self):
        out = draw("pane_outdoor", climate=self.CLIMATE)
        self.assertEqual(out["errors"], [])
        self.assertNotIn("high-low", out["html"])

    def test_on_beside_the_temperature(self):
        out = draw("pane_outdoor", climate=self.CLIMATE, settings="[display.card_outdoor]\nhigh_low = true\n")
        self.assertEqual(out["errors"], [])
        self.assertIn('<div class="high-low" title="Today\'s high and low"><div>▲ 61°</div><div>▼ 39°</div></div>',
                      text(out["html"]))
        self.assertIn('data-n="atlas.high_today"', out["html"])     # kept fresh between redraws

    def test_on_in_celsius(self):
        out = draw("pane_outdoor", {"units": {"temperature": "c"}}, climate=self.CLIMATE, settings="[display.card_outdoor]\nhigh_low = true\n")
        self.assertIn("<div>▲ 16°</div><div>▼ 4°</div>", text(out["html"]))

    def test_not_yesterdays(self):
        old = dict(self.CLIMATE, today="2000-01-01")
        self.assertNotIn("high-low", draw("pane_outdoor", climate=old, settings="[display.card_outdoor]\nhigh_low = true\n")["html"])


if __name__ == "__main__":
    unittest.main()
