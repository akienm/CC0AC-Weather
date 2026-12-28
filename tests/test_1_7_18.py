"""1.7.18: the Sun & moon card ends with a year of daylight at the station, solstices and
equinoxes marked, a dot for today and what comes next (Akien 2026-12-20: "a timeline that
shows where we are with solstices and equinoxes"; picked the daylight curve).

The page has no JS engine here, so this reads the Meeus tables out of weather.html and
redoes the sum in Python: a typo in a coefficient is the bug that would move a date."""
import datetime
import json
import math
import re
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
PAGE = (HERE / "weather.html").read_text(encoding="utf-8")
SKY = (HERE / "sky.js").read_text(encoding="utf-8")   # 1.8: the sun and moon moved here, shared with the station


def table(name):
    m = re.search(r"const " + name + r" = (\[.*?\]\]);", SKY, re.S)
    return json.loads(re.sub(r"\s+", "", m.group(1)))


def seasons(year):
    terms, mean = table("SEASON_TERMS"), table("SEASON_MEAN")
    y, out = (year - 2000) / 1000, []
    for a, b, c, d, e in mean:
        jde0 = a + b * y + c * y * y + d * y ** 3 + e * y ** 4
        t = (jde0 - 2451545) / 36525
        w = math.radians(35999.373 * t - 2.47)
        dl = 1 + 0.0334 * math.cos(w) + 0.0007 * math.cos(2 * w)
        s = sum(A * math.cos(math.radians(B + C * t)) for A, B, C in terms)
        jd = jde0 + 0.00001 * s / dl - 69 / 86400
        out.append(datetime.datetime(1970, 1, 1) + datetime.timedelta(days=jd - 2440587.5))
    return out


# Published UTC times (USNO): March equinox, June solstice, September equinox, December solstice.
PUBLISHED = {
    2024: ["2024-03-20 03:06", "2024-06-20 20:51", "2024-09-22 12:44", "2024-12-21 09:20"],
    2025: ["2025-03-20 09:01", "2025-06-21 02:42", "2025-09-22 18:19", "2025-12-21 15:03"],
}


class TheYearOfDaylight(unittest.TestCase):
    def test_the_tables_give_the_published_times(self):
        for year, want in PUBLISHED.items():
            for got, w in zip(seasons(year), want):
                w = datetime.datetime.strptime(w, "%Y-%m-%d %H:%M")
                self.assertLess(abs((got - w).total_seconds()), 120, (year, got, w))

    def test_the_sun_and_moon_card_draws_it(self):
        card = PAGE[PAGE.index("function skyCard("):]
        card = card[:card.index("\n}\n")]
        self.assertIn("yearOfDaylight(station, new Date())", card)
        self.assertIn("function yearOfDaylight(", SKY)

    def test_the_south_and_the_tropics_name_their_own_seasons(self):
        body = SKY[SKY.index("function yearOfDaylight("):]
        self.assertIn("'summer solstice']", body)          # north: December is winter
        self.assertIn("'winter solstice', 'spring equinox', 'summer solstice'", body)
        self.assertIn("'December solstice'", body)           # within 10° of the equator


if __name__ == "__main__":
    unittest.main()
