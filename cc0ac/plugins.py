"""
Plugin files (SPEC 5.4–5.5): what subscribers and source plugins share.

A plugin is a module in a shipped folder (output_plugins/, source_plugins/), loaded by
its name. A file beside config.ini can set one up, `<name>.<kind>.ini`:

    [<kind>]
    plugin = windy          ; a shipped plugin, by name, never a path
    station_id = abc123

with its credentials in `<name>.<kind>.creds`, which only the owner reads. A plugin
of many instances (MANY = True, the url source plugin) takes a file per instance,
each read into its own section (the plugin's section_for(name)). What
the files say is read into the plugin's section of the settings, over what is
there. A file with a problem is left out whole, loudly, and the rest carry on.
The station never serves a .creds file, and nothing it shows or bundles carries
what one holds.
"""

from __future__ import annotations

import configparser
import importlib
import logging
import re
from functools import lru_cache
from pathlib import Path
from typing import Any, Callable, NamedTuple

log = logging.getLogger("acurite")

PLUGIN_NAME = re.compile(r"[a-z][a-z0-9_]*")


class Setting(NamedTuple):
    """One setting a plugin publishes, for its pagelet. A secret one is set or replaced,
    never shown back, and saved to the .creds file."""
    key: str
    label: str
    secret: bool = False


@lru_cache(maxsize=None)
def shipped(folder: Path) -> tuple[str, ...]:
    """The plugins in a folder: its modules, but not the _private ones."""
    return tuple(p.stem for p in sorted(Path(folder).glob("*.py")) if not p.name.startswith("_"))


def load(folder: Path, package: str, kind: str, name: str) -> Any:
    """A plugin by its name. A name that isn't one of the shipped plugins is refused before
    anything is imported: a file names a plugin, never a path or a module (SPEC 5.5)."""
    if not isinstance(name, str) or not PLUGIN_NAME.fullmatch(name) or name not in shipped(folder):
        raise LookupError(f"no {kind.replace('_', ' ')} called {name!r}")
    return importlib.import_module(f"{package}.{name}")


def read_creds(path: Path) -> dict[str, str]:
    """`name = value` (or NAME=value) lines; # and ; start a comment line."""
    out = {}
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line[0] in "#;" or "=" not in line:
            continue
        k, _, v = line.partition("=")
        if k.strip():
            out[k.strip().lower()] = v.strip()
    return out


def secret_keys(plugin: Any) -> set[str]:
    return {s.key for s in getattr(plugin, "SETTINGS", ()) if s.secret}


def overlay(cfg: configparser.ConfigParser, folder: Path, kind: str, load_plugin: Callable[[str], Any],
            section_of: Callable[[Any, str], str], from_creds: set, files: list,
            check: Callable[[Any, str, dict, dict], None] | None = None) -> list[dict]:
    """Read every <name>.<kind>.ini (and its .creds) in folder into cfg, over the settings.

    section_of(plugin, plugin_name) names the settings section a plugin reads.
    check(plugin, plugin_name, values, entry) may refuse a file (ValueError) or note
    things in its entry. Returns what was found, problems included; `files` and
    `from_creds` are filled in for the status page and the diagnostics file."""
    found: list[dict] = []
    taken: dict[str, str] = {}
    from_creds.clear()
    suffix = f".{kind}.ini"
    for path in sorted(Path(folder).glob(f"*{suffix}")):
        name = path.name[:-len(suffix)]
        entry: dict = {"name": name, "file": path.name, "creds": False}
        found.append(entry)
        own = configparser.ConfigParser(interpolation=None)
        try:
            own.read(path, encoding="utf-8")
            if not own.has_section(kind):
                raise ValueError(f"it has no [{kind}] section")
            values = dict(own.items(kind))
            plugin_name = values.pop("plugin", "").strip()
            entry["plugin"] = plugin_name
            plugin = load_plugin(plugin_name)
            many = bool(getattr(plugin, "MANY", False))    # one file per instance (url.py)
            if plugin_name in taken and not many:
                raise ValueError(f"{taken[plugin_name]} already uses the {plugin_name} plugin")
            if check is not None:
                check(plugin, plugin_name, values, entry)
            creds_path = path.with_name(f"{name}.{kind}.creds")
            creds = read_creds(creds_path) if creds_path.is_file() else {}
            # A credential belongs in .creds: one written in the .ini is used, and said.
            inline = sorted(k for k in values if k in secret_keys(plugin))
            if inline:
                entry["warning"] = f"{', '.join(inline)} belongs in {creds_path.name}, not in {path.name}"
        except (OSError, UnicodeDecodeError, configparser.Error, ValueError, LookupError) as e:
            entry["problem"] = str(e)
            log.error("%s left out: %s", path.name, e)
            continue
        taken[plugin_name] = path.name
        entry["creds"] = bool(creds)
        section = plugin.section_for(name) if many else section_of(plugin, plugin_name)
        if section != plugin_name:
            entry["section"] = section      # a source plugin's: rtl_433 reads [capture]
        if not cfg.has_section(section):
            cfg.add_section(section)
        values.setdefault("enabled", "true")
        for k, v in {**values, **creds}.items():
            cfg.set(section, k, v.replace("%", "%%"))
        from_creds.update((section, k) for k in creds)
        if "warning" in entry:
            log.warning("%s: %s", path.name, entry["warning"])
    files[:] = found
    return found
