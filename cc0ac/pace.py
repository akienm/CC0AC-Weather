"""How often the station asks a service on the internet: the `*every` settings.

Each fetch has a default (what a station nobody has touched does) and a floor.
A setting may make a fetch slower without limit, but never faster than its floor:
the free services ask their callers not to hammer them, and a station that gets
itself blocked loses the service for nobody but itself while it lasts. A setting
faster than the floor is used at the floor, and the log says so.

    every = 6h        30m, 90s, 2d, 1.5h; a bare number is minutes
"""

from __future__ import annotations

import configparser
import logging
import re

log = logging.getLogger("acurite")

UNITS = {"s": 1, "m": 60, "h": 3600, "d": 86400}
_FORM = re.compile(r"\s*(\d+(?:\.\d+)?)\s*([a-z]*)\s*", re.I)
_WORDS = {"sec": "s", "secs": "s", "second": "s", "seconds": "s", "min": "m", "mins": "m", "minute": "m",
          "minutes": "m", "hr": "h", "hrs": "h", "hour": "h", "hours": "h", "day": "d", "days": "d"}


def seconds(text: str) -> float:
    """'6h' → 21600. A bare number is minutes. ValueError if it can't be read."""
    m = _FORM.fullmatch(text)
    if not m:
        raise ValueError(f"not a length of time: {text!r}")
    unit = m.group(2).lower() or "m"
    unit = _WORDS.get(unit, unit)
    if unit not in UNITS:
        raise ValueError(f"not a length of time: {text!r} (use s, m, h or d)")
    value = float(m.group(1)) * UNITS[unit]
    if value <= 0:
        raise ValueError(f"not a length of time: {text!r}")
    return value


def say(s: float) -> str:
    for unit, n in (("d", 86400), ("h", 3600), ("m", 60)):
        if s >= n and s % n == 0:
            return f"{int(s // n)}{unit}"
    return f"{s:g}s"


def every(cfg: configparser.ConfigParser | None, section: str, key: str, default: float, floor: float) -> float:
    """Seconds between fetches: [section] key if set and readable, at least `floor`; else `default`."""
    text = cfg.get(section, key, fallback="").strip() if cfg is not None else ""
    if not text:
        return default
    try:
        asked = seconds(text)
    except ValueError as e:
        log.warning("[%s] %s: %s; using the default, %s", section, key, e, say(default))
        return default
    if asked < floor:
        log.warning("[%s] %s = %s is faster than this service allows; using %s", section, key, text, say(floor))
        return floor
    return asked
