"""The National Weather Service forecast, nearest airport observation and alerts (or Open-Meteo), written to forecast.json / forecast.js."""

from __future__ import annotations

import configparser
import json
import logging
import sqlite3
import time
import urllib.parse
import urllib.request
from collections.abc import Callable
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

from cc0ac import forecast_check, iolog, service, snow
from cc0ac.config import database_path, sensor_map, station_settings
from cc0ac.fsutil import write_atomic
from cc0ac.source_plugins import online

log = logging.getLogger("acurite")


#
# api.weather.gov: free, no key, US only. It asks every caller to name itself
# in the User-Agent with a way to reach whoever runs it ([forecast] contact).
# The forecast, the airport and the alerts are sensors (SPEC 5.2, step 7): the
# lookup is their source plugin (source_plugins/weather_service.py), and this file holds
# what both halves share (addresses, how to read the answers) and the database's
# half, record(), which writes forecast.json / forecast.js beside current.json.
# Each part keeps its last good copy when a fetch fails, so the page shows an old
# forecast with its age rather than nothing.

NWS_API = "https://api.weather.gov"

DEFAULT_CONTACT = "github.com/akienm/CC0AC-Weather"

# Each is a default: [forecast] forecast_every, observation_every and alerts_every
# change it, never below its floor (pace.py).
FORECAST_EVERY_S = 3600      # the Weather Service reissues forecasts about hourly
FORECAST_FLOOR_S = 900
OBSERVATION_FLOOR_S = 600
ALERTS_FLOOR_S = 120
ALERTS_SLOW_S = 1800         # slower than this, the log says what it costs

OBSERVATION_EVERY_S = 1200   # airports report hourly, some more often

ALERTS_EVERY_S = 600         # a warning shouldn't wait an hour

POINT_EVERY_S = 86400        # the grid square for a location rarely changes

HOURS_KEPT = 48


def _nws_get(url: str, contact: str) -> dict:
    req = urllib.request.Request(url, headers={
        "User-Agent": f"CC0AC-Weather ({contact})", "Accept": "application/geo+json"})
    return json.loads(service.fetch(req, timeout=30))


def _mph(wind: str | None) -> int | None:
    """'5 mph' or '5 to 10 mph' → the larger number."""
    nums = [int(w) for w in str(wind or "").split() if w.isdigit()]
    return max(nums) if nums else None


def _value(q: dict | None, scale: float = 1.0, places: int = 0) -> float | None:
    """A Weather Service quantity ({"value": ..., "unitCode": ...}) → a plain number."""
    v = (q or {}).get("value")
    return None if v is None else round(v * scale, places) if places else round(v * scale)


def _miles_between(lat1: Any, lon1: Any, lat2: Any, lon2: Any) -> float:
    from math import asin, cos, radians, sin, sqrt
    a = sin(radians(lat2 - lat1) / 2) ** 2 + cos(radians(lat1)) * cos(radians(lat2)) * sin(radians(lon2 - lon1) / 2) ** 2
    return 3958.8 * 2 * asin(sqrt(a))


def _hourly(doc: dict) -> dict:
    props = doc["properties"]
    return {"updated": props.get("updateTime") or props.get("generatedAt"), "periods": [
        {"start": p["startTime"], "day": p.get("isDaytime"), "temp_f": p.get("temperature"),
         "pop": _value(p.get("probabilityOfPrecipitation")),
         "humidity_pct": _value(p.get("relativeHumidity")),
         "wind_mph": _mph(p.get("windSpeed")), "wind_from": p.get("windDirection"),
         "sky": p.get("shortForecast")}
        for p in props["periods"][:HOURS_KEPT]]}


def _daily(doc: dict) -> dict:
    props = doc["properties"]
    return {"updated": props.get("updateTime") or props.get("generatedAt"), "periods": [
        {"name": p["name"], "start": p["startTime"], "day": p.get("isDaytime"),
         "temp_f": p.get("temperature"), "pop": _value(p.get("probabilityOfPrecipitation")),
         "wind": p.get("windSpeed"), "wind_from": p.get("windDirection"),
         "sky": p.get("shortForecast"), "detail": p.get("detailedForecast")}
        for p in props["periods"]]}


def _observation(station: dict, doc: dict, lat: float, lon: float) -> dict:
    props, s = doc["properties"], station["properties"]
    s_lon, s_lat = station["geometry"]["coordinates"][:2]
    return {"station": s["stationIdentifier"], "name": s.get("name"),
            "distance_mi": round(_miles_between(lat, lon, s_lat, s_lon), 1),
            "time": props.get("timestamp"), "sky": props.get("textDescription"),
            "visibility_mi": _value(props.get("visibility"), 1 / 1609.344, 1),
            "clouds": [{"amount": c.get("amount"), "base_ft": _value(c.get("base"), 3.28084)}
                       for c in props.get("cloudLayers") or []]}


def _alerts(doc: dict) -> list:
    return [{"event": p.get("event"), "severity": p.get("severity"), "headline": p.get("headline"),
             "onset": p.get("onset"), "ends": p.get("ends") or p.get("expires"),
             "description": p.get("description"), "instruction": p.get("instruction")}
            for p in (f["properties"] for f in doc.get("features", []))]


# What forecast.json says: the last good copy of each part and the last error of each.
# The database subscriber keeps it while the station runs.
_OUT: dict[str, dict] = {}


def _kept(db_path: Path | None, work: Callable[[sqlite3.Connection], Any]) -> Any:
    """The forecast and the sky into weather.db; a failure there is logged and never stops forecast.json."""
    if db_path is None:
        return None
    try:
        con = sqlite3.connect(db_path, timeout=30)
        try:
            return work(con)
        finally:
            con.close()
    except Exception as exc:
        log.warning("Forecast record not kept: %s", exc)
        return None


def record(reading: Any, write_path: Path, db_path: Path | None, cfg: configparser.ConfigParser | None = None) -> None:
    """The database subscriber, handed a reading of `forecast`, `airport` or `weather_alerts`
    (source_plugins/weather_service.py, SPEC 5.2): the grid and the sky into weather.db, and
    forecast.json written. A part that failed (its error in the saddlebag) keeps its last
    good copy and is named on the page."""
    doc = reading.doc or {}
    bag = (reading.saddlebags or [{}])[0]
    out = _OUT.setdefault(str(write_path), {"source": doc.get("source", "National Weather Service"), "errors": {}})
    if doc.get("source"):
        out["source"] = doc["source"]
    today = date.today()
    if "radar" in doc:
        out["radar"] = doc["radar"]
    if "cards" in doc:
        out.update(doc["cards"])
    if "grid" in doc:
        props = doc["grid"]
        new = _kept(db_path, lambda con: forecast_check.keep_grid(con, props))
        out.setdefault("snow", {})["forecast"] = {"day": today.isoformat(), "issued": props.get("updateTime"),
                                                  "snow_in": snow.forecast_today(props, today)}
        if new or out.get("local", {}).get("today") != today.isoformat():
            # Worked out only when there's a new grid: that's when there's anything new to correct.
            found = _kept(db_path, lambda con: forecast_check.local(con, cfg, today,
                                                                   sensor_map(cfg) if cfg is not None else {}))
            if found is not None:
                out["local"] = found
    if "observation" in doc:
        out["observation"] = doc["observation"]
        _kept(db_path, lambda con: forecast_check.keep_sky(con, doc["observation"]))
        snowed = out.setdefault("snow", {})
        if "metars" in doc:
            try:
                found = snow.airport_water(doc["metars"], forecast_check._local(today))
                snowed["airport"] = {"station": doc["observation"]["station"], "day": today.isoformat(), **found}
                snowed.pop("airport_error", None)
            except Exception as exc:
                log.warning("Airport precipitation not worked out: %s", exc)
                snowed["airport_error"] = str(exc)
        elif "metars_error" in doc:
            snowed["airport_error"] = doc["metars_error"]
    if "alerts" in doc:
        out["alerts"] = doc["alerts"]
    errors = bag.get("errors") or {}
    when = bag.get("received_utc") or datetime.now(timezone.utc).isoformat(timespec="seconds")
    for part in bag.get("asked") or []:
        if part in errors:
            out["errors"][part] = f"{when}: {errors[part]}"
        else:
            out["errors"].pop(part, None)
    out["written"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    body = json.dumps(out, indent=2)
    write_atomic(write_path / "forecast.json", body)
    write_atomic(write_path / "forecast.js", f"window.ACURITE_FORECAST = {body};\n")


def run_forecast(cfg: configparser.ConfigParser, write_path: Path) -> None:
    """The source plugin and the database's half wired together without a station (the tests,
    a one-off run): source_plugins/weather_service.py carries, record() keeps."""
    from cc0ac.source_plugins import weather_service
    _OUT.pop(str(write_path), None)
    db_path = database_path(cfg) if cfg.has_option("device", "write_path") else None
    weather_service.carry(cfg, lambda r: record(r, write_path, db_path, cfg))
