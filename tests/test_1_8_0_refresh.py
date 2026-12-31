"""1.8 refresh (SPEC 3.5.3): a new reading is laid over the page in place.

Runs the real weather.html in headless Chrome over a small station, with the clock frozen;
skipped where there's no Chrome (the station itself needs none)."""

import json
import shutil
import subprocess
import tempfile
import unittest
import unittest.mock
from datetime import datetime, timedelta, timezone
from pathlib import Path

from cc0ac import display

HERE = Path(__file__).resolve().parent.parent
CHROME = next((c for c in ("google-chrome", "chromium", "chromium-browser") if shutil.which(c)), None)
NOW = datetime(2026, 12, 28, 20, 20, tzinfo=timezone.utc)

FREEZE = """(() => { const T = %d; const D = Date;
  class F extends D { constructor(...a) { super(...(a.length ? a : [T])); } static now() { return T; } }
  window.Date = F; })();""" % int(NOW.timestamp() * 1000)


def forecast():
    start = NOW.replace(minute=0)
    hours = [{"start": (start + timedelta(hours=i)).isoformat(), "day": 6 < ((i + 13) % 24) < 18, "temp_f": 50 - i % 12,
              "pop": 0, "humidity_pct": 20, "wind_mph": 10, "wind_from": "SE", "sky": "Sunny"} for i in range(48)]
    names = ["This Afternoon", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
    days = [{"name": n, "start": (start + timedelta(days=i)).isoformat(), "day": True, "temp_f": 50 + i, "pop": 0,
             "wind": "10 mph", "wind_from": "SE", "sky": "Sunny", "detail": f"Sunny on {n}."} for i, n in enumerate(names)]
    return {"hourly": {"updated": NOW.isoformat(), "periods": hours},
            "daily": {"updated": NOW.isoformat(), "periods": days}, "errors": {}, "alerts": []}


def moved():
    f = forecast()
    f["daily"]["periods"].pop(0)
    f["daily"]["updated"] = "2026-12-29T07:00:00Z"
    return f


@unittest.skipUnless(CHROME, "no headless Chrome here")
class Refresh(unittest.TestCase):

    def page(self, then: str, next_forecast: dict | None = None) -> dict:
        """Draw the page, run `then` (JavaScript) after the first draw, return what it reports.
        next_forecast: the station's values with it, as window.NEXT_VALUES (a later values.js)."""
        out = Path(tempfile.mkdtemp())
        data = Path(tempfile.mkdtemp())
        current = {"title": "Test", "version": "1.8.0/1", "written": "2026-12-28T20:17:38Z",
                   "station": {"latitude": 32.8, "longitude": -108.3}, "units": {"temperature": "f"},
                   "zambretti": "Fine weather", "advisories": [], "sensor_cards": {},
                   "sensors": [{"sensor_id": "1", "type": "Atlas", "name": "Atlas", "updated": "2026-12-28T20:17:38Z",
                                "fields": {"temp_f": 50.0, "humidity_pct": 19, "wind_mph": 8}}]}
        for name, doc in (("current", current), ("forecast", forecast())):
            (data / f"{name}.json").write_text(json.dumps(doc))
            (out / f"{name}.js").write_text(f"window.ACURITE_{name.upper()} = {json.dumps(doc)};")
        for f in ("weather.html", "theme.css", "units.js", "render.js", "sky.js"):
            shutil.copy(HERE / f, out / f)
        (out / "display.js").write_bytes(display.display_js(None))
        (out / "values.js").write_bytes(display.values_js(data))
        (out / "freeze.js").write_text(FREEZE)
        if next_forecast:
            (data / "forecast.json").write_text(json.dumps(next_forecast))
            (out / "next.js").write_text("window.NEXT_VALUES = " + display.values_js(data).decode()
                                         .split("=", 1)[1].strip().rstrip(";") + ";")
        else:
            (out / "next.js").write_text("")
        (out / "then.js").write_text("setTimeout(() => { const r = {};\n" + then +
                                     "\n setTimeout(() => document.body.insertAdjacentHTML('beforeend', "
                                     "'<pre id=\"result\">' + JSON.stringify(r) + '</pre>'), 50); }, 1500);")
        page = (HERE / "weather.html").read_text()
        i = page.index("<script")
        page = page[:i] + '<script src="freeze.js"></script>\n' + page[i:]
        page = page.replace("</body>", '<script src="next.js"></script><script src="then.js"></script></body>')
        (out / "weather.html").write_text(page)
        run = subprocess.run([CHROME, "--headless=new", "--disable-gpu", "--no-sandbox", "--allow-file-access-from-files",
                              "--virtual-time-budget=8000", "--window-size=1400,3000", "--dump-dom",
                              (out / "weather.html").as_uri()], capture_output=True, text=True, timeout=90)
        start = run.stdout.find('<pre id="result">')
        self.assertNotEqual(start, -1, run.stderr[-500:])
        import html
        return json.loads(html.unescape(run.stdout[start + 17:run.stdout.index("</pre>", start)]))

    def test_a_new_reading_changes_only_what_changed(self):
        r = self.page("""
          const temp = () => document.querySelector('#p-outdoor [data-n="atlas.temperature"]');
          const was = temp(); r.before = was.textContent;
          const strip = document.querySelector('#p-hourly .hours'); strip.scrollLeft = 300; r.scroll = strip.scrollLeft;
          document.querySelectorAll('#p-daily details')[2].open = true;
          let added = 0, removed = 0;
          new MutationObserver(ms => ms.forEach(m => { added += m.addedNodes.length; removed += m.removedNodes.length; }))
            .observe(document.getElementById('grid'), { childList: true, subtree: true });
          const cur = window.ACURITE_CURRENT, v = window.CC0AC_VALUES;
          cur.written = v['database.wrangler.written'] = '2026-12-28T20:19:38Z';
          v['database.atlas.temperature'] += 3.2; cur.sensors[0].fields.temp_f += 3.2;
          drawCurrent(); drawForecast();
          r.after = temp().textContent;
          r.sameNode = temp() === was; r.added = added; r.removed = removed;
          r.scrollAfter = document.querySelector('#p-hourly .hours').scrollLeft;
          r.open = [...document.querySelectorAll('#p-daily details')].map(d => d.open);""")
        self.assertEqual((r["added"], r["removed"]), (0, 0))
        self.assertEqual((r["before"], r["after"]), ("50.0", "53.2"))
        self.assertTrue(r["sameNode"])
        self.assertGreater(r["scroll"], 0)
        self.assertEqual(r["scrollAfter"], r["scroll"])
        self.assertEqual(r["open"], [False, False, True, False, False, False, False])

    def test_an_open_day_stays_open_when_the_days_move_up(self):
        r = self.page("""
          [...document.querySelectorAll('#p-daily details')].find(d => d.textContent.includes('Wednesday')).open = true;
          r.first = document.querySelector('#p-daily summary span').textContent;
          const fc = window.ACURITE_FORECAST;
          fc.daily.periods.shift(); fc.daily.updated = '2026-12-29T07:00:00Z';
          window.CC0AC_VALUES = window.NEXT_VALUES;
          drawForecast();
          r.firstAfter = document.querySelector('#p-daily summary span').textContent;
          r.open = [...document.querySelectorAll('#p-daily details')].filter(d => d.open)
                   .map(d => d.querySelector('summary span').textContent);""", next_forecast=moved())
        self.assertEqual((r["first"], r["firstAfter"]), ("This Afternoon", "Tuesday"))
        self.assertEqual(r["open"], ["Wednesday"])

    def test_a_page_left_open_loads_an_updated_station_once(self):
        r = self.page("""
          const had = sessionStorage.getItem('layout');
          r.layoutsMatch = window.CC0AC_VALUES['display.layout'] === window.CC0AC_DISPLAY.layout;
          r.reloaded = had;
          if (!had) { window.CC0AC_VALUES['display.layout'] = 'updated1'; afterCurrent(); r.stayed = true; }
          else { window.CC0AC_VALUES['display.layout'] = had; r.second = newLayout(); }""")
        self.assertTrue(r["layoutsMatch"])
        self.assertEqual(r["reloaded"], "updated1")   # this report is from the page after the reload
        self.assertNotIn("stayed", r)
        self.assertFalse(r["second"])                  # the same layout again: no second reload


class Layout(unittest.TestCase):

    def test_the_layout_follows_the_display_files(self):
        own = Path(tempfile.mkdtemp())
        shipped = display.layout(None)
        self.assertEqual(display.layout(own), shipped)
        (own / "display").mkdir()
        (own / "display" / "card_room.html").write_text("<b>mine</b>\n")
        self.assertNotEqual(display.layout(own), shipped)
        self.assertIn(b'"display.layout":"' + display.layout(own).encode(), display.values_js(own, own))

    def test_the_layout_follows_the_release(self):
        before = display.layout(None)
        version = Path(tempfile.mkdtemp()) / "VERSION"
        version.write_text("9.9.9/1\n")
        with unittest.mock.patch.object(display, "VERSION", version):
            self.assertNotEqual(display.layout(None), before)


if __name__ == "__main__":
    unittest.main()
