"""1.7.1: the dashboard as a full-screen app, and a Full screen button.
python3 -m unittest tests/test_1_7_1.py

Born of a question (Akien, 2026-12-14): "install the page as an app" and full screen,
isn't that the kiosk? It is, over https; over plain http a browser makes only a
shortcut, so the page also has a button that asks for full screen itself.
"""
import json
import sys
import tempfile
import threading
import unittest
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))
from cc0ac import web   # noqa: E402


class Installable(unittest.TestCase):
    def test_the_app_description_with_icons_that_exist(self):
        app = json.loads((HERE / "manifest.webmanifest").read_text())
        # 1.7.30: an app with Android's own bars, so it can be left (Akien 2026-12-25: installed full
        # screen, it "obviously can't exit it cleanly"); ⛶ Full screen still fills the screen.
        self.assertEqual(app["display"], "standalone")
        self.assertEqual(app["start_url"], "./")   # the page's own folder (1.7.26: a published copy)
        sizes = {i["sizes"] for i in app["icons"]}
        self.assertTrue({"192x192", "512x512"} <= sizes)     # what Chrome asks before it installs
        for icon in app["icons"]:
            self.assertTrue((HERE / icon["src"]).is_file(), icon["src"])

    def test_the_dashboard_points_at_it(self):
        page = (HERE / "weather.html").read_text()
        self.assertIn('<link rel="manifest" href="manifest.webmanifest">', page)
        self.assertIn('id="fullscreen"', page)
        self.assertIn("requestFullscreen", page)

    def test_served_with_its_type_and_to_outside_visitors_too(self):
        for path in ("/manifest.webmanifest", "/icon-192.png", "/icon-512.png"):
            self.assertIn(path, web.OUTSIDE_PATHS)
        with tempfile.TemporaryDirectory() as d:
            httpd = ThreadingHTTPServer(("127.0.0.1", 0), web._make_web_handler(Path(d)))
            threading.Thread(target=httpd.serve_forever, daemon=True).start()
            try:
                base = f"http://127.0.0.1:{httpd.server_port}"
                with urllib.request.urlopen(base + "/manifest.webmanifest", timeout=10) as r:
                    self.assertEqual(r.headers["Content-Type"], "application/manifest+json")
                    self.assertEqual(json.loads(r.read())["display"], "standalone")
                with urllib.request.urlopen(base + "/icon-512.png", timeout=10) as r:
                    self.assertEqual(r.headers["Content-Type"], "image/png")
                    self.assertEqual(r.read()[:8], b"\x89PNG\r\n\x1a\n")
            finally:
                httpd.shutdown()
                httpd.server_close()


if __name__ == "__main__":
    unittest.main()
