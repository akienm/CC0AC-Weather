"""1.7.26: an installed published copy opens where it was installed from (Anthony, 2026-12-24:
"adds an app icon, but opens to the / root instead of /weather")."""
import json
import unittest
from pathlib import Path
from urllib.parse import urljoin

HERE = Path(__file__).resolve().parent.parent


class OpensWhereInstalled(unittest.TestCase):
    def test_start_and_scope_follow_the_manifest_s_folder(self):
        app = json.loads((HERE / "manifest.webmanifest").read_text())
        for at, folder in (("https://example.com/weather/manifest.webmanifest", "https://example.com/weather/"),
                           ("http://10.0.0.138:12345/manifest.webmanifest", "http://10.0.0.138:12345/")):
            self.assertEqual(urljoin(at, app["start_url"]), folder)
            self.assertEqual(urljoin(at, app["scope"]), folder)


if __name__ == "__main__":
    unittest.main()
