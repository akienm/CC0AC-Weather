"""
--diagnostics: one file to attach to a problem report.

It bundles what a fix needs and nothing personal: the raw uploads and radio
lines of the last few days, what was sent to other services and their answers,
the service's log, the radio and console settings, the sensor IDs, the
versions, the alert rules, and when each alert and dashboard banner came and went
(not their words). Passwords, station keys and IDs, MACs, public IP addresses,
positions, sensor names and the station's name are replaced with ****. Location, alert addresses and
everything else in config.ini are left out. In Docker, where there is no
journal, the station keeps its own log for this (station.log beside config.ini,
2 MB at most, and one older file).

Download it from the status page (/status), or: python3 acurite-capture.py --diagnostics
"""

from __future__ import annotations

import configparser
import io
import ipaddress
import json
import logging
import logging.handlers
import os
import platform
import re
import subprocess
import sys
import tarfile
import time
from collections.abc import Iterator
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from cc0ac import alert_rules, private, sensor_config, subscriber, source_plugin

CONFIG_DIR = Path.home() / ".cc0ac-weather"
HERE = Path(__file__).resolve().parent.parent
RAW_DIRS = ("hub-raw", "console-raw", "radio-raw")
# Set by the boot loader (updates/bootloader.py) for the station it starts.
BOOT_ROOT = Path(os.environ["CC0AC_BOOTLOADER_ROOT"]) if os.environ.get("CC0AC_BOOTLOADER_ROOT") else None
DAYS = 3
DOCKER_LOG = "station.log"      # beside config.ini, in Docker only
DOCKER_LOG_BYTES = 2_000_000


def in_docker() -> bool:
    return os.path.exists("/.dockerenv")


def keep_docker_log(config_dir: Path | None = None) -> None:
    """In Docker the log is the container's output, which the station can't read back: keep
    a copy beside config.ini as well, so a diagnostics file carries it."""
    path = (config_dir or CONFIG_DIR) / DOCKER_LOG
    root = logging.getLogger()
    if any(getattr(h, "baseFilename", None) == str(path) for h in root.handlers):
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    h = logging.handlers.RotatingFileHandler(path, maxBytes=DOCKER_LOG_BYTES, backupCount=1, encoding="utf-8")
    h.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    root.addHandler(h)


WORDS = ("title", "message", "label", "text")   # an alert's words: a Weather Service one names the county


def timing(path: Path) -> str:
    """An alert file (alert-state.json, alerts.json) with its words left out: which rows, when."""
    def strip(o: Any) -> Any:
        if isinstance(o, dict):
            return {k: strip(v) for k, v in o.items() if k not in WORDS}
        if isinstance(o, list):
            return [strip(v) for v in o]
        return o
    try:
        return json.dumps(strip(json.loads(path.read_text())), indent=1) + "\n"
    except (OSError, ValueError):
        return ""


def alert_rules_text(cfg: configparser.ConfigParser) -> str:
    """The [alert_rules] rows as the station reads them, and any it leaves out and why."""
    if not cfg.has_section(alert_rules.SECTION):
        return "No [alert_rules] section: the older [alerts] settings say what to alert on.\n"
    out = [f"{name} = {line}" for name, line in alert_rules._lines(cfg)]
    out += [f"left out: {p}" for p in alert_rules.problems(cfg)]
    return "\n".join(out) + "\n"

_KEYS = re.compile(r"\b((?:PASSKEY|MAC|ID|id|PASSWORD|hub_id|station)=)[^&\s'\"]+")
_IPV4 = re.compile(r"\b\d{1,3}(?:\.\d{1,3}){3}\b")
_APRS_POSITION = re.compile(r"\d{4}\.\d{2}[NS]/\d{5}\.\d{2}[EW]")   # in a CWOP packet: 3230.00N/10815.00W
# Settings whose values are someone's identity or secret, in any section.
SECRET_KEYS = private.PRIVATE_KEYS


def _public(ip: str) -> bool:
    try:
        a = ipaddress.ip_address(ip)
    except ValueError:
        return False
    return not (a.is_private or a.is_loopback or a.is_link_local or a.is_unspecified)


def scrub(text: str, names: Any = ()) -> str:
    """The text with station keys, passwords, MACs, public IP addresses and the
    given sensor names as ****."""
    for name in sorted((n for n in names if n.strip()), key=len, reverse=True):
        text = text.replace(name, "****")
    text = _KEYS.sub(r"\1****", text)
    text = _APRS_POSITION.sub("****", text)
    return _IPV4.sub(lambda m: "****" if _public(m.group(0)) else m.group(0), text)


def _run(cmd: list[str]) -> str:
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
        return (p.stdout + p.stderr).strip()
    except Exception as exc:   # not installed, or not allowed
        return f"({' '.join(cmd)}: {exc})"


def settings(cfg: configparser.ConfigParser) -> str:
    out = []
    for section, keys in (("capture", None), ("console", None), ("hub", ("port", "tls", "relay"))):
        if not cfg.has_section(section):
            continue
        out.append(f"[{section}]")
        for k, v in cfg.items(section, raw=True):
            if keys is None or k in keys:
                out.append(f"{k} = {'****' if k in ('station', 'hub_id') and v else v}")
        out.append("")
    ids = sensor_config.titles(cfg)
    if ids:
        out.append("Sensor IDs (names left out): " + ", ".join(ids))
    return "\n".join(out) + "\n"


def info(cfg: configparser.ConfigParser) -> str:
    rtl = _run(["rtl_433", "-V"])
    return "\n".join([
        f"made: {datetime.now(timezone.utc):%Y-%m-%dT%H:%M:%SZ}",
        f"version: {_tail(HERE / 'VERSION', 1).strip() or '?'}",
        f"commit: {_run(['git', '-C', str(HERE), 'rev-parse', '--short', 'HEAD']) if (HERE / '.git').exists() else 'none'}",
        f"boot loader: {BOOT_ROOT or 'none'}",
        f"python: {sys.version.split()[0]}",
        f"system: {platform.platform()}",
        f"rtl_433: {rtl.splitlines()[0] if rtl else '?'}",
        f"usb: \n{_run(['lsusb'])}",
    ]) + "\n"


def recent_raw(days: int = DAYS) -> Iterator[tuple[str, Path]]:
    """(name in the bundle, path) for each raw log, and each log of what was
    sent (iolog.py), of the last `days` days."""
    since = f"{datetime.now(timezone.utc) - timedelta(days=days):%Y-%m-%d}"
    folders = list(RAW_DIRS) + [f"sent/{d.name}" for d in sorted((CONFIG_DIR / "sent").glob("*")) if d.is_dir()]
    for d in folders:
        for f in sorted((CONFIG_DIR / d).glob("*.log")):
            if f.stem >= since:
                yield f"{d}/{f.name}", f


def _tail(path: Path, lines: int) -> str:
    try:
        return "\n".join(path.read_text(errors="replace").splitlines()[-lines:]) + "\n"
    except OSError:
        return ""


def service_log() -> str:
    """The service's own log: systemd's journal, or the file the boot loader keeps where there
    is none (Windows, macOS). Docker has neither: its log is the container's output."""
    if BOOT_ROOT is not None and (BOOT_ROOT / "station.log").exists():
        return _tail(BOOT_ROOT / "station.log", 3000)
    if in_docker():
        kept = CONFIG_DIR / DOCKER_LOG
        if kept.exists():
            return _tail(kept, 3000)
        return ("No systemd journal here; in Docker the station's log is the container's output:\n"
                "docker compose logs cc0ac-weather\n")
    unit = f"cc0ac-weather@{os.environ.get('USER', '')}" if BOOT_ROOT is None else "cc0ac-weather"
    return _run(["journalctl", "-u", unit, "-n", "3000", "--no-pager"])


def bundle(cfg: configparser.ConfigParser, out_dir: Path | None = None) -> Path:
    out_dir = out_dir or Path.home()
    path = out_dir / f"cc0ac-diagnostics-{datetime.now():%Y%m%d-%H%M}.tar.gz"
    names = [t for sid, t in sensor_config.titles(cfg).items() if t != sid]
    # The station's own name heads every alert, so it's in the email and ntfy logs, and
    # people name a station by its street address (a station's file, 2026-12-09).
    station_name = cfg.get("station", "name", fallback="").strip()
    if len(station_name) >= 4 and station_name not in ("CC0AC Weather", "Weather station"):
        names.append(station_name)
    # Station IDs, keys and the like, wherever they turn up (a CWOP answer names its station).
    # The values themselves, a file: reference followed, so a secret that turns up in a log is caught.
    names += [v.strip() for s in cfg.sections() if s != "sensors"
              for k in cfg.options(s) if private.is_private(s, k)
              for v in (private.get_raw(cfg, s, k),) if len(v.strip()) >= 4]
    # And whatever a .creds file gave, whatever the setting is called.
    names += [v.strip() for s, k in subscriber.FROM_CREDS | source_plugin.FROM_CREDS if cfg.has_option(s, k)
              for v in (cfg.get(s, k, fallback=""),) if len(v.strip()) >= 4]
    parts = {
        "info.txt": info(cfg),
        "settings.txt": settings(cfg),
        "service-log.txt": service_log(),
    }
    if BOOT_ROOT is not None:
        parts["updates.log"] = _tail(BOOT_ROOT / "updates.log", 3000)
        parts["boot-state.json"] = _tail(BOOT_ROOT / "state.json", 200)
        parts["disks.json"] = _tail(BOOT_ROOT / "disks.json", 200)
    parts["backup.json"] = _tail(CONFIG_DIR / "backup.json", 50)
    parts["alert-rules.txt"] = alert_rules_text(cfg)
    parts["alert-state.json"] = timing(CONFIG_DIR / "alert-state.json")
    write_path = Path(cfg.get("device", "write_path", fallback="~/AcuRite")).expanduser()
    parts["alerts.json"] = timing(write_path / "alerts.json")     # the banners on the dashboard now
    try:
        # What the readings decoded to, with the sensors' names left out.
        current = json.loads((write_path / "current.json").read_text())
        parts["current.json"] = json.dumps([{k: v for k, v in e.items() if k != "name"}
                                            for e in current.get("sensors", [])], indent=1)
    except (OSError, ValueError):
        pass
    for name, f in recent_raw():
        parts[name] = f.read_text(errors="replace")
    with tarfile.open(path, "w:gz") as tar:
        for name, text in parts.items():
            data = scrub(text, names).encode()
            member = tarfile.TarInfo(f"cc0ac-diagnostics/{name}")
            member.size, member.mtime = len(data), int(time.time())
            tar.addfile(member, io.BytesIO(data))
    return path
