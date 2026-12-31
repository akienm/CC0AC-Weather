"""
Air quality and pollen, asked of the web: a source plugin (SPEC 5.2).

Two sensors come in by this pipe. `air` is Open-Meteo's air-quality model for the
station's spot (its AQI, pollutants and UV now, and its past hours for the charts).
`pollen` is the first pollen service that answers: Google's Pollen API, then
pollen.com (and pollen.com's past 30 days, once a day). What each brings back is
a reading of its sensor carrying this lookup's saddlebag: what was asked, which
service answered, and the error if none did. air.py's record() keeps them and
writes air.json; this file stores nothing.

How far the air history has got is this source plugin's own memory, kept across
restarts (memory_path()), so it asks only for the hours it hasn't had.
"""

from __future__ import annotations

import configparser
import json
import logging
import os
import threading
import time
from datetime import datetime, timezone
from typing import Any

from cc0ac import air, iolog, service
from cc0ac.plugins import Setting
from cc0ac.source_plugins import Emit, Reading, memory_path, saddlebag

log = logging.getLogger("acurite")

NAME = "open_meteo_air"
SECTION = "air"
SENSORS = ("air", "pollen")   # the sensors it carries in (NAMES.md)
SETTINGS = (Setting("every", "How often"), Setting("pollen_zip", "Pollen: US ZIP code (pollen.com)"),
            Setting("google_api_key", "Pollen: Google API key", secret=True),
            Setting("pollen_every", "Pollen: how often"))
SADDLEBAG = ("asked", "error")
HOST = "air-quality-api.open-meteo.com"
DEFAULT_CONTACT = "github.com/akienm/CC0AC-Weather"


def enabled(cfg: configparser.ConfigParser) -> bool:
    return cfg.getboolean("air", "enabled", fallback=False)


def _recall() -> dict:
    path = memory_path(NAME)
    try:
        saved = json.loads(path.read_text()) if path is not None else {}
    except (OSError, ValueError):
        return {}
    return saved if isinstance(saved, dict) else {}


def _remember(memory: dict) -> None:
    path = memory_path(NAME)
    if path is None:
        return
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(memory))
        os.replace(tmp, path)
    except OSError:
        pass   # a full disk costs the memory: the next start asks for the 92 days again


def _now_utc() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _reading(sensor: str, receiver: str | None, doc: dict, asked: list[str], error: str | None) -> Reading:
    at = _now_utc()
    return Reading(source_plugin=NAME, sensor_id=sensor, type=sensor, received_utc=at, raw="", receiver=receiver,
                   name="Air quality" if sensor == "air" else "Pollen",
                   saddlebags=[saddlebag(NAME, receiver, at, None, asked=asked, error=error)], doc=doc)


def air_round(lat: float, lon: float, contact: str, memory: dict, history: bool, now: float) -> tuple[Reading, dict]:
    """The sensor `air`: its past hours (when the station keeps history), then now."""
    doc: dict[str, Any] = {"now": None, "hours": []}
    asked = []
    if history:
        try:
            past = air.days_to_fetch(memory.get("last_hour"), now)
            doc["hours"] = air.fetch_history(lat, lon, contact, past, now)
            asked.append(f"history, {past} days")
            if doc["hours"]:
                memory = {**memory, "last_hour": max(r["hour_utc"] for r in doc["hours"])}
            log.info("Air history: %d hours (%d days asked for)", len(doc["hours"]), past)
            iolog.report("open_meteo_air_history", True, f"{len(doc['hours'])} hours")
        except Exception as exc:     # never stops air.json
            log.warning("Air history fetch failed: %s", exc)
            iolog.report("open_meteo_air_history", False, f"air history: {exc}")
    error = None
    try:
        doc["now"] = air.fetch(lat, lon, contact)
        asked.append("now")
        iolog.report("open_meteo_air", True, "air quality fetched")
    except Exception as exc:
        # Loud in the log, named on the page; the last good copy stays.
        log.warning("Air quality fetch failed: %s", exc)
        iolog.report("open_meteo_air", False, f"air: {exc}")
        error = str(exc)
    return _reading("air", HOST, doc, asked, error), memory


def pollen_history(zip_code: str) -> tuple[list[dict], str | None]:
    """pollen.com's past 30 days (its index alone)."""
    try:
        days = air.fetch_pollen_com_history(zip_code)
        log.info("Pollen history: %d days from pollen.com", len(days))
        iolog.report("pollen_com_history", True, f"{len(days)} days")
        return days, None
    except Exception as exc:
        log.warning("Pollen history from pollen.com failed: %s", exc)
        iolog.report("pollen_com_history", False, f"pollen history: {exc}")
        return [], str(exc)


def pollen_round(sources: list, google_key: str, history: list[dict]) -> tuple[Reading, str]:
    """The sensor `pollen`: the forecast from the first service that answers. Returns the
    reading and the name of the service that answered ("" if none did)."""
    failed = []
    for name, get in sources:     # the first that answers
        try:
            forecast = get()
            if not forecast["days"]:
                raise ValueError("no days in its answer")
            iolog.report(name, True, "pollen fetched")
            return _reading("pollen", name, {"forecast": forecast, "history": history}, [name], None), name
        except Exception as exc:
            said = air._redact(str(exc), google_key)
            log.warning("Pollen from %s failed: %s", name, said)
            iolog.report(name, False, f"pollen: {said}")
            failed.append(f"{name}: {said}")
    return _reading("pollen", None, {"forecast": None, "history": history}, [n for n, _ in sources],
                    "; ".join(failed)), ""


def pollen_wait(answered: str, every: float | None) -> float:
    """Seconds until pollen is asked again: RETRY_S when none answered, else `every` if
    set, else the pace of the service that answered (Google's calls count against a key)."""
    if not answered:
        return air.RETRY_S
    return every or air.POLLEN_EVERY_S.get(answered, air.EVERY_S)


def carry(lat: float, lon: float, contact: str, emit: Emit, google_key: str = "", zip_code: str = "",
          history: bool = True, every: float = air.EVERY_S, pollen_every: float | None = None) -> None:
    """Forever: each sensor on its own clock (a pollen site down for days is retried on its
    own, without the air quality fetched every 5 minutes)."""
    sources = air.pollen_sources(lat, lon, google_key, zip_code)
    memory = _recall()
    pollen_due = 0.0
    air_at = pollen_at = 0.0
    while True:
        now = time.time()
        if now >= air_at:
            reading, memory = air_round(lat, lon, contact, memory, history, now)
            _remember(memory)
            air_at = now + (air.RETRY_S if reading.saddlebags[0]["error"] else every)
            emit(reading)
        if sources and now >= pollen_at:
            days = []
            if history and zip_code and now >= pollen_due:
                days, error = pollen_history(zip_code)
                pollen_due = now + (air.RETRY_S if error else air.POLLEN_BACKFILL_S)
            reading, answered = pollen_round(sources, google_key, days)
            pollen_at = now + pollen_wait(answered, pollen_every)
            emit(reading)
        time.sleep(max(1.0, min([air_at] + ([pollen_at] if sources else [])) - time.time()))


def run(cfg: configparser.ConfigParser, emit: Emit) -> None:
    """Never returns: the station takes a source plugin that ends for one that finished its work."""
    try:
        lat, lon = cfg.getfloat("station", "latitude"), cfg.getfloat("station", "longitude")
    except (configparser.Error, ValueError):
        log.warning("Air quality is on but [station] latitude/longitude are not set; air quality off")
        threading.Event().wait()
        return
    contact = cfg.get("forecast", "contact", fallback="").strip() or DEFAULT_CONTACT
    asked = cfg.get("air", "pollen_every", fallback="").strip()
    carry(lat, lon, contact, emit, google_key=cfg.get("air", "google_api_key", fallback="").strip(),
          zip_code=cfg.get("air", "pollen_zip", fallback="").strip(), history=True,
          every=service.every(cfg, "air", "every", air.EVERY_S, air.EVERY_S),
          pollen_every=service.every(cfg, "air", "pollen_every", 0, air.POLLEN_FLOOR_S) if asked else None)
