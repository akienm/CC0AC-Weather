"""
Subscribers (SPEC 5.3–5.6): what a sensor's readings are handed to.

The database is the first subscriber: built in, always on, handed every reading.
Every other one is a plugin in subscribers/ (Weather Underground, Windy, MQTT, …),
handed what the database emits: the reading after calibration and the sanity
check, when its sensor's disposition says it is sent.

A subscriber can have a file of its own beside config.ini, `<name>.subscriber.ini`:

    [subscriber]
    plugin = windy          ; a plugin in subscribers/, by name, never a path
    mode = push             ; handed each reading as it comes (the only mode uploads have)
    station_id = abc123
    every_minutes = 5

and its credentials in `<name>.subscriber.creds`, which only the owner reads:

    password = hunter2

What the files say is used over the same plugin's section in the settings; a
station without them goes on reading the settings (and secrets.env) as before.
The station never serves a .creds file, and nothing it shows or bundles carries
what one holds.

A plugin publishes (subscribers/__init__.py):

    SETTINGS = (Setting("station_id", "Station ID"), Setting("password", "Password", secret=True))
    def sending(cfg) -> bool                 # "are you sending?": the one question any
                                             # other subscriber may ask it
    def questions(cfg, ask) -> list[str]     # anything to put to the owner; ask(name)
                                             # is another subscriber's sending()
    def also_sends(cfg, reading) -> set[str] # other subscribers' names this reading already
                                             # reaches through this one (AcuRite → Weather
                                             # Underground); asked by already_sent_to()

Things ask each other; none reaches inside another (SPEC 5.6).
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

FOLDER = Path(__file__).resolve().parent / "subscribers"
PLUGIN_NAME = re.compile(r"[a-z][a-z0-9_]*")
MODES = ("push", "pull")
DATABASE = {"name": "database", "plugin": "database", "mode": "push", "builtin": True, "sending": True,
            "from": "built in", "questions": []}

# What the subscriber files said when the settings were last read: the status page shows it.
FILES: list[dict] = []
# (section, option) of every value a .creds file gave: a diagnostics file leaves them out.
FROM_CREDS: set[tuple[str, str]] = set()


class Setting(NamedTuple):
    """One setting a plugin publishes, for its pagelet. A secret one is set or replaced,
    never shown back, and saved to the .creds file."""
    key: str
    label: str
    secret: bool = False


def plugin_names() -> list[str]:
    """The plugins shipped in subscribers/."""
    return list(_shipped())


@lru_cache(maxsize=1)
def _shipped() -> tuple[str, ...]:
    return tuple(p.stem for p in sorted(FOLDER.glob("*.py")) if not p.name.startswith("_"))


def load(name: str) -> Any:
    """A plugin by its name. A name that isn't one of the shipped plugins is refused before
    anything is imported: a file names a plugin, never a path or a module (SPEC 5.5)."""
    if not isinstance(name, str) or not PLUGIN_NAME.fullmatch(name) or name not in plugin_names():
        raise LookupError(f"no subscriber plugin called {name!r}")
    return importlib.import_module(f"cc0ac.subscribers.{name}")


def modes(plugin: Any) -> tuple:
    return tuple(getattr(plugin, "MODES", ("push",)))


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


def overlay(cfg: configparser.ConfigParser, folder: Path) -> list[dict]:
    """Read every <name>.subscriber.ini (and its .creds) in folder into cfg, over the
    settings. Returns what was found, problems included; a file with a problem is left
    out whole, loudly, and the rest carry on."""
    found: list[dict] = []
    taken: dict[str, str] = {}
    FROM_CREDS.clear()
    for path in sorted(Path(folder).glob("*.subscriber.ini")):
        name = path.name[:-len(".subscriber.ini")]
        entry: dict = {"name": name, "file": path.name, "creds": False}
        found.append(entry)
        own = configparser.ConfigParser(interpolation=None)
        try:
            own.read(path, encoding="utf-8")
            if not own.has_section("subscriber"):
                raise ValueError("it has no [subscriber] section")
            values = dict(own.items("subscriber"))
            plugin_name = values.pop("plugin", "").strip()
            entry["plugin"] = plugin_name
            plugin = load(plugin_name)
            if plugin_name in taken:
                raise ValueError(f"{taken[plugin_name]} already uses the {plugin_name} plugin")
            mode = values.get("mode", "push").strip() or "push"
            if mode not in MODES:
                raise ValueError(f"mode = {mode}: a subscriber is push or pull")
            if mode not in modes(plugin):
                raise ValueError(f"mode = {mode}: {plugin_name} can only be {' or '.join(modes(plugin))}")
            entry["mode"] = mode
            creds_path = path.with_name(f"{name}.subscriber.creds")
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
        if not cfg.has_section(plugin_name):
            cfg.add_section(plugin_name)
        values.setdefault("enabled", "true")
        for k, v in {**values, **creds}.items():
            cfg.set(plugin_name, k, v.replace("%", "%%"))
        FROM_CREDS.update((plugin_name, k) for k in creds)
        if "warning" in entry:
            log.warning("%s: %s", path.name, entry["warning"])
    FILES[:] = found
    return found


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
