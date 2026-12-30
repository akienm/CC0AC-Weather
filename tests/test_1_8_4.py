"""1.8.4 / Android 3.4: a published copy carries the phone's widget. A plain web server can't
answer /widget.json?sensor=, so publishing writes one widget-<sensor>.json per sensor, filled in
by the station from display/widget.ini (an owner's own included), and the app falls back to it
(Anthony, 2026-12-29: "The publishing routine won't push it ... those settings would apply to
every widget, regardless of which sensor is selected?")."""

import configparser
import json
import re
import sys
import tempfile
import threading
import unittest
import unittest.mock
import urllib.error
import urllib.request
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from cc0ac import display, publish

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "tests"))
from test_1_8_0_widget import station   # noqa: E402
STATION_JAVA = (REPO / "android" / "weather" / "src" / "org" / "cc0ac" / "weather" / "Station.java").read_text()


def cfg_for(d: Path) -> configparser.ConfigParser:
    cfg = configparser.ConfigParser()
    cfg.read_string(f"[device]\nwrite_path = {d}\n[station]\nname = Test Station\n")
    return cfg


def published(d: Path, pages: str = "dashboard", own: Path | None = None) -> dict[str, Path]:
    return {f.name: f for f in publish.compose(cfg_for(d), d, d / "published", pages, own)}


class TheCopyCarriesTheWidget(unittest.TestCase):
    def test_one_file_per_sensor_the_same_as_the_station_answers(self):
        d = station(Path(tempfile.mkdtemp()))
        files = published(d)
        self.assertIn("widget-00000505.json", files)
        self.assertIn("widget-7.json", files)
        for sensor_id in ("00000505", "7"):
            sent = json.loads(files[publish.widget_file(sensor_id)].read_text())
            self.assertEqual(sent, display.widget(d, sensor_id))
            self.assertEqual(sent["sensor_id"], sensor_id)   # the app checks this before drawing (Render.java)
            self.assertTrue(sent["cells"])

    def test_each_sensor_gets_its_own_reading(self):
        d = station(Path(tempfile.mkdtemp()))
        files = published(d)
        atlas = json.dumps(json.loads(files["widget-00000505.json"].read_text())["cells"])
        laundry = json.dumps(json.loads(files["widget-7.json"].read_text())["cells"])
        self.assertIn("Atlas", atlas)
        self.assertIn("Laundry", laundry)
        self.assertNotIn("Laundry", atlas)

    def test_an_owners_widget_ini_goes_out_with_it_and_can_tell_sensors_apart(self):
        d = station(Path(tempfile.mkdtemp()))
        own = Path(tempfile.mkdtemp())
        (own / "display").mkdir()
        (own / "display" / "widget.ini").write_text(
            "[widget.name]\nkind = line\n"
            "text = {{if .sensor_id = 00000505}}Outside{{else}}In: {{=.display_name}}{{end}}\n")
        files = published(d, own=own)
        texts = {sid: [c.get("text") for c in json.loads(files[publish.widget_file(sid)].read_text())["cells"]]
                 for sid in ("00000505", "7")}
        self.assertIn("Outside", texts["00000505"])
        self.assertIn("In: Laundry", texts["7"])
        self.assertNotIn("Outside", texts["7"])

    def test_the_charts_alone_carry_none(self):
        d = station(Path(tempfile.mkdtemp()))
        self.assertFalse([n for n in published(d, "charts") if n.startswith("widget-")])

    def test_a_sensor_gone_from_the_station_leaves_the_copy(self):
        d = station(Path(tempfile.mkdtemp()))
        published(d)
        doc = json.loads((d / "current.json").read_text())
        doc["sensors"] = [s for s in doc["sensors"] if s["sensor_id"] != "7"]
        (d / "current.json").write_text(json.dumps(doc))
        files = published(d)
        self.assertIn("widget-00000505.json", files)
        self.assertNotIn("widget-7.json", files)
        self.assertFalse((d / "published" / "widget-7.json").exists())

    def test_one_broken_sensor_does_not_stop_the_rest(self):
        d = station(Path(tempfile.mkdtemp()))
        published(d)
        real = display.widget

        def flaky(write_path, sensor_id, own_dir=None, **kw):
            if sensor_id == "7":
                raise RuntimeError("boom")
            return real(write_path, sensor_id, own_dir, **kw)
        with unittest.mock.patch.object(display, "widget", flaky), self.assertLogs("cc0ac.publish", "WARNING"):
            files = published(d)
        self.assertIn("widget-00000505.json", files)
        self.assertIn("values.js", files)

    def test_a_file_name_is_safe_for_any_radio_id(self):
        self.assertEqual(publish.widget_file("00000505"), "widget-00000505.json")
        self.assertEqual(publish.widget_file("a b/../c:d"), "widget-a_b_.._c_d.json")
        self.assertNotIn("/", publish.widget_file("../../etc"))


class Quiet(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


class APlainWebServerServesIt(unittest.TestCase):
    """What the app meets at a web host: no answer to ?sensor=, the file by its name."""

    def test_the_query_fails_and_the_file_answers(self):
        d = station(Path(tempfile.mkdtemp()))
        published(d)
        handler = partial(Quiet, directory=str(d / "published"))
        httpd = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        base = f"http://127.0.0.1:{httpd.server_port}/"
        try:
            with self.assertRaises(urllib.error.HTTPError) as no:
                urllib.request.urlopen(base + "widget.json?sensor=00000505")
            self.assertEqual(no.exception.code, 404)
            no.exception.close()
            with urllib.request.urlopen(base + "widget-00000505.json") as r:
                self.assertEqual(json.loads(r.read())["sensor_id"], "00000505")
        finally:
            httpd.shutdown()


class TheAppAsksForIt(unittest.TestCase):
    def test_the_station_first_then_the_published_file(self):
        body = STATION_JAVA[STATION_JAVA.index("static void refresh("):]
        query = body.index('"widget.json?sensor="')
        fallback = body.index("widgetFile(sensor(c, id))")
        self.assertLess(query, fallback)

    def test_the_same_file_name_as_the_station_writes(self):
        java = re.search(r'"widget-" \+ sensorId\.replaceAll\("([^"]+)", "_"\) \+ "\.json"', STATION_JAVA)
        self.assertIsNotNone(java)
        py = re.search(r're\.sub\(r"([^"]+)", "_", sensor_id\)', (REPO / "cc0ac" / "publish.py").read_text())
        self.assertEqual(java.group(1), py.group(1))


if __name__ == "__main__":
    unittest.main()
