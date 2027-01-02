"""
The namespace (SPEC.md 3.4, 1.8): every value the station has, under one dotted name.

    atlas.temperature            the Atlas's temperature now, in its stored unit (°F)
    database.atlas.temperature   where that lives: readings.temp_f for the Atlas's sensor id
    wrangler.name                the wrangler's own facts, which every part reads
    forecast.hourly.periods.0.temp_f   a data file, under its own name

A sensor's key (`atlas`, `living_room`) is made from its name the first time the
station sees it and is kept for ever in names.json beside the data. Renaming the
sensor changes its display_name, never its key, and a key is never given to anything
else, even after its sensor is gone (Akien, Dec 28: a newcomer gets `livingroom2`).

This module only reads (apart from names.json); the pages don't use it yet.
"""

from __future__ import annotations

import json
import re
import time
from datetime import date, datetime
from pathlib import Path
from typing import Any

from . import catalog, iolog
from .source_plugins import OUTDOOR_TYPES

# The stored fields (source_plugins/__init__.py FIELDS) as channel names, and the kind of
# unit each is kept in (units.py KINDS), so a surface can show it in the owner's units.
CHANNELS: dict[str, tuple[str, str | None]] = {
    "temp_f": ("temperature", "temperature"),
    "humidity_pct": ("humidity", None),
    "dew_point_f": ("dew_point", "temperature"),
    "heat_index_f": ("heat_index", "temperature"),
    "feels_like_f": ("feels_like", "temperature"),
    "wind_chill_f": ("wind_chill", "temperature"),
    "wind_mph": ("wind", "wind"),
    "wind_avg_mph": ("wind_average", "wind"),
    "wind_gust_mph": ("gust", "wind"),
    "wind_dir_deg": ("wind_direction", None),
    "wind_gust_dir_deg": ("gust_direction", None),
    "rain_hour_in": ("rain_hour", "rain"),
    "rain_day_in": ("rain_today", "rain"),
    "pressure_inhg": ("pressure", "pressure"),
    "uv_index": ("uv", None),
    "light_lux": ("light", None),
    "light_seconds": ("light_seconds", None),
    "strike_count": ("strikes", None),
    "strikes_today": ("strikes_today", None),
    "last_strike_mi": ("last_strike_distance", "distance"),
    "last_strike_ts": ("last_strike_time", None),
    "interference": ("interference", None),
    "battery": ("battery", None),
    "signal": ("signal", None),
    "hub_battery": ("hub_battery", None),
}
FIELD_OF = {channel: field for field, (channel, _) in CHANNELS.items()}

# The data files the station writes, each read under its own name.
DOCUMENTS = ("forecast", "air", "alerts", "climate", "measured", "quakes")

# The roots (SPEC 3.4.0, NAMES.md). A sensor's key may not be one of them, nor a document's name.
ROOTS = ("source", "source_plugin", "database", "process", "output_plugin", "display",
         "wrangler", "outfit", "device")
# 1.8.0-1.8.24's root for the wrangler's facts: `station.name` reads as `wrangler.name`.
OLD_ROOT = {"station": "wrangler"}
RESERVED = (set(ROOTS) | set(OLD_ROOT) | set(DOCUMENTS) | set(catalog.BUILT_IN) | set(catalog.OLD_NAME)
            | {"outlook", "sky", "advisories", "warnings", "sensors"})

SEGMENT = re.compile(r"^[a-z][a-z0-9_]*$")


def key_from(title: str) -> str:
    """A key made from a sensor's name: lower case, letters, digits and underscores."""
    key = re.sub(r"[^a-z0-9]+", "_", (title or "").lower()).strip("_")
    if not key:
        return "sensor"
    return key if key[0].isalpha() else "s_" + key


class Keys:
    """The keys given to sensors, kept in names.json: {"sensors": {id: key}, "retired": [key]}.
    A key once given is never given again."""

    def __init__(self, path: Path):
        self.path = path
        try:
            doc = json.loads(path.read_text())
        except (OSError, ValueError):
            doc = {}
        self.sensors: dict[str, str] = dict(doc.get("sensors") or {})
        self.retired: list[str] = list(doc.get("retired") or [])

    def taken(self) -> set[str]:
        return set(self.sensors.values()) | set(self.retired) | RESERVED

    def key(self, sensor_id: str, title: str) -> str:
        """The sensor's key, given now (and saved) if it has none yet."""
        if sensor_id in self.sensors:
            return self.sensors[sensor_id]
        base, taken = key_from(title), self.taken()
        key, n = base, 2
        while key in taken:
            key, n = f"{base}{n}", n + 1
        self.sensors[sensor_id] = key
        self.save()
        return key

    def retire(self, sensor_id: str) -> None:
        """The sensor is gone: its key is kept out of use for good."""
        key = self.sensors.pop(sensor_id, None)
        if key and key not in self.retired:
            self.retired.append(key)
            self.save()

    def retire_key(self, key: str) -> None:
        """A name given to something that isn't a sensor (a source taken away) kept out of use for good."""
        if key and key not in self.retired:
            self.retired.append(key)
            self.save()

    def save(self) -> None:
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps({"sensors": self.sensors, "retired": self.retired}, indent=1) + "\n")
        tmp.replace(self.path)


def _flat(prefix: str, value: Any, out: dict[str, Any]) -> None:
    """A document's values under dotted names; a list's items by number, and its count."""
    if isinstance(value, dict):
        for k, v in value.items():
            _flat(f"{prefix}.{k}", v, out)
    elif isinstance(value, list):
        out[f"{prefix}.count"] = len(value)
        for i, v in enumerate(value):
            _flat(f"{prefix}.{i}", v, out)
    else:
        out[prefix] = value


def forecast_days(fc: dict) -> list[dict]:
    """The daily forecast as days: each day's daytime and night halves paired by their date,
    with how far ahead it is (lead, from forecast.local.today) and the corrections the station
    has learned for that lead at this station (a night's low is the next morning's, so it takes
    the correction one day further ahead). A day may be night only (the first, after dark)."""
    periods = (fc.get("daily") or {}).get("periods") or []
    local = fc.get("local") or {}
    try:
        today = date.fromisoformat(local["today"]) if local.get("today") else None
    except ValueError:
        today = None

    def add(name: str, lead: int) -> float:
        table = (local.get("corrections") or {}).get(name) or []
        c = table[lead] if 0 <= lead < len(table) else None
        return c["add"] if c and c.get("days") else 0

    days: dict[str, dict] = {}
    for period in periods:
        try:
            when = datetime.fromisoformat(period["start"]).date()
        except (KeyError, TypeError, ValueError):
            continue
        d = days.setdefault(when.isoformat(), {"date": when})
        d["day_half" if period.get("day") else "night_half"] = period
    out = []
    for d in days.values():
        day, night = d.get("day_half"), d.get("night_half")
        lead = (d["date"] - today).days if today else None
        out.append({
            "date": d["date"].isoformat(),
            "name": (day or night).get("name"),
            "day": day is not None,                 # has a daytime half
            "sky": (day or night).get("sky"),
            "high_f": day.get("temp_f") if day else None,
            "low_f": night.get("temp_f") if night else None,
            "lead": lead,
            "high_add": add("high", lead) if lead is not None and day else 0,
            "low_add": add("low", lead + 1) if lead is not None and night else 0,
            "pop": max((day or {}).get("pop") or 0, (night or {}).get("pop") or 0),
            "today": lead == 0 and day is not None,
            # Each half's own line beside the NWS text: date, sky, high or low, wind (issue #11).
            "halves": [{"name": h.get("name"), "detail": h.get("detail"), "date": d["date"].isoformat(),
                        "sky": h.get("sky"), "day": h is day, "temp_f": h.get("temp_f"),
                        "wind": h.get("wind"), "wind_from": h.get("wind_from")}
                       for h in (day, night) if h],
        })
    return out


def _read(path: Path) -> dict | None:
    try:
        doc = json.loads(path.read_text())
    except (OSError, ValueError):
        return None
    return doc if isinstance(doc, dict) else None


_ZONES: dict[int, list[list[int]]] = {}


def zone_offsets(now: float | None = None) -> list[list[int]]:
    """The station's time zone as the pages read it (sky.js, the station's clock): each offset
    from UTC it keeps, in minutes, with the moment (ms) it starts, from 2000 to the end of next
    year: far enough back for the oldest history a station shows (its status page, all-time
    charts). From the system's own clock rules (time.localtime), so it needs no
    zone database, on Windows too."""
    now = time.time() if now is None else now
    year = time.localtime(now).tm_year
    if year not in _ZONES:
        start = int(time.mktime((min(2000, year - 1), 1, 1, 0, 0, 0, 0, 0, -1)))
        end = int(time.mktime((year + 2, 1, 1, 0, 0, 0, 0, 0, -1)))

        def off(s: int) -> int:
            return (time.localtime(s).tm_gmtoff or 0) // 60

        out = [[start * 1000, off(start)]]
        s = start
        while s < end:
            n = s + 86400
            if off(n) != out[-1][1]:
                lo, hi = s, n              # the first second of the new offset
                while hi - lo > 1:
                    mid = (lo + hi) // 2
                    lo, hi = (mid, hi) if off(mid) == out[-1][1] else (lo, mid)
                out.append([hi * 1000, off(hi)])
            s = n
        _ZONES.clear()
        _ZONES[year] = out
    return _ZONES[year]


def gather(write_path: Path, keys: Keys | None = None) -> dict[str, Any]:
    """Every name the station has a value for right now, from the files it writes."""
    keys = keys or Keys(write_path / "names.json")
    out: dict[str, Any] = {}
    current = _read(write_path / "current.json") or {}

    out["wrangler.name"] = current.get("title")
    out["wrangler.version"] = current.get("version")
    out["wrangler.written"] = current.get("written")
    out["wrangler.hub"] = current.get("hub")
    for k, v in (current.get("station") or {}).items():
        out[f"wrangler.{k}"] = v
    for k, v in (current.get("units") or {}).items():
        out[f"wrangler.units.{k}"] = v
    _flat("wrangler.zone", [{"from": f, "offset": o} for f, o in zone_offsets()], out)

    out["outlook.zambretti"] = current.get("zambretti")
    out["outlook.pressure_change_3h"] = current.get("pressure_change_3h")
    out["sky.icon"] = current.get("sun_moon_icon")
    # The Maps pane's pictures ([maps], config.map_list): data like any other, so under their own
    # root (maps.0.url, maps.radar), the radar the owner chose.
    _flat("maps", current.get("maps") or [], out)
    out["maps.radar"] = current.get("map_radar") or None
    _flat("advisories", current.get("advisories") or [], out)
    _flat("warnings", current.get("warnings") or [], out)

    cards = current.get("sensor_cards") or {}
    lists: dict[str, list[str]] = {"all": [], "outdoor": [], "indoor": []}
    for sensor in current.get("sensors") or []:
        sid = str(sensor.get("sensor_id"))
        key = keys.key(sid, sensor.get("name") or sid)
        # The sensors in display order ([sensor_order]), each list's items the sensors' names.
        lists["all"].append(key)
        lists["outdoor" if sensor.get("type") in OUTDOOR_TYPES else "indoor"].append(key)
        out[f"{key}.sensor_id"] = sid
        out[f"{key}.link"] = (cards.get(sid.lower()) or {}).get("link")
        # How each receiver heard it this past hour, and what the station held back from it.
        _flat(f"{key}.receivers", [{"who": who, **r} for who, r in (sensor.get("reception") or {}).items()], out)
        for field, h in (sensor.get("suspect") or {}).items():
            channel = CHANNELS.get(field, (field, None))[0]
            out[f"{key}.held.{channel}.why"] = h.get("why")
            out[f"{key}.held.{channel}.since"] = h.get("since")
        out[f"{key}.display_name"] = sensor.get("name")
        out[f"{key}.type"] = sensor.get("type")
        out[f"{key}.updated"] = sensor.get("updated")
        out[f"{key}.channel"] = sensor.get("channel")
        out[f"{key}.icon"] = (cards.get(sid.lower()) or {}).get("icon")
        for field, value in (sensor.get("fields") or {}).items():
            channel, kind = CHANNELS.get(field, (field, None))
            out[f"{key}.{channel}"] = value
            # Where the channel's history is kept, and what kind of value it is (its units).
            out[f"{key}.{channel}.stored"] = f"readings.{field}"
            if kind:
                out[f"{key}.{channel}.kind"] = kind

    for name, items in lists.items():
        _flat(f"sensors.{name}", items, out)
    # The wiring (catalog.py, wiring.json): each source plugin, source and process under its
    # own root, what it is, whether it is on, what it writes, and how its last fetch went.
    for name, spec in catalog.read(write_path).items():
        root = spec.get("root")
        if root not in (catalog.SOURCE_PLUGIN, catalog.SOURCE, catalog.PROCESS) or not SEGMENT.match(name):
            continue
        at = f"{root}.{name}"
        _flat(at, {k: v for k, v in spec.items() if k != "root"}, out)
        sent = iolog.latest(spec["log"]) if isinstance(spec.get("log"), str) and iolog.NAME.fullmatch(spec["log"]) else None
        if sent:
            out[f"{at}.last.at"] = (sent.get("last") or {}).get("at")
            out[f"{at}.last.ok"] = (sent.get("last") or {}).get("ok")
            out[f"{at}.last.detail"] = (sent.get("last") or {}).get("detail")
            out[f"{at}.last_ok"] = sent.get("last_ok")
    taken = set(keys.sensors.values()) | set(keys.retired) | RESERVED
    own_docs = [n for n in catalog.documents(write_path) if n not in taken]
    for doc in (*DOCUMENTS, *own_docs):
        data = _read(write_path / f"{doc}.json")
        if data is not None:
            _flat(doc, data, out)
            if doc == "forecast":
                _flat("forecast.days", forecast_days(data), out)
    # Each outdoor sensor's high and low so far today (climate.json), on its own names; none
    # from a climate.json written yesterday (just after midnight, before it is written again).
    by_id = {str(v): k[:-len(".sensor_id")] for k, v in out.items()
             if k.endswith(".sensor_id") and k.count(".") == 1}
    today = out.get("climate.today") == date.today().isoformat()
    for i in range((out.get("climate.sensors.count") or 0) if today else 0):
        key = by_id.get(str(out.get(f"climate.sensors.{i}.id")))
        if key:
            out[f"{key}.high_today"] = out.get(f"climate.sensors.{i}.high")
            out[f"{key}.low_today"] = out.get(f"climate.sensors.{i}.low")
    return {k: v for k, v in out.items() if v is not None}


def database(write_path: Path, keys: Keys | None = None) -> dict[str, Any]:
    """What a display may read (SPEC 3.4.5): gather's names, each under the database root
    (database.atlas.temperature). The pages and the widget are given these and nothing else."""
    return as_database(gather(write_path, keys))


def as_database(values: dict[str, Any]) -> dict[str, Any]:
    """Names to the database root: atlas.temperature to database.atlas.temperature. A name
    already under database or display stays as it is."""
    return {k if k.startswith(("database.", "display.")) else f"database.{k}": v for k, v in values.items()}


def where(name: str, values: dict[str, Any]) -> tuple[str, str, str] | None:
    """Where a sensor channel's history lives: (table, column, sensor_id), or None."""
    parts = name.split(".")
    if len(parts) != 2:
        return None
    key, channel = parts
    sid, stored = values.get(f"{key}.sensor_id"), values.get(f"{key}.{channel}.stored")
    if not sid or not stored:
        return None
    table, column = stored.split(".", 1)
    return table, column, sid


def valid(name: str) -> bool:
    """Lower case, letters, digits and underscores in each segment (a number is a list's item)."""
    return bool(name) and all(SEGMENT.match(s) or s.isdigit() for s in name.split("."))
