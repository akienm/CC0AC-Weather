"""
What you measured yourself: snow on a board, a ruler in the drift, your own rain gauge.

Entered on the dashboard, from your own network only (web.py, /measured.cgi), kept in
weather.db beside the station's readings and shown on the outdoor card marked as measured
by hand. Akien 2026-12-22, the morning the unheated gauge sat under an inch and a quarter
of snow: "any end user provided measurements could have places on that page... and we
would just mark them as user provided."

Amounts are kept in inches, like the station's rain; the page converts what you type.
measured.js carries the last two days, so the page can show today's and draw them again
without asking the server.
"""

from __future__ import annotations

import json
import sqlite3
import time
from pathlib import Path
from typing import Any

from cc0ac.fsutil import write_atomic

# kind: (what the page calls it, the largest amount believed, in inches)
KINDS: dict[str, tuple[str, float]] = {
    "snowfall": ("New snow", 120.0),
    "snow_depth": ("Snow on the ground", 400.0),
    "rain": ("Rain, your own gauge", 30.0),
    "hail": ("Hail, the largest stone", 8.0),
}
KEPT_ON_PAGE_S = 2 * 86400       # measured.js: the last two days
BACK_LIMIT_S = 7 * 86400         # an entry may be dated up to a week back
NOTE_MAX = 200


def open_table(con: sqlite3.Connection) -> None:
    con.execute("""CREATE TABLE IF NOT EXISTS measured (
        id INTEGER PRIMARY KEY,
        time_utc REAL NOT NULL,       -- when it was measured (epoch seconds)
        kind TEXT NOT NULL,           -- one of measured.KINDS
        value_in REAL NOT NULL,       -- inches
        note TEXT NOT NULL DEFAULT '',
        entered_utc REAL NOT NULL)""")


def check(ask: Any, now: float) -> dict:
    """The page's {kind, value_in, time, note} → a row to keep; ValueError says what's wrong,
    in words for the page."""
    if not isinstance(ask, dict):
        raise ValueError("expected {kind, value_in, time}")
    kind = ask.get("kind")
    if kind not in KINDS:
        raise ValueError(f"what was measured? one of: {', '.join(KINDS)}")
    try:
        value = float(ask.get("value_in"))
    except (TypeError, ValueError):
        raise ValueError("the amount isn't a number") from None
    name, most = KINDS[kind]
    if not 0 <= value <= most:     # a NaN fails both
        raise ValueError(f"{name}: {value:g} in is more than believable")
    try:
        when = float(ask.get("time", now))
    except (TypeError, ValueError):
        raise ValueError("the time isn't a time") from None
    if when > now + 300:
        raise ValueError("that time hasn't come yet")
    if when < now - BACK_LIMIT_S:
        raise ValueError("that's more than a week ago")
    note = str(ask.get("note") or "").strip()[:NOTE_MAX]
    return {"time_utc": when, "kind": kind, "value_in": round(value, 3), "note": note}


def add(con: sqlite3.Connection, row: dict, now: float) -> int:
    open_table(con)
    cur = con.execute("INSERT INTO measured (time_utc, kind, value_in, note, entered_utc) VALUES (?,?,?,?,?)",
                      (row["time_utc"], row["kind"], row["value_in"], row["note"], now))
    con.commit()
    return int(cur.lastrowid or 0)


def remove(con: sqlite3.Connection, entry_id: int) -> bool:
    open_table(con)
    gone = con.execute("DELETE FROM measured WHERE id = ?", (entry_id,)).rowcount
    con.commit()
    return bool(gone)


def recent(con: sqlite3.Connection, now: float, span: float = KEPT_ON_PAGE_S) -> list[dict]:
    open_table(con)
    rows = con.execute("SELECT id, time_utc, kind, value_in, note FROM measured WHERE time_utc >= ? "
                       "ORDER BY time_utc", (now - span,)).fetchall()
    return [{"id": r[0], "time": r[1], "kind": r[2], "value_in": r[3], "note": r[4], "by": "hand"} for r in rows]


def write(write_path: Path, db_path: Path, now: float | None = None) -> None:
    """measured.json / measured.js: the last two days' entries, for the dashboard."""
    now = time.time() if now is None else now
    entries: list[dict] = []
    if db_path.exists():       # never the one to make weather.db: the recorder makes it, with its tables
        con = sqlite3.connect(db_path, timeout=30)
        try:
            entries = recent(con, now)
        finally:
            con.close()
    doc = {"written": now, "kinds": {k: v[0] for k, v in KINDS.items()}, "entries": entries}
    body = json.dumps(doc, indent=1)
    write_atomic(write_path / "measured.json", body)
    write_atomic(write_path / "measured.js", f"window.ACURITE_MEASURED = {body};\n")
