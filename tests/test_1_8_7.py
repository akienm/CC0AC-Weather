"""1.8.7: the editor, step 1 (SPEC 3.10): look, don't touch. The renderer measures what each
display element reads itself (by_unit), formats included, and the station serves /editor to
its own network only, never publishing it."""
import configparser
import http.server
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from tempfile import TemporaryDirectory

from cc0ac import display, render, web

HERE = Path(__file__).resolve().parent.parent
NOW = 1798489200000


def draw(files, units, root, values, **kw):
    return render.render({"files": files, "units": units, "root": root, "surface": "dashboard",
                          "values": values, "now": NOW, **kw})


class WhoReadsWhat(unittest.TestCase):
    def test_a_row_reads_its_own_names_and_its_card_only_its_own(self):
        files = {"card": "{{=database.a.title}}{{@children}}", "row.x": "{{=database.a.temperature}} {{if database.a.humidity}}h{{end}}"}
        units = {"card": {"kind": "card", "children": "row.x"}, "row.x": {"kind": "row"}}
        out = draw(files, units, "card", {"database.a.title": "A", "database.a.temperature": 50,
                                          "database.a.humidity": 20})
        self.assertEqual(out["errors"], [])
        self.assertEqual(out["by_unit"]["card"], ["database.a.title"])
        self.assertEqual(out["by_unit"]["row.x"], ["database.a.humidity", "database.a.temperature"])
        self.assertEqual(sorted(out["used"]), sorted(set(out["by_unit"]["card"]) | set(out["by_unit"]["row.x"])))

    def test_what_a_format_reads_for_itself_is_read_by_its_element(self):
        # The map gallery is handed only maps.count; the pictures it reads count as read.
        m = display.load()
        values = {"database.maps.count": 1, "database.maps.0.label": "Radar",
                  "database.maps.0.url": "https://example.com/r.gif", "database.maps.0.link": "https://example.com/"}
        out = draw(m["files"], m["units"], "pane_maps", values)
        self.assertEqual(out["errors"], [])
        for name in ("database.maps.0.url", "database.maps.0.label", "database.maps.0.link"):
            self.assertIn(name, out["by_unit"]["pane_maps"])

    def test_each_widget_cell_is_its_own_reader(self):
        m = display.load()
        values = {"database.atlas.temperature": 50, "database.atlas.display_name": "Atlas",
                  "database.atlas.feels_like": 48}
        out = draw(m["files"], m["units"], "widget", values, cells=True, prefix="database.atlas")
        self.assertEqual(out["errors"], [])
        self.assertIn("database.atlas.temperature", out["by_unit"]["widget.temperature"])
        self.assertIn("database.atlas.display_name", out["by_unit"]["widget.name"])
        self.assertNotIn("database.atlas.temperature", out["by_unit"].get("widget.name", []))

    def test_every_name_read_is_a_database_name(self):
        m = display.load()
        out = draw(m["files"], m["units"], "pane_outdoor", {"database.atlas.temperature": 50})
        for unit, read in out["by_unit"].items():
            for name in read:
                self.assertTrue(name.startswith("database."), (unit, name))


class TheEditorPage(unittest.TestCase):
    def serve(self, config_path):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        handler = web._make_web_handler(Path(tmp.name), config_path=config_path, mcp=False)
        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        return server.server_port

    def get(self, port, host):
        req = urllib.request.Request(f"http://127.0.0.1:{port}/editor", headers={"Host": host})
        try:
            with urllib.request.urlopen(req, timeout=10) as r:
                return r.status, r.read().decode()
        except urllib.error.HTTPError as e:
            return e.code, ""

    def config(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        p = Path(tmp.name) / "config.ini"
        p.write_text("[web]\nenabled = true\n")
        return p

    def test_served_at_home(self):
        status, body = self.get(self.serve(self.config()), "localhost")
        self.assertEqual(status, 200)
        self.assertIn("by_unit", body)

    def test_not_served_by_a_public_name(self):
        self.assertEqual(self.get(self.serve(self.config()), "weather.example.com")[0], 404)

    def test_not_served_without_settings(self):
        self.assertEqual(self.get(self.serve(None), "localhost")[0], 404)

    def test_never_published(self):
        self.assertNotIn("editor.html", web.SHIPPED_PAGES)

    def test_it_reads_the_renderer_and_the_stations_values(self):
        page = (HERE / "editor.html").read_text()
        for script in ("render.js", "display.js", "values.js", "units.js", "sky.js"):
            self.assertIn(f'src="{script}"', page)
        self.assertIn("CC0AC.render", page)

    def test_the_dashboard_and_status_link_to_it(self):
        self.assertIn('href="/editor"', (HERE / "weather.html").read_text())
        self.assertIn('href="/editor"', (HERE / "status.html").read_text())


if __name__ == "__main__":
    unittest.main()
