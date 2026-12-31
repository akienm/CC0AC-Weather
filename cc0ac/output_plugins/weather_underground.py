"""
Upload to Weather Underground ([weather_underground]).

Only outdoor sensors' readings are sent; a room sensor's temperature isn't the
station's. Before sending, this asks the other subscribers whether the reading
already reaches Weather Underground through one of them (subscriber.already_sent_to),
and leaves those alone, so no reading arrives twice. It never needs to know who.
"""

from __future__ import annotations

import configparser
import logging

from cc0ac import service
from cc0ac.iolog import report
from cc0ac.source_plugins import OUTDOOR_TYPES, Reading
from cc0ac import subscriber
from cc0ac.subscriber import Setting

log = logging.getLogger("acurite")

NAME = "weather_underground"
SETTINGS = (Setting("station_id", "Station ID"),
            Setting("station_key", "Station key", secret=True),)
WU_URL = "https://weatherstation.wunderground.com/weatherstation/updateweatherstation.php"
pace = service.Pace("weather_underground")

# Reading fields → Weather Underground's upload names, and decimal places.
WU_FIELDS = {"temp_f": ("tempf", 1), "humidity_pct": ("humidity", 0), "dew_point_f": ("dewptf", 1),
             "wind_mph": ("windspeedmph", 1), "wind_gust_mph": ("windgustmph", 1),
             "wind_dir_deg": ("winddir", 0), "rain_hour_in": ("rainin", 2),
             "rain_day_in": ("dailyrainin", 2), "pressure_inhg": ("baromin", 2), "uv_index": ("UV", 0)}


def enabled(cfg: configparser.ConfigParser) -> bool:
    if not cfg.getboolean("weather_underground", "enabled", fallback=False):
        return False
    if not (cfg.get("weather_underground", "station_id", fallback="").strip()
            and cfg.get("weather_underground", "station_key", fallback="").strip()):
        log.warning("WU upload enabled but station_id / station_key not set in config")
        return False
    return True


def params(cfg: configparser.ConfigParser, reading: Reading) -> dict | None:
    """The upload's query parameters, or None if this reading isn't sent."""
    if reading.type not in OUTDOOR_TYPES:
        return None
    out = {"ID": cfg.get("weather_underground", "station_id").strip(),
           "PASSWORD": cfg.get("weather_underground", "station_key").strip(),
           "dateutc": "now", "action": "updateraw"}
    for field, (name, places) in WU_FIELDS.items():
        v = reading.fields.get(field)
        if isinstance(v, (int, float)):
            out[name] = str(round(float(v), places) if places else int(round(v)))
    return out if len(out) > 4 else None


def send(cfg: configparser.ConfigParser, reading: Reading) -> None:
    p = params(cfg, reading)
    if p is None or subscriber.already_sent_to(cfg, "weather_underground", reading) or not pace.due(0):        # every reading, unless WU asked us to wait
        return
    answer = service.call(WU_URL, p, timeout=10)
    pace.mark()
    pace.answered(answer, 60)
    status, body = answer
    if status == 200:
        log.info("WU upload OK: %s", body)
        report(NAME, True, body)
    else:
        why = f"{status} {body[:200]}" if status else body
        log.warning("WU upload failed: %s", why)
        report(NAME, False, why)
