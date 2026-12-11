"""1.6.0: the Weather Service's forecast numbers and the airport's sky are kept, and
the forecast is corrected by how it has done at this station (forecast_check.py)."""

import configparser
import json
import sqlite3
import sys
import tempfile
import unittest
from datetime import date, datetime, timedelta
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))

from cc0ac import forecast, forecast_check as fc, store   # noqa: E402

DAY0 = date(2026, 12, 11)


def at(day: date, hour: int = 0) -> str:
    """Local wall-clock time as the grid writes it (with its offset)."""
    return (datetime(day.year, day.month, day.day) + timedelta(hours=hour)).astimezone().isoformat()


def issued(g: dict) -> float:
    return datetime.fromisoformat(g["updateTime"]).timestamp()


def grid(day0: date = DAY0, issued_hour: int = 5, high_c: float = 20.0) -> dict:
    """A made-up grid: highs 6 am + 12 h, lows 6 pm + 14 h, the sky 30% by day and 80% at
    night, wind 10 mph gusting 20, a 40% chance in each 6 hours and 0.1 in in each."""
    days = [day0 + timedelta(days=i) for i in range(-1, 9)]
    hours = [(d, h) for d in days for h in range(24)]
    return {"updateTime": at(day0, issued_hour),
            "maxTemperature": {"uom": "wmoUnit:degC",
                               "values": [{"validTime": f"{at(d, 6)}/PT12H", "value": high_c + i} for i, d in enumerate(days)]},
            "minTemperature": {"uom": "wmoUnit:degC",
                               "values": [{"validTime": f"{at(d, 18)}/PT14H", "value": -5.0 + i} for i, d in enumerate(days)]},
            "skyCover": {"uom": "wmoUnit:percent",
                         "values": [{"validTime": f"{at(d, h)}/PT1H", "value": 30 if 7 <= h < 18 else 80} for d, h in hours]},
            "windSpeed": {"uom": "wmoUnit:km_h-1", "values": [{"validTime": f"{at(d, h)}/PT1H", "value": 16.09344} for d, h in hours]},
            "windGust": {"uom": "wmoUnit:km_h-1", "values": [{"validTime": f"{at(d, h)}/PT1H", "value": 32.18688} for d, h in hours]},
            "probabilityOfPrecipitation": {"uom": "wmoUnit:percent",
                                           "values": [{"validTime": f"{at(d, h)}/PT6H", "value": 40} for d in days for h in (0, 6, 12, 18)]},
            "quantitativePrecipitation": {"uom": "wmoUnit:mm",
                                          "values": [{"validTime": f"{at(d, h)}/PT6H", "value": 2.54} for d in days for h in (0, 6, 12, 18)]}}


class Grid(unittest.TestCase):
    def test_a_row_for_each_day_in_our_units(self):
        g = grid()
        rows = fc.grid_days(g, issued(g))
        self.assertEqual([r["lead"] for r in rows], list(range(7)))
        r = rows[1]
        self.assertEqual(r["day"], "2026-12-12")
        self.assertEqual(r["high_f"], 71.6)                  # 22 °C: the period starting that morning
        self.assertEqual(r["low_f"], 24.8)                   # -4 °C: the night before, ending that morning
        self.assertEqual((r["sky_day_pct"], r["sky_night_pct"]), (30, 80))
        self.assertEqual((r["wind_avg_mph"], r["gust_max_mph"], r["wind_night_mph"]), (10.0, 20.0, 10.0))
        self.assertEqual((r["pop_pct"], r["qpf_in"]), (40, 0.4))

    def test_nothing_already_under_way_when_issued(self):
        g = grid()                                           # issued 5 am on day 0
        r = fc.grid_days(g, issued(g))[0]
        self.assertEqual((r["high_f"], r["sky_day_pct"]), (69.8, 30))   # still ahead at 5 am
        self.assertEqual([r[k] for k in ("low_f", "pop_pct", "qpf_in", "wind_avg_mph", "gust_max_mph",
                                         "wind_night_mph", "sky_night_pct")], [None] * 7)

    def test_issued_late_at_night_the_day_ending_has_no_row(self):
        g = grid(day0=DAY0 - timedelta(days=1), issued_hour=23)
        rows = fc.grid_days(g, issued(g))
        self.assertEqual((rows[0]["day"], rows[0]["lead"]), ("2026-12-11", 1))
        self.assertIsNone(rows[0]["low_f"])                  # its night began at 6 pm, before the issue
        self.assertEqual(rows[0]["high_f"], 71.6)

    def test_the_whole_period_wins_over_what_is_left_of_one(self):
        g = grid()
        g["maxTemperature"]["values"].insert(0, {"validTime": f"{at(DAY0 + timedelta(days=1), 16)}/PT2H", "value": 99})
        self.assertEqual(fc.grid_days(g, issued(g))[1]["high_f"], 71.6)

    def test_rain_amount_only_for_a_day_the_grid_covers(self):
        g = grid()
        g["quantitativePrecipitation"]["values"] = g["quantitativePrecipitation"]["values"][:10]   # to midday on day 1
        self.assertIsNone(fc.grid_days(g, issued(g))[1]["qpf_in"])

    def test_each_issue_kept_once(self):
        con = sqlite3.connect(":memory:")
        self.assertTrue(fc.keep_grid(con, grid()))
        self.assertFalse(fc.keep_grid(con, grid()))
        self.assertTrue(fc.keep_grid(con, grid(issued_hour=6)))
        self.assertEqual(con.execute("SELECT count(*), count(DISTINCT issued_utc) FROM forecast_days").fetchone(), (14, 2))

    def test_rows_kept_under_the_old_rule_are_dropped_once(self):
        con = sqlite3.connect(":memory:")
        fc.keep_grid(con, grid())
        con.execute("UPDATE forecast_rule SET rule = 1")
        fc.open_tables(con)
        self.assertEqual(con.execute("SELECT count(*) FROM forecast_days").fetchone()[0], 0)
        fc.keep_grid(con, grid())
        fc.open_tables(con)
        self.assertEqual(con.execute("SELECT count(*) FROM forecast_days").fetchone()[0], 7)


class Sky(unittest.TestCase):
    def test_cover_is_the_thickest_layer(self):
        self.assertEqual(fc.cover_pct([{"amount": "FEW"}, {"amount": "BKN"}]), 75)
        self.assertEqual(fc.cover_pct([{"amount": "CLR"}]), 0)
        self.assertIsNone(fc.cover_pct([]))

    def test_each_observation_kept_once(self):
        con = sqlite3.connect(":memory:")
        ob = {"station": "KSVC", "time": "2026-12-11T14:53:00+00:00",
              "clouds": [{"amount": "FEW", "base_ft": 4500}, {"amount": "OVC", "base_ft": 12000}]}
        fc.keep_sky(con, ob)
        fc.keep_sky(con, ob)
        self.assertEqual(con.execute("SELECT * FROM sky_obs").fetchall(),
                         [("2026-12-11T14:53:00Z", "KSVC", 100, "FEW@4500 OVC@12000")])


def station(days: list[tuple], forecasts: list[tuple]) -> sqlite3.Connection:
    """days: (day, sensor, type, temp_max, temp_min, wind_avg, gust, rain, readings);
    forecasts: (issued, day, lead, high, low, pop, wind, gust)."""
    con = sqlite3.connect(":memory:")
    store.open_daily(con)
    fc.open_tables(con)
    for d in days:
        con.execute("""INSERT INTO daily (day, sensor_id, type, temp_max, temp_min, wind_avg, wind_gust_max, rain_in, readings)
            VALUES (?,?,?,?,?,?,?,?,?)""", d)
    for f in forecasts:
        con.execute("""INSERT INTO forecast_days (issued_utc, day, lead, source, high_f, low_f, pop_pct, wind_avg_mph, gust_max_mph)
            VALUES (?,?,?,'nws',?,?,?,?,?)""", f)
    return con


def ago(n: int, today: date = DAY0) -> str:
    return (today - timedelta(days=n)).isoformat()


class Corrections(unittest.TestCase):
    def ran(self, miss_high: float, n: int = 10, readings: int = 2000, wind=(5.0, 10.0)) -> dict:
        days = [(ago(i), "00000505", "Atlas", 50 + miss_high, 30, wind[0], 15, 0, readings) for i in range(1, n + 1)]
        fcs = [(f"{ago(i)}T07:00:00Z", ago(i), 0, 50, 30, 10, wind[1], 15) for i in range(1, n + 1)]
        return fc.corrections(station(days, fcs), "00000505", DAY0)

    def test_nothing_to_go_on_is_zero(self):
        c = fc.corrections(station([], []), "00000505", DAY0)
        self.assertEqual(c["high"][0], {"lead": 0, "add": 0.0, "days": 0})
        self.assertEqual(c["wind"][0], {"lead": 0, "times": 1.0, "days": 0})

    def test_a_steady_miss_is_learned_short_of_all_of_it(self):
        c = self.ran(3.0)
        self.assertEqual(c["high"][0]["days"], 10)
        self.assertTrue(2.0 < c["high"][0]["add"] < 3.0, c["high"][0])
        self.assertEqual(c["low"][0]["add"], 0.0)
        self.assertEqual(c["high"][1]["days"], 0)           # only lead 0 was forecast

    def test_never_more_than_8_degrees(self):
        self.assertEqual(self.ran(40.0)["high"][0]["add"], 8.0)

    def test_a_day_the_station_missed_much_of_is_left_out(self):
        self.assertEqual(self.ran(3.0, readings=20)["high"][0]["days"], 0)

    def test_wind_is_a_ratio(self):
        times = self.ran(0.0)["wind"][0]["times"]
        self.assertTrue(0.5 < times < 0.75, times)          # half the forecast's wind, pulled toward 1

    def test_the_first_issue_of_the_day_is_the_one_compared(self):
        con = station([(ago(1), "s", "Atlas", 60, 30, 5, 15, 0, 2000)],
                      [(f"{ago(1)}T07:00:00Z", ago(1), 0, 50, 30, 0, 5, 15),
                       (f"{ago(1)}T20:00:00Z", ago(1), 0, 60, 30, 0, 5, 15)])
        self.assertGreater(fc.corrections(con, "s", DAY0)["high"][0]["add"], 3)

    def test_the_same_weeks_last_year_count_the_middle_of_the_year_does_not(self):
        self.assertEqual(fc._weight(ago(365), DAY0), fc.SEASON_WEIGHT)
        self.assertEqual(fc._weight(ago(365 + 10), DAY0), fc.SEASON_WEIGHT)
        self.assertEqual(fc._weight(ago(180), DAY0), 0.0)
        self.assertEqual(fc._weight(ago(1), DAY0), 1.0)
        self.assertEqual(fc._weight(ago(8), DAY0), 0.5)
        self.assertEqual(fc._weight(ago(0), DAY0), 0.0)     # today isn't over


class Choosing(unittest.TestCase):
    def test_the_outdoor_sensor_with_wind(self):
        con = station([(ago(i), sid, t, 50, 30, w, 10, 0, 2000) for i in range(1, 5)
                       for sid, t, w in (("00006455", "tower", None), ("iris", "Iris", None), ("00000505", "Atlas", 4))], [])
        self.assertEqual(fc.compare_sensor(con, None, DAY0), "00000505")

    def test_the_setting_wins(self):
        cfg = configparser.ConfigParser()
        cfg.read_string("[forecast]\ncompare_sensor = iris\n")
        self.assertEqual(fc.compare_sensor(station([], []), cfg, DAY0), "iris")


class Local(unittest.TestCase):
    def test_rain_record_and_today_against_yesterday(self):
        days = [(ago(i), "s", "Atlas", 50, 30, 5, 10, 0.2 if i % 2 else 0, 2000) for i in range(1, 7)]
        fcs = [(f"{ago(i)}T07:00:00Z", ago(i), 0, 50, 30, 30, 5, 10) for i in range(1, 7)]
        fcs += [(f"{DAY0}T07:00:00Z", DAY0.isoformat(), 0, 44.8, 30, 0, 5, 10)]
        out = fc.local(station(days, fcs), None, DAY0, {"s": "Atlas"})
        self.assertEqual(out["rain"], [{"from": 20, "to": 40, "days": 6, "rained": 3}])
        self.assertEqual(out["vs_yesterday_f"], -5.2)
        self.assertEqual((out["sensor"], out["sensor_name"]), ("s", "Atlas"))

    def test_a_new_station_has_nothing_to_say(self):
        self.assertEqual(fc.local(sqlite3.connect(":memory:"), None, DAY0), {"today": DAY0.isoformat()})


class Stop(Exception):
    pass


class Running(unittest.TestCase):
    """run_forecast fetches the grid with the forecast, keeps it and the sky, and writes "local"."""

    def test_kept_and_written(self):
        today = date.today()
        point = {"properties": {"observationStations": "stations", "forecastHourly": "h", "forecast": "f",
                                "forecastGridData": "grid"},
                 "features": [{"properties": {"stationIdentifier": "KSVC", "name": "Airport"},
                               "geometry": {"coordinates": [-108.2, 32.6]}}]}
        obs = {"properties": {"timestamp": f"{today}T12:00:00+00:00", "textDescription": "Cloudy",
                              "cloudLayers": [{"amount": "BKN", "base": {"value": 1000}}]}}

        def get(url, contact):
            return {"grid": {"properties": grid(today)}}.get(url) or (obs if "observations" in url else point)
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            cfg = configparser.ConfigParser()
            cfg.read_string(f"[device]\nwrite_path = {root}\n[station]\nlatitude = 32.7\nlongitude = -108.2\n"
                            "[forecast]\nsource = nws\n")
            with mock.patch.object(forecast, "_nws_get", side_effect=get), \
                 mock.patch.object(forecast, "_hourly", return_value={}), \
                 mock.patch.object(forecast, "_daily", return_value={}), \
                 mock.patch.object(forecast, "_alerts", return_value=[]), \
                 mock.patch.object(forecast.time, "sleep", side_effect=Stop), \
                 mock.patch.object(forecast.iolog, "report"):
                with self.assertRaises(Stop):
                    forecast.run_forecast(cfg, root)
            con = sqlite3.connect(root / "weather.db")
            self.assertEqual(con.execute("SELECT count(*) FROM forecast_days").fetchone()[0], 7)
            self.assertEqual(con.execute("SELECT cover_pct FROM sky_obs").fetchall(), [(75,)])
            con.close()
            written = json.loads((root / "forecast.json").read_text())
        self.assertEqual(written["local"]["today"], today.isoformat())
        self.assertNotIn("grid", written["errors"])


if __name__ == "__main__":
    unittest.main()
