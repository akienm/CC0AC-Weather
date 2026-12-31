"""The settings file: reading it, the options the pages and the daemon share, and saving it."""

from __future__ import annotations

import configparser
import logging
import os
import re
import shutil
import sys
import threading
import time
from datetime import date
from pathlib import Path
from typing import Dict

from cc0ac import private, renames, sensor, sensor_config, subscriber, source_plugin, wizard
from cc0ac.layout import LAYOUT, high_low, layout  # noqa: F401  (the pages' settings read it from here)

log = logging.getLogger("acurite")

class SensorNames(Dict[str, str]):
    """sensor id → its name, in display order. ``hidden``: the sensors the pages leave
    out (sensor_config.hidden: disposition hide, record_only or ignore)."""
    hidden: frozenset = frozenset()
    outdoor: frozenset = frozenset()    # sensor_config.outdoor: drawn with the outdoor readings

Query = Dict[str, str]         # a request's ?name=value pairs


ROOT = Path(__file__).resolve().parent.parent   # the install folder: pages, VERSION, config.ini.example

DEFAULT_CONFIG = Path.home() / ".cc0ac-weather" / "config.ini"


def load_config(path: Path) -> configparser.ConfigParser:
    path = Path(path)
    cfg = private.parser(path)
    try:
        migrate(path)
    except OSError as e:
        log.error("Couldn't move config.ini's settings into the namespace files: %s", e)
    try:        # the last round of names (NAMES.md §12): what this station wrote under an old one
        renames.files(path.parent)
        renames.state(path.parent)
        renames.config_files([path, *namespace_files(path).values()])
    except OSError as e:
        log.error("Names: couldn't move a file to its new name: %s", e)
    if not path.exists() and not migrated(path):
        log.error("Config not found: %s", path)
        log.error("Copy config.ini.example to %s and edit it.", path)
        sys.exit(1)
    cfg.read_string(read_text(path), source=str(path))
    if add_new_settings(path):
        cfg = private.parser(path)
        cfg.read_string(read_text(path), source=str(path))
    for problem in private.problems(cfg):
        log.error("Config: %s", problem)
    subscriber.overlay(cfg, path.parent)      # <name>.output_plugin.ini and .creds, over the settings
    source_plugin.overlay(cfg, path.parent)       # <name>.source_plugin.ini and .creds, the same way
    sensor.overlay(cfg, path.parent)          # <name>.source.ini, over the sensor's section
    return cfg


def read_config(path: Path) -> configparser.ConfigParser:
    """The settings as the station reads them, without moving or adding anything."""
    cfg = private.parser(Path(path))
    cfg.read_string(read_text(Path(path)), source=str(path))
    subscriber.overlay(cfg, Path(path).parent)
    source_plugin.overlay(cfg, Path(path).parent)
    sensor.overlay(cfg, Path(path).parent)
    return cfg


def add_new_settings(path: Path, example: Path = ROOT / "config.ini.example") -> list[str]:
    """Settings that came with an update, written into the settings as they stand by
    default (every upload off), so they can be found where the rest are: each in its
    root's file, at its end. Nothing already there is touched."""
    path = Path(path)
    try:
        text = read_text(path)
        added, names = wizard.missing_sections(text, example.read_text())
        if "acurite" in names:
            added = _acurite_as_relayed(text, added, path.parent)
        if added:
            note = (f"\n; ── Added by {station_version().split('/')[0]} on {date.today()}: settings newer than "
                    f"this file, at their defaults ──\n\n")
            whole = text + ("" if text.endswith("\n") or not text else "\n") + note + added
            if migrated(path):
                save_config(path, whole)
            else:
                with open(path, "a") as f:      # appended, so the file keeps its owner and permissions
                    f.write(whole[len(text):])
            log.info("Config: added new settings, at their defaults: %s", ", ".join(f"[{n}]" for n in names))
        return names
    except OSError as e:
        log.warning("Config: could not add new settings to %s: %s", path, e)
        return []


def _acurite_as_relayed(text: str, added: str, folder: Path) -> str:
    """A station from before 1.8.14 passed the hub's posts on to AcuRite unless [hub]
    relay said not (SPEC 5.7): if a hub ever posted to it, its new [acurite] says the
    same, so nothing changes the day it updates. One that never heard a hub (the hub
    listener is on by default, so most radio-only stations "relayed" nothing) gets the
    default, off, and is never asked about AcuRite and Weather Underground."""
    old = configparser.ConfigParser(interpolation=None)
    try:
        old.read_string(text)
    except configparser.Error:
        return added
    if not old.has_section("hub"):
        return added
    raw = Path(old.get("hub", "raw_dir", fallback=str(folder / "hub-raw"))).expanduser()
    relayed = (old.getboolean("hub", "relay", fallback=True) and old.getboolean("hub", "enabled", fallback=True)
               and raw.is_dir() and any(raw.glob("*.log")))
    head, sep, rest = added.partition("[acurite]")
    body, nxt, tail = rest.partition("\n[")
    body = re.sub(r"(?m)^enabled = false$", f"enabled = {'true' if relayed else 'false'}", body, count=1)
    return head + sep + body + nxt + tail


ZONEINFO = Path("/usr/share/zoneinfo")


def apply_timezone(cfg: configparser.ConfigParser) -> None:
    """[station] timezone: "today", each day's rain and the records are the
    station's own days, wherever the computer's clock is set (a container's is
    usually UTC), and so is the time the hub is told. Unset, the computer's own."""
    tz = cfg.get("station", "timezone", fallback="").strip()
    if not tz or not hasattr(time, "tzset"):   # Windows: the computer's own zone, which is its user's
        return
    if not re.fullmatch(r"[A-Za-z0-9_+-]+(/[A-Za-z0-9_+-]+)*", tz) or not (ZONEINFO / tz).is_file():
        log.error("[station] timezone = %s is not a time zone this computer has (%s); "
                  "days follow the computer's clock", tz, ZONEINFO)
        return
    os.environ["TZ"] = tz
    time.tzset()
    log.info("Time zone: %s", tz)


def sensor_map(cfg: configparser.ConfigParser) -> SensorNames:
    """{sensor_id: display name}, in display order: each sensor's own section in
    the order they come in the file, then the older [sensors] (sensor_config.py)."""
    names = SensorNames(sensor_config.titles(cfg))
    names.hidden = sensor_config.hidden(cfg)
    names.outdoor = sensor_config.outdoor(cfg)
    return names


def add_heard_sensor(path: Path | None, sensor_id: str, kind: str) -> None:
    """A sensor of the house's own heard for the first time: a bare section for it
    at the end of config.ini, its ID for a title until someone gives it one."""
    if path is None:
        return
    try:
        section = sensor_config.new_section(sensor_id, kind, date.today().isoformat())
        if migrated(path):          # since 1.8 a sensor's own section is [source.sensor.<id>] in source.ini
            path, section = namespace_files(path)["source"], to_namespace(section)
        with open(path, "a") as f:      # appended, so the file keeps its owner and permissions
            f.write(section)
        log.info("Config: a new sensor, %s (%s); added [%s] for its title and icon", sensor_id, kind, sensor_id)
    except OSError as e:
        log.warning("Config: could not add new sensor %s to %s: %s", sensor_id, path, e)


def display_order(sensors: SensorNames, sensor_id: str, name: str) -> tuple:
    """Sort key: sensors in sensor_map's order, then any others by name."""
    position = list(sensors).index(sensor_id) if sensor_id in sensors else len(sensors)
    return position, name.lower()


def database_path(cfg: configparser.ConfigParser) -> Path:
    write_path = Path(cfg.get("device", "write_path")).expanduser()
    return Path(cfg.get("storage", "database", fallback=str(write_path / "weather.db"))).expanduser()


def reception_window_s(cfg: configparser.ConfigParser) -> float:
    """[station] reception_minutes: how far back each card's "radio 98%" counts the
    readings that arrived, against those the sensor sent. Unset or not a number, an hour."""
    text = cfg.get("station", "reception_minutes", fallback="").strip()
    try:
        minutes = float(text) if text else 60
    except ValueError:
        log.warning("[station] reception_minutes = %s isn't a number; counting the last hour", text)
        return 3600
    if minutes < 5:
        log.warning("[station] reception_minutes = %s is under 5; counting the last 5 minutes", text)
        minutes = 5
    return minutes * 60


def same_reading_s(cfg: configparser.ConfigParser, default: float = 20.0) -> float:
    """[station] same_reading_seconds: how soon after a reading another source plugin's copy of
    it joins it as one reading (SPEC 5.13). 0 for never; unset or not a number, 20."""
    text = cfg.get("station", "same_reading_seconds", fallback="").strip()
    try:
        seconds = float(text) if text else default
    except ValueError:
        log.warning("[station] same_reading_seconds = %s isn't a number; using %g", text, default)
        return default
    return max(seconds, 0.0)


def listed(cfg: configparser.ConfigParser, section: str, key: str) -> list[str]:
    """A comma-separated setting as its items, blanks dropped; [] when unset."""
    return [v.strip() for v in cfg.get(section, key, fallback="").split(",") if v.strip()]


def hub_ids(cfg: configparser.ConfigParser) -> list[str]:
    """[hub] hub_id: the hubs whose readings are kept, upper case. [] keeps every hub's."""
    return [h.upper() for h in listed(cfg, "hub", "hub_id")]


def dongles(cfg: configparser.ConfigParser) -> list[str]:
    """[capture] device_index: the radio dongles rtl_433 listens with, one rtl_433 each."""
    return listed(cfg, "capture", "device_index") or ["0"]


def receiver_kind(who: str) -> str:
    """"hub 2" -> "hub"; "radio" -> "radio"."""
    return who.split(" ", 1)[0]


def receiver_names(cfg: configparser.ConfigParser) -> dict[str, str]:
    """What each receiver is called on the pages and in alerts, from what a reading
    says received it (a hub's ID, "rtl_433 dongle 1"). One hub is "hub" and one radio
    "radio", as always; with several, each is numbered in the order config.ini lists
    them: "hub 1", "hub 2". Hubs nobody listed are all "hub"."""
    def numbered(kind: str, raw: list[str]) -> dict[str, str]:
        return {r: kind if len(raw) == 1 else f"{kind} {n}" for n, r in enumerate(raw, 1)}
    return {**numbered("hub", hub_ids(cfg)), **numbered("radio", [f"rtl_433 dongle {d}" for d in dongles(cfg)])}


def strike_limit(cfg: configparser.ConfigParser) -> float | None:
    """[lightning] ignore_beyond_mi: strikes farther than this many miles are not
    counted, charted, reported or alerted on. None (the default): every strike is."""
    text = cfg.get("lightning", "ignore_beyond_mi", fallback="").strip()
    try:
        return float(text) if text else None
    except ValueError:
        log.warning("[lightning] ignore_beyond_mi = %s isn't a number; every strike is counted", text)
        return None


def station_settings(cfg: configparser.ConfigParser) -> dict:
    """[station] latitude/longitude/elevation_ft, for the page's sun and moon.
    Empty (and the sun/moon card hidden) unless latitude and longitude are set."""
    out = {}
    for key in ("latitude", "longitude", "elevation_ft"):
        try:
            out[key] = cfg.getfloat("station", key)
        except (configparser.Error, ValueError):
            pass
    return out if "latitude" in out and "longitude" in out else {}


def page_title(cfg: configparser.ConfigParser) -> str:
    """[station] name: the pages' title and heading."""
    return cfg.get("station", "name", fallback="").strip() or DEFAULT_TITLE


# The dashboard's Maps pane (issue #14): pictures that other services draw, fetched by the
# browser straight from them. With no [maps] of its own, a station the Weather Service covers
# gets these, the ones Daniel Weeks' own page shows: NOAA's, public domain. {radar} is the
# station's nearest Weather Service radar, from the forecast's point (forecast.radar);
# "us" ones show only where the Weather Service forecasts.
DEFAULT_MAPS = [
    {"label": "Radar", "url": "https://radar.weather.gov/ridge/standard/{radar}_loop.gif",
     "link": "https://radar.weather.gov/station/{radar}/standard", "us": True},
    {"label": "Satellite", "url": "https://cdn.star.nesdis.noaa.gov/GOES19/ABI/CONUS/GEOCOLOR/1250x750.jpg",
     "link": "https://www.star.nesdis.noaa.gov/GOES/conus.php?sat=G19", "us": True},
    *({"label": f"{h} hours", "url": f"https://www.wpc.ncep.noaa.gov/basicwx/{code}fndfd.gif",
       "link": "https://www.wpc.ncep.noaa.gov/basicwx/basicwx_ndfd.php", "us": True}
      for h, code in ((12, 92), (24, 94), (36, 96), (48, 98))),
    *({"label": f"Day {d}", "url": f"https://www.wpc.ncep.noaa.gov/NationalForecastChart/staticmaps/noaad{d}.png",
       "link": "https://www.wpc.ncep.noaa.gov/national_forecast/natfcst.php", "us": True} for d in (1, 2, 3)),
]


def map_list(cfg: configparser.ConfigParser) -> list[dict]:
    """[maps] mapN = Label | picture URL | Link=<page a tap opens>, in number order: the
    dashboard's Maps pane, one picture at a time with a tab for each. {lat}, {lon} and
    {radar} in either URL are filled in on the page. None set: DEFAULT_MAPS. `map1 = none`
    and nothing else: no maps. A blank one, or one missing its label or picture, is left out."""
    if not cfg.has_section("maps") or not any(k.startswith("map") and k[3:].isdigit() for k in cfg.options("maps")):
        return [dict(m) for m in DEFAULT_MAPS]
    numbered = []
    for key, value in cfg.items("maps"):
        if not (key.startswith("map") and key[3:].isdigit()):
            continue
        label, url, *rest = [part.strip() for part in value.split("|")] + [""]
        if not (label and url) or label.lower() == "none":
            continue
        one = {"label": label, "url": url}
        for part in rest:
            name, eq, link = part.partition("=")
            if eq and name.strip().lower() == "link" and link.strip():
                one["link"] = link.strip()
        numbered.append((int(key[3:]), one))
    return [m for _, m in sorted(numbered, key=lambda n: n[0])]


def map_radar(cfg: configparser.ConfigParser) -> str:
    """[maps] radar = KXXX: the radar {radar} means, in place of the nearest one."""
    radar = cfg.get("maps", "radar", fallback="").strip().upper()
    return radar if re.fullmatch(r"[A-Z0-9]{4}", radar) else ""


def button_list(cfg: configparser.ConfigParser) -> list[dict]:
    """[buttons] button1..buttonN = Label | URL, in number order, for the row at the dashboard's foot.
    A third part, Target=<window name>, names the browser window it opens in
    (Target=_blank: a new tab every time). {lat} and {lon} in a URL are the station's
    place; a button that needs them is left out until it has one. A blank button, or
    one missing its label or URL, is left out."""
    if not cfg.has_section("buttons"):
        return []
    where = station_settings(cfg)
    numbered = []
    for key, value in cfg.items("buttons"):
        if not (key.startswith("button") and key[6:].isdigit()):
            continue
        label, url, *rest = [part.strip() for part in value.split("|")] + [""]
        if "{lat}" in url or "{lon}" in url:
            if not where:
                continue
            url = url.replace("{lat}", f"{where['latitude']:.4f}").replace("{lon}", f"{where['longitude']:.4f}")
        button = {"label": label, "url": url}
        for part in rest:
            name, eq, target = part.partition("=")
            if eq and name.strip().lower() == "target" and target.strip():
                button["target"] = target.strip()
        if label and url:
            numbered.append((int(key[6:]), button))
    return [b for _, b in sorted(numbered, key=lambda n: n[0])]


# The row names each kind of dashboard card knows (weather.html's OUTDOOR_ROWS and
# SENSOR_ROWS), so a misspelt one in config.ini is reported rather than ignored.
CARD_ROWS = {
    "outdoor_rows": ("feels_like", "humidity", "dew_point", "wind", "gust", "pressure", "outlook",
                     "rain_today", "rain_rate", "snow_forecast", "airport_water", "measured",
                     "uv", "light", "lightning", "last_strike"),
    "sensor_rows": ("humidity", "dew_point"),
}


def card_rows(cfg: configparser.ConfigParser, section: str) -> list[str]:
    """[outdoor_rows] / [sensor_rows]: number = row name, the order of the rows on
    that kind of card. Rows not listed follow in their usual order."""
    if not cfg.has_section(section):
        return []
    numbered = []
    for key, value in cfg.items(section):
        name = value.strip().lower()
        if not key.isdigit():
            log.warning("[%s] %s: the key should be a number", section, key)
        elif name not in CARD_ROWS[section]:
            log.warning("[%s] %s = %s: no such row; the rows are %s",
                        section, key, value, ", ".join(CARD_ROWS[section]))
        else:
            numbered.append((int(key), name))
    return [n for _, n in sorted(numbered)]


#
# Serves the dashboard and its data, read-only, and nothing else: no directory
# listing, no other files. The pages come from beside this script (so a repo
# update shows at once); the data comes from write_path.
#
# [web] pages names a folder of your own: a page, stylesheet, script or image
# put there is served by its name, and one named like a shipped page (theme.css,
# weather.html, charts.html, units.js) replaces it. An update never touches that folder.

DEFAULT_TITLE = "CC0AC Weather"

# /config.cgi edits config.ini in the browser: one pane, Save and Revert. It is
# answered only for addresses on your own network (and this machine); a request
# through the router's port forward comes from an outside address and gets a 404.
# There is no password yet, so anyone on your network can use it. Save checks the
# file reads as an ini file, keeps the old one as config.ini.previous, writes the
# new one and restarts the service so it takes effect.

CONFIG_MAX_BYTES = 1_000_000


def check_config(text: str, config_path: Path | None = None) -> str | None:
    """Why this text can't be config.ini, or None if it reads cleanly (its file: references
    pointing at lines that are there)."""
    cfg = private.parser(config_path)
    try:
        cfg.read_string(text, source="config.ini")
        for section in cfg.sections():
            cfg.items(section)          # a broken %(name)s shows up only when read
    except configparser.Error as e:
        return f"Not saved: {e}"
    missing = private.problems(cfg)
    return f"Not saved: {'; '.join(missing)}" if missing else None


def save_config(config_path: Path, text: str) -> None:
    """Save the settings (code-named, config.ini-shaped text) into the four namespace
    files, each keeping its old self as <name>.previous, replaced in one step each, with
    the permissions the settings had (they hold passwords)."""
    config_path = Path(config_path)
    if not migrated(config_path) and config_path.exists():
        migrate(config_path)        # so the config.ini left behind says it's no longer read
    files = namespace_files(config_path)
    have = files["station"] if files["station"].exists() else config_path
    mode = have.stat().st_mode & 0o777 if have.exists() else 0o600
    parts = split(text)
    for root in ("source", "process", "display", "station"):
        _write_kept(files[root], parts[root], mode, keep_previous=True)


def restart_soon(delay: float = 1.0) -> None:
    """Restart the whole program once the browser has its answer. Under the boot
    loader or systemd it exits and they start it again, which also ends a running
    rtl_433; run by hand, it starts itself over in place."""
    def restart() -> None:
        time.sleep(delay)
        for handler in logging.getLogger().handlers:
            handler.flush()
        if os.environ.get("CC0AC_BOOTLOADER_ROOT") or os.environ.get("INVOCATION_ID"):
            os._exit(0)
        os.execv(sys.executable, [sys.executable, str(Path(sys.argv[0]).resolve()), *sys.argv[1:]])
    threading.Thread(target=restart, daemon=True).start()


def station_version() -> str:
    """This copy's version, from the VERSION file beside it: shown on the dashboard and to MCP."""
    try:
        return (ROOT / "VERSION").read_text().strip()
    except OSError:
        return "unknown"


# ── The namespace (1.8) ──────────────────────────────────────────────────────
# config.ini's settings live in four files beside it, one per root of the station's
# namespace (SPEC 3.3, 3.9): station.ini, source.ini, process.ini and display.ini. A
# section's heading there is its namespace name ([station.units], [source.hub],
# [source.sensor.00001234], [process.alerts], [display.layout]); every key in it means
# what it meant in config.ini. The code reads them as one config, by the old section
# names, so nothing that reads a setting changed. The station moves an existing
# config.ini across on its first start of 1.8 and keeps it beside, marked as no longer
# read (1.7 still reads it, if an update ever goes back). Until then config.ini is read;
# after, only the four files. Nothing reads both.

ROOTS = ("station", "source", "process", "display")

ROOT_OF = {
    **dict.fromkeys(("station", "units", "device", "storage", "web", "duckdns", "updates"), "station"),
    **dict.fromkeys(("sensors", "hub", "capture", "console", "online", "forecast", "air", "quakes",
                     "climate", "lightning"), "source"),
    **dict.fromkeys(("calibration", "sanity", "alerts", "alert_rules", "reports", "publish", "backup",
                     "acurite", "weather_underground", "mqtt", "webhook", "influxdb", "windy", "pwsweather",
                     "weathercloud", "cwop"), "process"),
    **dict.fromkeys(("layout", "sensor_order", "outdoor_rows", "sensor_rows", "sun_moon", "buttons", "maps"), "display"),
}

FILE_HEADS = {
    "station": "; station.ini: what every part of the station reads (its name, place, units,\n"
               "; folders, web server, updates). Moved here from config.ini by 1.8.",
    "source": "; source.ini: where readings come from (the hub, the radio, a console, online\n"
              "; lookups, your own [source.<name>] fetches) and each sensor's own settings.",
    "process": "; process.ini: what works things out and sends them on: calibration, the\n"
               "; sanity checks, alerts, reports, uploads, publishing and backups.",
    "display": "; display.ini: what the pages show and in what order: the layout, rows, the\n"
               "; Sun & moon icon, the buttons and the maps. (The pages' templates are in display/.)",
}

MOVED_NOTE = ("; ── Not read since 1.8 ──────────────────────────────────────────────────────\n"
              "; The station moved these settings into station.ini, source.ini, process.ini and\n"
              "; display.ini beside this file, and reads only those now. This copy is kept as\n"
              "; it was, for an update that ever goes back to 1.7. Edit the new files (or the\n"
              "; setup page, or /config.cgi) instead.\n\n")


def namespace_name(section: str) -> str:
    """config.ini's section name -> its heading in the namespace files."""
    s = section.strip()
    if s in ROOT_OF:
        return s if s == "station" else f"{ROOT_OF[s]}.{s}"
    if s.split(".", 1)[0] in ROOTS:
        return s                            # already a namespace name: an owner's [source.river]
    return f"source.sensor.{s}"             # anything else is a sensor's own section, as before


def internal_name(name: str) -> str:
    """A namespace heading -> the section name the code reads."""
    s = name.strip()
    root, _, rest = s.partition(".")
    if s == "station":
        return s
    if root == "source" and rest.startswith("sensor."):
        return rest[len("sensor."):]
    if root in ROOTS and ROOT_OF.get(rest) == root:
        return rest
    return s


def root_of(name: str) -> str | None:
    """The root a namespace heading belongs to; None when it names none."""
    root = name.strip().split(".", 1)[0]
    return root if root in ROOTS else None


def namespace_files(config_path: Path) -> dict[str, Path]:
    folder = Path(config_path).parent
    return {root: folder / f"{root}.ini" for root in ROOTS}


def migrated(config_path: Path) -> bool:
    return namespace_files(config_path)["station"].exists()


def _rename(text: str, how) -> str:
    out = []
    for line in text.splitlines(keepends=True):
        m = wizard._SECTION.match(line)
        out.append(line.replace(f"[{m.group(1)}]", f"[{how(m.group(1))}]", 1) if m else line)
    return "".join(out)


def to_namespace(text: str) -> str:
    """config.ini-shaped text with its headings as namespace names (what /config.cgi shows)."""
    return _rename(text, namespace_name)


def from_namespace(text: str) -> str:
    """Namespace text back to the names the code reads. ValueError: a heading under no root."""
    for line in text.splitlines():
        m = wizard._SECTION.match(line)
        if m and root_of(m.group(1)) is None:
            raise ValueError(f"[{m.group(1).strip()}] isn't under station, source, process or display "
                             f"(a sensor's own section is [source.sensor.<its ID>])")
    return _rename(text, internal_name)


def read_text(config_path: Path) -> str:
    """The settings as one config.ini-shaped text, by the code's section names: the four
    files once they're there, else config.ini."""
    config_path = Path(config_path)
    if not migrated(config_path):
        return config_path.read_text(encoding="utf-8")
    parts = []
    for root, path in namespace_files(config_path).items():
        if not path.exists():
            continue
        text = path.read_text(encoding="utf-8")
        head = FILE_HEADS[root] + "\n"
        if root != "station" and text.startswith(head):
            text = text[len(head):].lstrip("\n")
        parts.append(_rename(text, internal_name).rstrip("\n") + "\n")
    return "\n".join(p for p in parts if p.strip())


def split(text: str) -> dict[str, str]:
    """Code-named config text -> {root: that file's text, headings as namespace names}.
    The text before the first section goes to station.ini; a group heading ("; ── … ──")
    at the end of one section goes with the section after it."""
    lines = text.splitlines()
    starts = [i for i, line in enumerate(lines) if wizard._SECTION.match(line)] + [len(lines)]
    chunks: dict[str, list[str]] = {root: [] for root in ROOTS}
    lead = lines[:starts[0]]
    carry: list[str] = []
    last = "station"
    for start, end in zip(starts, starts[1:]):
        own = lines[start:end]
        heading = next((i for i in range(1, len(own)) if wizard._GROUP.match(own[i])), None)
        block = carry + (own if heading is None else own[:heading])
        carry = [] if heading is None else own[heading:]
        while block and not block[-1].strip():
            block.pop()
        last = root_of(namespace_name(wizard._SECTION.match(lines[start]).group(1))) or "station"
        chunks[last].append(_rename("\n".join(block), namespace_name))
    if any(line.strip() for line in carry):
        chunks[last].append("\n".join(carry).rstrip())
    out = {}
    for root in ROOTS:
        head = ("\n".join(lead).rstrip() if root == "station" and any(line.strip() for line in lead)
                else FILE_HEADS[root])
        out[root] = head + "\n\n" + "\n\n".join(chunks[root]) + ("\n" if chunks[root] else "")
    return out


def _write_kept(path: Path, text: str, mode: int, keep_previous: bool) -> None:
    if keep_previous and path.exists():
        shutil.copy2(path, path.with_name(path.name + ".previous"))
    tmp = path.with_name(path.name + ".saving")
    tmp.write_text(text, encoding="utf-8")
    tmp.chmod(mode)
    tmp.replace(path)


def migrate(config_path: Path) -> bool:
    """On the first start of 1.8: config.ini's settings into the four files, config.ini
    kept beside with a note that it's no longer read. False when there's nothing to move."""
    config_path = Path(config_path)
    if migrated(config_path) or not config_path.exists():
        return False
    text = config_path.read_text(encoding="utf-8")
    mode = config_path.stat().st_mode & 0o777
    files, parts = namespace_files(config_path), split(text)
    for root in ("source", "process", "display", "station"):     # station.ini last: it marks the move done
        _write_kept(files[root], parts[root], mode, keep_previous=False)
    if not text.startswith(MOVED_NOTE):
        _write_kept(config_path, MOVED_NOTE + text, mode, keep_previous=False)
    log.info("Moved config.ini's settings into station.ini, source.ini, process.ini and display.ini "
             "(config.ini is kept beside, no longer read)")
    return True
