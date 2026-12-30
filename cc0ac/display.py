"""The display map (SPEC.md 3, 1.8): units and filelets, and the values they draw.

Units are sections of the .ini files in a display folder; filelets are its .html files,
each named for the unit it draws (`room_card.html`) or for a kind (`kind.reading.html`,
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
from pathlib import Path
from typing import Any

from . import names

SHIPPED = Path(__file__).resolve().parent.parent / "display"
VERSION = SHIPPED.parent / "VERSION"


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
                units[section] = dict(cp[section])
        for html in sorted(folder.glob("*.html")):
            stem = html.stem
            name = "kind:" + stem[5:] if stem.startswith("kind.") else stem
            # One newline at the end is the file's, not the page's.
            text = html.read_text(encoding="utf-8")
            files[name] = text[:-1] if text.endswith("\n") else text
    if cfg is not None:
        settings(units, cfg)
    return {"units": units, "files": files}


# The older settings, each the property of one unit it always meant.
ROWS_OF = {"outdoor_rows": "outdoor_card", "sensor_rows": "temperature_card"}
PANES, CHART_LINES, HIGH_LOW = ("page_dashboard", "panes"), ("chart.outdoor", "lines"), ("outdoor_card", "high_low")


def _first(children: str, first: list[str]) -> str:
    """children with the ones whose last part `first` names moved to the front, in its order."""
    kids = children.split()
    front = [c for want in first for c in kids if c.split(".")[-1] == want]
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
            own[section[len("display."):]] = {k: cfg.get(section, k, raw=True) for k in cfg.options(section)
                                              if not cfg.has_option(configparser.DEFAULTSECT, k)}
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


# The editor's live preview (SPEC 3.10): a page shown inside the editor, from the same station,
# draws with the properties being edited, which the editor holds as window.CC0AC_PREVIEW. Any
# other page, or a page on another site, has no such parent and draws as saved.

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
