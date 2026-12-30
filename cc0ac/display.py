"""The display map (SPEC.md 3, 1.8): units and filelets, and the values they draw.

Units are sections of the .ini files in a display folder; filelets are its .html files,
each named for the unit it draws (`room_card.html`) or for a kind (`kind.reading.html`,
which the renderer knows as "kind:reading"). The shipped folder is `display/` beside the
pages; a [web] pages folder's own `display/` adds to it, and a file with the same name
replaces the shipped one (SPEC 3.6).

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


def load(own_dir: Path | None = None, shipped: Path = SHIPPED) -> dict[str, Any]:
    """{"units": {name: {setting: value}}, "files": {name: html}}, the owner's over the shipped."""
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
    return {"units": units, "files": files}


def layout(own_dir: Path | None = None) -> str:
    """The layout version (SPEC 3.5.3): changes when the station is updated or a display
    file is edited. A page left open (the kiosk) reloads when its values carry another."""
    release = VERSION.read_text(encoding="utf-8").strip() if VERSION.is_file() else ""
    text = release + json.dumps(load(own_dir), sort_keys=True, ensure_ascii=False)
    return hashlib.sha1(text.encode("utf-8")).hexdigest()[:12]


def display_js(own_dir: Path | None = None) -> bytes:
    doc = {**load(own_dir), "layout": layout(own_dir)}
    return ("window.CC0AC_DISPLAY = " + json.dumps(doc, ensure_ascii=False, separators=(",", ":"))
            + ";\n").encode("utf-8")


def values_js(write_path: Path, own_dir: Path | None = None) -> bytes:
    values = {**names.database(write_path), "display.layout": layout(own_dir)}
    return ("window.CC0AC_VALUES = " + json.dumps(values, ensure_ascii=False, separators=(",", ":"))
            + ";\n").encode("utf-8")


def widget(write_path: Path, sensor_id: str, own_dir: Path | None = None, unit: str = "widget",
           run: Any = None) -> dict[str, Any] | None:
    """The phone's widget (SPEC.md 4): the [widget] unit's cells, filled in by the station's
    renderer for one sensor, as plain text in the station's own units and clock. None when
    the station has no such sensor (a widget set up for one since retired)."""
    from . import render as renderer
    keys = names.Keys(write_path / "names.json")
    values = {**names.database(write_path, keys), "display.layout": layout(own_dir)}
    key = keys.sensors.get(sensor_id)
    if key is None and sensor_id in set(keys.sensors.values()):
        key = sensor_id                     # asked for by its name rather than its radio id
    if key is None or not any(k.startswith(f"database.{key}.") for k in values):
        return None
    out = (run or renderer.render)({**load(own_dir), "values": values, "root": unit,
                                    "cells": True, "prefix": key})
    return {"layout": values["display.layout"], "sensor": key, "sensor_id": values.get(f"database.{key}.sensor_id"),
            "updated": values.get(f"database.{key}.updated"), "cells": out.get("cells") or [],
            "errors": out.get("errors") or []}
