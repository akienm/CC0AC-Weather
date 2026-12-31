"""
Upload to Weathercloud ([weathercloud]): weathercloud.net.

Add a device at https://app.weathercloud.net and copy its Weathercloud ID and
key. A free account takes an upload every 10 minutes. Weathercloud's own
format: metric, most values times ten, and the answer is a status number in
the body ("200" is accepted). Checked 2026-10-21: the endpoint answers a wrong
key with "401".
"""

from __future__ import annotations

import configparser
import logging
from typing import Any

from cc0ac.iolog import report
from cc0ac.output_plugins._station import VERSION, Station, get, needs, number
from cc0ac.source_plugins import Reading
from cc0ac.subscriber import Setting

log = logging.getLogger("acurite")

NAME = "weathercloud"
SETTINGS = (Setting("weathercloud_id", "Weathercloud ID"),
            Setting("key", "Key", secret=True),
            Setting("sensor", "Sensor (its radio ID)"),
            Setting("every_minutes", "Every (minutes)"),)
URL = "https://api.weathercloud.net/v01/set"
station = Station("weathercloud", every_minutes=10)

ANSWERS = {"200": "OK", "400": "bad request", "401": "wrong ID or key",
           "429": "too often for this account", "500": "Weathercloud's error"}


def _c(f: float) -> float: return (f - 32) * 5 / 9                 # °F → °C
def _ms(mph: float) -> float: return mph * 0.44704                # mph → m/s
def _hpa(inhg: float) -> float: return inhg * 33.8639             # inHg → hPa
def _mm(inches: float) -> float: return inches * 25.4             # in → mm


# Reading field → Weathercloud name, conversion to its units (before × 10).
WC_FIELDS = {"temp_f": ("temp", _c), "dew_point_f": ("dew", _c), "wind_chill_f": ("chill", _c),
             "heat_index_f": ("heat", _c), "wind_mph": ("wspd", _ms), "wind_avg_mph": ("wspdavg", _ms),
             "wind_gust_mph": ("wspdhi", _ms), "pressure_inhg": ("bar", _hpa),
             "rain_day_in": ("rain", _mm), "rain_hour_in": ("rainrate", _mm), "uv_index": ("uvi", float)}


def enabled(cfg: configparser.ConfigParser) -> bool:
    return needs(cfg, "weathercloud", "weathercloud_id", "key")


def params(cfg: configparser.ConfigParser, fields: dict, when: Any) -> dict:
    out = {"wid": cfg.get("weathercloud", "weathercloud_id").strip(),
           "key": cfg.get("weathercloud", "key").strip(), "ver": VERSION}
    # No time sent: sources disagree on its format, and Weathercloud stamps
    # an upload with its arrival, which is within seconds of the reading.
    for field, (name, convert) in WC_FIELDS.items():
        v = number(fields, field)
        if v is not None:
            out[name] = str(int(round(convert(v) * 10)))
    for field, name in (("humidity_pct", "hum"), ("wind_dir_deg", "wdir")):
        v = number(fields, field)
        if v is not None:
            out[name] = str(int(round(v)) % 360 if name == "wdir" else int(round(v)))
    return out


def send(cfg: configparser.ConfigParser, reading: Reading) -> None:
    due = station.take(cfg, reading)
    if due is None:
        return
    answer = get(URL, params(cfg, *due))
    status, body = answer
    # Weathercloud says "too often" as a 200 whose body is "429".
    station.answered(cfg, (429, body) if body == "429" else answer)
    ok = status == 200 and body == "200"
    if ok:
        log.info("Weathercloud upload OK")
    else:
        log.warning("Weathercloud upload failed (%s): %s", status, ANSWERS.get(body, body[:200]))
    report(NAME, ok, f"{status} {ANSWERS.get(body, body[:200])}")
