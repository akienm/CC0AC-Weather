"""The web server: the dashboard's pages and data, /config.cgi, /status, /history.json and the rest."""

from __future__ import annotations

import configparser
import ipaddress
import json
import logging
import re
import sqlite3
import tempfile
import threading
import time
import urllib.parse
import urllib.request
from collections.abc import Callable
from http.server import BaseHTTPRequestHandler
from pathlib import Path
from typing import Any

from cc0ac import alert_rules, alerts, archive, chart_cache, diagnostics, display, hub_point, mcp_server, measured, place, private, publish, release, reports, secure_web, things, units, upkeep, wizard
from cc0ac.config import (
    from_namespace,
    read_config,
    read_text,
    to_namespace,
    CONFIG_MAX_BYTES,
    DEFAULT_TITLE,
    ROOT,
    Query,
    SensorNames,
    check_config,
    database_path,
    load_config,
    page_title,
    restart_soon,
    save_config,
    sensor_map,
    station_version,
    strike_limit,
)
from cc0ac.status import LOG_PATH, log_folder, system_status
from cc0ac.store import noaa_summary, summaries

log = logging.getLogger("acurite")


# manifest.webmanifest and its icons let a browser install the dashboard as a full-screen app.
SHIPPED_PAGES = ("weather.html", "charts.html", "theme.css", "units.js", "render.js", "sky.js",
                 "manifest.webmanifest", "icon-192.png", "icon-512.png")

PAGE_TYPES = {".html": "text/html; charset=utf-8", ".css": "text/css", ".js": "application/javascript",
              ".png": "image/png", ".jpg": "image/jpeg", ".svg": "image/svg+xml",
              ".ico": "image/x-icon", ".webp": "image/webp", ".webmanifest": "application/manifest+json"}

PAGE_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*")

DATA_FILES = {"/current.js": "application/javascript", "/current.json": "application/json",
              "/forecast.js": "application/javascript", "/forecast.json": "application/json",
              "/climate.js": "application/javascript", "/climate.json": "application/json",
              "/air.js": "application/javascript", "/air.json": "application/json",
              "/quakes.js": "application/javascript", "/quakes.json": "application/json",
              "/alerts.js": "application/javascript", "/alerts.json": "application/json",
              "/measured.js": "application/javascript", "/measured.json": "application/json",
              "/history.csv": "text/csv"}

# From outside your network (anything through the router's port forward) only the
# dashboard and the charts are served, with what those two pages load; everything
# else answers 404. Your own network gets every page, the data files and /config.cgi.
OUTSIDE_PATHS = {"/", "/weather.html", "/charts.html", "/theme.css", "/units.js", "/render.js", "/sky.js",
                 "/display.js", "/values.js", "/widget.json",
                 "/current.js", "/forecast.js", "/climate.js", "/air.js", "/quakes.js", "/alerts.js", "/measured.js",
                 "/history.json",
                 "/manifest.webmanifest", "/icon-192.png", "/icon-512.png"}


def _local_client(address: str) -> bool:
    try:
        ip = ipaddress.ip_address(address)
    except ValueError:
        return False
    if ip.version == 6 and ip.ipv4_mapped:
        ip = ip.ipv4_mapped
    return ip.is_loopback or ip.is_private or ip.is_link_local


def _local_host(host: str) -> bool:
    """The address the browser asked for: an address on your network, localhost,
    or a bare or .local machine name. Another site's name pointed at this machine
    (DNS rebinding) is refused."""
    if host.startswith("["):                       # [IPv6]:port
        name = host[1:].split("]", 1)[0]
    else:
        name = host.rsplit(":", 1)[0] if host.count(":") == 1 else host
    name = name.rstrip(".").lower()
    if not name:
        return False
    if name == "localhost" or name.endswith(".local") or "." not in name and ":" not in name:
        return True
    return _local_client(name)


def _find_page(name: str, own_dir: Path | None, page_dir: Path) -> Path | None:
    """The file to serve for /<name>: yours first, then the shipped one."""
    if not PAGE_NAME.fullmatch(name) or Path(name).suffix.lower() not in PAGE_TYPES:
        return None
    if own_dir is not None and (own_dir / name).is_file():
        return own_dir / name
    return page_dir / name if name in SHIPPED_PAGES else None


def _make_web_handler(write_path: Path, db_path: Path | None = None, sensors: SensorNames | None = None,
                      own_dir: Path | None = None, title: str = DEFAULT_TITLE,
                      config_path: Path | None = None, mcp: bool = True,
                      cfg: configparser.ConfigParser | None = None) -> type[BaseHTTPRequestHandler]:
    page_dir = ROOT
    # The charts read the [units] choice from /history.json.
    shown_in = units.chosen(cfg) if cfg is not None else units.SYSTEMS["us"]

    def read_data(name: str) -> dict | None:
        try:
            return json.loads((write_path / name).read_text())
        except (OSError, ValueError):
            return None

    def query(answer: Callable[[Path, dict, dict], dict]) -> Callable[[dict], dict]:
        def run(q: Query) -> dict:
            if db_path is None or not db_path.exists():
                raise ValueError("no readings stored yet")
            return answer(db_path, sensors or {}, q)
        return run

    # [lightning] ignore_beyond_mi leaves far strikes off the lightning chart too.
    beyond = strike_limit(cfg) if cfg is not None else None

    def charts_data(db: Path, names: SensorNames, q: Query) -> dict:
        # One kept copy per period button for every visitor and for publishing (chart_cache.py).
        return chart_cache.history(db, names, q, beyond)

    mcp_server_ = mcp_server.Server(mcp_server.Station(read_data, query(charts_data), query(summaries)),
                                    station_version()) if mcp else None

    class WebHandler(BaseHTTPRequestHandler):
        # A visitor that connects and then says nothing would hold its thread forever.
        timeout = 30
        def log_message(self, fmt: str, *args: Any) -> None:
            pass

        def do_GET(self) -> None:
            url = urllib.parse.urlparse(self.path)
            path = url.path
            if path not in OUTSIDE_PATHS and not _local_client(self.client_address[0]):
                self.send_error(404)
                return
            if path == "/config.cgi":
                self._config_page(dict(urllib.parse.parse_qsl(url.query)))
                return
            if path == "/mcp" and mcp_server_ is not None:
                # No server-sent stream to open: every answer comes back on its POST.
                self.send_response(405)
                self.send_header("Allow", "POST")
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            if path in ("/setup", "/setup.json"):
                self._setup_page(path)
                return
            if path in ("/alerts", "/alert-rules.json"):
                self._alerts_page(path)
                return
            if path == "/hubs.json":
                # The Access hubs on the house network (a few seconds' scan): setup step 1's button.
                if self._config_allowed():
                    pointed = hub_point.pointed_names()
                    hubs = [dict(hub_point.public(h), here=h["server"] in pointed or h["server"] == hub_point.name_for(
                        hub_point.facing(h["ip"]) or "")) for h in hub_point.find()]
                    self._send(json.dumps({"hubs": hubs}).encode(), "application/json")
                return
            if path == "/update.json":
                if self._config_allowed():
                    self._send(json.dumps(release.newest()).encode(), "application/json")
                return
            if path in ("/things", "/things.html"):
                # The editors for source plugins, uploads and sensors (SPEC 5.8): from home only.
                if self._config_allowed():
                    self._send((page_dir / "things.html").read_bytes(), PAGE_TYPES[".html"])
                return
            if path == "/things.json":
                if self._config_allowed():
                    self._things_state(dict(urllib.parse.parse_qsl(url.query)).get("kind", ""))
                return
            if path in ("/earlier", "/earlier.html"):
                # Earlier settings and earlier versions (SPEC 3.13): from home only.
                if self._config_allowed():
                    self._send((page_dir / "earlier.html").read_bytes(), PAGE_TYPES[".html"])
                return
            if path == "/earlier.json":
                if self._config_allowed():
                    self._earlier_state(dict(urllib.parse.parse_qsl(url.query)).get("copy", ""))
                return
            if path in ("/editor", "/editor.html"):
                # The editor (SPEC 3.10): from home only, like the settings it saves.
                if self._config_allowed():
                    self._send((page_dir / "editor.html").read_bytes(), PAGE_TYPES[".html"])
                return
            if path == "/editor.json":
                if self._config_allowed():
                    self._send(json.dumps(display.editing(own_dir, cfg), ensure_ascii=False).encode("utf-8"),
                               "application/json")
                return
            if path in ("/status", "/status.json", "/log", "/diagnostics") and cfg is not None:
                self._status(path, dict(urllib.parse.parse_qsl(url.query)))
                return
            # Not set up yet: a visit from home goes to the setup page first.
            if (path in ("/", "/weather.html") and config_path is not None
                    and _local_host(self.headers.get("Host", "")) and self._unconfigured()):
                self.send_response(302)
                self.send_header("Location", "/setup")
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            if path in ("/noaa", "/noaa.json", "/noaa.txt") and cfg is not None:
                self._noaa(path, dict(urllib.parse.parse_qsl(url.query)))
                return
            if path in ("/report", "/report.json", "/report.html") and cfg is not None:
                self._report(path, dict(urllib.parse.parse_qsl(url.query)))
                return
            if path in ("/history.json", "/summaries.json"):
                self._query(charts_data if path == "/history.json" else summaries,
                            dict(urllib.parse.parse_qsl(url.query)))
                return
            # 1.8: the display map and the values it draws (display.py).
            if path == "/display.js":
                self._send(display.display_js(own_dir, cfg), PAGE_TYPES[".js"])
                return
            if path == "/values.js":
                self._send(display.values_js(write_path, own_dir, cfg), PAGE_TYPES[".js"])
                return
            # The phone's widget: its cells for one sensor (?sensor=<radio id or name>).
            if path == "/widget.json":
                query = dict(urllib.parse.parse_qsl(url.query))
                try:
                    cells = display.widget(write_path, query.get("sensor", ""), own_dir, cfg=cfg)
                except Exception as e:   # the renderer failed: say so, the phone keeps its last copy
                    self._send_json_error(500, f"the station couldn't fill in the widget: {e}")
                    return
                if cells is None:
                    self._send_json_error(404, "that sensor isn't on the station now")
                    return
                self._send(json.dumps(cells, ensure_ascii=False).encode("utf-8"), "application/json")
                return
            if path in DATA_FILES:
                target, ctype = write_path / path.lstrip("/"), DATA_FILES[path]
            else:
                found = _find_page(path.lstrip("/") or "weather.html", own_dir, page_dir)
                if found is None:
                    self.send_error(404)
                    return
                target = found
                ctype = PAGE_TYPES[target.suffix.lower()]
            try:
                body = target.read_bytes()
            except FileNotFoundError:
                self.send_error(404, "No data yet")
                return
            self._send(body, ctype)

        def _config_allowed(self) -> bool:
            if (config_path is not None and _local_client(self.client_address[0])
                    and _local_host(self.headers.get("Host", ""))):
                return True
            self.send_error(404)
            return False

        def _config_page(self, q: Query) -> None:
            if not self._config_allowed():
                return
            assert config_path is not None   # _config_allowed
            if q.get("raw"):
                # The settings as their namespace files hold them, one after another (1.8).
                self._send(to_namespace(read_text(config_path)).encode("utf-8"), "text/plain; charset=utf-8")
            else:
                self._send((page_dir / "config.html").read_bytes(), PAGE_TYPES[".html"])

        def _status(self, path: str, q: Query) -> None:
            if not self._config_allowed():
                return
            assert cfg is not None   # do_GET routes /status here only with a config
            if path == "/status":
                self._send((page_dir / "status.html").read_bytes(), PAGE_TYPES[".html"])
            elif path == "/status.json":
                self._send(json.dumps(system_status(cfg, write_path)).encode(), "application/json")
            elif path == "/diagnostics":
                with tempfile.TemporaryDirectory() as d:
                    # As config.ini says now: the alert rules are read anew every minute, not at start.
                    made = diagnostics.bundle(load_config(config_path) if config_path else cfg, Path(d))
                    body = made.read_bytes()
                self.send_response(200)
                self.send_header("Content-Type", "application/gzip")
                self.send_header("Content-Disposition", f'attachment; filename="{made.name}"')
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
            elif q.get("f") == "service":
                self._send(diagnostics.service_log().encode(), "text/plain; charset=utf-8")
            else:
                m = LOG_PATH.fullmatch(q.get("f", ""))
                folder = log_folder(cfg, m.group(1)) if m else None
                target = folder / m.group(2) if m and folder else None
                if target is None or not target.is_file():
                    self.send_error(404)
                    return
                text = target.read_text(errors="replace")
                find = q.get("find", "")
                if find:
                    text = "".join(line for line in text.splitlines(keepends=True) if find in line)
                self._send(text.encode(), "text/plain; charset=utf-8")

        def _unconfigured(self) -> bool:
            assert config_path is not None   # do_GET checks before asking
            try:
                return wizard.needs_setup(load_config(config_path))
            except SystemExit:
                return False

        def _setup_page(self, path: str) -> None:
            if not self._config_allowed():
                return
            if path == "/setup":
                self._send((page_dir / "setup.html").read_bytes(), PAGE_TYPES[".html"])
                return
            assert config_path is not None   # _config_allowed
            state = wizard.setup_state(load_config(config_path))
            self._send(json.dumps(state).encode(), "application/json")

        def _alerts_page(self, path: str) -> None:
            if not self._config_allowed():
                return
            if path == "/alerts":
                self._send((page_dir / "alerts.html").read_bytes(), PAGE_TYPES[".html"])
                return
            assert config_path is not None   # _config_allowed
            self._send(json.dumps(alert_rules.page_state(load_config(config_path))).encode(), "application/json")

        def _save_alert_rules(self, body: str) -> None:
            """The alerts page's rows -> [alert_rules]. No restart: the check reads
            config.ini afresh each minute."""
            assert config_path is not None   # do_POST checked _config_allowed
            try:
                answers = json.loads(body)
                if not isinstance(answers, dict) or not isinstance(answers.get("rows"), list):
                    raise ValueError("expected {rows: [...]}")
                text = alert_rules.apply_rows(read_text(config_path), answers["rows"])
            except ValueError as e:
                self._answer(400, f"Not saved: {e}")
                return
            problem = check_config(text, config_path)
            if problem:
                self._answer(400, problem)
                return
            try:
                save_config(config_path, text)
            except OSError as e:
                log.error("Saving %s failed: %s", config_path, e)
                self._answer(500, f"Not saved: {e}")
                return
            log.info("alert rules saved from %s", self.client_address[0])
            self._answer(200, "Saved. The next check, within a minute, uses them.")

        def do_POST(self) -> None:
            target = urllib.parse.urlparse(self.path).path
            if target == "/mcp" and mcp_server_ is not None:
                self._mcp()
                return
            if target not in ("/config.cgi", "/setup.cgi", "/update.cgi", "/alerts.cgi", "/dismiss.cgi", "/retry.cgi", "/hub.cgi", "/radio.cgi", "/place.cgi",
                              "/measured.cgi", "/editor.cgi", "/things.cgi", "/earlier.cgi"):
                self.send_error(404)
                return
            if not self._config_allowed():
                return
            # Only the page's own script sends this header; a form on another
            # site can't, so it can't save over your config from your browser.
            if self.headers.get("X-CC0AC-Config") != "save":
                self.send_error(403)
                return
            if target == "/dismiss.cgi":
                length = int(self.headers.get("Content-Length") or 0)
                alert_id = self.rfile.read(length).decode("utf-8", "replace").strip() if 0 < length <= 1000 else ""
                if not alert_id or cfg is None:
                    self._answer(400, "Nothing to cancel.")
                    return
                alerts.dismiss(cfg, alert_id)
                self._answer(200, "Cancelled.")
                return
            if target == "/retry.cgi":      # a System advisory's Try now
                length = int(self.headers.get("Content-Length") or 0)
                what = self.rfile.read(length).decode("utf-8", "replace").strip() if 0 < length <= 100 else ""
                if what not in upkeep.RETRY.values() or config_path is None:
                    self._answer(400, "Nothing to try again.")
                    return
                if not upkeep.retry(what, config_path):
                    self._answer(409, "Already trying.")
                    return
                log.info("%s tried again from %s", what, self.client_address[0])
                self._answer(202, "Trying now. The advisory goes once it works.")
                return
            if target == "/hub.cgi":
                self._point_hub()
                return
            if target == "/measured.cgi":
                self._measured()
                return
            if target == "/things.cgi":
                self._save_thing()
                return
            if target == "/earlier.cgi":
                self._load_earlier()
                return
            if target == "/place.cgi":
                self._look_up_place()
                return
            if target == "/radio.cgi":
                if not wizard.radio_can_install():
                    self._answer(409, "The station installs the radio software itself only on a Raspberry Pi "
                                      "or Debian computer it was installed on with the boot loader.")
                    return
                try:
                    release.ask("radio")
                except OSError as e:
                    self._answer(500, f"Couldn't ask for the radio software: {e}")
                    return
                self._answer(200, "Installing the radio software: a minute or two.")
                return
            if target == "/update.cgi":
                if not release.boot_loader_running():
                    self._answer(409, "This copy wasn't installed with the boot loader, so it can't update itself; "
                                      "see UPDATES.md, \"The boot loader\".")
                    return
                try:
                    release.ask()
                except OSError as e:
                    self._answer(500, f"Couldn't ask for the update: {e}")
                    return
                self._answer(200, "Updating. It downloads, restarts and checks itself, which takes a few minutes; "
                                  "if the new version doesn't work, it goes back by itself.")
                return
            length = int(self.headers.get("Content-Length") or 0)
            if not 0 < length <= CONFIG_MAX_BYTES:
                self._answer(400, "Not saved: empty, or too big for a config file.")
                return
            assert config_path is not None   # _config_allowed
            try:
                text = self.rfile.read(length).decode("utf-8")
            except UnicodeDecodeError:
                self._answer(400, "Not saved: the text isn't UTF-8.")
                return
            if target == "/alerts.cgi":
                self._save_alert_rules(text)
                return
            if target == "/setup.cgi":
                answered = self._setup_answers(text)
                if answered is None:
                    return
                text = answered
            elif target == "/editor.cgi":
                # {"units": {element: {property: value, or null for as it came}}}: one save, one restart.
                try:
                    ask = json.loads(text)
                    if not isinstance(ask, dict) or not isinstance(ask.get("units"), dict) or not ask["units"]:
                        raise ValueError("expected {\"units\": {element: {property: value}}}")
                    shipped = display.load(own_dir)
                    own = display.editing(cfg=load_config(config_path))["own"]
                    text = wizard.elements_values(read_text(config_path), ask["units"], shipped["units"], own,
                                                  files=shipped["files"])
                except (ValueError, TypeError, OSError, configparser.Error) as e:
                    self._answer(400, f"Not saved: {e}")
                    return
            elif target == "/config.cgi":
                try:
                    text = from_namespace(text)
                except ValueError as e:
                    self._answer(400, f"Not saved: {e}")
                    return
            own_files = {}
            if target == "/setup.cgi":
                # A setting with its own file from /things is saved there (SPEC 3.11 step 4).
                try:
                    text, own_files = things.own_files_take(config_path.parent, read_text(config_path), text)
                except (ValueError, OSError, configparser.Error) as e:
                    self._answer(400, f"Not saved: {e}")
                    return
            problem = check_config(text, config_path)
            if problem:
                self._answer(400, problem)
                return
            try:
                things.write_own_files(own_files)
                if target == "/setup.cgi":
                    # What the page saves that is private goes to secrets.env; config.ini keeps a reference.
                    text = private.move_private(text, config_path)
                save_config(config_path, text)
            except OSError as e:
                log.error("Saving %s failed: %s", config_path, e)
                self._answer(500, f"Not saved: {e}")
                return
            log.info("Settings saved from %s; restarting", self.client_address[0])
            # The restart is set going before the answer, never after: it waits its second
            # either way, and a caller that has its answer has the whole of what it asked
            # for. Answered first, a test's stand-in for restart_soon could already be gone,
            # and the real one ended the test run in the middle, with exit code 0.
            alerts.mark_restart()
            restart_soon()
            self._answer(200, "Saved; restarting.")

        def _things_state(self, kind: str) -> None:
            """A kind's things for its editor, as the station would read them now. A credential's
            value is never in it, only whether one is set."""
            assert config_path is not None
            try:
                now = read_config(config_path)
                state = things.sensors(now) if kind == "source" else {"things": things.pagelets(now, kind)}
                if kind == "source_plugin":
                    state["own"] = things.instances(now)        # your own sources (SPEC 3.11)
            except ValueError as e:
                self._answer(400, str(e))
                return
            self._send(json.dumps(state, ensure_ascii=False).encode("utf-8"), "application/json")

        def _earlier_state(self, copy: str) -> None:
            """The settings files and their copies, and the versions that can be loaded; with
            ?copy=, what loading that copy would change."""
            assert config_path is not None
            try:
                if copy:
                    state = {"copy": copy, "difference": archive.difference(config_path.parent, copy)}
                else:
                    state = {"files": archive.listing(config_path.parent),
                             "keep_days": archive.days(cfg) if cfg is not None else archive.DEFAULT_DAYS,
                             "software": release.earlier()}
            except (ValueError, LookupError, OSError) as e:
                self._answer(400, str(e))
                return
            self._send(json.dumps(state, ensure_ascii=False).encode("utf-8"), "application/json")

        def _load_earlier(self) -> None:
            """{copy}: that copy becomes the active settings file, the active one kept with the
            time, then a restart. {version}: the boot loader is asked to load that version."""
            assert config_path is not None
            length = int(self.headers.get("Content-Length") or 0)
            try:
                ask = json.loads(self.rfile.read(length).decode("utf-8")) if 0 < length <= 1000 else None
                if not isinstance(ask, dict):
                    raise ValueError("expected {copy} or {version}")
                if ask.get("version"):
                    said = release.load(str(ask["version"]))
                    log.info("Version %s asked for from %s", ask["version"], self.client_address[0])
                    self._answer(202, said)
                    return
                name = archive.restore(config_path.parent, str(ask.get("copy") or ""),
                                       check=lambda: read_config(config_path))
            except (ValueError, LookupError, UnicodeDecodeError) as e:
                self._answer(400, f"Not loaded: {e}")
                return
            except OSError as e:
                log.error("Loading an earlier copy failed: %s", e)
                self._answer(500, f"Not loaded: {e}")
                return
            log.info("%s loaded as the active %s from %s; restarting", ask["copy"], name, self.client_address[0])
            alerts.mark_restart()
            restart_soon()
            self._answer(200, f"{ask['copy']} is now the active {name}; the one it replaced is kept. Restarting.")

        def _save_thing(self) -> None:
            """{kind, name, values, creds}: one thing's own files, then a restart. A save the
            station would leave out is refused, and nothing is written."""
            assert config_path is not None
            length = int(self.headers.get("Content-Length") or 0)
            if not 0 < length <= CONFIG_MAX_BYTES:
                self._answer(400, "Not saved: empty, or too big.")
                return
            said = ""
            try:
                ask = json.loads(self.rfile.read(length).decode("utf-8"))
                if not isinstance(ask, dict):
                    raise ValueError("expected {kind, name, values}")
                read_config(config_path)                    # the station's files lists, as they stand
                if ask.get("kind") == "source_plugin" and ask.get("instance") is not None:
                    if ask.get("remove"):
                        gone = things.remove_instance(config_path.parent, write_path, ask["instance"])
                        saved = ", ".join(gone)
                        said = f"{ask['instance']} taken away ({saved}); its name is retired"
                    else:
                        saved = things.save_instance(config_path.parent, write_path, ask["instance"], ask.get("values"),
                                                     ask.get("creds"), new=bool(ask.get("new")))
                elif ask.get("kind") == "source":
                    saved = things.save_sensor(config_path.parent, ask.get("name"), ask.get("values"))
                else:
                    saved = things.save_pagelet(config_path.parent, ask.get("kind"), ask.get("name"),
                                                ask.get("values"), ask.get("creds"))
            except (ValueError, LookupError, UnicodeDecodeError) as e:
                self._answer(400, f"Not saved: {e}")
                return
            except OSError as e:
                log.error("Saving a thing failed: %s", e)
                self._answer(500, f"Not saved: {e}")
                return
            log.info("%s saved from %s; restarting", saved, self.client_address[0])
            alerts.mark_restart()
            restart_soon()
            self._answer(200, f"{said or f'Saved into {saved}'}; restarting.")

        def _measured(self) -> None:
            """Something you measured, from the dashboard: {kind, value_in, time, note} adds it,
            {"remove": id} takes one back. measured.js is written again either way."""
            if db_path is None or not db_path.exists():
                self._answer(409, "This station has no readings kept yet, so it has nowhere to keep this.")
                return
            length = int(self.headers.get("Content-Length") or 0)
            now = time.time()
            try:
                ask = json.loads(self.rfile.read(length)) if 0 < length <= 2000 else None
                con = sqlite3.connect(db_path, timeout=30)
                try:
                    if isinstance(ask, dict) and "remove" in ask:
                        done = measured.remove(con, int(ask["remove"]))
                        said = "Taken back." if done else "Already gone."
                    else:
                        row = measured.check(ask, now)
                        measured.add(con, row, now)
                        said = "Kept."
                finally:
                    con.close()
                measured.write(write_path, db_path, now)
            except (ValueError, TypeError) as e:
                self._answer(400, f"Not kept: {e}")
                return
            except (OSError, sqlite3.Error) as e:
                log.error("Keeping a measurement failed: %s", e)
                self._answer(500, f"Not kept: {e}")
                return
            log.info("measurement from %s: %s", self.client_address[0], said)
            self._answer(200, said)

        def _point_hub(self) -> None:
            """Point a hub on the house network at this station ("here") or back at AcuRite
            ("back"): {"ip": "...", "to": "here"|"back"} -> {"ok": ..., "why"|"hub": ...}."""
            length = int(self.headers.get("Content-Length") or 0)
            try:
                ask = json.loads(self.rfile.read(length)) if 0 < length <= 1000 else {}
                ip = str(ipaddress.ip_address(ask.get("ip", "")))
            except (ValueError, AttributeError):
                self._answer(400, "Which hub? Press Find first.")
                return
            if not ipaddress.ip_address(ip).is_private or ask.get("to") not in ("here", "back"):
                self._answer(400, "Only a hub on the house network, pointed here or back.")
                return
            log.info("hub pointing: %s asked to point %s %s", self.client_address[0], ip, ask["to"])
            done = hub_point.point_here(ip) if ask["to"] == "here" else hub_point.point_back(ip)
            self._send(json.dumps(done).encode(), "application/json")

        def _look_up_place(self) -> None:
            """Where the station is, from {"postal": "..."} or {"address": "..."} ->
            {"places": [{label, latitude, longitude, elevation_ft, timezone}, ...]}, and for an
            address {"stamp": ...} to save in its place; {"same": true} for the address
            already looked up, which isn't sent anywhere again."""
            length = int(self.headers.get("Content-Length") or 0)
            try:
                ask = json.loads(self.rfile.read(length)) if 0 < length <= 1000 else {}
                postal, address = str(ask.get("postal") or ""), str(ask.get("address") or "")
            except (ValueError, AttributeError):
                self._answer(400, "Type a ZIP or postal code, or an address.")
                return
            try:
                if address.strip():
                    assert config_path is not None   # _config_allowed
                    cfg = load_config(config_path)
                    if place.same_address(address, cfg.get("station", "address_lookup", fallback="")):
                        self._send(json.dumps({"same": True}).encode(), "application/json")
                        return
                    found = {"places": place.by_address(address), "stamp": place.stamp(address)}
                elif postal.strip():
                    found = {"places": place.by_postal(postal)}
                else:
                    raise ValueError("Type a ZIP or postal code, or an address.")
            except ValueError as e:
                self._answer(400, str(e))
                return
            except OSError as e:
                self._answer(502, f"Couldn't look it up just now ({e}); try again in a minute.")
                return
            self._send(json.dumps(found).encode(), "application/json")

        def _place_buttons(self, text: str) -> str:
            """The dashboard's buttons for the station's place, where they're still ours to set."""
            assert config_path is not None
            before, after = read_config(config_path), private.parser(config_path)
            after.read_string(text)
            values = place.buttons_after(before, after)
            return wizard.set_values(text, "buttons", values) if values else text

        def _setup_answers(self, body: str) -> str | None:
            """The setup page's answers as the new config.ini text; or None,
            the reply already sent (a test message, or a refusal)."""
            assert config_path is not None   # do_POST checked _config_allowed
            try:
                answers = json.loads(body)
                if not isinstance(answers, dict):
                    raise ValueError("expected an object")
                text = wizard.apply_setup(read_text(config_path), answers, wizard.sensor_keys(load_config(config_path)))
                text = self._place_buttons(text)
            except (ValueError, TypeError, KeyError, OSError) as e:
                self._answer(400, f"Not saved: {e}")
                return None
            if answers.get("test_alert"):
                cfg = private.parser(config_path)
                cfg.read_string(text)
                problems = alerts.send(cfg, f"{page_title(cfg)}: test", "A test message from the weather station's setup page.")
                if not cfg.get("alerts", "ntfy_topic", fallback="").strip() and not cfg.get("alerts", "email_to", fallback="").strip():
                    problems.append("no ntfy topic or email address to send to")
                self._answer(200 if not problems else 502, "Sent." if not problems else "Not sent: " + "; ".join(problems))
                return None
            if answers.get("backup_now"):
                # To the place on the page, of the settings as saved now.
                cfg = private.parser(config_path)
                cfg.read_string(text)
                result = upkeep.backup(cfg, config_path)
                if result["ok"] is not None:
                    upkeep.write_record(result)
                self._answer(200 if result["ok"] else 502,
                             f"Backed up: {result['file']}" + (" (plain FTP, not encrypted)." if result.get("unencrypted") else ".") if result["ok"] else f"Not backed up: {result['problem']}")
                return None
            if answers.get("publish_now"):
                # Once, as the page now says, whether or not the timer is on: blank place, composed only.
                cfg = private.parser(config_path)
                cfg.read_string(text)
                s = publish.settings(cfg) or {"pages": cfg.get("publish", "pages", fallback="dashboard").strip().lower()
                                              or "dashboard", "path": cfg.get("publish", "path", fallback="").strip()}
                try:
                    files = publish.compose(cfg, write_path, write_path / "published",
                                            s["pages"] if s["pages"] in publish.PAGES else "dashboard", own_dir)
                    if not s["path"]:
                        self._answer(200, f"Composed {len(files)} files into {write_path / 'published'}; nowhere to send them.")
                        return None
                    dest, count = publish.send_changed(cfg, write_path, s["path"], files)
                except Exception as e:
                    self._answer(502, f"Not published: {e}")
                    return None
                self._answer(200, f"Sent {count} changed file{'' if count == 1 else 's'} of {len(files)} to {s['path']}"
                             + (" (plain FTP, not encrypted)." if getattr(dest, "encrypted", None) is False else "."))
                return None
            return text

        def _mcp(self) -> None:
            """/mcp (mcp_server.py): your own network only; a page from another
            site, which a browser marks with its Origin, is refused."""
            origin = self.headers.get("Origin")
            if not _local_client(self.client_address[0]) or (
                    origin and not _local_host(urllib.parse.urlparse(origin).netloc)):
                self.send_error(403 if origin else 404)
                return
            length = int(self.headers.get("Content-Length") or 0)
            if not 0 < length <= CONFIG_MAX_BYTES:
                self.send_error(400, "Empty or too big")
                return
            assert mcp_server_ is not None   # do_POST routes /mcp here only when it is on
            code, reply = mcp_server_.handle(self.rfile.read(length))
            if reply is None:
                self.send_response(code)
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            body = json.dumps(reply, separators=(",", ":")).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-cache")
            self.end_headers()
            self.wfile.write(body)

        def _answer(self, code: int, message: str) -> None:
            body = message.encode()
            self.send_response(code)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _query(self, answer: Any, q: Query) -> None:
            if db_path is None or not db_path.exists():
                self.send_error(404, "No database yet")
                return
            try:
                data = {"title": title, "units": shown_in, **answer(db_path, sensors or {}, q)}
            except ValueError as e:
                self.send_error(400, str(e))
                return
            except sqlite3.Error as e:
                log.error("%s query failed: %s", answer.__name__, e)
                self.send_error(500, "Database error")
                return
            self._send(json.dumps(data, separators=(",", ":")).encode(), "application/json")

        def _noaa(self, path: str, q: Query) -> None:
            if path == "/noaa":
                self._send((page_dir / "noaa.html").read_bytes(), PAGE_TYPES[".html"])
                return
            if db_path is None or not db_path.exists():
                self.send_error(404, "No database yet")
                return
            assert cfg is not None   # do_GET routes /noaa here only with a config
            try:
                got = noaa_summary(cfg, db_path, sensors or {}, q)
            except ValueError as e:
                self.send_error(400, str(e))
                return
            except sqlite3.Error as e:
                log.error("NOAA summary failed: %s", e)
                self.send_error(500, "Database error")
                return
            if path == "/noaa.json":
                self._send(json.dumps(got).encode(), "application/json")
                return
            body = got["text"].encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.send_header("Content-Disposition", f'inline; filename="NOAA-{got["period"]}.txt"')
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _report(self, path: str, q: Query) -> None:
            if db_path is None or not db_path.exists():
                self.send_error(404, "No database yet")
                return
            assert cfg is not None   # do_GET routes /report here only with a config
            try:
                got = reports.report(cfg, db_path, sensors or {}, write_path, q)
            except ValueError as e:
                self.send_error(400, str(e))
                return
            except sqlite3.Error as e:
                log.error("Report failed: %s", e)
                self.send_error(500, "Database error")
                return
            if path == "/report.json":
                self._send(json.dumps(got).encode(), "application/json")
            elif path == "/report.html":
                self._send(got["html"].encode(), PAGE_TYPES[".html"])
            else:
                self._send(got["text"].encode(), "text/plain; charset=utf-8")

        def _send_json_error(self, code: int, message: str) -> None:
            body = json.dumps({"error": message}).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-cache")
            self.end_headers()
            self.wfile.write(body)

        def _send(self, body: bytes, ctype: str) -> None:
            self.send_response(200)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-cache")
            self.end_headers()
            self.wfile.write(body)

    return WebHandler


def run_web_server(cfg: configparser.ConfigParser, write_path: Path, config_path: Path | None = None) -> None:
    # One or more ports, comma-separated: e.g. "12345, 80" when a router can only
    # forward 80 to 80 but the inside address should stay easy to remember.
    ports = [int(p) for p in cfg.get("web", "port", fallback="12345").split(",") if p.strip()]
    own = cfg.get("web", "pages", fallback="").strip()
    own_dir = Path(own).expanduser() if own else None
    if own_dir is not None and not own_dir.is_dir():
        log.warning("[web] pages folder %s not found; serving the shipped pages only", own_dir)
    handler = _make_web_handler(write_path, database_path(cfg), sensor_map(cfg), own_dir, page_title(cfg), config_path,
                                cfg.getboolean("web", "mcp", fallback=True), cfg)
    chart_cache.keep_stats_in(write_path / "chart-stats.json")   # how the charts are used, for the Status page
    try:     # the page's copy of what you measured, fresh at each start (and the table made)
        measured.write(write_path, database_path(cfg))
    except Exception as exc:
        log.warning("measured.js not written: %s", exc)
    # [publish]: the pages composed on a timer and sent to a web server (publish.py); off by default.
    threading.Thread(target=publish.run, args=(cfg, write_path, own_dir if own_dir and own_dir.is_dir() else None),
                     daemon=True, name="publish").start()
    servers = [secure_web.WebServer(("", port), handler) for port in ports]
    cert = secure_web.certificate(cfg)
    for server in servers:
        server.certificate = cert       # https on the same port(s) as http (secure_web.py)
    for port, server in zip(ports[1:], servers[1:]):
        threading.Thread(target=server.serve_forever, daemon=True).start()
    log.info("Web server on port(s) %s%s", ", ".join(map(str, ports)), ", http and https" if cert else "")
    servers[0].serve_forever()
