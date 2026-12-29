"""1.8.0: the charts page's order as a unit (display/charts.ini, page_charts.html). The drawing
stays charts.html's own code (SPEC.md 3.3); these keep the two in step."""

import re
import unittest
from pathlib import Path

from cc0ac import display, render

ROOT = Path(__file__).resolve().parent.parent
PAGE = (ROOT / "charts.html").read_text(encoding="utf-8")


def placed(own=None):
    mp = display.load(own)
    out = render.render({"files": mp["files"], "units": mp["units"], "root": "page_charts",
                         "surface": "charts", "values": {}, "now": 0})
    return out, re.findall(r'data-kind="chart" data-of="([a-z0-9_]+)"', out["html"])


class ChartsOrder(unittest.TestCase):
    def test_the_shipped_order_is_the_pages_own(self):
        out, names = placed()
        self.assertEqual(out["errors"], [])
        order = re.findall(r'"([a-z]+)"', re.search(r"const ORDER = \[(.*?)\];", PAGE).group(1))
        self.assertEqual(names, order)
        self.assertEqual(len(names), 12)

    def test_every_placed_chart_has_its_drawing(self):
        body = PAGE[PAGE.index("const CHARTS = {"):PAGE.index("for (const k of LAYOUT.order)")]
        drawn = re.findall(r"^    ([a-z]+): \(\) =>", body, re.M)
        self.assertEqual(sorted(drawn), sorted(placed()[1]))

    def test_an_owner_moves_and_drops(self):
        import tempfile
        own = Path(tempfile.mkdtemp())
        (own / "display").mkdir()
        (own / "display" / "page_charts.html").write_text("<h2>Mine</h2>{{chart humidity}}{{chart outdoor}}", encoding="utf-8")
        out, names = placed(own)
        self.assertEqual(names, ["humidity", "outdoor"])
        self.assertTrue(out["html"].startswith("<h2>Mine</h2>"))

    def test_the_page_draws_into_the_places(self):
        # Each card goes into its chart's place, in the station's clock, with uPlot's labels too.
        self.assertIn("document.getElementById(\"charts\").innerHTML = LAYOUT.html;", PAGE)
        self.assertIn("...TIME_OPTS, ...opts", PAGE)
        # A browser's own date words appear only behind a missing station clock (T is null).
        lines = PAGE.splitlines()
        for i, line in enumerate(lines):
            if "toLocale" in line:
                self.assertIn("T ?", lines[i - 1] + line, line)


if __name__ == "__main__":
    unittest.main()
