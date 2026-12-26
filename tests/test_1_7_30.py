"""1.7.30 / Android 3.1: the dashboard offers the Android apps on Android (phone app or wall
display), the kiosk's hidden menu (five quick taps top-left: leave, or start over), Start over in
the weather app, and the web app no longer opens full screen with no way out (Akien, 2026-12-25)."""
import json
import re
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
PAGE = (REPO / "weather.html").read_text()
AND = REPO / "android"
KIOSK = AND / "kiosk" / "src" / "org" / "cc0ac" / "weatherkiosk"
WEATHER = AND / "weather" / "src" / "org" / "cc0ac" / "weather"


def version_name(app):
    return re.search(r'android:versionName="([^"]+)"', (AND / app / "AndroidManifest.xml").read_text()).group(1)


class TheDashboardOffersTheApps(unittest.TestCase):
    def test_a_hidden_link_and_a_two_choice_box(self):
        self.assertIn('id="android-app" hidden', PAGE)
        self.assertIn('<dialog id="android-app-box">', PAGE)
        self.assertIn('id="apk-weather"', PAGE)
        self.assertIn('id="apk-kiosk"', PAGE)
        self.assertIn("On this phone", PAGE)
        self.assertIn("As a wall display", PAGE)

    def test_shown_only_on_android_and_never_inside_our_own_apps(self):
        self.assertIn("/Android/i.test(navigator.userAgent)", PAGE)
        self.assertIn("/CC0AC-App/.test(navigator.userAgent)", PAGE)

    def test_the_links_name_the_release_the_apps_carry(self):
        rel = re.search(r"const ANDROID_RELEASE = 'android-v([0-9.]+)'", PAGE).group(1)
        self.assertEqual(rel, version_name("weather"))
        self.assertEqual(rel, version_name("kiosk"))
        self.assertIn("APK('cc0ac-weather.apk')", PAGE)
        self.assertIn("APK('cc0ac-kiosk.apk')", PAGE)

    def test_both_apps_say_who_they_are(self):
        for f in (KIOSK / "KioskActivity.java", WEATHER / "MainActivity.java"):
            self.assertIn('getUserAgentString() + " CC0AC-App"', f.read_text(), f.name)


class TheWebAppCanBeLeft(unittest.TestCase):
    def test_standalone_not_fullscreen(self):
        m = json.loads((REPO / "manifest.webmanifest").read_text())
        self.assertEqual(m["display"], "standalone")
        self.assertNotIn("display_override", m)


class TheKioskHasAWayOut(unittest.TestCase):
    src = (KIOSK / "KioskActivity.java").read_text()
    kiosk = (KIOSK / "Kiosk.java").read_text()

    def test_five_quick_taps_open_a_menu_to_leave_or_start_over(self):
        self.assertIn("EXIT_TAPS = 5", self.src)
        self.assertIn("cornerMenu()", self.src)
        self.assertIn('"Leave kiosk mode"', self.src)
        self.assertIn('"Start over"', self.src)
        self.assertIn("Kiosk.reset(this)", self.src)

    def test_a_locked_kiosk_still_asks_for_its_pin_and_without_one_has_no_menu(self):
        self.assertRegex(self.src, r"if \(Kiosk\.locked\(this\)\) askForPin\(\);\s*else cornerMenu\(\);")
        self.assertIn("if (Kiosk.locked(this) && cfg.exitPin.isEmpty()) return;", self.src)

    def test_start_over_forgets_everything_and_gives_the_home_screen_back(self):
        body = self.kiosk[self.kiosk.index("static void reset("):]
        body = body[:body.index("\n    }\n")]
        for needed in ("if (locked(a)) return;", "edit().clear()", "claimHome(a, false)",
                       "stopLockTask()", "InfoActivity.class"):
            self.assertIn(needed, body)

    def test_the_help_says_five(self):
        for f in (AND / "setup-phone.sh", AND / "README.md"):
            t = f.read_text()
            self.assertIn("5 times quickly", t, f.name)
            self.assertNotIn("corner 7 times", t, f.name)   # "Build number 7 times" is Android's own


class TheWeatherAppCanStartOver(unittest.TestCase):
    def test_a_menu_item_that_forgets_the_station_and_shows_setup(self):
        src = (WEATHER / "MainActivity.java").read_text()
        self.assertIn("MENU_START_OVER", src)
        body = src[src.index("void startOver("):]
        body = body[:body.index("\n    }\n")]
        for needed in ("clear()", "clearCache(true)", "removeAllCookies", "deleteAllData", "showSetup()"):
            self.assertIn(needed, body)


if __name__ == "__main__":
    unittest.main()
