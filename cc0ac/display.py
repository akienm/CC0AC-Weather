"""The display map (SPEC.md 3, 1.8): units and filelets, and the values they draw.

Units are sections of the .ini files in a display folder; filelets are its .html files,
each named for the unit it draws (`card_room.html`) or for a kind (`kind.reading.html`,
which the renderer knows as "kind:reading"). The shipped folder is `display/` beside the
pages; a [web] pages folder's own `display/` adds to it, and a file with the same name
replaces the shipped one (SPEC 3.6). Then the station's own display settings (display.ini)
set the units' properties one by one: `[display.<unit>]` sections, and the older
[layout] / [outdoor_rows] / [sensor_rows], read as the properties they always were
(SPEC 3.4.5: a display setting is a property of its display element, never data).

The page loads both as scripts, so it works the same from the station, from a published
copy and from a file: display.js (window.CC0AC_DISPLAY = {units, files}) and values.js
(window.CC0AC_VALUES = every name the station has a value for, under database.*: names.database).
"""
from __future__ import annotations

import configparser
import hashlib
import json
import re
from pathlib import Path
from typing import Any

from . import names

SHIPPED = Path(__file__).resolve().parent.parent / "display"
VERSION = SHIPPED.parent / "VERSION"


# 1.8.0-1.8.25's names for the shipped elements (NAMES.md section 10). An owner's own file or
# unit under an old name, a reference to one in their units and filelets, and a
# [display.<old name>] section all mean the new one, so nothing an owner made stops working.
OLD_ELEMENT = {
    "outdoor_card": "card_outdoor", "temperature_card": "card_temperature", "climate_card":
    "card_climate", "room_card": "card_room", "rain_card": "card_rain", "chart.outdoor":
    "chart_outdoor", "air_peak": "item_air_peak", "air_pollen": "item_pollen", "quake_item":
    "item_quake", "quake_line": "row_quakes_felt", "hour_cell": "item_hour", "day_row":
    "item_day", "day_half": "item_day_half", "top_updated": "row_updated",
    "top_station_alerts": "notice_station_alerts", "top_weather_alerts":
    "notice_weather_alerts", "top_system_advisories": "notice_system_advisories",
    "status_station": "card_status_station", "status_sensors": "card_status_sensors",
    "status_sources": "card_status_source_plugins", "status_sends": "card_status_subscribers",
    "status_charts": "card_status_charts", "status_sensor_log": "item_status_sensor_log",
    "status_sensor": "item_status_sensor", "status_source": "item_status_source_plugin",
    "status_send": "item_status_subscriber", "status_reception": "item_status_reception",
    "status_suspect": "item_status_suspect", "status_period": "item_status_period",
    "status_log": "item_status_log", "status_warnings": "notice_status_warnings",
    "status_warning": "item_status_warning", "status_written": "row_status_written",
    "row.feels_like": "row_feels_like", "row.humidity": "row_humidity", "row.dew_point":
    "row_dew_point", "row.wind": "row_wind", "row.gust": "row_gust", "row.pressure":
    "row_pressure", "row.outlook": "row_outlook", "row.rain_today": "row_rain_today",
    "row.rain_rate": "row_rain_rate", "row.snow_forecast": "row_snow_forecast",
    "row.airport_water": "row_airport_water", "row.measured": "row_measured", "row.uv":
    "row_uv", "row.light": "row_light", "row.lightning": "row_lightning", "row.last_strike":
    "row_last_strike",
}
_OLD = re.compile(r"(?<![A-Za-z0-9_.|:])(" + "|".join(re.escape(k) for k in sorted(OLD_ELEMENT, key=len, reverse=True))
                  + r")(?![A-Za-z0-9_])")


def new_name(name: str) -> str:
    """Today's name for an element, given an old one or a new one."""
    return OLD_ELEMENT.get(name, name)


def _renamed(text: str) -> str:
    """The old names in a unit's value or inside a filelet's {{ }} tags, as today's."""
    return re.sub(r"\{\{[^}]*\}\}", lambda m: _OLD.sub(lambda o: OLD_ELEMENT[o.group(1)], m.group(0)), text) \
        if "{{" in text else _OLD.sub(lambda o: OLD_ELEMENT[o.group(1)], text)


def _folders(own_dir: Path | None, shipped: Path = SHIPPED) -> list[Path]:
    folders = [shipped]
    if own_dir is not None and (own_dir / "display").is_dir():
        folders.append(own_dir / "display")
    return folders


def load(own_dir: Path | None = None, shipped: Path = SHIPPED,
         cfg: configparser.ConfigParser | None = None) -> dict[str, Any]:
    """{"units": {name: {setting: value}}, "files": {name: html}}, the owner's over the shipped,
    and the station's display settings over both (settings())."""
    units: dict[str, dict[str, str]] = {}
    files: dict[str, str] = {}
    for folder in _folders(own_dir, shipped):
        for ini in sorted(folder.glob("*.ini")):
            cp = configparser.ConfigParser(interpolation=None)
            cp.optionxform = str   # type: ignore[assignment,method-assign]
            cp.read(ini, encoding="utf-8")
            for section in cp.sections():
                unit = dict(cp[section])
                if folder != shipped:
                    unit = {k: _renamed(v) for k, v in unit.items()}
                units[new_name(section)] = unit
        for html in sorted(folder.glob("*.html")):
            stem = html.stem
            name = "kind:" + stem[5:] if stem.startswith("kind.") else stem
            # One newline at the end is the file's, not the page's.
            text = html.read_text(encoding="utf-8")
            text = text[:-1] if text.endswith("\n") else text
            files[new_name(name)] = _renamed(text) if folder != shipped else text
    if cfg is not None:
        settings(units, cfg)
    return {"units": units, "files": files}


# The older settings, each the property of one unit it always meant.
ROWS_OF = {"outdoor_rows": "card_outdoor", "sensor_rows": "card_temperature"}
PANES, CHART_LINES, HIGH_LOW = ("page_dashboard", "panes"), ("chart_outdoor", "lines"), ("card_outdoor", "high_low")


def _first(children: str, first: list[str]) -> str:
    """children with the ones whose last part `first` names moved to the front, in its order."""
    kids = children.split()
    front = [c for want in first for c in kids if c.split(".")[-1].removeprefix("row_") == want]
    return " ".join(dict.fromkeys(front + kids))


_READ: dict[int, tuple[configparser.ConfigParser, dict[str, Any]]] = {}


def _read(cfg: configparser.ConfigParser) -> dict[str, Any]:
    """The display settings in cfg, read once per settings (the old forms log what they leave
    out, and the pages ask for these on every refresh; saved settings restart the station)."""
    seen = _READ.get(id(cfg))
    if seen is not None and seen[0] is cfg:
        return seen[1]
    from . import config as station_config      # layout and card_rows check and log the old forms
    laid = station_config.layout(cfg)
    props: dict[str, dict[str, str]] = {}
    for (unit, prop), key in ((PANES, "dashboard"), (CHART_LINES, "outdoor_chart")):
        if cfg.get("layout", key, fallback="").strip():
            props.setdefault(unit, {})[prop] = " ".join(laid[key])
    if cfg.has_option("layout", "high_low"):
        props.setdefault(HIGH_LOW[0], {})[HIGH_LOW[1]] = "true" if station_config.high_low(cfg) else "false"
    own: dict[str, dict[str, str]] = {}
    for section in cfg.sections():
        if section.startswith("display.") and len(section) > len("display."):
            mine = {k: cfg.get(section, k, raw=True) for k in cfg.options(section)
                    if not cfg.has_option(configparser.DEFAULTSECT, k)}
            own.setdefault(new_name(section[len("display."):]), {}).update({k: _renamed(v) for k, v in mine.items()})
    read = {"props": props, "rows": {sec: station_config.card_rows(cfg, sec) for sec in ROWS_OF}, "own": own}
    _READ[id(cfg)] = (cfg, read)
    return read


def settings(units: dict[str, dict[str, str]], cfg: configparser.ConfigParser) -> None:
    """The station's display settings, as properties of the units they belong to:
    [layout] dashboard / outdoor_chart / high_low and [outdoor_rows] / [sensor_rows] as they
    always were, then each [display.<unit>] section, a property at a time (a unit it names
    that the map doesn't have yet is added)."""
    read = _read(cfg)
    for unit, props in read["props"].items():
        units.setdefault(unit, {}).update(props)
    for section, unit in ROWS_OF.items():
        if read["rows"][section] and unit in units:
            units[unit]["children"] = _first(units[unit].get("children", ""), read["rows"][section])
    # An owner's copy of an older dashboard.ini says `order = station.outdoor_rows`: the same thing.
    for name, unit in units.items():
        section = (unit.pop("order", None) or "").removeprefix("station.")
        if section in ROWS_OF and name != ROWS_OF[section] and read["rows"][section]:
            unit["children"] = _first(unit.get("children", ""), read["rows"][section])
    for name, props in read["own"].items():
        units.setdefault(name, {}).update(props)


def layout(own_dir: Path | None = None, cfg: configparser.ConfigParser | None = None) -> str:
    """The layout version (SPEC 3.5.3): changes when the station is updated or a display
    file is edited. A page left open (the kiosk) reloads when its values carry another."""
    release = VERSION.read_text(encoding="utf-8").strip() if VERSION.is_file() else ""
    text = release + json.dumps(load(own_dir, cfg=cfg), sort_keys=True, ensure_ascii=False)
    return hashlib.sha1(text.encode("utf-8")).hexdigest()[:12]


def display_js(own_dir: Path | None = None, cfg: configparser.ConfigParser | None = None) -> bytes:
    doc = {**load(own_dir, cfg=cfg), "layout": layout(own_dir, cfg)}
    return ("window.CC0AC_DISPLAY = " + json.dumps(doc, ensure_ascii=False, separators=(",", ":"))
            + ";\n").encode("utf-8")


def editing(own_dir: Path | None = None, cfg: configparser.ConfigParser | None = None) -> dict[str, Any]:
    """What the editor needs besides the page's own map: each unit as it came (the shipped
    files and the owner's own), and the station's own [display.<unit>] settings over them."""
    return {"came": load(own_dir)["units"], "own": _read(cfg)["own"] if cfg is not None else {}}


def values_js(write_path: Path, own_dir: Path | None = None, cfg: configparser.ConfigParser | None = None) -> bytes:
    values = {**names.database(write_path), "display.layout": layout(own_dir, cfg)}
    return ("window.CC0AC_VALUES = " + json.dumps(values, ensure_ascii=False, separators=(",", ":"))
            + ";\n").encode("utf-8")


def widget(write_path: Path, sensor_id: str, own_dir: Path | None = None, unit: str = "widget",
           run: Any = None, cfg: configparser.ConfigParser | None = None) -> dict[str, Any] | None:
    """The phone's widget (SPEC.md 4): the [widget] unit's cells, filled in by the station's
    renderer for one sensor, as plain text in the station's own units and clock. None when
    the station has no such sensor (a widget set up for one since retired)."""
    from . import render as renderer
    keys = names.Keys(write_path / "names.json")
    values = {**names.database(write_path, keys), "display.layout": layout(own_dir, cfg)}
    key = keys.sensors.get(sensor_id)
    if key is None and sensor_id in set(keys.sensors.values()):
        key = sensor_id                     # asked for by its name rather than its radio id
    if key is None or not any(k.startswith(f"database.{key}.") for k in values):
        return None
    out = (run or renderer.render)({**load(own_dir, cfg=cfg), "values": values, "root": unit,
                                    "cells": True, "prefix": key})
    return {"layout": values["display.layout"], "sensor": key, "sensor_id": values.get(f"database.{key}.sensor_id"),
            "updated": values.get(f"database.{key}.updated"), "cells": out.get("cells") or [],
            "errors": out.get("errors") or []}
