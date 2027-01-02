"""
1.8.17: the editors for things (SPEC 5.8, 5.11 step 6).

/things has an editor for each kind: source plugins, uploads (subscribers), sensors. A
source plugin's or an upload's card is its pagelet, drawn from what its plugin publishes;
a credential is set or replaced, never shown back, and saved to its .creds file. A
sensor's card is its identity and choices. A save goes into the thing's own file,
read back through the station's own reader first: a file it would leave out is never
written.
"""

import http.server
import json
import stat
import sys
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from cc0ac import config, plugins, sensor, sensor_config, subscriber, things, source_plugin, web  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent


class Home(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.config = self.dir / "config.ini"
        self.config.write_text("[station]\nname = Home\n\n[web]\nenabled = true\n\n[windy]\nenabled = false\n"
                               "station_id = old-id\npassword = hunter2\n\n[00001234]\ntitle = Atlas\n")
        self.saved = [(m.FILES, list(m.FILES)) for m in (source_plugin, subscriber, sensor)]

    def tearDown(self):
        for live, was in self.saved:
            live[:] = was

    def now(self):
        return config.read_config(self.config)


class Pagelets(Home):
    def test_drawn_from_what_each_plugin_publishes(self):
        for kind, mod in (("source_plugin", source_plugin), ("output_plugin", subscriber)):
            got = things.pagelets(self.now(), kind)
            one_each = [n for n in mod.plugin_names() if not getattr(mod.load(n), "MANY", False)]   # url: 1.8.33
            self.assertEqual([t["plugin"] for t in got], one_each)
            for t in got:
                published = getattr(mod.load(t["plugin"]), "SETTINGS", ())
                self.assertEqual([f["key"] for f in t["fields"]], [s.key for s in published])

    def test_a_credential_is_never_shown_back(self):
        windy = next(t for t in things.pagelets(self.now(), "output_plugin") if t["plugin"] == "windy")
        fields = {f["key"]: f for f in windy["fields"]}
        self.assertEqual(fields["station_id"]["value"], "old-id")
        self.assertEqual(fields["password"], {"key": "password", "label": "Password", "secret": True, "set": True})
        self.assertNotIn("hunter2", json.dumps(things.pagelets(self.now(), "output_plugin")))

    def test_the_page_knows_no_plugins_fields(self):
        page = (ROOT / "things.html").read_text()
        for mod in (subscriber, source_plugin):
            for name in mod.plugin_names():
                for s in getattr(mod.load(name), "SETTINGS", ()):
                    with self.subTest(plugin=name, key=s.key):
                        self.assertNotIn(f'data-key="{s.key}"', page)
                        self.assertNotIn(f'data-creds="{s.key}"', page)
                        if "_" in s.key:                       # station_id, every_minutes: one plugin's own words
                            self.assertNotIn(s.key, page)

    def test_no_editor_for_anything_else(self):
        with self.assertRaises(ValueError):
            things.pagelets(self.now(), "display")


class SavingAPagelet(Home):
    def test_into_its_own_files(self):
        saved = things.save_pagelet(self.dir, "output_plugin", "windy", {"station_id": "new-id", "enabled": True},
                                    {"password": "s3cret%"})
        self.assertEqual(saved, "windy.output_plugin.ini")
        ini = (self.dir / "windy.output_plugin.ini").read_text()
        self.assertIn("plugin = windy", ini)
        self.assertIn("station_id = new-id", ini)
        self.assertNotIn("s3cret", ini)
        creds = self.dir / "windy.output_plugin.creds"
        self.assertEqual(plugins.read_creds(creds), {"password": "s3cret%"})
        self.assertEqual(stat.S_IMODE(creds.stat().st_mode), 0o600)
        cfg = self.now()
        self.assertEqual(cfg.get("windy", "station_id"), "new-id")
        self.assertEqual(cfg.get("windy", "password", raw=True).replace("%%", "%"), "s3cret%")
        self.assertTrue(subscriber.sending(subscriber.load("windy"), cfg))

    def test_the_owners_lines_stand(self):
        (self.dir / "my-windy.output_plugin.ini").write_text("; mine\n[output_plugin]\nplugin = windy\nsensor = 1234\n")
        (self.dir / "my-windy.output_plugin.creds").write_text("# the key\npassword = old\n")
        self.now()
        self.assertEqual(things.save_pagelet(self.dir, "output_plugin", "windy", {"station_id": "x"}), "my-windy.output_plugin.ini")
        ini = (self.dir / "my-windy.output_plugin.ini").read_text()
        self.assertIn("; mine", ini)
        self.assertIn("sensor = 1234", ini)
        self.assertEqual((self.dir / "my-windy.output_plugin.creds").read_text(), "# the key\npassword = old\n")
        things.save_pagelet(self.dir, "output_plugin", "windy", creds={"password": "new"})
        self.assertEqual((self.dir / "my-windy.output_plugin.creds").read_text(), "# the key\npassword = new\n")

    def test_a_transport_over_its_own_section(self):
        things.save_pagelet(self.dir, "source_plugin", "rtl_433", {"frequency": "915M"} if any(
            s.key == "frequency" for s in source_plugin.load("rtl_433").SETTINGS) else {"enabled": "true"})
        self.assertTrue(self.now().getboolean("capture", "enabled"))

    def test_refused_and_nothing_written(self):
        for kind, name, values, creds, why in (
                ("output_plugin", "windy", {"password": "x"}, None, "isn't one of its settings"),     # a key, in plain
                ("output_plugin", "windy", None, {"station_id": "x"}, "isn't one of its settings"),
                ("output_plugin", "windy", {"nonsense": "x"}, None, "isn't one of its settings"),
                ("output_plugin", "windy", {"station_id": "a\nb"}, None, "one line"),
                ("output_plugin", "windy", {"mode": "pull"}, None, "can only be push"),
                ("output_plugin", "windy", {}, {}, "nothing to save"),
                ("output_plugin", "../windy", {"enabled": "true"}, None, "no output plugin"),
                ("source_plugin", "windy", {"enabled": "true"}, None, "no source plugin"),
                ("display", "windy", {"enabled": "true"}, None, "no editor")):
            with self.subTest(values=values, creds=creds, name=name):
                with self.assertRaises((ValueError, LookupError)) as e, self.assertLogs("acurite") if why == "can only be push" else _quiet():
                    things.save_pagelet(self.dir, kind, name, values, creds)
                self.assertIn(why, str(e.exception))
        self.assertEqual(sorted(p.name for p in self.dir.iterdir()), ["config.ini"])

    def test_the_station_lists_stand_after_a_check(self):
        (self.dir / "radio.source_plugin.ini").write_text("[source_plugin]\nplugin = rtl_433\n")
        (self.dir / "mine.output_plugin.ini").write_text("[output_plugin]\nplugin = cwop\n")
        self.now()
        lists = lambda: [list(m.FILES) for m in (source_plugin, subscriber, sensor)]   # noqa: E731
        before = lists()
        things.save_pagelet(self.dir, "output_plugin", "windy", {"station_id": "x"})
        self.assertEqual(lists(), before)
        (self.dir / "windy.output_plugin.ini").unlink()
        things.save_sensor(self.dir, "00001234", {"title": "Atlas", "icon": "x"})
        self.assertEqual(lists(), before)


class _quiet:
    def __enter__(self): return self
    def __exit__(self, *a): return False


class SavingASensor(Home):
    def test_into_a_file_named_for_it(self):
        saved = things.save_sensor(self.dir, "00001234", {"title": "Back yard 100%", "also": "rtl_433:1234",
                                                          "subscribers": "windy"})
        self.assertEqual(saved, "back-yard-100.source.ini")
        cfg = self.now()
        self.assertEqual(sensor_config.title(cfg, "00001234"), "Back yard 100%")
        self.assertEqual(sensor.aliases(cfg), {("rtl_433", "1234"): "00001234"})
        self.assertEqual(sensor.subscribers(cfg), {"00001234": {"windy"}})
        # and again into the same file, a key taken back out
        self.assertEqual(things.save_sensor(self.dir, "00001234", {"subscribers": None}), saved)
        self.assertEqual(sensor.subscribers(self.now()), {})

    def test_listed_with_its_choices(self):
        things.save_sensor(self.dir, "00001234", {"subscribers": ""})
        got = things.sensors(self.now())
        atlas = next(s for s in got["sensors"] if s["id"] == "00001234")
        self.assertEqual((atlas["title"], atlas["file"], atlas["chosen"]), ("Atlas", "atlas.source.ini", True))
        self.assertEqual(got["source_plugins"], source_plugin.plugin_names())
        self.assertIn("windy", got["subscribers"])
        self.assertIn("record_only", got["dispositions"])

    def test_refused_and_nothing_written(self):
        for sid, values, why in (("web", {"title": "x"}, "which sensor"), ("../x", {"title": "x"}, "which sensor"),
                                 ("00001234", {"also": "pigeon:1"}, "give a source plugin"),
                                 ("00001234", {"subscribers": "myspace"}, "no subscriber called that"),
                                 ("00001234", {"plugin": "x"}, "isn't one of its settings"),
                                 ("00001234", {}, "nothing to save")):
            with self.subTest(sid=sid, values=values):
                with self.assertRaises(ValueError) as e:
                    things.save_sensor(self.dir, sid, values)
                self.assertIn(why, str(e.exception))
        self.assertEqual(sorted(p.name for p in self.dir.iterdir()), ["config.ini"])


class TheDoors(Home):
    def setUp(self):
        super().setUp()
        handler = web._make_web_handler(self.dir, config_path=self.config, mcp=False, cfg=config.load_config(self.config))
        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

    def call(self, path, body=None, header="save"):
        req = urllib.request.Request(f"http://127.0.0.1:{self.server.server_port}{path}",
                                     data=None if body is None else json.dumps(body).encode(),
                                     headers={"Host": "localhost", **({"X-CC0AC-Config": header} if header else {})})
        with mock.patch.object(web, "restart_soon") as restart, mock.patch.object(web.alerts, "mark_restart"):
            try:
                with urllib.request.urlopen(req, timeout=10) as r:
                    return r.status, r.read().decode(), restart.called
            except urllib.error.HTTPError as e:
                return e.code, e.read().decode(), restart.called

    def test_the_page_and_its_state(self):
        status, page, _ = self.call("/things")
        self.assertEqual(status, 200)
        self.assertIn("/things.cgi", page)
        status, body, _ = self.call("/things.json?kind=output_plugin")
        self.assertEqual(status, 200)
        self.assertNotIn("hunter2", body)
        self.assertIn("windy", [t["plugin"] for t in json.loads(body)["things"]])
        self.assertEqual(json.loads(self.call("/things.json?kind=source")[1])["sensors"][0]["id"], "00001234")
        self.assertEqual(self.call("/things.json?kind=nothing")[0], 400)

    def test_a_save_then_a_restart(self):
        status, said, restarted = self.call("/things.cgi", {"kind": "output_plugin", "name": "windy",
                                                            "values": {"station_id": "via-door"}, "creds": {"password": "pw"}})
        self.assertEqual((status, restarted), (200, True), said)
        self.assertIn("windy.output_plugin.ini", said)
        self.assertEqual(self.now().get("windy", "station_id"), "via-door")
        status, said, restarted = self.call("/things.cgi", {"kind": "source", "name": "00001234",
                                                            "values": {"icon": "🌲"}})
        self.assertEqual((status, restarted), (200, True), said)

    def test_a_refusal_restarts_nothing(self):
        status, said, restarted = self.call("/things.cgi", {"kind": "source", "name": "00001234",
                                                            "values": {"also": "pigeon:1"}})
        self.assertEqual((status, restarted), (400, False))
        self.assertIn("Not saved", said)

    def test_only_the_pages_own_script_saves(self):
        before = sorted(p.name for p in self.dir.iterdir())
        status, _, restarted = self.call("/things.cgi", {"kind": "source", "name": "00001234",
                                                         "values": {"icon": "x"}}, header=None)
        self.assertEqual((status, restarted), (403, False))
        self.assertEqual(sorted(p.name for p in self.dir.iterdir()), before)


class Linked(unittest.TestCase):
    def test_from_the_status_page_and_the_page_editor(self):
        self.assertIn('href="/things', (ROOT / "status.html").read_text())
        self.assertIn('href="/things', (ROOT / "editor.html").read_text())


if __name__ == "__main__":
    unittest.main()
