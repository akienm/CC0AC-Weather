"""
Subscribers (SPEC 5.3–5.6): what a sensor's readings are handed to.

The database is the first subscriber: built in, always on, handed every reading.
Every other one is a plugin in output_plugins/ (Weather Underground, Windy, MQTT, …),
handed what the database emits: the reading after calibration and the sanity
check, when its sensor's disposition says it is sent.

A subscriber can have a file of its own beside config.ini, `<name>.output_plugin.ini`:

    [output_plugin]
    plugin = windy          ; a plugin in output_plugins/, by name, never a path
    mode = push             ; handed each reading as it comes (the only mode uploads have)
    station_id = abc123
    every_minutes = 5

and its credentials in `<name>.output_plugin.creds`, which only the owner reads:

    password = hunter2

What the files say is used over the same plugin's section in the settings; a
station without them goes on reading the settings (and secrets.env) as before.
The station never serves a .creds file, and nothing it shows or bundles carries
what one holds.

A plugin publishes (output_plugins/__init__.py):

    SETTINGS = (Setting("station_id", "Station ID"), Setting("password", "Password", secret=True))
    def sending(cfg) -> bool                 # "are you sending?": the one question any
                                             # other subscriber may ask it
    def questions(cfg, ask) -> list[str]     # anything to put to the owner; ask(name)
                                             # is another subscriber's sending()
    def also_sends(cfg, reading) -> set[str] # other subscribers' names this reading already
                                             # reaches through this one (AcuRite → Weather
                                             # Underground); asked by already_sent_to()

A plugin that works from one source plugin's saddlebag (AcuRite, the hub's post as it came)
names it: CARRIED_BY = ("acurite_access",). It is handed a reading when a bag of that
source plugin arrives, on its own or joining a reading another source plugin already carried
(SPEC 5.13), and at no other time. Every other subscriber is handed a reading when it is
kept, and again, whole, when another source plugin's copy adds fields to it (the hub's pressure
to the radio's reading); a copy that adds nothing is not handed twice.

Things ask each other; none reaches inside another (SPEC 5.6).
"""

from __future__ import annotations

import configparser
import logging
from pathlib import Path
from typing import Any, Callable

from cc0ac import plugins

log = logging.getLogger("acurite")

FOLDER = Path(__file__).resolve().parent / "output_plugins"
PLUGIN_NAME = plugins.PLUGIN_NAME
MODES = ("push", "pull")
DATABASE = {"name": "database", "plugin": "database", "mode": "push", "builtin": True, "sending": True,
            "from": "built in", "questions": []}

# What the subscriber files said when the settings were last read: the status page shows it.
FILES: list[dict] = []
# (section, option) of every value a .creds file gave: a diagnostics file leaves them out.
FROM_CREDS: set[tuple[str, str]] = set()


Setting = plugins.Setting
read_creds = plugins.read_creds
secret_keys = plugins.secret_keys


def plugin_names() -> list[str]:
    """The plugins shipped in output_plugins/."""
    return list(plugins.shipped(FOLDER))


def load(name: str) -> Any:
    """A plugin by its name; a name that isn't a shipped plugin is refused (SPEC 5.5)."""
    return plugins.load(FOLDER, "cc0ac.output_plugins", "output_plugin", name)


def modes(plugin: Any) -> tuple:
    return tuple(getattr(plugin, "MODES", ("push",)))


def _check(plugin: Any, plugin_name: str, values: dict, entry: dict) -> None:
    mode = values.get("mode", "push").strip() or "push"
    if mode not in MODES:
        raise ValueError(f"mode = {mode}: a subscriber is push or pull")
    if mode not in modes(plugin):
        raise ValueError(f"mode = {mode}: {plugin_name} can only be {' or '.join(modes(plugin))}")
    entry["mode"] = mode


def overlay(cfg: configparser.ConfigParser, folder: Path) -> list[dict]:
    """Read every <name>.output_plugin.ini (and its .creds) in folder into cfg, over the
    settings. Returns what was found, problems included; a file with a problem is left
    out whole, loudly, and the rest carry on."""
    return plugins.overlay(cfg, folder, "output_plugin", load, lambda plugin, name: name,
                           FROM_CREDS, FILES, _check)


def sending(plugin: Any, cfg: configparser.ConfigParser) -> bool:
    """The plugin's answer to "are you sending?"; one that can't answer says no."""
    try:
        answer = getattr(plugin, "sending", None) or plugin.enabled
        return bool(answer(cfg))
    except Exception as e:      # a plugin's own mistake is its own
        log.warning("%s couldn't say whether it is sending: %s", getattr(plugin, "NAME", plugin), e)
        return False


def asker(cfg: configparser.ConfigParser) -> Callable[[str], bool | None]:
    """ask(name): another subscriber's answer to "are you sending?", None if there's none
    by that name. The only thing one subscriber can learn about another."""
    def ask(name: str) -> bool | None:
        if name == "database":
            return True
        try:
            return sending(load(name), cfg)
        except LookupError:
            return None
    return ask


def questions(plugin: Any, cfg: configparser.ConfigParser) -> list[str]:
    """What the plugin wants to put to the owner, now."""
    ask_owner = getattr(plugin, "questions", None)
    if ask_owner is None:
        return []
    try:
        return [str(q) for q in ask_owner(cfg, asker(cfg)) or []]
    except Exception as e:
        log.warning("%s couldn't say what it wants to ask: %s", getattr(plugin, "NAME", plugin), e)
        return []


def already_sent_to(cfg: configparser.ConfigParser, name: str, reading: Any) -> list[str]:
    """The other subscribers that say this reading already reaches `name` through them.
    What a subscriber asks before sending, so one reading isn't sent twice; it never needs
    to know who answered, or why."""
    out = []
    for other in plugin_names():
        if other == name:
            continue
        plugin = load(other)
        also = getattr(plugin, "also_sends", None)
        if also is None:
            continue
        try:
            if name in (also(cfg, reading) or ()):
                out.append(other)
        except Exception as e:
            log.warning("%s couldn't say where else it sends: %s", getattr(plugin, "NAME", other), e)
    return out


def listing(cfg: configparser.ConfigParser) -> list[dict]:
    """Every subscriber, the database first: what each is, whether it is sending, where
    its settings come from, and what it wants to ask. No setting's value is in it."""
    files = {f.get("plugin"): f for f in FILES if "problem" not in f}
    out = [dict(DATABASE)]
    for name in plugin_names():
        plugin = load(name)
        f = files.get(name)
        out.append({"name": f["name"] if f else name, "plugin": name, "mode": f["mode"] if f else "push",
                    "builtin": False, "sending": sending(plugin, cfg),
                    "from": f["file"] if f else "settings", "creds": bool(f and f["creds"]),
                    "warning": (f or {}).get("warning", ""), "questions": questions(plugin, cfg)})
    out += [{"name": f["name"], "plugin": f.get("plugin", ""), "from": f["file"], "problem": f["problem"],
             "sending": False, "questions": []} for f in FILES if "problem" in f]
    return out
