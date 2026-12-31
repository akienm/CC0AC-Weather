"""
Pass the hub's posts on to AcuRite, so the My AcuRite app keeps showing them (SPEC 5.7).

Off unless chosen: [acurite] enabled, or, on a station set up before 1.8.14, [hub] relay
(which was on by default). Each reading the Access hub carried is handed here after the
database has it, and its post goes on to AcuRite exactly as the hub sent it: same method,
path and query, body and User-Agent (AcuRite refuses anything not calling itself Atlas/<fw>),
all from the hub's saddlebag. The hub itself was answered at once by the station; nothing
here keeps it waiting.

AcuRite answers {"timezone": ...} or {}, and that is all it said to 70,085 posts in a month
on one station (SPEC 5.7). Anything else it says is logged, in case it is a message for the hub.

[sanity] hold_back_from_acurite = yes: what the sanity check held back is taken out of the
post first, so the AcuRite app (and whatever AcuRite forwards to) never shows it.

AcuRite can also upload to Weather Underground, if it is linked in My AcuRite. Two uploads
of every reading would make each arrive twice, so while Weather Underground is sending too,
this asks the owner which of us should (questions), and until the owner says AcuRite doesn't
([acurite] sends_to_weather_underground = no), it tells anyone who asks that it already sends
the hub's readings there (also_sends), and Weather Underground leaves them to it.
"""

from __future__ import annotations

import configparser
import json
import logging
import time
from calendar import timegm
from typing import Any, Callable

from cc0ac import service
from cc0ac.iolog import report
from cc0ac.source_plugins import Reading, acurite_access
from cc0ac.subscriber import Setting

log = logging.getLogger("acurite")

NAME = "acurite"
# Handed a reading when the hub's saddlebag arrives, on its own or joining a reading the
# radio already kept (SPEC 5.13), so each post goes on once.
CARRIED_BY = (acurite_access.NAME,)
SETTINGS = (Setting("url", "AcuRite's address"),
            Setting("sends_to_weather_underground", "AcuRite also uploads to Weather Underground (yes / no)"),)
URL = "https://atlasapi.myacurite.com"
WU = "weather_underground"
# A post older than this is not passed on: readings read back from the raw logs ([capture] read)
# go to the subscribers too, and AcuRite has no use for last month's.
FRESH_S = 600
QUESTION = ("AcuRite also uploads to Weather Underground, if it is linked in My AcuRite, so every reading "
            "would arrive there twice. Unlink Weather Underground in My AcuRite and set [acurite] "
            "sends_to_weather_underground = no (we upload them, with our checks), or set it to yes to leave "
            "the hub's readings to AcuRite, or stop sending to AcuRite. Until then, Weather Underground "
            "leaves the hub's readings to AcuRite.")


def enabled(cfg: configparser.ConfigParser) -> bool:
    if not cfg.getboolean("hub", "enabled", fallback=True):
        return False
    if cfg.has_option(NAME, "enabled"):
        return cfg.getboolean(NAME, "enabled", fallback=False)
    return cfg.getboolean("hub", "relay", fallback=True)


def _url(cfg: configparser.ConfigParser) -> str:
    return (cfg.get(NAME, "url", fallback="").strip() or cfg.get("hub", "relay_url", fallback="").strip()
            or URL).rstrip("/")


def _says_it_sends_to_wu(cfg: configparser.ConfigParser) -> str:
    return cfg.get(NAME, "sends_to_weather_underground", fallback="").strip().lower()


def _hub_bag(reading: Reading) -> dict | None:
    """The hub's saddlebag, if the hub carried this reading as a live post."""
    for bag in reading.saddlebags or ():
        if bag.get("source_plugin") == acurite_access.NAME and bag.get("user_agent") and bag.get("path"):
            return bag
    return None


def _fresh(bag: dict, now: float) -> bool:
    try:
        return now - timegm(time.strptime(bag["received_utc"], "%Y-%m-%dT%H:%M:%SZ")) <= FRESH_S
    except (KeyError, TypeError, ValueError):
        return False


def forwarded(cfg: configparser.ConfigParser, reading: Reading, now: float | None = None) -> tuple | None:
    """(url, body, headers) for AcuRite, or None if this reading isn't passed on."""
    bag = _hub_bag(reading)
    if bag is None or not _fresh(bag, now or time.time()):
        return None
    path, body = bag["path"], bag.get("body")
    ctype = bag.get("content_type") or ""
    if cfg.getboolean("sanity", "hold_back_from_acurite", fallback=False) and reading.suspect:
        head, _, query = path.partition("?")
        path = f"{head}?{acurite_access.without(query, reading.suspect)}"
        if body and "form-urlencoded" in ctype:
            body = acurite_access.without(body, reading.suspect)
    if body is None and bag.get("method") == "POST":
        body = ""
    headers = {"User-Agent": bag["user_agent"]}
    if ctype:
        headers["Content-Type"] = ctype
    return _url(cfg) + path, (body.encode() if body is not None else None), headers


def usual(body: str) -> bool:
    """One of the two things AcuRite has been measured to say."""
    try:
        said = json.loads(body)
    except ValueError:
        return False
    return said == {} or isinstance(said, dict) and list(said) == ["timezone"]


def send(cfg: configparser.ConfigParser, reading: Reading) -> None:
    out = forwarded(cfg, reading)
    if out is None:
        return
    url, body, headers = out
    answer = service.call(url, body=body, headers=headers, timeout=10)
    status, said = answer
    report("acurite", 200 <= status < 300, f"{status} {said[:200]}" if status else f"no answer: {said[:200]}")
    if status and not usual(said):
        log.warning("AcuRite answered something new to the hub's post: %d %r", status, said[:500])


def also_sends(cfg: configparser.ConfigParser, reading: Reading) -> set[str]:
    """Where else this reading goes through AcuRite: Weather Underground, for the hub's
    readings, unless the owner has said AcuRite doesn't upload there."""
    if _says_it_sends_to_wu(cfg) == "no" or _hub_bag(reading) is None or not enabled(cfg):
        return set()
    return {WU}


def questions(cfg: configparser.ConfigParser, ask: Callable[[str], Any]) -> list[str]:
    if enabled(cfg) and not _says_it_sends_to_wu(cfg) and ask(WU):
        return [QUESTION]
    return []
