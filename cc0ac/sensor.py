"""
Sensors (SPEC 5.2, 5.4, 5.11 step 5): a file of its own for each, if the owner likes.

A sensor is anything whose output we capture. Its settings have lived in its own
section of config.ini, named by its ID (sensor_config.py); a file beside config.ini
can hold them instead, `<name>.source.ini`:

    [source]
    id = 00001234                 ; the ID it is known by: the section it stands for
    title = Atlas
    icon = sky
    disposition = all
    also = rtl_433:1234           ; the same sensor under another ID on another source plugin
    subscribers = windy, cwop     ; only these subscribers are handed its readings

What the file says is read over that section. Two keys are new:

- `also`: one sensor can be carried by more than one source plugin, and a source plugin
  may know it by another ID. A reading that comes through that source plugin with that
  ID is this sensor's: recorded, shown and sent under `id`. So one source plugin going
  quiet no longer takes the sensor with it.
- `subscribers`: which subscribers (by name: `windy`, `weather_underground`) are
  handed its readings. Unset, every one that is sending, as before. The database is
  always handed them; what it keeps is the disposition's say.

A sensor has no credentials: what reaches it with a key is a source plugin. A file with
a problem is left out whole, loudly, and the rest carry on.
"""

from __future__ import annotations

import configparser
import logging
import re
from functools import lru_cache
from pathlib import Path

from cc0ac import sensor_config, subscriber, source_plugin

log = logging.getLogger("acurite")

KIND = "source"
ID = re.compile(r"[0-9a-z][0-9a-z_-]{0,23}")

# What the sensor files said when the settings were last read: the status page shows it.
FILES: list[dict] = []


@lru_cache(maxsize=None)
def plugin_spellings() -> dict[str, str]:
    """Every way a source plugin may be named ({acurite_access, acurite-access} → acurite-access):
    a file may use its plugin's name or the name its readings carry."""
    out = {}
    for plugin in source_plugin.plugin_names():
        name = source_plugin.load(plugin).NAME
        for spelling in (plugin, name, name.replace("-", "_")):
            out[spelling] = name
    return out


@lru_cache(maxsize=None)
def subscriber_names() -> dict[str, str]:
    """The same for subscribers ({weather_underground, weather-underground} → weather-underground)."""
    out = {"database": "database"}
    for plugin in subscriber.plugin_names():
        name = subscriber.load(plugin).NAME
        for spelling in (plugin, name, name.replace("-", "_")):
            out[spelling] = name
    return out


def _list(text: str) -> list[str]:
    return [p.strip().lower() for p in (text or "").split(",") if p.strip()]


def _check(sid: str, values: dict) -> None:
    for item in _list(values.get("also", "")):
        via, _, other = item.partition(":")
        if not other or via.strip() not in plugin_spellings():
            raise ValueError(f"also = {item}: give a source plugin ({', '.join(source_plugin.plugin_names())}), a colon "
                             "and its ID there")
        if not ID.fullmatch(other.strip()):
            raise ValueError(f"also = {item}: {other.strip()!r} isn't an ID")
    for name in _list(values.get("subscribers", "")):
        if name not in subscriber_names():
            raise ValueError(f"subscribers = {name}: no subscriber called that "
                             f"({', '.join(subscriber.plugin_names())})")


def overlay(cfg: configparser.ConfigParser, folder: Path) -> list[dict]:
    """Read every <name>.source.ini in folder into cfg, over the sensor's section."""
    found: list[dict] = []
    taken: dict[str, str] = {}
    suffix = f".{KIND}.ini"
    for path in sorted(Path(folder).glob(f"*{suffix}")):
        entry: dict = {"name": path.name[:-len(suffix)], "file": path.name}
        found.append(entry)
        own = configparser.ConfigParser(interpolation=None)
        try:
            own.read(path, encoding="utf-8")
            if not own.has_section(KIND):
                raise ValueError(f"it has no [{KIND}] section")
            values = dict(own.items(KIND))
            sid = values.pop("id", "").strip().lower()
            if not ID.fullmatch(sid) or not sensor_config.is_sensor(sid):
                raise ValueError(f"id = {sid!r}: give the sensor's ID (its hub or radio ID)")
            entry["id"] = sid
            if sid in taken:
                raise ValueError(f"{taken[sid]} is already sensor {sid}")
            _check(sid, values)
        except (OSError, UnicodeDecodeError, configparser.Error, ValueError, LookupError) as e:
            entry["problem"] = str(e)
            log.error("%s left out: %s", path.name, e)
            continue
        taken[sid] = path.name
        # Read in as a section of config.ini is, word for word: sensor settings are read raw, so a
        # title may say 100% (set() would refuse it, and %% would show as %%).
        lines = [f"{k} = {v}".replace("\n", "\n\t") for k, v in values.items()]
        cfg.read_string("\n".join([f"[{sid}]", *lines]) + "\n", source=path.name)
        if not cfg.has_section(sid):
            cfg.add_section(sid)
    FILES[:] = found
    return found


def aliases(cfg: configparser.ConfigParser) -> dict[tuple[str, str], str]:
    """{(source plugin name, ID on it): the sensor's ID}, from every sensor's `also`. A pairing that
    two sensors both claim is left out, said."""
    out: dict[tuple[str, str], str] = {}
    clash = set()
    for section in cfg.sections():
        if not sensor_config.is_sensor(section):
            continue
        sid = section.strip().lower()
        for item in _list(cfg.get(section, "also", raw=True, fallback="")):
            via, _, other = item.partition(":")
            name = plugin_spellings().get(via.strip())
            if not name or not ID.fullmatch(other.strip()):
                log.warning("[%s] also = %s isn't a source plugin and an ID; left out", section, item)
                continue
            pair = (name, other.strip())
            if pair in out and out[pair] != sid:
                clash.add(pair)
            out[pair] = sid
    for pair in clash:
        log.warning("%s on %s is claimed by more than one sensor; left as it is", pair[1], pair[0])
        del out[pair]
    return out


def subscribers(cfg: configparser.ConfigParser) -> dict[str, frozenset[str]]:
    """{sensor ID: the subscriber names it is handed to}, for each sensor that lists them."""
    out = {}
    for section in cfg.sections():
        if not sensor_config.is_sensor(section) or not cfg.has_option(section, "subscribers"):
            continue
        names = set()
        for name in _list(cfg.get(section, "subscribers", raw=True)):
            if name in subscriber_names():
                names.add(subscriber_names()[name])
            else:
                log.warning("[%s] subscribers = %s: no subscriber called that; left out", section, name)
        out[section.strip().lower()] = frozenset(names)
    return out


def handed(subscribers_of: dict[str, frozenset[str]], sensor_id: str, name: str) -> bool:
    """Is a reading of this sensor handed to this subscriber?"""
    chosen = subscribers_of.get(sensor_id.strip().lower())
    return chosen is None or name in chosen


def listing() -> list[dict]:
    """The sensor files: which sensor each stands for, or why it was left out."""
    return [dict(f) for f in FILES]
