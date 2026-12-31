"""
Talking to a service on the internet: one piece for both directions (SPEC 5.12).

A download (the Weather Service, Open-Meteo) and an upload (Windy, Weather
Underground) do the same thing facing opposite ways: call a service on a
schedule, and slow down when it says so. This is that piece.

    pace = Pace("windy")                 # one per service, named like its section
    if pace.due(300):                     # five minutes since the last call, and
        answer = call(url, params)        # not inside a wait the service asked for
        pace.mark()
        pace.answered(answer, 300)        # a 429 or a "come back at" starts a wait

A pace remembers its last call and any wait across a restart, once keep() has
named a folder (the running station does; a test or one-off command leaves no
trace). Without that memory a restarted station called again at once, and Windy
refused it: 23 of its 24 refusals in the week to Dec 30, 2026 came within a
minute of a restart.

How often a download asks is its `*every` setting (every()): a default, and a floor
a setting can't go under, because the free services ask their callers not to hammer
them. (This was pace.py until 1.8.15.)

    every = 6h        30m, 90s, 2d, 1.5h; a bare number is minutes

A service says "wait" three ways, and all three are honoured: an HTTP
`Retry-After` header (seconds, or a date), a JSON body with `retry_after`
(Windy: {"retry_after":"2026-12-31T01:14:01.000Z"}), or a bare 429, which waits
one more interval. No wait is held longer than a day, so a service that names a
date years off, or a clock that jumps, can't silence an output for good.
"""

from __future__ import annotations

import configparser
import json
import logging
import os
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path

log = logging.getLogger("acurite")

VERSION = (Path(__file__).resolve().parent.parent / "VERSION").read_text().split("/")[0].strip()
SOFTWARE = f"CC0AC-Weather-{VERSION}"
CONFIG_DIR = Path.home() / ".cc0ac-weather"
LONGEST_WAIT = 86400.0

# Set by the program at work with keep(); until then a pace lives in memory only.
STATE_DIR: Path | None = None


def keep(folder: Path | None = None) -> None:
    global STATE_DIR
    STATE_DIR = folder or CONFIG_DIR / "pace"


class Answer(tuple):
    """(status, body), as every caller already unpacks it, plus `retry_at`:
    when the service asked to be called again (epoch seconds), or None."""

    def __new__(cls, status: int, body: str, retry_at: float | None = None):
        self = super().__new__(cls, (status, body))
        self.retry_at = retry_at
        return self


def retry_at(status: int, headers, body: str, now: float | None = None) -> float | None:
    """When the service asked to be called again, from any of its three ways of saying it."""
    now = time.time() if now is None else now
    said = headers.get("Retry-After") if headers is not None else None
    if said:
        said = said.strip()
        if said.isdigit():
            return now + int(said)
        try:
            return parsedate_to_datetime(said).timestamp()
        except (TypeError, ValueError, IndexError):
            pass
    try:
        text = json.loads(body).get("retry_after") if body and body.lstrip().startswith("{") else None
    except (ValueError, AttributeError):
        text = None
    if isinstance(text, (int, float)) and not isinstance(text, bool):
        return now + float(text)
    if isinstance(text, str):
        try:
            return datetime.fromisoformat(text.replace("Z", "+00:00")).astimezone(timezone.utc).timestamp()
        except ValueError:
            pass
    return None


def call(url: str, params: dict | None = None, body: bytes | None = None,
         headers: dict | None = None, timeout: float = 20) -> Answer:
    """One call: GET url?params, or POST body. The status and body, errors included
    (they say why); a server that can't be reached is status 0 with the reason."""
    if params:
        url += ("&" if "?" in url else "?") + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, data=body, method="POST" if body is not None else "GET",
                                 headers={"User-Agent": SOFTWARE, **(headers or {})})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            text = resp.read().decode(errors="replace").strip()
            return Answer(resp.status, text, retry_at(resp.status, resp.headers, text))
    except urllib.error.HTTPError as exc:
        text = exc.read().decode(errors="replace").strip()
        return Answer(exc.code, text, retry_at(exc.code, exc.headers, text))
    except (urllib.error.URLError, OSError, ValueError) as exc:
        return Answer(0, str(getattr(exc, "reason", exc)))


DOWNLOAD_WAIT_S = 300.0   # a download refused with a bare 429 waits this long


class Waiting(OSError):
    """A download not made: its service asked us to wait, and the wait isn't over. An
    OSError, so every fetch's existing "couldn't reach it" handling covers it."""


_PACES: dict[str, "Pace"] = {}
_PACES_LOCK = threading.Lock()


def pace_of(name: str) -> "Pace":
    """The one Pace for a service, shared by every thread that talks to it."""
    with _PACES_LOCK:
        if name not in _PACES:
            _PACES[name] = Pace(name)
        return _PACES[name]


def forget() -> None:
    """Drop every wait held in memory (a test's clean slate; what is saved stays)."""
    with _PACES_LOCK:
        _PACES.clear()


def fetch(req: "urllib.request.Request | str", timeout: float = 30) -> bytes:
    """One download (SPEC 5.12): the body, or the error urlopen raises, as before. What
    it adds is the other half of being a good caller: the service is its host, and a
    host that answers 429, or sends Retry-After, isn't asked again by anything in the
    station until the wait it named is over (Waiting is raised instead). A request
    without a User-Agent gets the station's."""
    if isinstance(req, str):
        req = urllib.request.Request(req)
    if not req.has_header("User-agent"):
        req.add_header("User-Agent", SOFTWARE)
    host = urllib.parse.urlsplit(req.full_url).hostname or "unknown"
    pace = pace_of(f"host-{host}")
    if not pace.due(0):
        until = datetime.fromtimestamp(pace.not_before or 0, timezone.utc).strftime("%Y-%m-%d %H:%M:%SZ")
        raise Waiting(f"{host} asked us to wait until {until}")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.read()
    except urllib.error.HTTPError as exc:
        # The headers alone say it; the body is left for the caller, who may log it.
        if exc.code == 429 or (exc.headers is not None and exc.headers.get("Retry-After")):
            pace.answered(Answer(exc.code, "", retry_at(exc.code, exc.headers, "")), DOWNLOAD_WAIT_S)
        raise


class Pace:
    """How often one service is called, remembered across restarts."""

    def __init__(self, name: str):
        self.name = name
        self.last: float | None = None        # the last call, epoch seconds
        self.not_before: float | None = None  # a wait the service asked for
        self._loaded_from: Path | None = None
        self.lock = threading.Lock()

    def _path(self) -> Path | None:
        return STATE_DIR / f"{self.name}.json" if STATE_DIR is not None else None

    def _load(self) -> None:
        path = self._path()
        if path is None or path == self._loaded_from:
            return
        self._loaded_from = path
        try:
            saved = json.loads(path.read_text())
        except (OSError, ValueError):
            return
        for key in ("last", "not_before"):
            v = saved.get(key) if isinstance(saved, dict) else None
            if isinstance(v, (int, float)) and not isinstance(v, bool):
                setattr(self, key, float(v))

    def _save(self) -> None:
        path = self._path()
        if path is None:
            return
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp = path.with_suffix(".tmp")
            tmp.write_text(json.dumps({"last": self.last, "not_before": self.not_before}))
            os.replace(tmp, path)
        except OSError:
            pass   # a full disk costs the memory, not the upload

    def due(self, every: float, now: float | None = None) -> bool:
        """Has `every` passed since the last call, and any asked-for wait ended?"""
        now = time.time() if now is None else now
        with self.lock:
            self._load()
            if self.not_before is not None and now < min(self.not_before, now + LONGEST_WAIT):
                return False
            # A last call "in the future" is a clock that moved back: not a reason to wait.
            return self.last is None or not (0 <= now - self.last < every)

    def mark(self, now: float | None = None) -> None:
        with self.lock:
            self._load()
            self.last = time.time() if now is None else now
            self._save()

    def answered(self, answer, every: float, now: float | None = None) -> float | None:
        """Note what the service said; the end of a wait it asked for, or None."""
        now = time.time() if now is None else now
        status = answer[0]
        until = getattr(answer, "retry_at", None)
        if until is None and status == 429:
            until = retry_at(status, None, answer[1], now) or now + every
        if until is None or until <= now:
            return None
        until = min(until, now + LONGEST_WAIT)
        with self.lock:
            self._load()
            self.not_before = until
            self._save()
        log.info("%s asked us to wait until %s; waiting",
                 self.name, datetime.fromtimestamp(until, timezone.utc).strftime("%Y-%m-%d %H:%M:%SZ"))
        return until


# ── How often: the *every settings (was pace.py) ──────────────────────────────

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
