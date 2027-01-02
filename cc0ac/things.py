"""
The editors for things (SPEC 5.8, 5.11 step 6): source plugins, subscribers and sensors.

Each kind has its own editor, and none shares anything with the page editor (3.10).
A source plugin's or subscriber's settings are a pagelet: the plugin publishes them,
field by field, as SETTINGS (plugins.Setting), and which of them are credentials;
the editor draws what it is given and knows no plugin's fields itself (5.6). A
sensor's are its identity and choices: its title, which source plugins carry it under
which IDs (`also`), its calibration, who is handed its readings.

What the editor saves goes into the thing's own file beside config.ini,
`<name>.<kind>.ini`, and a credential into `<name>.<kind>.creds`: set or replaced,
never shown back. A save is read back through the station's own reader before it
is written, so a file the station would leave out is never saved; and the owner's
own lines and comments in a file stand.
"""

from __future__ import annotations

import configparser
import os
import re
import tempfile
from pathlib import Path
from typing import Any

from cc0ac import archive, plugins, private, sensor, sensor_config, subscriber, source_plugin, wizard

KINDS = ("source_plugin", "output_plugin")
SENSOR_KEYS = ("title", "icon", "link", "calibration", "disposition", "outdoor", "also", "subscribers")
MAX_VALUE = 500


def _module(kind: str) -> Any:
    if kind not in KINDS:
        raise ValueError(f"no editor for {kind!r}")
    return source_plugin if kind == "source_plugin" else subscriber


def _section(kind: str, plugin: Any, name: str) -> str:
    return source_plugin.section(plugin, name) if kind == "source_plugin" else name


def _file_of(kind: str, name: str) -> str | None:
    """The file that sets this plugin up now, if one does."""
    for f in _module(kind).FILES:
        if f.get("plugin") == name and "problem" not in f:
            return f["file"]
    return None


def _about(plugin):
    """The first paragraph of a plugin's own words, on one line, without its section's name ("([windy])")."""
    first = (plugin.__doc__ or "").strip().split("\n\n")[0]
    return re.sub(r"\s*\(\[[a-z0-9_]+\]\)", "", " ".join(first.split()))


def pagelets(cfg: configparser.ConfigParser, kind: str) -> list[dict]:
    """Every plugin of a kind with its pagelet: the fields it publishes, each with its value
    as the station reads it now; a credential's value never, only whether one is set."""
    mod = _module(kind)
    problems = {f.get("plugin"): f for f in mod.FILES if "problem" in f}
    out = []
    for name in mod.plugin_names():
        plugin = mod.load(name)
        if getattr(plugin, "MANY", False):
            continue        # a plugin of many instances (url) has no one card
        section = _section(kind, plugin, name)
        fields = []
        for s in getattr(plugin, "SETTINGS", ()):
            value = cfg.get(section, s.key, raw=True, fallback="") if cfg.has_section(section) else ""
            fields.append({"key": s.key, "label": s.label, "secret": s.secret,
                           **({"set": bool(value.strip())} if s.secret else {"value": value})})
        on = source_plugin.carrying(plugin, cfg) if kind == "source_plugin" else subscriber.sending(plugin, cfg)
        row = {"plugin": name, "name": getattr(plugin, "NAME", name), "section": section, "on": on,
               "file": _file_of(kind, name), "fields": fields,
               "about": _about(plugin)}
        if kind == "output_plugin":
            row["modes"] = list(subscriber.modes(plugin))
        if name in problems:
            row["problem"] = f"{problems[name]['file']} left out: {problems[name]['problem']}"
        out.append(row)
    return out


def sensors(cfg: configparser.ConfigParser) -> dict:
    """Every sensor the settings know, with what its editor changes, and the choices it
    offers: the source plugins, the subscribers, the dispositions."""
    files = {f.get("id"): f["file"] for f in sensor.FILES if "problem" not in f}
    rows = []
    for sid in cfg.sections():
        if not sensor_config.is_sensor(sid):
            continue
        key = sid.strip().lower()
        row = {"id": key, "file": files.get(key)}
        for k in SENSOR_KEYS:
            row[k] = cfg.get(sid, k, raw=True, fallback="")
        row["chosen"] = cfg.has_option(sid, "subscribers")      # unset: every subscriber that is sending
        rows.append(row)
    return {"sensors": rows,
            "source_plugins": source_plugin.plugin_names(),
            "subscribers": subscriber.plugin_names(),
            "dispositions": list(sensor_config.DISPOSITIONS),
            "problems": [f"{f['file']} left out: {f['problem']}" for f in sensor.FILES if "problem" in f]}


def _clean(values: Any, allowed: set[str], what: str) -> dict[str, str | None]:
    if values is None:
        return {}
    if not isinstance(values, dict):
        raise ValueError(f"{what} should be {{key: value}}")
    out: dict[str, str | None] = {}
    for k, v in values.items():
        if k not in allowed:
            raise ValueError(f"{k!r} isn't one of its settings")
        if v is not None:
            if not isinstance(v, (str, int, float, bool)):
                raise ValueError(f"{k}: a value is text")
            v = str(v).lower() if isinstance(v, bool) else str(v)
            if "\n" in v or "\r" in v or len(v) > MAX_VALUE:
                raise ValueError(f"{k}: one line, at most {MAX_VALUE} characters")
        out[k] = v
    return out


def _creds_text(old: str, values: dict[str, str | None]) -> str:
    """The .creds file with these keys set (None: taken out); its other lines stand."""
    lines, todo = [], dict(values)
    for line in old.splitlines():
        k = line.split("=", 1)[0].strip().lower() if "=" in line and line.strip()[:1] not in "#;" else None
        if k in todo:
            v = todo.pop(k)
            if v is not None:
                lines.append(f"{k} = {v}")
            continue
        lines.append(line)
    lines += [f"{k} = {v}" for k, v in todo.items() if v is not None]
    return "\n".join(lines) + "\n"


def _write(path: Path, text: str, private_file: bool = False, when: str | None = None) -> None:
    """Whole or not at all; a .creds file is the owner's alone. The old file goes to archive/."""
    archive.keep(path, text, when)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(text)
        if private_file:
            os.chmod(tmp, 0o600)
        elif path.exists():
            os.chmod(tmp, path.stat().st_mode & 0o777)
        else:
            os.chmod(tmp, 0o644)
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8") if path.is_file() else ""


def _checked(folder: Path, written: dict[str, str], read_back) -> dict:
    """Read the files as they would stand through the station's own reader, in a folder of
    their own; its entry for the first file, or ValueError with why it would be left out."""
    # The reader keeps what it read for the status page: the station's own lists stand.
    kept = [(m.FILES, list(m.FILES)) for m in (source_plugin, subscriber, sensor)]
    kept += [(m.FROM_CREDS, set(m.FROM_CREDS)) for m in (source_plugin, subscriber)]
    try:
        with tempfile.TemporaryDirectory() as d:
            for name, text in written.items():
                (Path(d) / name).write_text(text, encoding="utf-8")
            cfg = private.parser(Path(d) / "config.ini")
            found = read_back(cfg, Path(d))
    finally:
        for live, was in kept:
            live.clear()
            live.extend(was) if isinstance(live, list) else live.update(was)
    first = next(iter(written))
    entry = next((f for f in found if f["file"] == first), None)
    if entry is None or "problem" in entry:
        raise ValueError((entry or {}).get("problem", "the station wouldn't read it"))
    return entry


def save_pagelet(folder: Path, kind: str, name: str, values: Any = None, creds: Any = None) -> str:
    """Save one plugin's pagelet into its own files. `values` are its plain settings (and
    `enabled`, and a subscriber's `mode`); `creds` its credentials. A value of None takes the
    key out of the file, so the settings say again. Returns the file it saved."""
    mod = _module(kind)
    if not isinstance(name, str):
        raise ValueError("which plugin?")
    plugin = mod.load(name)                            # a shipped plugin by name, or LookupError
    settings = getattr(plugin, "SETTINGS", ())
    plain = {s.key for s in settings if not s.secret} | {"enabled"} | ({"mode"} if kind == "output_plugin" else set())
    values = _clean(values, plain, "values")
    creds = _clean(creds, {s.key for s in settings if s.secret}, "creds")
    if not values and not creds:
        raise ValueError("nothing to save")
    folder = Path(folder)
    ini_name = _file_of(kind, name) or f"{name}.{kind}.ini"
    ini, creds_path = folder / ini_name, folder / ini_name.replace(f".{kind}.ini", f".{kind}.creds")
    text = _read(ini)
    if not text.strip():
        text = f"[{kind}]\nplugin = {name}\n"
    text = wizard.set_values(text, kind, values)
    written = {ini.name: text}
    creds_text = _creds_text(_read(creds_path), creds) if creds else None
    if creds_text is not None:
        written[creds_path.name] = creds_text
    entry = _checked(folder, written, mod.overlay)
    if entry.get("plugin") != name:
        raise ValueError(f"{ini.name} sets up {entry.get('plugin')!r}, not {name}")
    when = archive.stamp()
    _write(ini, text, when=when)
    if creds_text is not None:
        _write(creds_path, creds_text, private_file=True, when=when)
    return ini.name


def own_files_take(folder: Path, old_text: str, new_text: str) -> tuple[str, dict[Path, str]]:
    """One home for each setting (SPEC 3.11 step 4). A setting the setup page changes whose
    plugin has its own file (`<name>.<kind>.ini`, saved from /things) goes into that file,
    which the station reads over the settings; written into the settings it would change
    nothing. Returns the settings text with those keys as they were, and {file: its text}.
    A credential is left where setup puts it: its own page never shows it back."""
    def parsed(text: str) -> configparser.ConfigParser:
        cp = configparser.ConfigParser(interpolation=None, strict=False)
        cp.read_string(text)
        return cp
    old, new = parsed(old_text), parsed(new_text)
    folder, out = Path(folder), {}
    for kind in KINDS:
        mod = _module(kind)
        for ini_path in sorted(folder.glob(f"*.{kind}.ini")):
            try:
                own = parsed(_read(ini_path))
                f = {"plugin": own.get(kind, "plugin", fallback="").strip(), "file": ini_path.name}
                plugin = mod.load(f["plugin"])
            except (configparser.Error, LookupError, ValueError):
                continue        # a file the station leaves out itself; its page says why
            if getattr(plugin, "MANY", False):
                continue        # an own source's instance: setup never shows it
            section = _section(kind, plugin, f["plugin"])
            secret = {s.key for s in getattr(plugin, "SETTINGS", ()) if s.secret}
            had = dict(old[section]) if old.has_section(section) else {}
            has = dict(new[section]) if new.has_section(section) else {}
            # What the station reads now: its own file over the settings.
            reads = {**had, **{k: v for k, v in own[kind].items() if k != "plugin"}} if own.has_section(kind) else had
            changed = {k: has.get(k) for k in set(had) | set(has)
                       if reads.get(k) != has.get(k) and k not in secret}
            if not changed:
                continue
            ini = folder / f["file"]
            text = _read(ini) or f"[{kind}]\nplugin = {f['plugin']}\n"
            out[ini] = wizard.set_values(text, kind, changed)
            new_text = wizard.set_values(new_text, section, {k: had.get(k) for k in changed})
    for kind in KINDS:
        mine = {p.name: t for p, t in out.items() if p.name.endswith(f".{kind}.ini")}
        if mine:
            _checked(folder, mine, _module(kind).overlay)
    return new_text, out


def write_own_files(files: dict[Path, str]) -> None:
    for path, text in files.items():
        _write(path, text)


SLUG = re.compile(r"[^a-z0-9]+")


def save_sensor(folder: Path, sid: Any, values: Any) -> str:
    """Save one sensor's choices into its own file. A value of None takes the key out of
    the file, so config.ini's line says again. Returns the file it saved."""
    if not isinstance(sid, str) or not sensor.ID.fullmatch(sid.strip().lower()) or not sensor_config.is_sensor(sid):
        raise ValueError("which sensor? (its ID)")
    sid = sid.strip().lower()
    values = _clean(values, set(SENSOR_KEYS), "values")
    if not values:
        raise ValueError("nothing to save")
    folder = Path(folder)
    existing = next((f["file"] for f in sensor.FILES if f.get("id") == sid and "problem" not in f), None)
    if existing is None:
        from cc0ac import config            # not at the top: config reads the things' files
        title = values.get("title") or sensor_config.title(config.read_config(folder / "config.ini"), sid)
        stem = SLUG.sub("-", title.lower()).strip("-") or sid
        if (folder / f"{stem}.source.ini").exists():
            stem = f"{stem}-{sid}"
        existing = f"{stem}.source.ini"
    path = folder / existing
    text = _read(path)
    if not text.strip():
        text = f"[{sensor.KIND}]\nid = {sid}\n"
    text = wizard.set_values(text, sensor.KIND, values)
    entry = _checked(folder, {path.name: text}, sensor.overlay)
    if entry.get("id") != sid:
        raise ValueError(f"{path.name} is sensor {entry.get('id')}, not {sid}")
    _write(path, text)
    return path.name



# ── Your own sources (SPEC 3.11 step 2): the url source plugin's instances ─────────────

SOURCES_FILE = "source.ini"
MAX_NAME = 40


def taken_names(cfg: configparser.ConfigParser, write_path: Path) -> set[str]:
    """Every name a new source may not have: the sensors' keys and every name ever retired
    (names.json), the roots, the built-in sources and plugins, and the sources there now."""
    from cc0ac import catalog, names
    return (names.Keys(Path(write_path) / "names.json").taken() | set(catalog.BUILT_IN) | set(catalog.OLD_NAME)
            | set(source_plugin.plugin_names()) | set(subscriber.plugin_names()) | set(catalog.own(cfg)[0]))


def _instance_file(name: str) -> str | None:
    for f in source_plugin.FILES:
        if f.get("name") == name and f.get("plugin") == "url" and "problem" not in f:
            return f["file"]
    return None


def instances(cfg: configparser.ConfigParser) -> dict:
    """Your own sources, one card each, and the fields a new one is made with: what the url
    source plugin publishes, a key's value never, only whether one is set."""
    from cc0ac import catalog
    from cc0ac.source_plugins import url
    found, problems = catalog.own(cfg)
    cards = []
    for name, spec in sorted(found.items()):
        section = url.section_for(name)
        fields = []
        for s in url.SETTINGS:
            value = cfg.get(section, s.key, raw=True, fallback="")
            fields.append({"key": s.key, "label": s.label, "secret": s.secret,
                           **({"set": bool(value.strip())} if s.secret else {"value": value})})
        cards.append({"instance": name, "on": spec["enabled"], "host": spec["host"], "every": spec["every"],
                      "file": _instance_file(name) or f"{SOURCES_FILE} [{section}]", "fields": fields})
    return {"instances": cards, "problems": problems, "about": _about(url),
            "fields": [{"key": s.key, "label": s.label, "secret": s.secret} for s in url.SETTINGS]}


def _check_name(name: Any) -> str:
    from cc0ac import catalog
    if not isinstance(name, str) or not catalog.NAME.match(name.strip()) or len(name.strip()) > MAX_NAME:
        raise ValueError(f"a source's name is lower case letters, digits and underscores, starting with a letter, "
                         f"at most {MAX_NAME}")
    return name.strip()


def save_instance(folder: Path, write_path: Path, name: Any, values: Any = None, creds: Any = None,
                  new: bool = False) -> str:
    """Make a new source (new=True), or change one, in its own <name>.source_plugin.ini and its
    key in <name>.source_plugin.creds. Checked the way the station reads it before anything is
    written: a name taken now or ever, an address that isn't http(s), a clock faster than a
    minute, each refused. Returns the file it saved."""
    from cc0ac import catalog, config
    from cc0ac.source_plugins import url
    name = _check_name(name)
    folder = Path(folder)
    live = config.read_config(folder / "config.ini")
    existing = catalog.own(live)[0]
    if new and name in taken_names(live, write_path):
        raise ValueError(f"the name {name!r} is taken (by a sensor, a source, or one retired): pick another")
    if not new and name not in existing:
        raise ValueError(f"there's no source {name!r}")
    settings = url.SETTINGS
    values = _clean(values, {s.key for s in settings if not s.secret} | {"enabled"}, "values")
    creds = _clean(creds, {s.key for s in settings if s.secret}, "creds")
    if new and not (values.get("url") or "").strip():
        raise ValueError("a new source needs its address")
    if not values and not creds:
        raise ValueError("nothing to save")
    ini_name = _instance_file(name) or f"{name}.source_plugin.ini"
    ini, creds_path = folder / ini_name, folder / ini_name.replace(".source_plugin.ini", ".source_plugin.creds")
    text = _read(ini) or "[source_plugin]\nplugin = url\n"
    text = wizard.set_values(text, "source_plugin", values)
    written = {ini.name: text}
    creds_text = _creds_text(_read(creds_path), creds) if creds else None
    if creds_text is not None:
        written[creds_path.name] = creds_text
    entry = _checked(folder, written, source_plugin.overlay)
    if entry.get("plugin") != "url" or entry.get("name") != name:
        raise ValueError(f"{ini.name} sets up {entry.get('plugin')!r}, not the source {name}")
    # As it would stand: what source.ini says of it now, under what is saved.
    section = url.section_for(name)
    merged = configparser.ConfigParser(interpolation=None)
    merged.add_section(section)
    for k, v in (live.items(section, raw=True) if live.has_section(section) else ()):
        merged.set(section, k, v)
    for k, v in {**values, **creds}.items():
        if v is None:
            merged.remove_option(section, k)
        else:
            merged.set(section, k, v.replace("%", "%%"))
    found, problems = catalog.own(merged)
    if name not in found:
        raise ValueError(next((p for p in problems), "the station wouldn't read it"))
    if "{key}" in merged.get(section, "url", raw=True, fallback="") and not merged.get(section, "key", fallback="").strip():
        raise ValueError("the address has {key} in it, and no key is set")
    when = archive.stamp()
    _write(ini, text, when=when)
    if creds_text is not None:
        _write(creds_path, creds_text, private_file=True, when=when)
    return ini.name


def _without_section(text: str, section: str) -> str:
    lines = text.splitlines()
    spans = wizard._section_spans(lines)
    if section not in spans:
        return text
    start, end = spans[section]
    return "\n".join(lines[:start] + lines[end:]).rstrip("\n") + "\n"


def remove_instance(folder: Path, write_path: Path, name: Any) -> list[str]:
    """Take a source away: its own files, and its section in source.ini if it has one. Its name
    is retired (names.json), so no source or sensor is ever given it again and nothing built on
    it can come to mean something else. What it last fetched stays, unread. Returns the files."""
    from cc0ac import catalog, config, names
    from cc0ac.source_plugins import url
    name = _check_name(name)
    folder = Path(folder)
    live = config.read_config(folder / "config.ini")
    if name not in catalog.own(live)[0]:
        raise ValueError(f"there's no source {name!r}")
    section = url.section_for(name)
    changed: list[str] = []
    when = archive.stamp()
    own = _instance_file(name)
    plain = folder / SOURCES_FILE
    if plain.is_file() and f"[{section}]" in _read(plain):
        _write(plain, _without_section(_read(plain), section), when=when)
        changed.append(plain.name)
    if own:
        for path in (folder / own, folder / own.replace(".source_plugin.ini", ".source_plugin.creds")):
            if path.exists():
                archive.keep(path, None, when)
                path.unlink()
                changed.append(path.name)
    if name in catalog.own(config.read_config(folder / "config.ini"))[0]:
        raise ValueError(f"{name} is still set somewhere other than {SOURCES_FILE} or its own file")
    names.Keys(Path(write_path) / "names.json").retire_key(name)
    return changed
