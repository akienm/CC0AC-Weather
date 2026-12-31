"""The Weather Service's forecast numbers, kept; the airport's sky, kept; and how the
forecast has done at this station, worked into a correction.

Kept (in weather.db, for good, so a better idea later has the data to work on):
  * forecast_days: from the Weather Service's grid (the numbers its forecast text is
    written from), one row for each day ahead, each time the grid is reissued: high,
    low, chance of rain, rain amount, wind, gusts, the night's wind, and the sky
    cover by day and by night, in percent.
  * sky_obs: the nearest airport's sky, each observation: the cloud layers as
    reported and the cover in percent (the thickest layer). An automatic airport
    station sees clouds only up to 12,000 ft, so its "clear" can be high cirrus.

The correction (worked out only when a new grid arrives, which is when there's
anything new to correct):
  * For each day already over, the station's own high, low and wind (one outdoor
    sensor, the one that reports wind; [forecast] compare_sensor to choose) against
    the forecast made for it 0 to 6 days before.
  * Highs and lows: the miss in degrees, averaged with the latest days counting most
    (half as much a week older, nothing past 30 days), plus the same weeks of other
    years at a lesser weight. Pulled toward 0 while there are few days, so with none
    it is 0, and never more than 8 degrees either way.
  * Wind: the same, as a ratio (a sensor's height and shelter make it read a share of
    the forecast wind, not a fixed number less).
  * Rain isn't corrected: most days are dry, and the misses are all-or-nothing. What's
    kept instead is how often it rained here after each chance of rain was forecast.
"""

from __future__ import annotations

import configparser
import logging
import math
import re
import sqlite3
from datetime import date, datetime, timedelta, timezone
from typing import Any

from cc0ac.source_plugins import OUTDOOR_TYPES

log = logging.getLogger("acurite")

DAYS_AHEAD = 7
RULE = 2   # what forecast_days means; a change of meaning drops the rows kept under the old one
RECENT_DAYS = 30
HALF_LIFE_DAYS = 7.0
SEASON_WINDOW = 15          # days either side of the date, in other years
SEASON_WEIGHT = 0.3         # each such day, against 1 for yesterday
PULL = 2.0                  # weight of the zero every correction starts from
MOST_DEGREES = 8.0
WIND_RATIO = (0.25, 4.0)
FULL_DAY_READINGS = 100     # fewer, and the station missed too much of the day to say
ABOUT_THE_SAME_F = 2        # today's forecast high within this of yesterday's: "about the same"

# A layer's amount → percent of the sky (the middle of its eighths).
COVER = {"SKC": 0, "CLR": 0, "NCD": 0, "FEW": 19, "SCT": 44, "BKN": 75, "OVC": 100, "VV": 100}


def open_tables(con: sqlite3.Connection) -> None:
    con.execute("""CREATE TABLE IF NOT EXISTS forecast_days (
        issued_utc TEXT NOT NULL,     -- the grid's updateTime
        day TEXT NOT NULL,            -- the local date forecast, YYYY-MM-DD
        lead INTEGER NOT NULL,        -- days ahead of the issued date (local); a value is kept
                                      -- only if its period starts after the issue
        source TEXT NOT NULL,
        high_f REAL, low_f REAL,      -- low: the night ending that morning
        pop_pct REAL,                 -- the highest chance of rain in the day
        qpf_in REAL,                  -- the day's rain amount; NULL unless the grid covers all of it
        wind_avg_mph REAL, gust_max_mph REAL,
        wind_night_mph REAL,          -- 6 pm the day before to 6 am
        sky_day_pct REAL,             -- 7 am to 6 pm
        sky_night_pct REAL,           -- 6 pm the day before to 6 am
        PRIMARY KEY (issued_utc, day))""")
    con.execute("""CREATE TABLE IF NOT EXISTS sky_obs (
        time_utc TEXT PRIMARY KEY, station TEXT, cover_pct REAL,
        layers TEXT)                  -- as reported: FEW@4500 BKN@12000""")
    # 1.6.0 kept values whose period was already under way at the issue (part hindsight).
    # Its few hours of rows are dropped once.
    con.execute("CREATE TABLE IF NOT EXISTS forecast_rule (rule INTEGER NOT NULL)")
    if (con.execute("SELECT max(rule) FROM forecast_rule").fetchone()[0] or 0) < RULE:
        con.execute("DELETE FROM forecast_days")
        con.execute("DELETE FROM forecast_rule")
        con.execute("INSERT INTO forecast_rule VALUES (?)", (RULE,))
        con.commit()


#
# The grid.

_DURATION = re.compile(r"P(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?)?")


def _span(valid: str) -> tuple[float, float]:
    """'2026-12-11T14:00:00+00:00/PT13H' → (start, seconds)."""
    start, length = valid.split("/")
    m = _DURATION.fullmatch(length)
    if not m:
        raise ValueError(f"not a duration: {length}")
    d, h, mi = (int(x or 0) for x in m.groups())
    return datetime.fromisoformat(start).timestamp(), d * 86400 + h * 3600 + mi * 60


def _convert(uom: str) -> Any:
    unit = (uom or "").split(":")[-1]
    return {"degC": lambda v: v * 9 / 5 + 32, "km_h-1": lambda v: v / 1.609344, "m_s-1": lambda v: v * 2.236936,
            "mm": lambda v: v / 25.4}.get(unit, lambda v: v)


def _periods(layer: dict) -> list[tuple[float, float, float]]:
    """A grid layer → [(start, seconds, value)] in °F, mph, inches or percent."""
    conv = _convert(layer.get("uom", ""))
    out = []
    for v in layer.get("values", []):
        if v.get("value") is not None:
            start, secs = _span(v["validTime"])
            out.append((start, secs, conv(v["value"])))
    return out


def _hourly(layer: dict, spread: bool = False) -> dict[int, float]:
    """Each hour (epoch of its start) → the value; spread=True shares an amount over its hours."""
    out: dict[int, float] = {}
    for start, secs, value in _periods(layer):
        n = max(1, int(secs // 3600))
        for i in range(n):
            out[int(start) + 3600 * i] = value / n if spread else value
    return out


def _local(day: date, hour: int = 0) -> float:
    """Local wall-clock `hour` on `day`, as an epoch."""
    return (datetime(day.year, day.month, day.day) + timedelta(hours=hour)).astimezone().timestamp()


def _hours(lo: float, hi: float) -> list[int]:
    first = int(math.ceil(lo / 3600) * 3600)
    return list(range(first, int(hi), 3600))


def _mean(series: dict[int, float], hours: list[int]) -> float | None:
    have = [series[h] for h in hours if h in series]
    return round(sum(have) / len(have), 1) if have else None


def _local_date(epoch: float) -> date:
    return datetime.fromtimestamp(epoch).date()


def grid_days(props: dict, issued: float, days: int = DAYS_AHEAD) -> list[dict]:
    """The grid's properties → a row for each local day from the issue's on (issued: epoch).
    A value is kept only if its period starts at or after the issue: a forecast of
    something already under way is part hindsight. So a morning high is forecast that
    day only before 6 am, and a low (its night starts the evening before) never is."""
    issued_day = _local_date(issued)
    highs, lows = _periods(props.get("maxTemperature", {})), _periods(props.get("minTemperature", {}))
    pop = _hourly(props.get("probabilityOfPrecipitation", {}))
    qpf = _hourly(props.get("quantitativePrecipitation", {}), spread=True)
    wind, gust = _hourly(props.get("windSpeed", {})), _hourly(props.get("windGust", {}))
    sky = _hourly(props.get("skyCover", {}))
    rows = []
    for lead in range(days):
        day = issued_day + timedelta(days=lead)
        whole = _hours(_local(day), _local(day + timedelta(days=1)))
        night = _hours(_local(day - timedelta(days=1), 18), _local(day, 6))
        daytime = _hours(_local(day, 7), _local(day, 18))
        # A high is the day its period starts; a low, the morning its night ends. The longest
        # wins: the grid starts with what's left of a period already under way.
        high = max((p for p in highs if _local_date(p[0]) == day), key=lambda p: p[1], default=None)
        low = max((p for p in lows if _local_date(p[0] + p[1] - 1) == day), key=lambda p: p[1], default=None)
        high, low = (p if p and p[0] >= issued else None for p in (high, low))
        ahead = lambda hours: hours if hours and hours[0] >= issued else []   # noqa: E731
        whole, night, daytime = ahead(whole), ahead(night), ahead(daytime)
        pops = [pop[h] for h in whole if h in pop]
        winds, gusts = [wind[h] for h in whole if h in wind], [gust[h] for h in whole if h in gust]
        row = {"day": day.isoformat(), "lead": lead,
               "high_f": None if high is None else round(high[2], 1),
               "low_f": None if low is None else round(low[2], 1),
               "pop_pct": max(pops) if pops else None,
               "qpf_in": round(sum(qpf[h] for h in whole), 2) if whole and all(h in qpf for h in whole) else None,
               "wind_avg_mph": round(sum(winds) / len(winds), 1) if winds else None,
               "gust_max_mph": round(max(gusts), 1) if gusts else None,
               "wind_night_mph": _mean(wind, night),
               "sky_day_pct": _mean(sky, daytime), "sky_night_pct": _mean(sky, night)}
        if any(v is not None for k, v in row.items() if k not in ("day", "lead")):
            rows.append(row)
    return rows


def keep_grid(con: sqlite3.Connection, props: dict, source: str = "nws") -> bool:
    """The grid's days into forecast_days; True if this issue wasn't kept already."""
    issued = props.get("updateTime")
    if not issued:
        raise ValueError("the grid has no updateTime")
    issued_utc = datetime.fromisoformat(issued).astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    open_tables(con)
    if con.execute("SELECT 1 FROM forecast_days WHERE issued_utc = ? LIMIT 1", (issued_utc,)).fetchone():
        return False
    rows = grid_days(props, datetime.fromisoformat(issued).timestamp())
    for r in rows:
        con.execute("""INSERT OR IGNORE INTO forecast_days (issued_utc, day, lead, source, high_f, low_f, pop_pct,
            qpf_in, wind_avg_mph, gust_max_mph, wind_night_mph, sky_day_pct, sky_night_pct)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                    (issued_utc, r["day"], r["lead"], source, r["high_f"], r["low_f"], r["pop_pct"], r["qpf_in"],
                     r["wind_avg_mph"], r["gust_max_mph"], r["wind_night_mph"], r["sky_day_pct"], r["sky_night_pct"]))
    con.commit()
    return bool(rows)


#
# The airport's sky.

def cover_pct(layers: list[dict]) -> float | None:
    """The thickest layer's share of the sky; None if the report gave no layers."""
    amounts = [COVER[c["amount"]] for c in layers if c.get("amount") in COVER]
    return max(amounts) if amounts else None


def keep_sky(con: sqlite3.Connection, observation: dict) -> None:
    """One observation (forecast._observation's shape) into sky_obs."""
    when = observation.get("time")
    if not when:
        return
    t = datetime.fromisoformat(when).astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    layers = observation.get("clouds") or []
    said = " ".join(f"{c.get('amount')}@{c['base_ft']}" if c.get("base_ft") is not None else str(c.get("amount"))
                    for c in layers)
    open_tables(con)
    con.execute("INSERT OR IGNORE INTO sky_obs VALUES (?,?,?,?)", (t, observation.get("station"), cover_pct(layers), said))
    con.commit()


#
# How the forecast has done here.

def compare_sensor(con: sqlite3.Connection, cfg: configparser.ConfigParser | None, today: date) -> str | None:
    """[forecast] compare_sensor, else the outdoor sensor that reported wind on the most of the last 30 days."""
    chosen = cfg.get("forecast", "compare_sensor", fallback="").strip() if cfg is not None else ""
    if chosen:
        return chosen
    row = con.execute(f"""SELECT sensor_id FROM daily WHERE day >= ? AND type IN ({",".join("?" * len(OUTDOOR_TYPES))})
        GROUP BY sensor_id ORDER BY count(wind_avg) DESC, count(temp_max) DESC LIMIT 1""",
                      ((today - timedelta(days=RECENT_DAYS)).isoformat(), *OUTDOOR_TYPES)).fetchone()
    return row[0] if row else None


def _pairs(con: sqlite3.Connection, sensor: str, today: date) -> list[dict]:
    """Each finished day with the forecast made for it at each lead (the day's first issue)."""
    rows = con.execute("""SELECT f.day, f.lead, f.high_f, f.low_f, f.wind_avg_mph, f.gust_max_mph, f.pop_pct,
            d.temp_max, d.temp_min, d.wind_avg, d.wind_gust_max, d.rain_in
        FROM forecast_days f JOIN daily d ON d.day = f.day AND d.sensor_id = ?
        WHERE f.day < ? AND d.readings >= ?
          AND f.issued_utc = (SELECT min(issued_utc) FROM forecast_days g WHERE g.day = f.day AND g.lead = f.lead)""",
                       (sensor, today.isoformat(), FULL_DAY_READINGS)).fetchall()
    keys = ["day", "lead", "high_f", "low_f", "wind_f", "gust_f", "pop", "high", "low", "wind", "gust", "rain"]
    return [dict(zip(keys, r)) for r in rows]


def _weight(day: str, today: date) -> float:
    d = date.fromisoformat(day)
    age = (today - d).days
    if 1 <= age <= RECENT_DAYS:
        return 0.5 ** ((age - 1) / HALF_LIFE_DAYS)
    if age > 365 - SEASON_WINDOW:
        apart = abs(d.timetuple().tm_yday - today.timetuple().tm_yday)
        if min(apart, 365 - apart) <= SEASON_WINDOW:
            return SEASON_WEIGHT
    return 0.0


def corrections(con: sqlite3.Connection, sensor: str, today: date) -> dict:
    """{"high"|"low": [{"lead", "add", "days"}], "wind"|"gust": [{"lead", "times", "days"}]}, leads 0-6."""
    pairs = _pairs(con, sensor, today)
    out: dict[str, list] = {}
    for name, fc, obs, ratio in (("high", "high_f", "high", False), ("low", "low_f", "low", False),
                                 ("wind", "wind_f", "wind", True), ("gust", "gust_f", "gust", True)):
        out[name] = []
        for lead in range(DAYS_AHEAD):
            total = weights = 0.0
            days = 0
            for p in pairs:
                w = _weight(p["day"], today)
                if p["lead"] != lead or w == 0 or p[fc] is None or p[obs] is None:
                    continue
                total += w * (math.log((p[obs] + 1) / (p[fc] + 1)) if ratio else p[obs] - p[fc])
                weights += w
                days += 1
            mean = total / (weights + PULL)
            if ratio:
                out[name].append({"lead": lead, "times": round(min(max(math.exp(mean), WIND_RATIO[0]), WIND_RATIO[1]), 2),
                                  "days": days})
            else:
                out[name].append({"lead": lead, "add": round(min(max(mean, -MOST_DEGREES), MOST_DEGREES), 1),
                                  "days": days})
    return out


def rain_record(con: sqlite3.Connection, sensor: str, today: date) -> list[dict]:
    """How often it rained here (0.01 in or more) after each band of forecast chance, a day or less ahead."""
    bands = [(0, 20), (20, 40), (40, 60), (60, 80), (80, 101)]
    seen = {b: [0, 0] for b in bands}
    for p in _pairs(con, sensor, today):
        if p["lead"] > 1 or p["pop"] is None or p["rain"] is None:
            continue
        b = next(b for b in bands if b[0] <= p["pop"] < b[1])
        seen[b][0] += 1
        seen[b][1] += p["rain"] >= 0.01
    return [{"from": lo, "to": min(hi, 100), "days": n, "rained": r} for (lo, hi), (n, r) in seen.items() if n]


def latest_high(con: sqlite3.Connection, day: date) -> float | None:
    """The last forecast high for `day` the grid gave."""
    row = con.execute("""SELECT high_f FROM forecast_days WHERE day = ? AND high_f IS NOT NULL
        ORDER BY issued_utc DESC LIMIT 1""", (day.isoformat(),)).fetchone()
    return row[0] if row else None


def local(con: sqlite3.Connection, cfg: configparser.ConfigParser | None, today: date,
          names: dict | None = None) -> dict | None:
    """forecast.json's "local": the corrections, the rain record, and today against yesterday."""
    open_tables(con)
    have_daily = con.execute("SELECT 1 FROM sqlite_master WHERE name = 'daily'").fetchone()
    sensor = compare_sensor(con, cfg, today) if have_daily else None
    out: dict[str, Any] = {"today": today.isoformat()}
    if sensor:
        out.update({"sensor": sensor, "sensor_name": (names or {}).get(sensor, sensor),
                    "corrections": corrections(con, sensor, today), "rain": rain_record(con, sensor, today)})
    now, then = latest_high(con, today), latest_high(con, today - timedelta(days=1))
    if now is not None and then is not None:
        out["vs_yesterday_f"] = round(now - then, 1)
    return out
