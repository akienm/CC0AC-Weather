"""The display map (SPEC.md 3, 1.8): units and filelets, and the values they draw.

Units are sections of the .ini files in a display folder; filelets are its .html files,
each named for the unit it draws (`room_card.html`) or for a kind (`kind.reading.html`,
which the renderer knows as "kind:reading"). The shipped folder is `display/` beside the
pages; a [web] pages folder's own `display/` adds to it, and a file with the same name
replaces the shipped one (SPEC 3.6).

The page loads both as scripts, so it works the same from the station, from a published
copy and from a file: display.js (window.CC0AC_DISPLAY = {units, files}) and values.js
(window.CC0AC_VALUES = every name the station has a value for, names.gather).
"""
from __future__ import annotations

import configparser
import json
from pathlib import Path
from typing import Any

from . import names

SHIPPED = Path(__file__).resolve().parent.parent / "display"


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


def display_js(own_dir: Path | None = None) -> bytes:
    return ("window.CC0AC_DISPLAY = " + json.dumps(load(own_dir), ensure_ascii=False, separators=(",", ":"))
            + ";\n").encode("utf-8")


def values_js(write_path: Path) -> bytes:
    values = names.gather(write_path)
    return ("window.CC0AC_VALUES = " + json.dumps(values, ensure_ascii=False, separators=(",", ":"))
            + ";\n").encode("utf-8")
