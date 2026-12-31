"""
Earthquakes near the station, asked of USGS: a source plugin (SPEC 5.2).

The sensor is the USGS earthquake catalogue: what it lists for the circle around
the station is a source, and this lookup is the pipe it comes in by. Each round
emits one reading of the sensor `quakes`, its document the quakes USGS answered
with (quakes.py works out distance, bearing and the shaking here), its saddlebag
what was asked and what came back. The database subscriber stores them and
writes quakes.json (quakes.py record()); this file stores nothing.

A round that fails still emits a reading, with nothing in it and the error in its
saddlebag, so the page can say why its quakes are old.

How far the asking has got (the ten-year backfill, the last poll) is this
source plugin's own memory, kept across restarts (memory_path()).
"""

from __future__ import annotations

import configparser
import json
import logging
import os
import threading
import time
import urllib.request
from datetime import datetime, timezone
from typing import Any

from cc0ac import iolog, quakes, service
from cc0ac.plugins import Setting
from cc0ac.source_plugins import Emit, Reading, memory_path, saddlebag

log = logging.getLogger("acurite")

NAME = "usgs_quakes"
SECTION = "quakes"
SETTINGS = (Setting("miles", "Within (miles)"), Setting("min_magnitude", "From magnitude"),
            Setting("every", "How often"))
SADDLEBAG = ("asked", "answered", "error")
SENSOR = "quakes"
SENSORS = (SENSOR,)   # the sensors it carries in (NAMES.md)
HOST = "earthquake.usgs.gov"
DEFAULT_CONTACT = "github.com/akienm/CC0AC-Weather"


def enabled(cfg: configparser.ConfigParser) -> bool:
    return cfg.getboolean("quakes", "enabled", fallback=False)


def fetch(url: str, contact: str) -> dict:
    req = urllib.request.Request(url, headers={"User-Agent": f"CC0AC-Weather ({contact})"})
    return json.loads(service.fetch(req, timeout=60))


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
        pass   # a full disk costs the memory: the next start asks again, and nothing is kept twice


def round_reading(lat: float, lon: float, miles: float, min_mag: float, contact: str, memory: dict,
                  now: float, get=fetch) -> tuple[Reading, dict]:
    """One round: the reading to emit, and the memory after it (unchanged if it failed)."""
    received = datetime.fromtimestamp(now, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    doc: dict[str, Any] = {"signature": quakes.signature(lat, lon, miles, min_mag), "miles": miles,
                           "min_magnitude": min_mag, "quakes": []}
    try:
        rows, asked, memory = quakes.ask(lat, lon, miles, min_mag, contact, memory, now, get)
        doc["quakes"] = rows
        bag = saddlebag(NAME, HOST, received, None, asked=asked, answered=len(rows), error=None)
    except Exception as exc:
        bag = saddlebag(NAME, HOST, received, None, asked=None, answered=None, error=str(exc))
    reading = Reading(source_plugin=NAME, sensor_id=SENSOR, type=SENSOR, received_utc=received, raw="",
                      receiver=HOST, name="Earthquakes", saddlebags=[bag], doc=doc)
    return reading, memory


def run(cfg: configparser.ConfigParser, emit: Emit) -> None:
    """The loop: a round, emit, sleep. Never returns: the station takes a source plugin that
    ends for one that finished its work."""
    try:
        lat, lon = cfg.getfloat("station", "latitude"), cfg.getfloat("station", "longitude")
    except (configparser.Error, ValueError):
        log.warning("Earthquakes are on but [station] latitude/longitude are not set; earthquakes off")
        threading.Event().wait()
        return
    contact = cfg.get("forecast", "contact", fallback="").strip() or DEFAULT_CONTACT
    miles = cfg.getfloat("quakes", "miles", fallback=quakes.MILES)
    min_mag = cfg.getfloat("quakes", "min_magnitude", fallback=quakes.MIN_MAGNITUDE)
    every = service.every(cfg, "quakes", "every", quakes.EVERY_S, quakes.FLOOR_S)
    memory = _recall()
    while True:
        now = time.time()
        reading, memory = round_reading(lat, lon, miles, min_mag, contact, memory, now)
        bag = reading.saddlebags[0]
        if bag["error"]:
            log.warning("Earthquakes from USGS failed: %s", bag["error"])
            iolog.report(NAME, False, bag["error"])
            wait = quakes.RETRY_S
        else:
            iolog.report(NAME, True, f"{len(bag['asked'])} asked; new or revised: {bag['answered']}")
            _remember(memory)
            wait = min(every, 10) if quakes.backfilling(memory, now) else every   # the backfill: a year every 10 s
        try:
            emit(reading)
        except Exception:
            log.exception("Earthquakes: the reading was not taken")
        time.sleep(wait)
