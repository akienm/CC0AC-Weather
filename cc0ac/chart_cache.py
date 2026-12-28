"""One copy of each chart period's answer, shared by every visitor and by publishing.

Before, /history.json worked out the answer afresh for every visitor: ten people opening the
Year chart at once was ten copies of the same work. Now each period button's answer (Today,
24 hours, Week, Month, Year, All time) is kept for PACE_S and made again only when someone asks
for it after that. While it is being made, anyone else asking gets the copy kept from before at
once (and only the very first visitor of a period ever waits). Nobody asking: nothing made.

A Range (any two dates) can't be kept, since hardly two are alike, so it is worked out for each
visitor, one at a time: a crowd asking for ranges queues instead of piling onto the database.

How often each period is asked for and how long each takes to make is counted (stats), kept in
chart-stats.json beside the station's other data and shown on the Status page, so the paces can
be set from how the charts are used rather than guessed.
"""

from __future__ import annotations

import json
import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from cc0ac import store

# Seconds a period's answer is kept. Five minutes, the finest bucket (Today's): making all six
# takes a small computer about 3 seconds since 1.7.27, so this is about 1% of one core even
# with the charts published every minute.
PACE_S = {"today": 300, "24h": 300, "week": 300, "month": 300, "year": 300, "all": 300}
RANGE = "range"


class _Kept:
    __slots__ = ("value", "made", "lock")

    def __init__(self) -> None:
        self.value: dict | None = None
        self.made = 0.0
        self.lock = threading.Lock()


_kept: dict[tuple, _Kept] = {}
_guard = threading.Lock()
_one_range = threading.Lock()
_stats: dict[str, dict] = {}
_stats_file: Path | None = None
_stats_written = 0.0


def _key(db: Path, names: Any, period: str, beyond: Any) -> tuple:
    """Everything the answer depends on besides the readings: the database, the period, the
    lightning cut-off and the sensors' names and which are hidden."""
    shown = json.dumps(sorted((str(k), str(v)) for k, v in dict(names or {}).items()))
    hidden = tuple(sorted(getattr(names, "hidden", ()) or ()))
    outdoor = tuple(sorted(getattr(names, "outdoor", ()) or ()))
    return (str(db), period, beyond, shown, hidden, outdoor)


def _count(period: str, made_s: float | None = None) -> None:
    with _guard:
        s = _stats.setdefault(period, {"asked": 0, "made": 0, "made_s": 0.0, "last_s": None, "most_s": 0.0})
        if made_s is None:
            s["asked"] += 1
        else:
            s["made"] += 1
            s["made_s"] = round(s["made_s"] + made_s, 3)
            s["last_s"] = round(made_s, 3)
            s["most_s"] = round(max(s["most_s"], made_s), 3)
    _save()


def history(db: Path, names: Any, q: dict, beyond: Any = None,
            compute: Callable[..., dict] = store.history, clock: Callable[[], float] = time.monotonic) -> dict:
    """store.history's answer for q: a period button's from the kept copy (made again past
    PACE_S, one maker at a time), a Range's worked out now, one at a time."""
    period = q.get("period", "today") if set(q) <= {"period"} else None
    if period not in PACE_S:
        _count(RANGE)
        with _one_range:
            began = clock()
            got = compute(db, names, q, beyond)
            _count(RANGE, clock() - began)
            return got
    _count(period)
    key = _key(db, names, period, beyond)
    with _guard:
        kept = _kept.setdefault(key, _Kept())
    if kept.value is not None and clock() - kept.made < PACE_S[period]:
        return kept.value
    if kept.value is not None:
        if not kept.lock.acquire(blocking=False):
            return kept.value               # someone is making it: the copy from before, now
    else:
        kept.lock.acquire()                 # the first ever: wait for whoever is making it
    try:
        if kept.value is not None and clock() - kept.made < PACE_S[period]:
            return kept.value               # made while this one waited
        began = clock()
        got = compute(db, names, {"period": period}, beyond)
        kept.value, kept.made = got, clock()
        _count(period, kept.made - began)
        return got
    finally:
        kept.lock.release()


def stats() -> dict:
    """{period: asked, made, made_s (all told), last_s, most_s}, since `since`."""
    with _guard:
        return {"since": _stats.get("_since"), **{p: dict(s) for p, s in _stats.items() if p != "_since"}}


def keep_stats_in(path: Path) -> None:
    """Count on from what `path` says (so a restart doesn't start over), and keep writing it."""
    global _stats_file
    if _stats_file is not None:
        _save(force=True)                   # the counts not yet written, before reading back
    try:
        was = json.loads(path.read_text())
    except (OSError, ValueError):
        was = {}
    with _guard:
        _stats.clear()
        _stats["_since"] = was.get("since") or store.epoch_to_iso(time.time())
        for p, s in was.items():
            if p != "since" and isinstance(s, dict):
                _stats[p] = s
    _stats_file = path
    _save(force=True)


def _save(force: bool = False) -> None:
    global _stats_written
    if _stats_file is None or (not force and time.monotonic() - _stats_written < 60):
        return                              # a minute's counts at most lost to a power cut
    _stats_written = time.monotonic()
    try:
        tmp = _stats_file.with_suffix(".tmp")
        tmp.write_text(json.dumps(stats(), indent=1))
        tmp.replace(_stats_file)
    except OSError:
        pass                                # counting is for us; the charts don't wait on it


def forget() -> None:
    """Drop every kept answer and count (the tests start clean)."""
    global _stats_file
    with _guard:
        _kept.clear()
        _stats.clear()
    _stats_file = None
