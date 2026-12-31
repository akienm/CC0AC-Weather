"""The database: storing readings, the daily summaries, and the history and summary queries behind the charts."""

from __future__ import annotations

import configparser
import json
import logging
import math
import sqlite3
import time
from collections.abc import Callable
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from cc0ac import noaa, renames, sanity
from cc0ac.config import Query, SensorNames, display_order
from cc0ac.source_plugins import FIELDS, OUTDOOR_TYPES, RAIN_TYPES, Reading

log = logging.getLogger("acurite")


#
# Every source (see source_plugins/) hands its readings to record_reading(), which
# folds each one into current.json / current.js, appends it to history.csv and
# stores it in the database. Nothing here knows which source a reading came from.

HISTORY_FIELDS = ["timestamp", "sensor_id", "sensor_name", "type"] + sorted(FIELDS)


def iso_to_epoch(iso: str) -> float:
    return datetime.strptime(iso, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc).timestamp()


#
# One row per reading, kept for good: the reading's fields as columns for
# querying and charting, plus exactly what the source heard (for the hub, its
# whole query string) so nothing it sends is ever lost, even fields we don't map
# yet. history.csv stays as a plain-text copy. A reading the hub sends twice (it
# resends whatever AcuRite refused) is heard the same both times, so it is
# stored once.

DB_COLUMNS = sorted(FIELDS)


def open_db(path: Path) -> sqlite3.Connection:
    path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(path, check_same_thread=False, timeout=30)
    con.execute("PRAGMA journal_mode=WAL")
    con.execute("PRAGMA synchronous=NORMAL")
    con.execute(f"""CREATE TABLE IF NOT EXISTS readings (
        received_utc TEXT NOT NULL,  -- when it reached us, e.g. 2026-10-08T18:17:23Z
        hub_utc TEXT,                -- the hub's own dateutc for the reading
        hub_id TEXT,
        sensor_id TEXT NOT NULL,
        type TEXT,                   -- Atlas, tower, ...
        {", ".join(DB_COLUMNS)},
        query TEXT NOT NULL UNIQUE,  -- the hub's query string, exactly as sent
        suspect TEXT                 -- fields held back by sanity.py, as JSON: name, value and why
    )""")
    if "suspect" not in {r[1] for r in con.execute("PRAGMA table_info(readings)")}:
        con.execute("ALTER TABLE readings ADD COLUMN suspect TEXT")   # a database from before 1.3.10
    # One reading, many saddlebags (SPEC 5.13): the bags of the source plugins that carried a
    # reading after the first, beside its row (the first is the row's own hub_id and query).
    con.execute("""CREATE TABLE IF NOT EXISTS carried (
        reading_id INTEGER NOT NULL,     -- the readings row it joined (its rowid)
        source_plugin TEXT NOT NULL,   -- which source plugin carried it (transport before 1.8.23)
        receiver TEXT,
        received_utc TEXT NOT NULL,
        sensor_utc TEXT,
        raw TEXT NOT NULL UNIQUE,        -- what this source plugin heard, exactly
        bag TEXT                         -- the whole saddlebag, as JSON
    )""")
    renames.database(con)       # the names of the last round (1.8.23): carried.transport, nws- ...
    renames.keys(path.parent / "names.json")
    con.execute("CREATE INDEX IF NOT EXISTS carried_by_time ON carried (received_utc)")
    con.execute("CREATE INDEX IF NOT EXISTS readings_by_sensor ON readings (sensor_id, received_utc)")
    con.execute("CREATE INDEX IF NOT EXISTS readings_by_time ON readings (received_utc)")
    # The few readings with these, found without reading the rest (1.7.27): a year's chart
    # read every reading of the year to find the handful held back, or strikes where none were.
    have = {r[1] for r in con.execute("PRAGMA table_info(readings)")}
    for name, column in (("suspect", "suspect"), ("strikes", "strike_count"), ("rain", "rain_day_in")):
        if column in have:   # a database from before a column was added doesn't have it
            con.execute(f"CREATE INDEX IF NOT EXISTS readings_{name} ON readings (received_utc) WHERE {column} IS NOT NULL")
    open_daily(con)
    open_slots(con)
    return con


def store_reading(con: sqlite3.Connection, reading: Reading) -> int | None:
    """Insert one reading; its rowid, or None if that exact reading was already stored
    (as a row, or as a saddlebag another reading carries, SPEC 5.13)."""
    try:
        if con.execute("SELECT 1 FROM carried WHERE raw = ?", [reading.raw]).fetchone():
            return None
    except sqlite3.OperationalError:   # a database opened without open_db: no carried table
        pass
    row = {"received_utc": reading.received_utc, "hub_utc": reading.sensor_utc,
           "hub_id": reading.receiver, "sensor_id": reading.sensor_id, "type": reading.type,
           **reading.fields, "query": reading.raw,
           "suspect": json.dumps(reading.suspect) if reading.suspect else None}
    cur = con.execute(f"INSERT OR IGNORE INTO readings ({', '.join(row)}) VALUES ({', '.join('?' * len(row))})",
                      list(row.values()))
    con.commit()
    return cur.lastrowid if cur.rowcount == 1 else None


def store_carried(con: sqlite3.Connection, reading_id: int, added: dict, suspect: dict, joined: Reading) -> None:
    """A reading another source plugin also carried (SPEC 5.13): the fields it added go into
    the row, and its saddlebag and raw post into carried."""
    cols = {k: v for k, v in added.items() if k in DB_COLUMNS}
    sets = {**cols, "suspect": json.dumps(suspect) if suspect else None}
    con.execute(f"UPDATE readings SET {', '.join(f'{k} = ?' for k in sets)} WHERE rowid = ?",
                [*sets.values(), reading_id])
    for bag in joined.saddlebags:
        con.execute("INSERT OR IGNORE INTO carried (reading_id, source_plugin, receiver, received_utc, sensor_utc, raw, bag)"
                    " VALUES (?, ?, ?, ?, ?, ?, ?)",
                    [reading_id, bag.get("source_plugin") or joined.source_plugin, bag.get("receiver"),
                     bag.get("received_utc") or joined.received_utc, bag.get("sensor_utc"), joined.raw,
                     json.dumps(bag, default=str)])
    con.commit()


def believed_before(db_path: Path, sensor_id: str) -> dict:
    """{field: (value, epoch)}: a sensor's last stored value of each field sanity.py
    watches for jumps, from the last three hours, so a restart picks up where it was."""
    out: dict = {}
    try:
        con = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True, timeout=10)
    except sqlite3.Error:
        return out
    try:
        since = epoch_to_iso(time.time() - 3 * 3600)
        for name in sanity.STEADY:
            row = con.execute(f"""SELECT received_utc, {name} FROM readings WHERE sensor_id = ?
                AND received_utc >= ? AND {name} IS NOT NULL ORDER BY received_utc DESC LIMIT 1""",
                              [sensor_id, since]).fetchone()
            if row:
                out[name] = (float(row[1]), iso_to_epoch(row[0]))
    except sqlite3.Error as exc:
        log.warning("Could not read the last readings of %s: %s", sensor_id, exc)
    finally:
        con.close()
    return out


#
# /history.json?period=today|week|month|year|all, or ?from=...&to=... where each is
# a date (YYYY-MM-DD: from its midnight, to the end of that day) or a date and a
# time (YYYY-MM-DDTHH:MM: that minute exactly), in the station's local time.
# Readings are grouped into time buckets sized so any period comes back as a few
# hundred points: every reading for today, daily averages for a year. Days and
# weeks follow the station's local time, as the hub's daily rain does.
#
# Rain: the hub sends rainin, a rolling total for the last 60 minutes, and
# dailyrainin, the total since local midnight. A day's rain is its highest
# dailyrainin; shorter spans use how much dailyrainin grew within them.

HISTORY_STEPS = [300, 900, 1800, 3600, 2 * 3600, 3 * 3600, 6 * 3600, 12 * 3600, 86400, 7 * 86400]

HISTORY_POINTS = 600   # about how many buckets a chart gets at most


def _when(text: str) -> tuple[float, bool]:
    """A local date or date and time → (epoch, whether it was a date alone)."""
    text = text.strip()
    for fmt, whole_day in (("%Y-%m-%d", True), ("%Y-%m-%dT%H:%M", False), ("%Y-%m-%dT%H:%M:%S", False),
                           ("%Y-%m-%d %H:%M", False)):
        try:
            return datetime.strptime(text, fmt).astimezone().timestamp(), whole_day
        except ValueError:
            pass
    raise ValueError(f"{text!r} is not YYYY-MM-DD or YYYY-MM-DDTHH:MM")


def _history_bounds(q: Query, first: float, now: datetime) -> tuple[float, float, str]:
    """(from, to) in epoch seconds for the request, and the period it names."""
    midnight = now.replace(hour=0, minute=0, second=0, microsecond=0)
    period = q.get("period", "today")
    if "from" in q:
        lo, _ = _when(q["from"])
        hi, whole_day = _when(q.get("to", q["from"]))
        hi += 86400 if whole_day else 0
        if hi <= lo:
            raise ValueError("to must come after from")
        return lo, min(hi, now.timestamp()), "range"
    days = {"24h": 1, "week": 7, "month": 30, "year": 365}
    if period in days:
        return now.timestamp() - days[period] * 86400, now.timestamp(), period
    if period == "all":
        return first, now.timestamp(), period
    return midnight.timestamp(), now.timestamp(), "today"


def rain_step(period: str, lo: float, hi: float, step: int) -> int:
    """The rain bars' width: 5 minutes on Today, 15 on 24 hours, an hour on anything longer,
    or the chart's own step where that is wider (#11: 5-minute bars on a 24-hour chart were too
    thin to read). Each is a multiple of the ones before, so a bar never straddles two."""
    want = 300 if period == "today" else 900 if hi - lo <= 86400 + 60 else 3600
    return max(step, want)


# For SQL: the outdoor sensor types, as ('Atlas', 'Iris', '5N1').
OUTDOOR = "(" + ", ".join(f"'{t}'" for t in OUTDOOR_TYPES) + ")"
# The sensors whose rain counts: the outdoor ones and rain gauges on their own (RAIN_TYPES).
GAUGES = "(" + ", ".join(f"'{t}'" for t in OUTDOOR_TYPES + RAIN_TYPES) + ")"


def _local_days(con: sqlite3.Connection, lo: float | None = None, hi: float | None = None) -> list:
    """[(local date 'YYYY-MM-DD', that day's rain)] from the outdoor sensor's dailyrainin: the
    finished days from `daily` (roll_up), the rest from the readings. Reading every reading
    since the station began for the all-time total was most of a chart's time (1.7.27)."""
    lo_day = epoch_to_day(lo) if lo is not None else ""
    hi_day = epoch_to_day(hi) if hi is not None else "9999-12-31"
    stored: list = []
    since = lo
    if _has_table(con, "daily"):
        # Whole days only: the day `hi` falls in may be cut short, and comes from the readings.
        stored = con.execute(f"""SELECT day, max(rain_in) FROM daily
            WHERE type IN {GAUGES} AND rain_in IS NOT NULL AND day >= ? AND day < ?
            GROUP BY day ORDER BY day""", [lo_day, hi_day]).fetchall()
        last = con.execute("SELECT max(day) FROM daily WHERE day < ?", [hi_day]).fetchone()[0]
        if last is not None and last >= lo_day:
            after = datetime.strptime(last, "%Y-%m-%d") + timedelta(days=1)
            since = max(lo or 0, after.astimezone().timestamp())
    where, args = "", []
    if since is not None:
        where, args = "AND received_utc >= ?", [epoch_to_iso(since)]
    if hi is not None:
        where, args = where + " AND received_utc < ?", args + [epoch_to_iso(hi)]
    tail = con.execute(f"""SELECT date(received_utc, 'localtime') AS d, max(rain_day_in)
        FROM readings WHERE type IN {GAUGES} AND rain_day_in IS NOT NULL {where}
        GROUP BY d ORDER BY d""", args).fetchall()
    seen = {d for d, _ in stored}
    return stored + [r for r in tail if r[0] not in seen]


def epoch_to_iso(epoch: float) -> str:
    return datetime.fromtimestamp(epoch, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _rain_totals(con: sqlite3.Connection, now: datetime) -> dict:
    days = _local_days(con)
    today = now.date()
    week_start = today.toordinal() - (today.isoweekday() % 7)   # weeks start on Sunday
    dated = [(datetime.strptime(d, "%Y-%m-%d").date(), r) for d, r in days]   # once, not once per total
    def total(keep: Any) -> float:
        return round(sum(r for d, r in dated if keep(d)), 2)
    return {"today": total(lambda d: d == today),
            "week": total(lambda d: d.toordinal() >= week_start),
            "month": total(lambda d: (d.year, d.month) == (today.year, today.month)),
            "year": total(lambda d: d.year == today.year),
            "all": total(lambda d: True),
            "since": days[0][0] if days else None}


def _rain_buckets(con: sqlite3.Connection, lo: float, hi: float, step: int, off: int) -> dict:
    """Rain per bucket, at the chart's own step (5 minutes on Today; an hour at the finest
    before 1.7.35): a day's worth from `daily` once buckets reach a day. With more than one
    gauge, each is worked out on its own and a bucket gets the most any of them caught,
    as a day's total does (_local_days): their running totals don't mix."""
    buckets: dict[int, float] = {}
    def key(epoch: float) -> int:
        return int((epoch + off) // step * step - off)
    if step >= 86400:
        for d, rain in _local_days(con, lo, hi):
            day = datetime.strptime(d, "%Y-%m-%d").astimezone().timestamp()
            buckets[key(day)] = buckets.get(key(day), 0) + (rain or 0)
    else:
        gauges = [r[0] for r in con.execute(f"""SELECT DISTINCT sensor_id FROM readings
            WHERE type IN {GAUGES} AND rain_day_in IS NOT NULL AND received_utc >= ? AND received_utc < ?""",
                                             [epoch_to_iso(lo), epoch_to_iso(hi)])]
        for sid in gauges:
            mine: dict[int, float] = {}
            # The time as epoch seconds from SQLite: parsing each one in Python was most of a month's chart.
            # From the gauge's last reading before the period, so its first rain counts from there.
            rows = con.execute("""SELECT CAST(strftime('%s', received_utc) AS INTEGER), rain_day_in FROM readings
                WHERE sensor_id = ? AND rain_day_in IS NOT NULL AND received_utc < ?
                  AND received_utc >= (SELECT coalesce(max(received_utc), '') FROM readings
                                       WHERE sensor_id = ? AND rain_day_in IS NOT NULL AND received_utc < ?)
                ORDER BY received_utc""", [sid, epoch_to_iso(hi), sid, epoch_to_iso(lo)]).fetchall()
            prev = None
            for stamp, total in rows:
                if prev is not None:
                    # A fall to under half is the midnight reset: everything since is new
                    # rain. A smaller dip is the hub wobbling (0.32, 0.31, 0.32): not rain
                    # when it falls, and not rain again when it climbs back.
                    reset = total <= prev / 2
                    grew = total if reset else total - prev
                    if grew > 0 and stamp >= lo:
                        mine[key(stamp)] = mine.get(key(stamp), 0) + grew
                    if total < prev and not reset:
                        continue
                prev = total
            for b, v in mine.items():
                buckets[b] = max(buckets.get(b, 0), v)
    ticks = list(range(key(lo), int(hi) + 1, step))
    return {"step": step, "t": ticks, "in": [round(buckets.get(b, 0), 2) for b in ticks]}


#
# Lightning, strike by strike. A lightning sensor sends a running count of the
# strikes it has heard and the distance to the last one. Each rise in the count
# is that many new strikes (a count smaller than the last means it started again,
# so all of it is new), and a new time of the last strike is at least one, as the
# recorder counts them for the dashboard. A rise is put at the distance the same
# reading gives: the sensor sends only the last strike's, so when several came
# between two readings they share it. A strike farther than [lightning]
# ignore_beyond_mi is left out, here and wherever strikes are counted.

def strike_rise(last: float | None, count: float, last_at: str | None, at: str | None) -> int:
    """How many new strikes a reading's running count says, after the one before it."""
    if last is None:
        return 0
    grew = int(count - last if count >= last else count)
    if at and at != last_at:
        grew = max(grew, 1)
    return grew


def ignored(mi: Any, beyond: float | None) -> bool:
    """A strike past [lightning] ignore_beyond_mi."""
    return beyond is not None and isinstance(mi, (int, float)) and mi > beyond


STRIKES_SHOWN = 5000   # the newest this many readings with strikes, at most


def strikes(con: sqlite3.Connection, lo: float, hi: float, beyond: float | None = None,
            sensor: str | None = None) -> dict:
    """Every reading in [lo, hi) that brought new strikes: {"t", "mi", "n", "sensors"}.
    sensors counts the lightning sensors heard then, so a chart can tell "no strikes"
    from "no lightning sensor". The hour before lo is read as well, so the first
    reading in the period has one to follow."""
    rows = con.execute("""SELECT sensor_id, received_utc, strike_count, last_strike_ts, last_strike_mi,
            lag(strike_count) OVER w, lag(last_strike_ts) OVER w
        FROM readings WHERE strike_count IS NOT NULL AND received_utc >= ? AND received_utc < ?
          AND (? IS NULL OR sensor_id = ?)
        WINDOW w AS (PARTITION BY sensor_id ORDER BY received_utc)
        ORDER BY received_utc""", [epoch_to_iso(lo - 3600), epoch_to_iso(hi), sensor, sensor]).fetchall()
    out: dict = {"t": [], "mi": [], "n": [], "sensors": 0}
    heard = set()
    for sid, at, count, struck, mi, last, last_struck in rows:
        t = iso_to_epoch(at)
        if t < lo:
            continue
        heard.add(sid)
        n = strike_rise(last, count, last_struck, struck)
        if n and not ignored(mi, beyond):
            out["t"].append(int(t))
            out["mi"].append(None if mi is None else round(mi, 1))
            out["n"].append(n)
    for k in ("t", "mi", "n"):
        out[k] = out[k][-STRIKES_SHOWN:]
    out["sensors"] = len(heard)
    return out


# The fields the charts draw that a held-back value can be shown on.
HELD_SHOWN = ("temp_f", "humidity_pct", "wind_mph", "wind_gust_mph", "pressure_inhg", "uv_index")


def for_pages(db_path: Path, sensors: SensorNames) -> sqlite3.Connection:
    """The database read-only, as the pages see it: a sensor the pages leave out
    (sensors.hidden, sensor_config.py's disposition) is not in it. TEMP views named
    readings and daily stand in front of the tables, and SQLite looks a bare name up
    in TEMP first, so every query reading for a page leaves those sensors out without
    each one having to say so."""
    con = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True, timeout=10)
    left_out = sorted(getattr(sensors, "hidden", ()))
    if left_out:
        ids = ", ".join("'" + sid.replace("'", "''") + "'" for sid in left_out)
        for table in ("readings", "daily", "slots"):
            if con.execute("SELECT 1 FROM main.sqlite_master WHERE type = 'table' AND name = ?", [table]).fetchone():
                con.execute(f"CREATE TEMP VIEW {table} AS SELECT * FROM main.{table} "
                            f"WHERE lower(sensor_id) NOT IN ({ids})")
    return con


def history(db_path: Path, sensors: SensorNames, q: Query, ignore_beyond_mi: float | None = None) -> dict:
    con = for_pages(db_path, sensors)
    try:
        now = datetime.now().astimezone()
        off = int((now.utcoffset() or timedelta(0)).total_seconds())
        first = con.execute("SELECT min(received_utc) FROM readings").fetchone()[0]
        first = iso_to_epoch(first) if first else now.timestamp()
        if _has_table(con, "air_hours"):     # air's backfill reaches back before the station's first reading
            first = min(first, con.execute("SELECT min(hour_utc) FROM air_hours").fetchone()[0] or first)
        lo, hi, period = _history_bounds(q, first, now)
        period_lo = lo      # the quakes' start: their fill reaches back before the first reading
        lo = max(lo, first) if period != "today" else lo
        step = next((s for s in HISTORY_STEPS if (hi - lo) / s <= HISTORY_POINTS), HISTORY_STEPS[-1])
        bucket = "(CAST(strftime('%s', received_utc) AS INTEGER) + :off) / :step * :step - :off"
        span = {"off": off, "step": step, "lo": epoch_to_iso(lo), "hi": epoch_to_iso(hi), "lo_e": lo, "hi_e": hi}
        t = list(range(int((lo + off) // step * step - off), int(hi) + 1, step))
        index = {b: i for i, b in enumerate(t)}

        def column(rows: Any, n: Any) -> list[list]:
            cols = [[None] * len(t) for _ in range(n)]
            for b, *vals in rows:
                if b in index:
                    for c, v in zip(cols, vals):
                        c[index[b]] = None if v is None else round(v, 2)
            return cols

        out_names = ["temp_f", "temp_min", "temp_max", "dew_point_f", "feels_like_f", "humidity_pct",
                     "wind_mph", "wind_gust_mph", "wind_dir_deg", "pressure_inhg", "uv_index", "light_lux"]
        parts = _parts(con, lo, hi, step, off)
        outdoor = con.execute(f"""SELECT (slot + :off) / :step * :step - :off AS b,
                {_avg("temp_f")}, min(min_temp_f), max(max_temp_f), {_avg("dew_point_f")}, {_avg("feels_like_f")},
                {_avg("humidity_pct")}, {_avg("wind_mph")}, max(max_wind_gust_mph),
                (degrees(atan2(sum(sum_dir_sin), sum(sum_dir_cos))) + 360) % 360,
                {_avg("pressure_inhg")}, max(max_uv_index), {_avg("light_lux")}
            FROM ({parts["sql"]}) WHERE type IN {OUTDOOR} GROUP BY b""", {**span, **parts["args"]}).fetchall()
        by_room: dict = {}
        for b, sid, kind, temp, hum in con.execute(f"""SELECT (slot + :off) / :step * :step - :off AS b,
                sensor_id, max(type), {_avg("temp_f")}, {_avg("humidity_pct")}
            FROM ({parts["sql"]}) WHERE type NOT IN {GAUGES} GROUP BY b, sensor_id""", {**span, **parts["args"]}):
            by_room.setdefault((sid, kind), []).append((b, temp, hum))
        rooms = []
        for (sid, kind), rows in by_room.items():
            temp, hum = column(rows, 2)
            rooms.append({"id": sid, "name": sensors.get(sid, f"{kind} {sid}"), "temp_f": temp, "humidity_pct": hum})
        rooms.sort(key=lambda r: display_order(sensors, r["id"], r["name"]))
        marked = getattr(sensors, "outdoor", ()) or ()
        outside = [r for r in rooms if str(r["id"]).lower() in marked]
        rooms = [r for r in rooms if str(r["id"]).lower() not in marked]
        # What sanity.py held back, bucket by bucket, for the charts to show faded.
        held_out: dict = {}
        held_rooms: dict = {}
        for sid, kind, at, suspect in con.execute("""SELECT sensor_id, type, received_utc, suspect FROM readings
                WHERE suspect IS NOT NULL AND received_utc >= ? AND received_utc < ? ORDER BY received_utc""",
                                                  [epoch_to_iso(lo), epoch_to_iso(hi)]):
            try:
                suspect = json.loads(suspect)
            except ValueError:
                continue
            i = index.get(int((iso_to_epoch(at) + off) // step * step - off))
            into = held_out if kind in OUTDOOR_TYPES else held_rooms.setdefault(sid, {})
            for name in HELD_SHOWN:
                v = (suspect.get(name) or {}).get("value")
                if i is not None and isinstance(v, (int, float)):
                    into.setdefault(name, [None] * len(t))[i] = round(v, 2)
        for room in rooms + outside:
            room["held"] = held_rooms.get(room["id"], {})
        out = dict(zip(out_names, column(outdoor, len(out_names))))
        # An AcuRite Access hub has its own barometer and sends the pressure with every sensor's
        # reading, a room's or a rain gauge's as well (1.7.35, #11): a station with no outdoor
        # sensor had a hub measuring pressure and an empty pressure chart. Where no outdoor
        # sensor gave one, the bucket gets the others'.
        others = dict(con.execute(f"""SELECT (slot + :off) / :step * :step - :off AS b, {_avg("pressure_inhg")}
            FROM ({parts["sql"]}) WHERE type NOT IN {OUTDOOR} GROUP BY b HAVING sum(n_pressure_inhg) > 0""",
                                   {**span, **parts["args"]}).fetchall())
        if others:
            mine = out["pressure_inhg"]
            for i, b in enumerate(t):
                if mine[i] is None and others.get(b) is not None:
                    mine[i] = round(others[b], 2)
        return {"period": period, "from": lo, "to": hi, "step": step, "t": t,
                "outdoor": out,
                "held": held_out,
                "rooms": rooms,
                "outside": outside,
                "rain": _rain_buckets(con, lo, hi, rain_step(period, lo, hi, step), off),
                "strikes": {**strikes(con, lo, hi, ignore_beyond_mi), "ignore_beyond_mi": ignore_beyond_mi},
                "rain_totals": _rain_totals(con, now),
                "air": _air_buckets(con, span, index, len(t)),
                "pollen": _pollen_history(con, lo, hi),
                # From the period's start, not the first reading: the fill is older than the station.
                "quakes": quake_points(con, 0 if period == "all" else period_lo, hi)}
    finally:
        con.close()



#
# Air quality and pollen history (air.py writes, the charts read). Two tables of
# their own beside readings, so a database from before them loses nothing and
# readings' columns never change:
#   air_hours    one row an hour: Open-Meteo's modelled AQI and pollutants
#   pollen_days  one row a day per pollen source: its index and the plants behind it

AIR_COLUMNS = ["aqi", "pm2_5", "pm10", "ozone", "nitrogen_dioxide", "dust", "uv_index", "aod"]


def open_air(con: sqlite3.Connection) -> None:
    con.execute(f"""CREATE TABLE IF NOT EXISTS air_hours (hour_utc INTEGER PRIMARY KEY,
        {", ".join(f"{c} REAL" for c in AIR_COLUMNS)})""")
    con.execute("""CREATE TABLE IF NOT EXISTS pollen_days (day TEXT NOT NULL, source TEXT NOT NULL,
        idx REAL, scale REAL, types TEXT, PRIMARY KEY (day, source))""")
    con.commit()


# Earthquakes (quakes.py writes, the dashboard and charts read): one row a quake, by its
# USGS id, with its distance and bearing from the station and the shaking estimated
# there. quakes_state holds what they were asked for and how far back the fill reaches.
QUAKE_COLUMNS = ["id", "time_utc", "updated_utc", "mag", "mag_type", "place", "lat", "lon", "depth_km", "url",
                 "status", "dist_km", "bearing", "mmi"]
QUAKES_SHOWN = 20000   # the charts' dots, at most


def open_quakes(con: sqlite3.Connection) -> None:
    con.execute("""CREATE TABLE IF NOT EXISTS quakes (id TEXT PRIMARY KEY, time_utc INTEGER NOT NULL,
        updated_utc INTEGER, mag REAL, mag_type TEXT, place TEXT, lat REAL, lon REAL, depth_km REAL, url TEXT,
        status TEXT, dist_km REAL, bearing REAL, mmi REAL)""")
    con.execute("CREATE INDEX IF NOT EXISTS quakes_time ON quakes (time_utc)")
    con.execute("CREATE TABLE IF NOT EXISTS quakes_state (key TEXT PRIMARY KEY, value TEXT)")


def quake_state(con: sqlite3.Connection, key: str) -> str | None:
    row = con.execute("SELECT value FROM quakes_state WHERE key = ?", [key]).fetchone()
    return row[0] if row else None


def set_quake_state(con: sqlite3.Connection, key: str, value: str) -> None:
    con.execute("INSERT OR REPLACE INTO quakes_state (key, value) VALUES (?, ?)", [key, value])


def store_quakes(con: sqlite3.Connection, rows: list[dict]) -> int:
    """Each quake once: a revision from USGS replaces the row it revises."""
    con.executemany(f"INSERT OR REPLACE INTO quakes ({', '.join(QUAKE_COLUMNS)}) "
                    f"VALUES ({', '.join('?' * len(QUAKE_COLUMNS))})",
                    [[r[c] for c in QUAKE_COLUMNS] for r in rows])
    return len(rows)


def quake_points(con: sqlite3.Connection, lo: float, hi: float) -> dict | None:
    """The charts' quakes in [lo, hi): {"t", "mag", "mi", "depth_km"}, oldest first; None
    when the station has never fetched any (earthquakes off)."""
    if not _has_table(con, "quakes"):
        return None
    rows = con.execute("""SELECT time_utc, mag, dist_km, depth_km FROM (SELECT * FROM quakes
        WHERE time_utc >= ? AND time_utc < ? ORDER BY time_utc DESC LIMIT ?) ORDER BY time_utc""",
                       [int(lo), int(hi), QUAKES_SHOWN]).fetchall()
    return {"t": [r[0] for r in rows], "mag": [r[1] for r in rows],
            "mi": [None if r[2] is None else round(r[2] / 1.609344, 1) for r in rows],
            "depth_km": [r[3] for r in rows]}


def store_air_hours(con: sqlite3.Connection, hours: list[dict]) -> int:
    """Each {"hour_utc": epoch, <AIR_COLUMNS>...}; an hour already stored is replaced
    (the model's later answer for an hour is its better one). Returns rows written."""
    cols = ["hour_utc", *AIR_COLUMNS]
    con.executemany(f"INSERT OR REPLACE INTO air_hours ({', '.join(cols)}) VALUES ({', '.join('?' * len(cols))})",
                    [[h.get(c) for c in cols] for h in hours])
    con.commit()
    return len(hours)


def last_air_hour(con: sqlite3.Connection) -> int | None:
    return con.execute("SELECT max(hour_utc) FROM air_hours").fetchone()[0]


def store_pollen_days(con: sqlite3.Connection, source: str, scale: float, days: list[dict],
                      replace: bool = True) -> int:
    """Each {"day", "index", "types"}. replace=False keeps a day already stored: a
    backfill (index alone) never overwrites a forecast that named its plants."""
    verb = "INSERT OR REPLACE" if replace else "INSERT OR IGNORE"
    rows = [[d["day"], source, d.get("index"), scale, json.dumps(d.get("types") or [])] for d in days if d.get("day")]
    con.executemany(f"{verb} INTO pollen_days (day, source, idx, scale, types) VALUES (?, ?, ?, ?, ?)", rows)
    con.commit()
    return len(rows)


def _has_table(con: sqlite3.Connection, name: str) -> bool:
    return con.execute("SELECT 1 FROM main.sqlite_master WHERE type = 'table' AND name = ?", [name]).fetchone() is not None


def _air_buckets(con: sqlite3.Connection, span: dict, index: dict, n: int) -> dict:
    """The hourly air rows in the charts' buckets: averages, and the worst hour of PM2.5 and AQI."""
    names = ["aqi", "aqi_max", "pm2_5", "pm2_5_max", "pm10", "ozone", "dust", "aod"]
    out: dict[str, list] = {k: [None] * n for k in names}
    if not _has_table(con, "air_hours"):
        return out
    rows = con.execute("""SELECT (hour_utc + :off) / :step * :step - :off AS b, avg(aqi), max(aqi), avg(pm2_5),
            max(pm2_5), avg(pm10), avg(ozone), avg(dust), avg(aod)
        FROM air_hours WHERE hour_utc >= :lo_e AND hour_utc < :hi_e GROUP BY b""", span).fetchall()
    for b, *vals in rows:
        i = index.get(b)
        if i is None:
            continue
        for k, v in zip(names, vals):
            out[k][i] = None if v is None else round(v, 2)
    return out


def _pollen_history(con: sqlite3.Connection, lo: float, hi: float) -> list[dict]:
    """[{"day", "source", "index", "scale", "types"}] for the local days lo..hi touches."""
    if not _has_table(con, "pollen_days"):
        return []
    first = datetime.fromtimestamp(lo).astimezone().date().isoformat()
    last = datetime.fromtimestamp(hi).astimezone().date().isoformat()
    out = []
    for day, source, idx, scale, types in con.execute(
            "SELECT day, source, idx, scale, types FROM pollen_days WHERE day >= ? AND day <= ? ORDER BY day, source",
            [first, last]):
        try:
            types = json.loads(types or "[]")
        except ValueError:
            types = []
        out.append({"day": day, "source": source, "index": idx, "scale": scale, "types": types})
    return out

#
# One row per sensor per local day in the `daily` table: lows, highs, averages
# and the day's rain. A day is summed up once it is over (when the first reading
# of the next day arrives); today is worked out from the readings when asked.
# Weeks (starting Sunday), months and years are worked out from the days.

DAILY = {   # column → SQL over that day's readings
    "readings": "count(*)",
    "temp_min": "min(temp_f)", "temp_max": "max(temp_f)", "temp_avg": "avg(temp_f)",
    "humidity_min": "min(humidity_pct)", "humidity_max": "max(humidity_pct)",
    "humidity_avg": "avg(humidity_pct)",
    "dew_point_avg": "avg(dew_point_f)",
    "feels_like_min": "min(feels_like_f)", "feels_like_max": "max(feels_like_f)",
    "wind_avg": "avg(wind_mph)", "wind_gust_max": "max(wind_gust_mph)",
    "rain_in": "max(rain_day_in)",
    "pressure_min": "min(pressure_inhg)", "pressure_max": "max(pressure_inhg)",
    "pressure_avg": "avg(pressure_inhg)",
    "uv_max": "max(uv_index)", "light_max": "max(light_lux)",
}

# How a longer period combines its days' values, by column-name ending.
_COMBINE: dict[str, Callable[[list], float]] = {"_min": min, "_max": max, "_avg": lambda v: sum(v) / len(v), "rain_in": sum, "readings": sum}


def _combine(name: str, values: list) -> float | None:
    values = [v for v in values if v is not None]
    if not values:
        return None
    how = next(f for end, f in _COMBINE.items() if name.endswith(end))
    return int(how(values)) if name == "readings" else round(how(values), 2)


def open_daily(con: sqlite3.Connection) -> None:
    con.execute(f"""CREATE TABLE IF NOT EXISTS daily (
        day TEXT NOT NULL,           -- local date, YYYY-MM-DD
        sensor_id TEXT NOT NULL,
        type TEXT,
        {", ".join(f"{c} {'INTEGER' if c == 'readings' else 'REAL'}" for c in DAILY)},
        PRIMARY KEY (day, sensor_id)
    )""")


def epoch_to_day(epoch: float) -> str:
    return datetime.fromtimestamp(epoch).strftime("%Y-%m-%d")


def day_bounds(day: str) -> list[str]:
    """A local date's start and end as UTC times, as received_utc is stored."""
    start = datetime.strptime(day, "%Y-%m-%d")
    end = datetime.fromordinal(start.toordinal() + 1)
    return [epoch_to_iso(start.astimezone().timestamp()), epoch_to_iso(end.astimezone().timestamp())]


def _day_rows(con: sqlite3.Connection, day: str) -> list[dict]:
    rows = con.execute(f"""SELECT sensor_id, max(type), {", ".join(DAILY.values())} FROM readings
        WHERE received_utc >= ? AND received_utc < ? GROUP BY sensor_id""", day_bounds(day)).fetchall()
    return [{"day": day, "sensor_id": r[0], "type": r[1],
             **{c: None if v is None else round(v, 2) for c, v in zip(DAILY, r[2:])}} for r in rows]


def roll_up(con: sqlite3.Connection, now: float, rebuild: bool = False) -> int:
    """Sum up every finished day not yet in `daily` (every day, with rebuild).
    Returns how many days were summed up."""
    open_daily(con)
    if rebuild:
        con.execute("DELETE FROM daily")
    last = con.execute("SELECT max(day) FROM daily").fetchone()[0]
    first = con.execute("SELECT min(received_utc) FROM readings").fetchone()[0]
    if first is None:
        con.commit()
        return 0
    start = (datetime.strptime(last, "%Y-%m-%d").toordinal() + 1 if last
             else datetime.strptime(epoch_to_day(iso_to_epoch(first)), "%Y-%m-%d").toordinal())
    today = datetime.strptime(epoch_to_day(now), "%Y-%m-%d").toordinal()
    done = 0
    for n in range(start, today):
        rows = _day_rows(con, datetime.fromordinal(n).strftime("%Y-%m-%d"))
        for r in rows:
            con.execute(f"INSERT OR REPLACE INTO daily ({', '.join(r)}) VALUES ({', '.join('?' * len(r))})",
                        list(r.values()))
        done += bool(rows)
    con.commit()
    return done


#
# Half-hours (1.7.27). The charts' long periods averaged every reading in them on every visit:
# a year is 1.3 million readings, a minute of a small computer's time. `slots` keeps each
# finished half-hour's sums, counts, lows and highs per sensor, so a year reads 35 thousand
# rows instead, and the averages come out the same (a sum over the sums, over the counts).
# Half an hour, not an hour, so the buckets line up in the time zones half an hour off.

SLOT = 1800
SLOT_AVG = ("temp_f", "dew_point_f", "feels_like_f", "humidity_pct", "wind_mph", "pressure_inhg", "light_lux")
SLOT_COLUMNS = ([c for name in SLOT_AVG for c in (f"sum_{name}", f"n_{name}")]
                + ["min_temp_f", "max_temp_f", "max_wind_gust_mph", "max_uv_index", "sum_dir_sin", "sum_dir_cos"])
SLOT_SQL = ", ".join([f for name in SLOT_AVG for f in (f"sum({name})", f"count({name})")]
                     + ["min(temp_f)", "max(temp_f)", "max(wind_gust_mph)", "max(uv_index)",
                        "sum(sin(radians(wind_dir_deg)))", "sum(cos(radians(wind_dir_deg)))"])
SLOT_OF = f"CAST(strftime('%s', received_utc) AS INTEGER) / {SLOT} * {SLOT}"


def open_slots(con: sqlite3.Connection) -> None:
    con.execute(f"""CREATE TABLE IF NOT EXISTS slots (
        slot INTEGER NOT NULL,       -- the half-hour's start, epoch seconds
        sensor_id TEXT NOT NULL,
        type TEXT,
        {", ".join(f"{c} {'INTEGER' if c.startswith('n_') else 'REAL'}" for c in SLOT_COLUMNS)},
        PRIMARY KEY (slot, sensor_id)
    )""")
    # How far the half-hours are summed up: every reading before `through` is in `slots`.
    con.execute("CREATE TABLE IF NOT EXISTS slots_through (through INTEGER NOT NULL)")


def slots_through(con: sqlite3.Connection) -> int | None:
    """Epoch seconds every reading before which is summed up in `slots`; None before the first."""
    if not _has_table(con, "slots_through"):
        return None
    row = con.execute("SELECT max(through) FROM slots_through").fetchone()
    return row[0] if row else None


def roll_up_slots(con: sqlite3.Connection, now: float, rebuild: bool = False,
                  most_s: float | None = None) -> bool:
    """Sum up the finished half-hours not yet in `slots` (all of them again, with rebuild), at
    most `most_s` seconds of them: the first time, the station's whole history takes a small
    computer most of a minute, and readings arriving meanwhile would wait on the database, so
    the recorder catches up a week at a time. Readings are stored as they arrive, so a
    finished half-hour never changes; an import of old readings rebuilds. True once caught up."""
    open_slots(con)
    if rebuild:
        con.execute("DELETE FROM slots")
        con.execute("DELETE FROM slots_through")
    start = slots_through(con)
    if start is None:
        first = con.execute("SELECT min(received_utc) FROM readings").fetchone()[0]
        start = int(iso_to_epoch(first)) // SLOT * SLOT if first else int(now) // SLOT * SLOT
    goal = int(now) // SLOT * SLOT
    end = goal if most_s is None else min(goal, start + int(most_s) // SLOT * SLOT)
    if end > start:
        con.execute(f"""INSERT OR REPLACE INTO slots (slot, sensor_id, type, {", ".join(SLOT_COLUMNS)})
            SELECT {SLOT_OF} AS s, sensor_id, max(type), {SLOT_SQL} FROM readings
            WHERE received_utc >= ? AND received_utc < ? GROUP BY s, sensor_id""",
                    [epoch_to_iso(start), epoch_to_iso(end)])
    con.execute("DELETE FROM slots_through")
    con.execute("INSERT INTO slots_through (through) VALUES (?)", [max(end, start)])
    con.commit()
    return end >= goal


def _avg(name: str) -> str:
    return f"sum(sum_{name}) * 1.0 / sum(n_{name})"


def _parts(con: sqlite3.Connection, lo: float, hi: float, step: int, off: int) -> dict:
    """The readings of [lo, hi) as rows of sums per sensor and piece of time ("slot"): the
    stored half-hours where they fit whole, the readings themselves at the ends."""
    raw_grain = math.gcd(step, abs(off)) if off else step
    named = ", ".join(f"{e} AS {c}" for e, c in zip(SLOT_SQL.split(", "), SLOT_COLUMNS))
    raw = (f"""SELECT CAST(strftime('%s', received_utc) AS INTEGER) / :grain * :grain AS slot, sensor_id,
            max(type) AS type, {named} FROM readings WHERE {{where}} GROUP BY 1, sensor_id""")
    names = ", ".join(["slot", "sensor_id", "type", *SLOT_COLUMNS])
    through = slots_through(con) if step % SLOT == 0 and off % SLOT == 0 else None
    if through is not None:
        a = min(math.ceil(lo / SLOT) * SLOT, hi)                    # the first whole half-hour
        b = max(a, min(through, int(hi) // SLOT * SLOT))
        if b > a:
            grain = math.gcd(raw_grain, SLOT)
            where = "(received_utc >= :lo AND received_utc < :a_iso) OR (received_utc >= :b_iso AND received_utc < :hi)"
            sql = (f"SELECT {names} FROM slots WHERE slot >= :a AND slot < :b UNION ALL "
                   + raw.format(where=where))
            return {"sql": sql, "args": {"a": a, "b": b, "a_iso": epoch_to_iso(a), "b_iso": epoch_to_iso(b),
                                         "grain": grain}}
    return {"sql": raw.format(where="received_utc >= :lo AND received_utc < :hi"), "args": {"grain": raw_grain}}


def _period_start(day: str, period: str) -> str:
    if period == "weeks":   # weeks start on Sunday, as rain_totals has them
        d = datetime.strptime(day, "%Y-%m-%d").date()
        return datetime.fromordinal(d.toordinal() - d.isoweekday() % 7).strftime("%Y-%m-%d")
    return day[:7] if period == "months" else day[:4]


def summaries(db_path: Path, sensors: SensorNames, q: Query) -> dict:
    """Days, weeks, months and years for every sensor. q: days=N, how many of the
    latest days to list (default 400); weeks, months and years are listed in full."""
    try:
        keep = max(int(q.get("days", 400)), 1)
    except ValueError:
        raise ValueError("days must be a number")
    con = for_pages(db_path, sensors)
    try:
        today = epoch_to_day(time.time())
        stored = []
        if con.execute("SELECT 1 FROM sqlite_master WHERE name = 'daily'").fetchone():
            stored = [dict(zip(["day", "sensor_id", "type", *DAILY], r)) for r in con.execute(
                f"SELECT day, sensor_id, type, {', '.join(DAILY)} FROM daily WHERE day < ? ORDER BY day", [today])]
        days = stored + _day_rows(con, today)
    finally:
        con.close()
    out = []
    for sid in sorted({r["sensor_id"] for r in days}):
        mine = [r for r in days if r["sensor_id"] == sid]
        kind = mine[-1]["type"]
        entry = {"id": sid, "name": sensors.get(sid, f"{kind} {sid}"), "type": kind,
                 "outdoor": kind in OUTDOOR_TYPES,
                 "days": [{k: v for k, v in r.items() if k not in ("sensor_id", "type")} for r in mine[-keep:]]}
        for period in ("weeks", "months", "years"):
            groups: dict[str, list] = {}
            for r in mine:
                groups.setdefault(_period_start(r["day"], period), []).append(r)
            entry[period] = [{"start": k, "days": len(g), **{c: _combine(c, [r[c] for r in g]) for c in DAILY}}
                             for k, g in groups.items()]
        out.append(entry)
    out.sort(key=lambda e: display_order(sensors, e["id"], e["name"]))
    return {"today": today, "sensors": out}


def noaa_summary(cfg: configparser.ConfigParser, db_path: Path, sensors: SensorNames, q: Query) -> dict:
    """/noaa.json and --noaa: a month's or year's NOAA-style summary (noaa.py) for
    q["sensor"], or else the outdoor sensor with the most readings in it."""
    year, month = noaa.period(q.get("period") or datetime.now().strftime("%Y-%m"))
    first = f"{year:04d}-{month or 1:02d}-01"
    last = f"{year + (month or 12) // 12:04d}-{(month or 12) % 12 + 1:02d}-01"
    con = for_pages(db_path, sensors)
    try:
        # A day either side: the rows are UTC, the period is local.
        found = con.execute(f"""SELECT sensor_id, max(type), count(*) FROM readings WHERE type IN {OUTDOOR}
            AND sensor_id NOT LIKE 'open!_meteo%' ESCAPE '!' AND sensor_id NOT LIKE 'nws!_%' ESCAPE '!'
            AND received_utc >= date(?, '-1 day') AND received_utc < date(?, '+1 day')
            GROUP BY sensor_id ORDER BY count(*) DESC""", [first, last]).fetchall()
        choices = [{"id": sid, "name": sensors.get(sid, f"{kind} {sid}")} for sid, kind, _ in found]
        wanted = (q.get("sensor") or "").strip()
        sid = next((c["id"] for c in choices if c["id"].lower() == wanted.lower()), None) if wanted else None
        if wanted and sid is None:
            raise ValueError(f"no outdoor readings from {wanted} then")
        sid = sid or (choices[0]["id"] if choices else None)
        name = next((c["name"] for c in choices if c["id"] == sid), "no outdoor sensor")
        text = noaa.report(cfg, con, sid or "", name, year, month)
    finally:
        con.close()
    return {"period": f"{year:04d}" + (f"-{month:02d}" if month else ""), "sensor": sid,
            "sensors": choices, "text": text}
