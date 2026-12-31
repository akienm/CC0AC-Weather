"""
Transports (SPEC 5.2, 5.4–5.5): the pipes a sensor's readings come out of.

The sensor emits; a transport carries. Each is a plugin in transports/ (the
Access hub, the USB radio, a console's upload, the web services), loaded by its
name. Each publishes, besides what transports/__init__.py asks of it:

    SECTION = "capture"                          # the settings section it reads
    SETTINGS = (Setting("frequency", "Radio band"), ...)   # for its pagelet; a
                                                 # secret one is marked, and lives
                                                 # in the .creds file

A transport can have a file of its own beside config.ini, `<name>.transport.ini`:

    [transport]
    plugin = rtl_433        ; a plugin in transports/, by name, never a path
    frequency = 915M

and its credentials in `<name>.transport.creds`, which only the owner reads.
What the files say is read over the transport's section of the settings; a
station without them goes on reading the settings as before. Transports are
where credentials for reaching a sensor live (an API key for a web service).
"""

from __future__ import annotations

import configparser
from pathlib import Path
from typing import Any

from cc0ac import plugins

FOLDER = Path(__file__).resolve().parent / "transports"

# What the transport files said when the settings were last read: the status page shows it.
FILES: list[dict] = []
# (section, option) of every value a .creds file gave: a diagnostics file leaves them out.
FROM_CREDS: set[tuple[str, str]] = set()


def plugin_names() -> list[str]:
    """The plugins shipped in transports/."""
    return list(plugins.shipped(FOLDER))


def load(name: str) -> Any:
    """A plugin by its name; a name that isn't a shipped plugin is refused (SPEC 5.5)."""
    return plugins.load(FOLDER, "cc0ac.transports", "transport", name)


def section(plugin: Any, name: str | None = None) -> str:
    return getattr(plugin, "SECTION", None) or name or plugin.__name__.rsplit(".", 1)[-1]


def overlay(cfg: configparser.ConfigParser, folder: Path) -> list[dict]:
    """Read every <name>.transport.ini (and its .creds) in folder into cfg, over the
    settings. Returns what was found, problems included."""
    return plugins.overlay(cfg, folder, "transport", load, section, FROM_CREDS, FILES)


def carrying(plugin: Any, cfg: configparser.ConfigParser) -> bool:
    """Is it switched on? One that can't say is off."""
    try:
        return bool(plugin.enabled(cfg))
    except Exception:       # a plugin's own mistake is its own
        return False


def listing(cfg: configparser.ConfigParser) -> list[dict]:
    """Every transport: what it is, whether it is on, which section it reads and where its
    settings come from. No setting's value is in it."""
    files = {f.get("plugin"): f for f in FILES if "problem" not in f}
    out = []
    for name in plugin_names():
        plugin = load(name)
        f = files.get(name)
        out.append({"name": f["name"] if f else name, "plugin": name, "section": section(plugin, name),
                    "on": carrying(plugin, cfg), "from": f["file"] if f else "settings",
                    "creds": bool(f and f["creds"]), "warning": (f or {}).get("warning", "")})
    out += [{"name": f["name"], "plugin": f.get("plugin", ""), "from": f["file"], "problem": f["problem"],
             "on": False} for f in FILES if "problem" in f]
    return out
