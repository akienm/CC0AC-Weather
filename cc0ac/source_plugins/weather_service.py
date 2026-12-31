"""
The forecast, the airport's weather now, and the Weather Service's alerts, asked of
the web: a source plugin (SPEC 5.2).

Three sensors come in by this pipe. `forecast` is the Weather Service's model
output for the station's grid square (the hourly and 7-day cards, the grid behind
them, and the nearest radar for the Maps pane); outside the US it is Open-Meteo's.
`airport` is the nearest airport's latest observation and its METARs (the
water it measured today). `weather_alerts` is the Weather Service's active alerts
for the spot. What each brings back is a reading of its sensor carrying this
lookup's saddlebag: which parts were asked and the error of each that failed.
forecast.py's record() keeps them and writes forecast.json; this file stores nothing.

Each part keeps its own clock ([forecast] forecast_every, observation_every,
alerts_every); a part that fails is asked again in 5 minutes.
"""

from __future__ import annotations

import configparser
import logging
import threading
import time
from datetime import datetime, timezone
from typing import Any, Callable

from cc0ac import forecast, iolog, service, snow
from cc0ac.plugins import Setting
from cc0ac.source_plugins import Emit, Reading, online, saddlebag

log = logging.getLogger("acurite")

NAME = "weather_service"
SECTION = "forecast"
SETTINGS = (Setting("source", "Where from (auto, nws, open_meteo)"), Setting("contact", "Your contact, for the Weather Service"),
            Setting("forecast_every", "Forecast: how often"), Setting("observation_every", "Airport: how often"),
            Setting("alerts_every", "Alerts: how often"))
SADDLEBAG = ("asked", "errors")
HOST = "api.weather.gov"
RETRY_S = 300
SENSOR_OF = {"point": "forecast", "forecast": "forecast", "grid": "forecast",
             "observation": "airport", "alerts": "weather_alerts"}
SENSORS = tuple(dict.fromkeys(SENSOR_OF.values()))   # the sensors it carries in (NAMES.md)
NAMES = {"forecast": "Forecast", "airport": "Airport", "weather_alerts": "Weather alerts"}


def enabled(cfg: configparser.ConfigParser) -> bool:
    return cfg.getboolean("forecast", "enabled", fallback=False)


def _now_utc() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def reading(sensor: str, receiver: str, doc: dict, asked: list[str], errors: dict[str, str]) -> Reading:
    at = _now_utc()
    return Reading(source_plugin=NAME, sensor_id=sensor, type=sensor, received_utc=at, raw="", receiver=receiver,
                   name=NAMES.get(sensor, sensor),
                   saddlebags=[saddlebag(NAME, receiver, at, None, asked=asked, errors=errors)], doc=doc)


class Lookup:
    """The Weather Service's parts, each on its own clock. Each round, the sensors any
    of whose parts were asked are emitted, one reading each."""

    def __init__(self, lat: float, lon: float, contact: str, every: dict[str, float]):
        self.lat, self.lon, self.contact, self.every = lat, lon, contact, every
        self.due = {part: 0.0 for part in SENSOR_OF}
        self.point: dict | None = None
        self.stations: list | None = None

    def _get(self, url: str) -> dict:
        return forecast._nws_get(url, self.contact)

    def part(self, name: str, docs: dict, asked: dict, errors: dict, work: Callable[[dict], None]) -> None:
        if time.time() < self.due[name]:
            return
        sensor = SENSOR_OF[name]
        doc = docs.setdefault(sensor, {"source": "National Weather Service"})
        asked.setdefault(sensor, []).append(name)
        try:
            work(doc)
            self.due[name] = time.time() + self.every[name]
            iolog.report(NAME, True, f"{name} fetched")
        except Exception as exc:
            # Loud in the log, and named on the page; the last good copy stays.
            log.warning("Weather Service %s fetch failed: %s", name, exc)
            iolog.report(NAME, False, f"{name}: {exc}")
            errors.setdefault(sensor, {})[name] = str(exc)
            self.due[name] = time.time() + RETRY_S

    def get_point(self, doc: dict) -> None:
        self.point = self._get(f"{forecast.NWS_API}/points/{self.lat:.4f},{self.lon:.4f}")["properties"]
        doc["radar"] = self.point.get("radarStation")     # the Maps pane's {radar}
        self.stations = self._get(self.point["observationStations"])["features"]

    def get_forecast(self, doc: dict) -> None:
        assert self.point is not None   # fetched first
        doc["cards"] = {"hourly": forecast._hourly(self._get(self.point["forecastHourly"])),
                        "daily": forecast._daily(self._get(self.point["forecast"]))}

    def get_grid(self, doc: dict) -> None:
        assert self.point is not None
        doc["grid"] = self._get(self.point["forecastGridData"])["properties"]

    def get_observation(self, doc: dict) -> None:
        assert self.stations is not None
        nearest = self.stations[0]
        latest = self._get(f"{forecast.NWS_API}/stations/{nearest['properties']['stationIdentifier']}/observations/latest")
        doc["observation"] = forecast._observation(nearest, latest, self.lat, self.lon)
        # The water the airport measured today, beside the gauge that snow fools (snow.py).
        # Its own failure is named, and never costs the observation.
        try:
            doc["metars"] = snow.fetch_metars(doc["observation"]["station"], self.contact)
        except Exception as exc:
            log.warning("Airport precipitation not fetched: %s", exc)
            doc["metars_error"] = str(exc)

    def get_alerts(self, doc: dict) -> None:
        doc["alerts"] = forecast._alerts(self._get(f"{forecast.NWS_API}/alerts/active?point={self.lat:.4f},{self.lon:.4f}"))

    def round(self) -> list[Reading]:
        docs: dict[str, dict] = {}
        asked: dict[str, list] = {}
        errors: dict[str, dict] = {}
        self.part("point", docs, asked, errors, self.get_point)
        if self.point:
            self.part("forecast", docs, asked, errors, self.get_forecast)
            self.part("grid", docs, asked, errors, self.get_grid)
            self.part("observation", docs, asked, errors, self.get_observation)
            self.part("alerts", docs, asked, errors, self.get_alerts)
        return [reading(sensor, HOST, docs[sensor], asked[sensor], errors.get(sensor, {})) for sensor in docs]


def open_meteo_round(lat: float, lon: float, contact: str) -> Reading:
    """Outside the US: the hourly and 7-day cards from Open-Meteo. No alerts, no airport."""
    doc: dict[str, Any] = {"source": "Open-Meteo"}
    errors = {}
    try:
        doc["cards"] = online.open_meteo_forecast(lat, lon, contact)
        iolog.report("open_meteo", True, "forecast fetched")
    except Exception as exc:
        log.warning("Open-Meteo forecast fetch failed: %s", exc)
        iolog.report("open_meteo", False, f"forecast: {exc}")
        errors["forecast"] = str(exc)
    return reading("forecast", "api.open-meteo.com", doc, ["forecast"], errors)


def carry(cfg: configparser.ConfigParser, emit: Emit) -> None:
    """Forever. Returns at once if [station] has no latitude/longitude (run() then waits)."""
    from cc0ac.config import station_settings
    station = station_settings(cfg)
    if not station:
        log.warning("Forecast is on but [station] latitude/longitude are not set; forecast off")
        return
    lat, lon = station["latitude"], station["longitude"]
    contact = cfg.get("forecast", "contact", fallback=forecast.DEFAULT_CONTACT).strip() or forecast.DEFAULT_CONTACT
    forecast_every = service.every(cfg, "forecast", "forecast_every", forecast.FORECAST_EVERY_S, forecast.FORECAST_FLOOR_S)
    every = {"point": forecast.POINT_EVERY_S, "forecast": forecast_every, "grid": forecast_every,
             "observation": service.every(cfg, "forecast", "observation_every", forecast.OBSERVATION_EVERY_S,
                                          forecast.OBSERVATION_FLOOR_S),
             "alerts": service.every(cfg, "forecast", "alerts_every", forecast.ALERTS_EVERY_S, forecast.ALERTS_FLOOR_S)}
    if online.choose(cfg, "forecast", lat, lon) == "open_meteo":
        while True:
            r = open_meteo_round(lat, lon, contact)
            emit(r)
            time.sleep(RETRY_S if r.saddlebags[0]["errors"] else every["forecast"])
    if every["alerts"] > forecast.ALERTS_SLOW_S:
        log.warning("[forecast] alerts_every = %s: a tornado or flood warning can reach the page up to %s late",
                    service.say(every["alerts"]), service.say(every["alerts"]))
    lookup = Lookup(lat, lon, contact, every)
    while True:
        for r in lookup.round():
            emit(r)
        time.sleep(60)


def run(cfg: configparser.ConfigParser, emit: Emit) -> None:
    """Never returns: the station takes a source plugin that ends for one that finished its work."""
    carry(cfg, emit)
    threading.Event().wait()
