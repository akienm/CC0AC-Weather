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

A service says "wait" three ways, and all three are honoured: an HTTP
`Retry-After` header (seconds, or a date), a JSON body with `retry_after`
(Windy: {"retry_after":"2026-12-31T01:14:01.000Z"}), or a bare 429, which waits
one more interval. No wait is held longer than a day, so a service that names a
date years off, or a clock that jumps, can't silence an output for good.
"""

from __future__ import annotations

import json
import logging
import os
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
