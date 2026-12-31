"""
Upload to Windy ([windy]): stations.windy.com, its station API (v2, 2026).

Make a station at https://stations.windy.com/stations and copy its ID and
password. Windy shows observations in 5-minute steps, so every 5 minutes is
enough. Checked 2026-10-21: the endpoint answers a wrong password with
"Provided password is invalid" (400).
"""

from __future__ import annotations

import configparser
import logging
from typing import Any

from cc0ac.iolog import report
from cc0ac.output_plugins._station import Station, get, needs, wu_format
from cc0ac.source_plugins import Reading
from cc0ac.subscriber import Setting

log = logging.getLogger("acurite")

NAME = "windy"
SETTINGS = (Setting("station_id", "Station ID"),
            Setting("password", "Password", secret=True),
            Setting("sensor", "Sensor (its radio ID)"),
            Setting("every_minutes", "Every (minutes)"),)
URL = "https://stations.windy.com/api/v2/observation/update"
station = Station("windy", every_minutes=5)


def enabled(cfg: configparser.ConfigParser) -> bool:
    return needs(cfg, "windy", "station_id", "password")


def params(cfg: configparser.ConfigParser, fields: dict, when: Any) -> dict:
    return {"ID": cfg.get("windy", "station_id").strip(),
            "PASSWORD": cfg.get("windy", "password").strip(), **wu_format(fields, when)}


def send(cfg: configparser.ConfigParser, reading: Reading) -> None:
    due = station.take(cfg, reading)
    if due is None:
        return
    answer = get(URL, params(cfg, *due))
    station.answered(cfg, answer)
    status, body = answer
    if status == 200:
        log.info("Windy upload OK")
    else:
        log.warning("Windy upload failed (%s): %s", status, body[:200])
    report(NAME, status == 200, f"{status} {body[:200]}")
