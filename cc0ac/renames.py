"""The last round of names (NAMES.md §12), carried onto a station's own files.

A station updated past a rename keeps working: on start, what it wrote under an old
name is moved to the new one, once. Each step is idempotent: a second start finds
nothing to move. Nothing is deleted; a file that would land on one already there is
left where it is, and said.

1.8.23, plugins and their files:
- <name>.transport.ini/.creds -> <name>.source_plugin.ini/.creds, [transport] -> [source_plugin]
- <name>.subscriber.ini/.creds -> <name>.output_plugin.ini/.creds, [subscriber] -> [output_plugin]
- <name>.sensor.ini -> <name>.source.ini, [sensor] -> [source]
- plugin = console_upload -> console; hyphens in plugin names -> underscores
- transports/ (a source plugin's memory) -> source_plugins/, its files underscored
- sent/<name>/ (the send logs) underscored
- in the database: carried.transport -> carried.source_plugin, its values underscored;
  the internet's sensors nws-<station> and open-meteo -> nws_<station> and open_meteo
- names.json beside the database: those sensors keep the keys they were given

1.8.24, the settings files:
- station.ini -> wrangler.ini; its old copy is kept beside, marked as no longer read
- [source.hub], [source.capture], [source.forecast], [source.air], [source.quakes],
  [source.console], [source.online] -> [source_plugin.<the plugin's name>]
  (acurite_access, rtl_433, weather_service, open_meteo_air, usgs_quakes, console, online),
  in source_plugin.ini
- the uploads' [process.<name>] -> [output_plugin.<name>], in output_plugin.ini
- [source.climate] -> [process.climate]
- [station.device] write_path -> [wrangler] folder;
  [station.storage] database -> [database] file, in database.ini
The old headings and keys still read (settings(), folder(), database_file()).
"""

from __future__ import annotations

import configparser
import json
import logging
import re
import sqlite3
from pathlib import Path

log = logging.getLogger("acurite")

# old kind -> new kind, for <name>.<kind>.ini / .creds and its [<kind>] section
KINDS = {"transport": "source_plugin", "subscriber": "output_plugin", "sensor": "source"}
PLUGINS = {"console_upload": "console"}
SENSOR_IDS = (("nws-", "nws_"), ("open-meteo", "open_meteo"))


def underscored(name: str) -> str:
    return PLUGINS.get(name, name).replace("-", "_")


def _move(src: Path, dst: Path) -> bool:
    if dst.exists():
        log.warning("Names: %s left as it is, %s is already there", src.name, dst.name)
        return False
    src.rename(dst)
    log.info("Names: %s is now %s", src.name, dst.name)
    return True


def _section_and_plugin(text: str, old: str, new: str) -> str:
    text = re.sub(rf"^(\s*)\[{re.escape(old)}\](\s*)$", rf"\1[{new}]\2", text, count=1, flags=re.M)
    return re.sub(r"^(\s*plugin\s*[=:]\s*)(\S+)", lambda m: m.group(1) + underscored(m.group(2)), text, flags=re.M)


def files(folder: Path) -> list[str]:
    """The plugins' and sources' own files beside config.ini. Returns what was moved."""
    moved = []
    folder = Path(folder)
    if not folder.is_dir():
        return moved
    for old, new in KINDS.items():
        for ini in sorted(folder.glob(f"*.{old}.ini")):
            name = ini.name[:-len(f".{old}.ini")]
            dst = folder / f"{name}.{new}.ini"
            if dst.exists():
                log.warning("Names: %s left as it is, %s is already there", ini.name, dst.name)
                continue
            text = ini.read_text(encoding="utf-8")
            mode = ini.stat().st_mode & 0o777
            dst.write_text(_section_and_plugin(text, old, new), encoding="utf-8")
            dst.chmod(mode)
            ini.unlink()
            moved.append(f"{ini.name} -> {dst.name}")
            log.info("Names: %s is now %s", ini.name, dst.name)
            creds = folder / f"{name}.{old}.creds"
            if creds.exists() and _move(creds, folder / f"{name}.{new}.creds"):
                moved.append(f"{creds.name} -> {name}.{new}.creds")
    return moved


def state(folder: Path) -> list[str]:
    """transports/ -> source_plugins/, and every name under it and under sent/ underscored."""
    moved = []
    folder = Path(folder)
    old, new = folder / "transports", folder / "source_plugins"
    if old.is_dir() and not new.exists():
        old.rename(new)
        moved.append("transports/ -> source_plugins/")
    for kept in (new, folder / "sent", folder / "pace"):
        if not kept.is_dir():
            continue
        for path in sorted(kept.iterdir()):
            stem, dot, ext = path.name.partition(".") if path.is_file() else (path.name, "", "")
            fixed = underscored(stem) + dot + ext
            if fixed != path.name and _move(path, kept / fixed):
                moved.append(f"{kept.name}/{path.name} -> {fixed}")
    return moved


def database(con: sqlite3.Connection) -> list[str]:
    """The names stored in the database. Safe on any database open_db makes."""
    done = []
    try:
        cols = {r[1] for r in con.execute("PRAGMA table_info(carried)")}
        if "transport" in cols and "source_plugin" not in cols:
            con.execute("ALTER TABLE carried RENAME COLUMN transport TO source_plugin")
            done.append("carried.transport -> carried.source_plugin")
        if "source_plugin" in {r[1] for r in con.execute("PRAGMA table_info(carried)")}:
            for (name,) in con.execute("SELECT DISTINCT source_plugin FROM carried WHERE source_plugin LIKE '%-%' "
                                       "OR source_plugin = 'console_upload'").fetchall():
                con.execute("UPDATE carried SET source_plugin = ? WHERE source_plugin = ?", [underscored(name), name])
                done.append(f"carried {name} -> {underscored(name)}")
        tables = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
        for table in sorted(tables):
            if "sensor_id" not in {r[1] for r in con.execute(f"PRAGMA table_info({table})")}:
                continue
            for old, new in SENSOR_IDS:
                # A range, not substr(): the readings index answers it without reading every row.
                within = "sensor_id >= ? AND sensor_id < ?"
                ends = [old, old[:-1] + chr(ord(old[-1]) + 1)]
                found = con.execute(f"SELECT count(*) FROM {table} WHERE {within}", ends).fetchone()[0]
                if found:
                    # OR REPLACE: a table keyed by sensor (daily, slots) may already hold the new name
                    con.execute(f"UPDATE OR REPLACE {table} SET sensor_id = ? || substr(sensor_id, ?) "
                                f"WHERE {within}", [new, len(old) + 1, *ends])
                    done.append(f"{table}: {found} rows {old}… -> {new}…")
        if done:
            con.commit()
            for line in done:
                log.info("Names: %s", line)
    except sqlite3.Error as e:
        log.error("Names: the database's names weren't moved: %s", e)
    return done


def sensor_id(sid: str) -> str:
    for old, new in SENSOR_IDS:
        if sid.startswith(old):
            return new + sid[len(old):]
    return sid


def keys(path: Path) -> list[str]:
    """names.json: a renamed sensor keeps the key it was given, so its names don't change."""
    path = Path(path)
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    given = doc.get("sensors")
    if not isinstance(given, dict):
        return []
    fixed, moved = {}, []
    for sid, key in given.items():
        new = sensor_id(sid)
        if new != sid and new not in given:
            moved.append(f"names.json: {sid} -> {new}")
            sid = new
        fixed[sid] = key
    if moved:
        doc["sensors"] = fixed
        tmp = path.with_name(path.name + ".renaming")
        tmp.write_text(json.dumps(doc, indent=1) + "\n", encoding="utf-8")
        tmp.replace(path)
        for line in moved:
            log.info("Names: %s", line)
    return moved


def config_text(text: str) -> str:
    """Settings text with the internet's sensor sections renamed ([nws-x] -> [nws_x])."""
    def fix(m):
        name = m.group(2)
        for old, new in SENSOR_IDS:
            if old in name:
                name = name.replace(old, new)
        return m.group(1) + name + m.group(3)
    return re.sub(r"^(\s*\[)([^\]]+)(\]\s*)$", fix, text, flags=re.M)


def config_files(paths: list[Path]) -> list[str]:
    moved = []
    for path in paths:
        if not Path(path).is_file():
            continue
        text = path.read_text(encoding="utf-8")
        fixed = config_text(text)
        if fixed != text:
            mode = path.stat().st_mode & 0o777
            tmp = path.with_name(path.name + ".renaming")
            tmp.write_text(fixed, encoding="utf-8")
            tmp.chmod(mode)
            tmp.replace(path)
            moved.append(f"{path.name}: sensor sections underscored")
            log.info("Names: %s's internet sensor sections underscored", path.name)
    return moved


# ── 1.8.24: the settings ─────────────────────────────────────────────────────

DEFAULT_FOLDER = "~/AcuRite"   # config.ini.example's [station] folder, and the wizard's


def folder(cfg: configparser.ConfigParser, fallback: str | None = None) -> str:
    """The wrangler's folder ([wrangler] folder; [device] write_path before 1.8.24).
    No fallback and none set: NoOptionError, as cfg.get would."""
    for section, key in (("station", "folder"), ("device", "write_path")):
        if cfg.has_option(section, key) and cfg.get(section, key).strip():
            return cfg.get(section, key).strip()
    if fallback is None:
        raise configparser.NoOptionError("folder", "wrangler")
    return fallback


def database_file(cfg: configparser.ConfigParser) -> str | None:
    """The wrangler's database file as set ([database] file; [storage] database before
    1.8.24), or None: weather.db in its folder."""
    for section, key in (("database", "file"), ("storage", "database")):
        if cfg.has_option(section, key) and cfg.get(section, key).strip():
            return cfg.get(section, key).strip()
    return None


_HEAD = re.compile(r"^\s*\[([^\]]+)\]\s*$")
_KEY = re.compile(r"^(\s*;?\s*)([A-Za-z0-9_.-]+)(\s*[=:].*)$")


def _blocks(lines: list[str]) -> list[list]:
    """[[section name or None, first line, end line], ...] over config text's lines."""
    out = [[None, 0, len(lines)]]
    for i, line in enumerate(lines):
        m = _HEAD.match(line)
        if m:
            out[-1][2] = i
            out.append([m.group(1).strip(), i, len(lines)])
    return out


FOLDER_NOTE = ("; The wrangler's folder: current.json, current.js, history.csv, weather.html and\n"
               "; (unless [database] says otherwise) weather.db are written here.")


def settings(text: str) -> str:
    """Code-named settings text with the 1.8.24 keys: [device] write_path -> [station] folder
    ([wrangler] folder in wrangler.ini), [storage] database -> [database] file. Text that
    has them already comes back as it was."""
    lines = text.splitlines()
    blocks = _blocks(lines)
    names = [b[0] for b in blocks]
    drop: set[int] = set()
    add_to_station: list[str] = []
    for name, start, end in blocks:
        if name == "device":
            keys = [i for i in range(start + 1, end) if _KEY.match(lines[i]) and not lines[i].lstrip().startswith(";")]
            path = [i for i in keys if _KEY.match(lines[i]).group(2) == "write_path"]
            if path:
                value = re.split(r"[=:]", lines[path[0]], maxsplit=1)[1].strip()
                add_to_station = [FOLDER_NOTE, f"folder = {value}"]
                # Its own section goes with it, comments and all, unless it holds more.
                drop.update(range(start, end) if len(keys) == 1 else path)
        elif name == "storage" and "database" not in names:
            lines[start] = lines[start].replace("[storage]", "[database]", 1)
            for i in range(start + 1, end):
                m = _KEY.match(lines[i])
                if m and m.group(2) == "database":
                    lines[i] = f"{m.group(1)}file{m.group(3)}"
    if not add_to_station and not drop:
        return text
    out: list[str] = []
    station_seen = False
    for i, line in enumerate(lines):
        if i in drop:
            continue
        out.append(line)
        m = _HEAD.match(line)
        if m and m.group(1).strip() == "station" and add_to_station:
            station_seen = True
            has = any(_KEY.match(lines[j]) and _KEY.match(lines[j]).group(2) == "folder"
                      and not lines[j].lstrip().startswith(";")
                      for b in blocks if b[0] == "station" for j in range(b[1] + 1, b[2]))
            if not has:
                out.extend(add_to_station)
    if add_to_station and not station_seen:
        first = next((k for k, line in enumerate(out) if _HEAD.match(line)), len(out))
        out[first:first] = ["[station]", *add_to_station, ""]
    return "\n".join(out) + ("\n" if text.endswith("\n") else "")
