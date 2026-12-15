"""1.7.11: the setup page finds the location from a ZIP/postal code or a full address
(Akien 2026-12-15: "most folks won't know their longitude and latitude"). Never looked up
again unless it changes; the address itself is never kept."""
import json
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from datetime import date
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))
from cc0ac import place, web, wizard   # noqa: E402

ADDRESS = "123 Example St, Springfield, IL 62701"


def fake_get(answers, asked=None):
    def get(url, params, timeout=15):
        if asked is not None:
            asked.append(url)
        got = answers.get(url)
        if isinstance(got, Exception):
            raise got
        return got
    return get


POINT = {"elevation": 1624.0, "timezone": "America/Denver"}


class Lookups(unittest.TestCase):
    def test_a_postal_code_gives_the_place_its_height_and_zone(self):
        get = fake_get({place.GEOCODE: {"results": [{"name": "Denver", "admin1": "Colorado", "country": "United States",
                                                      "latitude": 39.73915, "longitude": -104.9847,
                                                      "elevation": 1609.0, "timezone": "America/Denver"}]},
                        place.POINT: POINT})
        [p] = place.by_postal("80202", get)
        self.assertEqual(p["label"], "Denver, Colorado, United States")
        self.assertEqual((p["latitude"], p["longitude"]), (39.73915, -104.9847))
        self.assertEqual(p["elevation_ft"], 5328)   # the spot's height (1624 m), not the town's (1609 m)
        self.assertEqual(p["timezone"], "America/Denver")

    def test_junk_isnt_sent(self):
        asked = []
        with self.assertRaises(ValueError):
            place.by_postal("<script>", fake_get({}, asked))
        with self.assertRaises(ValueError):
            place.by_address("x", fake_get({}, asked))
        self.assertEqual(asked, [])

    def test_an_address_goes_to_the_census_first_and_only_there_when_it_matches(self):
        asked = []
        census = {"result": {"addressMatches": [{"matchedAddress": "123 EXAMPLE ST, SPRINGFIELD, IL, 62701",
                                                 "coordinates": {"x": -89.65, "y": 39.78}}]}}
        [p] = place.by_address(ADDRESS, fake_get({place.CENSUS: census, place.POINT: POINT}, asked))
        self.assertEqual((p["latitude"], p["longitude"]), (39.78, -89.65))
        self.assertNotIn(place.OSM, asked)

    def test_outside_the_us_it_asks_openstreetmap(self):
        census = {"result": {"addressMatches": []}}
        osm = [{"display_name": "10 Downing Street, London", "lat": "51.5034", "lon": "-0.1276"}]
        [p] = place.by_address("10 Downing Street, London SW1A 2AA",
                               fake_get({place.CENSUS: census, place.OSM: osm, place.POINT: POINT}))
        self.assertEqual(p["label"], "10 Downing Street, London")
        self.assertEqual(p["latitude"], 51.5034)

    def test_without_the_height_service_the_place_still_comes_back(self):
        get = fake_get({place.GEOCODE: {"results": [{"name": "X", "latitude": 1, "longitude": 2}]},
                        place.POINT: OSError("down")})
        [p] = place.by_postal("12345", get)
        self.assertEqual((p["latitude"], p["elevation_ft"]), (1.0, None))


class TheAddressIsNeverKept(unittest.TestCase):
    def test_the_stamp_knows_the_address_again_without_holding_it(self):
        stamp = place.stamp(ADDRESS, today=date(2026, 12, 15))
        # Only hex and a date: no room for any of the address (digits can turn up by chance in hex).
        self.assertRegex(stamp, r"^[0-9a-f]{16}:[0-9a-f]{32}:2026-12-15$")
        self.assertTrue(place.same_address("  123 example st,  Springfield, IL 62701 ", stamp))
        self.assertFalse(place.same_address("125 Example St, Springfield, IL 62701", stamp))
        self.assertFalse(place.same_address(ADDRESS, ""))

    def test_each_station_salts_its_own(self):
        self.assertNotEqual(place.fingerprint(ADDRESS), place.fingerprint(ADDRESS))

    def test_setup_saves_the_code_and_the_stamp_and_nothing_else(self):
        stamp = place.stamp(ADDRESS)
        text = wizard.apply_setup("[station]\n", {"station": {"postal_code": "80202", "address_lookup": stamp}})
        self.assertIn("postal_code = 80202", text)
        self.assertIn(f"address_lookup = {stamp}", text)
        with self.assertRaises(ValueError):
            wizard.apply_setup("[station]\n", {"station": {"address_lookup": ADDRESS}})
        kept = wizard.apply_setup(text, {"station": {"postal_code": "80202"}})   # no new lookup: kept
        self.assertIn(f"address_lookup = {stamp}", kept)


class TheEndpoint(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.config = Path(self.tmp.name) / "config.ini"
        self.config.write_text(f"[device]\n[station]\naddress_lookup = {place.stamp(ADDRESS)}\n")
        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0),
                                         web._make_web_handler(Path(self.tmp.name), config_path=self.config))
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        self.url = f"http://127.0.0.1:{self.httpd.server_port}/place.cgi"

    def tearDown(self):
        self.httpd.shutdown()
        self.httpd.server_close()
        self.tmp.cleanup()

    def post(self, body, header=True):
        req = urllib.request.Request(self.url, data=json.dumps(body).encode(), headers={
            "Content-Type": "application/json", **({"X-CC0AC-Config": "save"} if header else {})})
        try:
            with urllib.request.urlopen(req, timeout=10) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, None

    def test_looks_up_a_code_with_the_pages_header_only(self):
        found = [{"label": "Denver", "latitude": 39.7, "longitude": -105.0, "elevation_ft": 5280, "timezone": "America/Denver"}]
        with mock.patch.object(place, "by_postal", return_value=found) as by:
            self.assertEqual(self.post({"postal": "80202"}, header=False)[0], 403)
            self.assertEqual(self.post({"postal": "80202"}), (200, {"places": found}))
        by.assert_called_once_with("80202")

    def test_the_same_address_isnt_sent_again(self):
        with mock.patch.object(place, "by_address") as by:
            self.assertEqual(self.post({"address": ADDRESS.upper()}), (200, {"same": True}))
        by.assert_not_called()

    def test_a_new_address_comes_back_with_its_stamp(self):
        with mock.patch.object(place, "by_address", return_value=[]):
            status, got = self.post({"address": "1 Other Rd, Springfield, IL"})
        self.assertEqual((status, got["places"]), (200, []))
        self.assertTrue(place.same_address("1 Other Rd, Springfield, IL", got["stamp"] + ":2026-12-15"))


class ThePage(unittest.TestCase):
    def test_asks_both_ways_in_akiens_words(self):
        page = (HERE / "setup.html").read_text(encoding="utf-8")
        for bit in ('id="postal"', "(better privacy)", 'id="address"', "gets sent over the web to be looked up",
                    "US Census", "OpenStreetMap", "Is that what you want?", "place.cgi", "address_lookup"):
            self.assertIn(bit, page)


if __name__ == "__main__":
    unittest.main()
