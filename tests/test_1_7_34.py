"""1.7.34: the Sun & moon card gives, for each solstice and equinox, where the sun rises on a
compass and how high it stands at noon, plus where true south is on a compass (Akien
2026-12-27, from Earthships: "degrees off magnetic north for sunrise, and degrees of angle
for the deepest angle at noon").

The page has no JS engine here, so this reads NOAA's coefficients out of weather.html and
redoes the World Magnetic Model sum in Python, against NOAA's own test values: a typo in a
coefficient is the bug that would turn a compass the wrong way. (The JS itself was checked
against the same values in headless Chrome when it was written: worst 0.005 degrees.)"""
import json
import math
import re
import subprocess
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
PAGE = (HERE / "sky.js").read_text(encoding="utf-8")   # 1.8: the sun and moon moved here from weather.html

# NOAA WMM2025_TestValues.txt: decimal year, km, latitude, longitude, declination.
NOAA = [
    (2025.000000, 28, 89, -121, -99.77),
    (2025.000000, 48, 80, -96, -29.91),
    (2025.000000, 54, 82, 87, 54.89),
    (2025.000000, 65, 43, 93, 0.50),
    (2025.000000, 51, -33, 109, -5.49),
    (2025.000000, 39, -59, -8, -15.75),
    (2025.000000, 3, -50, -103, 27.96),
    (2025.000000, 94, -29, -110, 15.74),
    (2025.000000, 66, 14, 143, -0.19),
    (2025.000000, 18, 0, 21, 1.29),
    (2025.500000, 6, -36, -137, 20.28),
    (2025.500000, 63, 26, 81, 0.51),
    (2025.500000, 69, 38, -144, 12.93),
    (2025.500000, 50, -70, -133, 57.21),
    (2025.500000, 8, -52, -75, 14.91),
    (2025.500000, 8, -66, 17, -33.14),
    (2025.500000, 22, -37, 140, 9.28),
    (2025.500000, 40, -12, -129, 10.76),
    (2025.500000, 44, 33, -118, 11.10),
    (2025.500000, 50, -81, -67, 28.13),
    (2026.000000, 74, -57, 3, -22.51),
    (2026.000000, 46, -24, -122, 14.01),
    (2026.000000, 69, 23, 63, 1.17),
    (2026.000000, 33, -3, -147, 9.71),
    (2026.000000, 47, -72, -22, -6.32),
    (2026.000000, 62, -14, 99, -1.43),
    (2026.000000, 83, 86, -46, -30.61),
    (2026.000000, 82, -64, 87, -81.74),
    (2026.000000, 34, -19, 43, -14.98),
    (2026.000000, 56, -81, 40, -59.77),
    (2026.500000, 14, 0, 80, -3.10),
    (2026.500000, 12, -82, -68, 29.79),
    (2026.500000, 44, -46, -42, -11.36),
    (2026.500000, 43, 17, 52, 1.19),
    (2026.500000, 64, 10, 78, -1.53),
    (2026.500000, 12, 33, -145, 11.96),
    (2026.500000, 12, -79, 115, -137.58),
    (2026.500000, 14, -33, -114, 18.12),
    (2026.500000, 19, 29, 66, 2.24),
    (2026.500000, 86, -11, 167, 10.24),
    (2027.000000, 37, -66, -5, -17.22),
    (2027.000000, 67, 72, -115, 13.73),
    (2027.000000, 44, 22, 174, 6.46),
    (2027.000000, 54, 54, 178, 0.63),
    (2027.000000, 57, -43, 50, -48.27),
    (2027.000000, 44, -43, -111, 24.31),
    (2027.000000, 12, -63, 178, 57.87),
    (2027.000000, 38, 27, -169, 8.48),
    (2027.000000, 61, 59, -77, -16.48),
    (2027.000000, 67, -47, -32, -13.52),
    (2027.500000, 8, 62, 53, 19.39),
    (2027.500000, 77, -68, -7, -16.19),
    (2027.500000, 98, -5, 159, 7.79),
    (2027.500000, 34, -29, -107, 15.64),
    (2027.500000, 60, 27, 65, 1.85),
    (2027.500000, 73, -72, 95, -102.64),
    (2027.500000, 96, -46, -85, 17.93),
    (2027.500000, 0, -13, -59, -17.49),
    (2027.500000, 16, 66, -178, 0.37),
    (2027.500000, 72, -87, 38, -65.44),
    (2028.000000, 49, 20, 167, 5.10),
    (2028.000000, 71, 5, -13, -6.47),
    (2028.000000, 95, 14, 65, -0.51),
    (2028.000000, 86, -85, -79, 41.09),
    (2028.000000, 30, -36, -64, -4.65),
    (2028.000000, 75, 79, 125, -18.59),
    (2028.000000, 21, 6, -32, -14.34),
    (2028.000000, 1, -76, -75, 29.87),
    (2028.000000, 45, -46, -41, -11.68),
    (2028.000000, 11, -22, -21, -23.24),
    (2028.500000, 28, 54, -120, 15.43),
    (2028.500000, 68, -58, 156, 41.57),
    (2028.500000, 39, -65, -88, 29.45),
    (2028.500000, 27, -23, 81, -13.27),
    (2028.500000, 11, 34, 0, 1.57),
    (2028.500000, 72, -62, 65, -67.87),
    (2028.500000, 55, 86, 70, 67.64),
    (2028.500000, 59, 32, 163, 0.15),
    (2028.500000, 65, 48, 148, -9.55),
    (2028.500000, 95, 30, 28, 4.56),
    (2029.000000, 95, -60, -59, 8.58),
    (2029.000000, 95, -70, 42, -55.06),
    (2029.000000, 50, 87, -154, -73.48),
    (2029.000000, 58, 32, 19, 4.11),
    (2029.000000, 57, 34, -13, -1.89),
    (2029.000000, 38, -76, 49, -64.28),
    (2029.000000, 49, -50, -179, 32.11),
    (2029.000000, 90, -55, -171, 38.65),
    (2029.000000, 41, 42, -19, -4.13),
    (2029.000000, 19, 46, -22, -5.65),
    (2029.500000, 31, 13, -132, 9.04),
    (2029.500000, 93, -2, 158, 7.09),
    (2029.500000, 51, -76, 40, -56.34),
    (2029.500000, 64, 22, -132, 10.23),
    (2029.500000, 26, -65, 55, -63.48),
    (2029.500000, 66, -21, 32, -14.63),
    (2029.500000, 18, 9, -172, 9.24),
    (2029.500000, 63, 88, 26, 36.52),
    (2029.500000, 33, 17, 5, 0.89),
    (2029.500000, 77, -18, 138, 4.45),
]


def coefficients():
    m = re.search(r"const WMM2025 = (\[.*?\]\]);", PAGE, re.S)
    return json.loads(re.sub(r"\s+", "", m.group(1)))


def declination(cof, lat, lon, km, year):
    a, f, re_ = 6378.137, 1 / 298.257223563, 6371.2
    e2 = f * (2 - f)
    phi, lam = math.radians(lat), math.radians(lon)
    rc = a / math.sqrt(1 - e2 * math.sin(phi) ** 2)
    p, z = (rc + km) * math.cos(phi), (rc * (1 - e2) + km) * math.sin(phi)
    r = math.hypot(p, z)
    pc = math.asin(z / r)
    x, s = math.sin(pc), math.cos(pc)
    P = [[0.0] * 14 for _ in range(14)]
    dP = [[0.0] * 14 for _ in range(14)]
    P[0][0] = 1.0
    for n in range(1, 13):
        for m in range(n + 1):
            if n == m:
                P[n][n] = (1.0 if n == 1 else math.sqrt((2 * n - 1) / (2 * n))) * s * P[n - 1][n - 1]
            else:
                back = math.sqrt((n - 1) ** 2 - m * m) * P[n - 2][m] if n >= 2 and m <= n - 2 else 0
                P[n][m] = ((2 * n - 1) * x * P[n - 1][m] - back) / math.sqrt(n * n - m * m)
            dP[n][m] = -(n * x * P[n][m] - math.sqrt(n * n - m * m) * P[n - 1][m]) / s
    dt = year - 2025
    X = Y = Z = 0.0
    for n, m, g, h, gd, hd in cof:
        g, h, k = g + dt * gd, h + dt * hd, (re_ / r) ** (n + 2)
        c, sn = math.cos(m * lam), math.sin(m * lam)
        X -= k * (g * c + h * sn) * dP[n][m]
        Y += k * m * (g * sn - h * c) * P[n][m] / s
        Z -= (n + 1) * k * (g * c + h * sn) * P[n][m]
    return math.degrees(math.atan2(Y, X * math.cos(pc - phi) - Z * math.sin(pc - phi)))


class TheCompassCorrection(unittest.TestCase):
    def test_the_page_carries_the_whole_model(self):
        cof = coefficients()
        self.assertEqual(len(cof), 90)                      # degree 12: 2 + 3 + ... + 13
        self.assertEqual(cof[0], [1, 0, -29351.8, 0, 12, 0])
        self.assertEqual(cof[-1], [12, 12, -0.7, 0.2, -0.1, -0.1])

    def test_it_gives_noaas_test_values(self):
        cof = coefficients()
        for year, km, lat, lon, want in NOAA:
            # NOAA prints two decimals.
            self.assertLess(abs(declination(cof, lat, lon, km, year) - want), 0.006, (lat, lon))

    def test_the_js_does_the_same_sum(self):
        js = PAGE[PAGE.index("function declination("):]
        js = js[:js.index("\n  }\n")]
        for piece in ["6378.137", "1 / 298.257223563", "6371.2", "(Re / r) ** (n + 2)",
                      "X * Math.cos(pc - phi) - Z * Math.sin(pc - phi)"]:
            self.assertIn(piece, js)
        # Past the model's five years it says nothing rather than something stale.
        self.assertIn("if (!(year >= 2025 && year < 2030)) return null;", js)


class TheSunAngles(unittest.TestCase):
    def test_the_year_of_daylight_shows_them(self):
        body = PAGE[PAGE.index("function yearOfDaylight("):]
        body = body[:body.index("\n}\n")]
        self.assertIn("${sunAngles(station, these, NAMES, now)}", body)
        angles = PAGE[PAGE.index("function sunAngles("):]
        angles = angles[:angles.index("\n}\n")]
        self.assertIn("Sunrise on a compass", angles)
        self.assertIn("Noon sun height", angles)
        self.assertIn("on a compass: ${bearing(south ? 180 : 0)}", angles)
        self.assertIn("For a flat horizon", angles)

    def test_sunrise_and_noon_numbers(self):
        # The page's formulas: sunrise azimuth at the standard -0.833 degree horizon, noon
        # height 90 - |latitude - declination|. At 33 N: about 61, 89, 118 degrees true, and
        # 80, 57, 34 degrees high.
        def rise(lat, dec):
            h = -0.833
            c = (math.sin(math.radians(dec)) - math.sin(math.radians(h)) * math.sin(math.radians(lat))) \
                / (math.cos(math.radians(h)) * math.cos(math.radians(lat)))
            return math.degrees(math.acos(c))
        self.assertEqual([round(rise(33, d)) for d in (23.44, 0, -23.44)], [61, 89, 118])
        self.assertEqual([round(90 - abs(33 - d)) for d in (23.44, 0, -23.44)], [80, 57, 34])
        angles = PAGE[PAGE.index("function sunAngles("):]
        self.assertIn("(sin(sun.dec) - sin(-0.833) * sin(lat)) / (cos(-0.833) * cos(lat))", angles)
        self.assertIn("90 - Math.abs(lat - sun.dec)", angles)


class TheJsItself(unittest.TestCase):
    """1.8 carries qjs, so the JS the page and the station run is now run here too."""

    def test_the_js_gives_noaas_test_values(self):
        from cc0ac import render
        cases = json.dumps([[lat, lon, km, year] for year, km, lat, lon, _ in NOAA])
        run = subprocess.run(render.command() + ["--std", "-I", str(render.SKY_JS), "-e",
                             f"print(JSON.stringify({cases}.map(c => CC0AC_SKY.declination(c[0], c[1], c[2], c[3]))))"],
                             capture_output=True, text=True, encoding="utf-8", timeout=30)
        got = json.loads(run.stdout)
        for (year, km, lat, lon, want), g in zip(NOAA, got):
            self.assertLess(abs(g - want), 0.006, (lat, lon, g, want))


if __name__ == "__main__":
    unittest.main()
