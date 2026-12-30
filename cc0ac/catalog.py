"""
Sources write channels (SPEC.md 3.4.3, 1.8): every place a value comes from, named, with
its type and the names it writes.

    fetched     on a schedule: a URL, how often, a parser, the names it writes
    triggered   when something arrives: the radio, the hub's posts, a console's uploads
    programmed  computed from the clock and place, or from other channels

The built-in sources are declared here. An owner can add a fetched source of their own
with settings alone, in config.ini:

    [source.river]
    url = https://waterservices.usgs.gov/nwis/iv/?format=json&sites=09430500
    every = 15m                  ; never faster than every minute
    parser = json                ; the one parser an owner's source can name (for now)

Its answer is kept as river.json beside the station's data and served under the name
`river` (river.value.timeSeries.0...), for a filelet in the owner's display folder to show.

At start the station writes sources.json: what each source is, whether it is on, and
the names it writes. The namespace serves that under `source.<name>`, with how its last
fetch went (iolog). A URL is never served whole (it may carry a key): only its host.
"""

from __future__ import annotations

import configparser
import json
import logging
import re
import threading
import time
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Callable

from . import iolog, pace

log = logging.getLogger("acurite")

FETCHED, TRIGGERED, PROGRAMMED = "fetched", "triggered", "programmed"

# Each built-in source: its type, the config.ini section that switches it on (and how),
# the parser (code, chosen by name), the iolog name its fetches are reported under, the
# host it asks, and the names it writes. `<sensor>` stands for every sensor's key.
BUILT_IN: dict[str, dict[str, Any]] = {
    "hub": {"type": TRIGGERED, "parser": "acurite_access", "writes": ["<sensor>.*"],
            "about": "the AcuRite Access hub's posts"},
    "radio": {"type": TRIGGERED, "parser": "rtl_433", "writes": ["<sensor>.*"],
              "about": "a radio dongle decoding the sensors off the air"},
    "console": {"type": TRIGGERED, "parser": "console_upload", "writes": ["<sensor>.*"],
                "about": "a weather console's uploads"},
    "online": {"type": FETCHED, "parser": "online", "log": "open-meteo", "writes": ["<sensor>.*"],
               "about": "readings from the Weather Service or Open-Meteo, for a station without sensors"},
    "forecast": {"type": FETCHED, "parser": "nws", "log": "weather-service", "host": "api.weather.gov",
                 "every": ("forecast", "forecast_every"), "writes": ["forecast.*", "alerts.*"],
                 "about": "the forecast and advisories"},
    "air": {"type": FETCHED, "parser": "open_meteo_air", "log": "open-meteo-air",
            "host": "air-quality-api.open-meteo.com", "every": ("air", "every"), "writes": ["air.*"],
            "about": "air quality and pollen"},
    "quakes": {"type": FETCHED, "parser": "usgs", "log": "usgs-quakes", "host": "earthquake.usgs.gov",
               "every": ("quakes", "every"), "writes": ["quakes.*"],
               "about": "earthquakes near the station"},
    "climate": {"type": PROGRAMMED, "parser": "climate", "writes": ["climate.*"],
                "about": "records and normals, from the station's own history (and NOAA's normals)"},
    "measured": {"type": TRIGGERED, "parser": "measured", "writes": ["measured.*"],
                 "about": "what you measured yourself (snow, rain), from the dashboard"},
    "derived": {"type": PROGRAMMED, "parser": "derive",
                "writes": ["<sensor>.dew_point", "<sensor>.feels_like", "<sensor>.heat_index",
                           "<sensor>.wind_chill", "outlook.*"],
                "about": "dew point, feels like, the pressure outlook: worked out from other channels"},
    "sky": {"type": PROGRAMMED, "parser": "sky", "writes": ["sky.*"],
            "about": "sun and moon, solstices: from the clock and the station's place"},
    "station": {"type": PROGRAMMED, "parser": "station",
                "writes": ["station.*", "sensors.*", "advisories.*", "warnings.*"],
                "about": "the station's own facts and checks, and its sensors in display order"},
    "status": {"type": PROGRAMMED, "parser": "status", "writes": ["status.*"],
               "about": "how the station itself is doing (the Status page)"},
    "maps": {"type": PROGRAMMED, "parser": "maps", "writes": ["maps.*"],
             "about": "the pictures the Maps pane shows: their addresses, from your [maps] and the forecast's radar"},
}

# Names a surface sets for itself (the page's own state: hours shown, what is open), given
# to the renderer as display.page.*; no source writes them.
SURFACE = ("page",)

OWN_PARSERS = ("json",)
OWN_FLOOR_S = 60.0
OWN_DEFAULT_S = 15 * 60.0
NAME = re.compile(r"^[a-z][a-z0-9_]*$")


def _on(cfg: configparser.ConfigParser, name: str) -> bool:
    """Whether a built-in source is switched on, as the station decides it."""
    from .sources import acurite_access, console_upload, online, rtl_433
    if name == "hub":
        return acurite_access.enabled(cfg)
    if name == "radio":
        return rtl_433.enabled(cfg)
    if name == "console":
        return console_upload.enabled(cfg)
    if name == "online":
        return online.enabled(cfg)
    if name in ("forecast", "air", "quakes"):
        return cfg.getboolean(name, "enabled", fallback=False)
    if name == "climate":
        return True
    return True


def own(cfg: configparser.ConfigParser, taken: set[str] = frozenset()) -> tuple[dict[str, dict], list[str]]:
    """The owner's fetched sources ([source.<name>] sections) and what's wrong with any left out."""
    found: dict[str, dict] = {}
    problems: list[str] = []
    for section in cfg.sections():
        if not section.startswith("source."):
            continue
        name = section[len("source."):]
        if not NAME.match(name):
            problems.append(f"[{section}]: a source's name is lower case letters, digits and underscores")
            continue
        if name in BUILT_IN or name in taken:
            problems.append(f"[{section}]: the name {name!r} is already used")
            continue
        url = cfg.get(section, "url", fallback="").strip()
        if urllib.parse.urlsplit(url).scheme not in ("http", "https"):
            problems.append(f"[{section}]: url must be an http or https address")
            continue
        parser = cfg.get(section, "parser", fallback="json").strip() or "json"
        if parser not in OWN_PARSERS:
            problems.append(f"[{section}]: parser {parser!r} isn't one the station has ({', '.join(OWN_PARSERS)})")
            continue
        try:
            every = pace.every(cfg, section, "every", OWN_DEFAULT_S, OWN_FLOOR_S)
        except ValueError as exc:
            problems.append(f"[{section}]: {exc}")
            continue
        found[name] = {"type": FETCHED, "parser": parser, "url": url, "every": every, "log": f"source-{name}",
                       "host": urllib.parse.urlsplit(url).hostname or "", "writes": [f"{name}.*"],
                       "enabled": cfg.getboolean(section, "enabled", fallback=True), "own": True}
    return found, problems


def every_of(cfg: configparser.ConfigParser, spec: dict) -> float | None:
    """A built-in fetched source's pace in seconds, if it has a setting for it."""
    at = spec.get("every")
    if not at:
        return None
    if isinstance(at, (int, float)):
        return float(at)
    section, key = at
    text = cfg.get(section, key, fallback="").strip()
    try:
        return pace.seconds(text) if text else None
    except ValueError:
        return None


def describe(cfg: configparser.ConfigParser, taken: set[str] = frozenset()) -> dict[str, dict]:
    """What sources.json holds: every source, whether it is on, and the names it writes."""
    out: dict[str, dict] = {}
    for name, spec in BUILT_IN.items():
        entry = {k: v for k, v in spec.items() if k != "every"}
        entry["enabled"] = _on(cfg, name)
        every = every_of(cfg, spec)
        if every is not None:
            entry["every"] = every
        out[name] = entry
    mine, _ = own(cfg, taken)
    for name, spec in mine.items():
        out[name] = {k: v for k, v in spec.items() if k != "url"}    # the host only: a URL may carry a key
    return out


def write(cfg: configparser.ConfigParser, write_path: Path, taken: set[str] = frozenset()) -> None:
    tmp = write_path / "sources.json.tmp"
    tmp.write_text(json.dumps(describe(cfg, taken), indent=1) + "\n")
    tmp.replace(write_path / "sources.json")


def documents(write_path: Path) -> list[str]:
    """The owner's sources' names, each served from <name>.json (from sources.json)."""
    try:
        doc = json.loads((write_path / "sources.json").read_text())
    except (OSError, ValueError):
        return []
    return [n for n, s in doc.items() if isinstance(s, dict) and s.get("own") and NAME.match(n)]


def writer_of(name: str, sources: dict[str, dict] | None = None, sensors: set[str] = frozenset()) -> str | None:
    """The source that writes `name`, or None. A sensor's key matches `<sensor>`."""
    sources = BUILT_IN if sources is None else sources
    head = name.split(".", 1)[0]
    best = None
    for src, spec in sources.items():
        for pattern in spec.get("writes", ()):
            p_head, _, p_rest = pattern.partition(".")
            if p_head == "<sensor>":
                if head not in sensors:
                    continue
            elif p_head != head:
                continue
            rest = name[len(head) + 1:] if "." in name else ""
            if p_rest == "*" or p_rest == rest:
                if p_rest != "*":
                    return src      # an exact name beats a wildcard
                best = best or src
    return best


def fetch_json(url: str, contact: str) -> Any:
    req = urllib.request.Request(url, headers={"User-Agent": f"CC0AC-Weather ({contact})",
                                               "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=60) as resp:
        return json.loads(resp.read())


def run_own(name: str, spec: dict, contact: str, write_path: Path,
            get: Callable[[str, str], Any] = fetch_json, rounds: int | None = None,
            sleep: Callable[[float], None] = time.sleep) -> None:
    """Forever (or `rounds` times): fetch the owner's source, keep its answer as <name>.json.
    A failed fetch keeps the last good file and is reported (iolog, the Status page)."""
    n = 0
    while rounds is None or n < rounds:
        n += 1
        try:
            data = get(spec["url"], contact)
            tmp = write_path / f"{name}.json.tmp"
            tmp.write_text(json.dumps(data))
            tmp.replace(write_path / f"{name}.json")
            iolog.report(spec["log"], True, f"{spec.get('host', '')}: {len(json.dumps(data))} bytes")
        except Exception as exc:
            log.warning("Source %s failed: %s", name, exc)
            iolog.report(spec["log"], False, str(exc))
        sleep(spec["every"])


def start_own(cfg: configparser.ConfigParser, write_path: Path, contact: str, taken: set[str] = frozenset()) -> list[str]:
    """Start a thread for each of the owner's sources that is switched on; log the ones left out."""
    mine, problems = own(cfg, taken)
    for problem in problems:
        log.error("Source left out: %s", problem)
    started = []
    for name, spec in mine.items():
        if spec["enabled"]:
            threading.Thread(target=run_own, args=(name, spec, contact, write_path), daemon=True,
                             name=f"source-{name}").start()
            started.append(name)
    return started
