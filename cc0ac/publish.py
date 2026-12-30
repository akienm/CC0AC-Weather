"""Publishing: the dashboard, the charts or both, composed as plain files every so often and
sent to a web server of your own (or a folder one serves), so the station can be seen from
anywhere without opening your network to the internet.

[publish]
regen = yes            compose the pages on a timer (default no: never)
pages = dashboard      dashboard, charts or both
every = 60             seconds between compositions (at least FLOOR_S)
path  = ftp://me@example.com/public_html/weather    where to send them; blank: composed, never sent
user / password / key_file    as [backup]'s (upkeep.destination)

What is composed is only what the station already shows outsiders (web.OUTSIDE_PATHS): the
pages, their data files, and for the charts one history-<period>.json per button, since a
plain web server can't answer /history.json's questions, and one widget-<sensor>.json per
sensor for the phone's widget, as it can't answer /widget.json's either. The charts' Range button needs those
questions, so a published copy leaves it out. The charts' answers are the ones the web server
keeps for its own visitors (chart_cache.py), made again only past their pace, so a history file
changes, and goes out, at most once per pace. The composition lands in <write_path>/published,
and only the files that changed since the last sending go out, in one login.
"""

from __future__ import annotations

import configparser
import hashlib
import json
import logging
import re
import shutil
import time
from pathlib import Path
from typing import Any

from cc0ac import chart_cache, display, iolog, names, units, upkeep
from cc0ac.config import ROOT, database_path, layout, page_title, sensor_map, strike_limit

log = logging.getLogger(__name__)

PAGES = ("dashboard", "charts", "both")
EVERY_S = 60
FLOOR_S = 10
# The charts' period buttons a published copy answers (charts.html's hashPeriod); not Range.
CHART_PERIODS = ("today", "24h", "week", "month", "year", "all")
DASHBOARD_DATA = ("current.js", "forecast.js", "climate.js", "air.js", "quakes.js", "alerts.js", "measured.js")
ASSETS = ("theme.css", "units.js", "render.js", "sky.js", "manifest.webmanifest", "icon-192.png", "icon-512.png")


def widget_file(sensor_id: str) -> str:
    """widget-<radio id>.json, the published widget for one sensor. Anything but letters,
    digits, '-', '_' and '.' becomes '_' (the app's Station.widgetFile does the same)."""
    return "widget-" + re.sub(r"[^A-Za-z0-9_.-]", "_", sensor_id) + ".json"


def settings(cfg: configparser.ConfigParser) -> dict | None:
    """{"pages", "every", "path"} from [publish], or None when regen is off (the default)."""
    if not cfg.getboolean("publish", "regen", fallback=False):
        return None
    pages = cfg.get("publish", "pages", fallback="dashboard").strip().lower() or "dashboard"
    if pages not in PAGES:
        log.warning("[publish] pages = %s isn't dashboard, charts or both; publishing the dashboard", pages)
        pages = "dashboard"
    text = cfg.get("publish", "every", fallback="").strip()
    try:
        every = float(text) if text else EVERY_S
    except ValueError:
        log.warning("[publish] every = %s isn't a number of seconds; every %d", text, EVERY_S)
        every = EVERY_S
    if every < FLOOR_S:
        log.warning("[publish] every = %s is too often; every %d seconds", text, FLOOR_S)
        every = FLOOR_S
    return {"pages": pages, "every": every, "path": cfg.get("publish", "path", fallback="").strip()}


def _page(name: str, own_dir: Path | None) -> Path:
    """Yours first ([web] pages), then the shipped one, as the web server serves it."""
    if own_dir is not None and (own_dir / name).is_file():
        return own_dir / name
    return ROOT / name


def _stamped(html: str, mark: dict) -> str:
    """The page with window.CC0AC_PUBLISHED set first thing in its <head>: the pages read it
    to fetch history-<period>.json and to leave out what a published copy can't do."""
    tag = f"<head>\n<script>window.CC0AC_PUBLISHED = {json.dumps(mark, separators=(',', ':'))};</script>"
    return html.replace("<head>", tag, 1)


def _write(path: Path, data: bytes) -> None:
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_bytes(data)
    tmp.replace(path)


def compose(cfg: configparser.ConfigParser, write_path: Path, out: Path, pages: str,
            own_dir: Path | None = None) -> list[Path]:
    """Write the published copy into out; returns its files. The charts' history files are the
    web server's kept answers (chart_cache). Old files not composed this time are removed (a gone alerts.js clears the banners)."""
    out.mkdir(parents=True, exist_ok=True)
    dashboard, charts = pages in ("dashboard", "both"), pages in ("charts", "both")
    # Nothing in it changes between compositions, so the pages are sent again only when they do.
    # "every": the page's ages go red only past it (weather.html STALE_MINUTES), as the copy is that old by design.
    mark = {"dashboard": dashboard, "charts": charts, "periods": list(CHART_PERIODS) if charts else [],
            "every": (settings(cfg) or {}).get("every", EVERY_S)}
    made: list[Path] = []
    for name in ASSETS:
        src = _page(name, own_dir)
        if src.is_file():
            _write(out / name, src.read_bytes())
            made.append(out / name)
    if dashboard:
        html = _stamped(_page("weather.html", own_dir).read_text(encoding="utf-8"), mark).encode()
        for name in ("weather.html", "index.html"):
            _write(out / name, html)
            made.append(out / name)
        for name in DASHBOARD_DATA:
            if (write_path / name).is_file():
                _write(out / name, (write_path / name).read_bytes())
                made.append(out / name)
        # 1.8: the display map and the named values the page draws its panes from.
        for name, data in (("display.js", display.display_js(own_dir)), ("values.js", display.values_js(write_path, own_dir))):
            _write(out / name, data)
            made.append(out / name)
        # 1.8.4: the phone's widget, filled in for each sensor. A plain web server can't answer
        # /widget.json?sensor=, so each sensor gets its own file, the name the app 3.4 asks for.
        for sensor_id in names.Keys(write_path / "names.json").sensors:
            try:
                cells = display.widget(write_path, sensor_id, own_dir)
            except Exception as e:   # noqa: BLE001 — the rest of the copy still goes out
                log.warning("Couldn't fill in the widget for sensor %s: %s", sensor_id, e)
                continue
            if cells is not None:
                target = out / widget_file(sensor_id)
                _write(target, json.dumps(cells, separators=(",", ":")).encode())
                made.append(target)
    if charts:
        html = _stamped(_page("charts.html", own_dir).read_text(encoding="utf-8"), mark).encode()
        _write(out / "charts.html", html)
        made.append(out / "charts.html")
        if not dashboard:
            _write(out / "index.html", html)
            made.append(out / "index.html")
        db = database_path(cfg)
        if db.exists():
            labels, beyond = sensor_map(cfg), strike_limit(cfg)
            head = {"title": page_title(cfg), "units": units.chosen(cfg), "layout": layout(cfg)}
            for period in CHART_PERIODS:
                target = out / f"history-{period}.json"
                data = {**head, **chart_cache.history(db, labels, {"period": period}, beyond)}
                _write(target, json.dumps(data, separators=(",", ":")).encode())
                made.append(target)
    for old in out.iterdir():
        if old not in made:
            old.unlink(missing_ok=True)
    return made


SENT_FILE = "published-sent.json"   # <write_path>/: what is at the far end, so a restart sends only changes
FULL_EVERY_S = 24 * 3600             # everything once a day all the same: a file lost at the far end comes back


def sent_record(write_path: Path, to: str, now: float | None = None) -> dict[str, str]:
    """What was sent to `to` last, {name: sha256}; empty for another place, or once a day."""
    now = time.time() if now is None else now
    try:
        r = json.loads((write_path / SENT_FILE).read_text())
        if r.get("to") == to and now - float(r.get("full_at") or 0) < FULL_EVERY_S:
            return dict(r.get("files") or {})
    except (OSError, ValueError, AttributeError, TypeError):
        pass
    return {}


def keep_sent(write_path: Path, to: str, files: dict[str, str], was: dict[str, str], now: float | None = None) -> None:
    """Keep what is at the far end now; `was` empty means this was a full send."""
    now = time.time() if now is None else now
    full_at = now
    if was:
        try:
            full_at = float(json.loads((write_path / SENT_FILE).read_text()).get("full_at") or now)
        except (OSError, ValueError, AttributeError, TypeError):
            pass
    try:
        _write(write_path / SENT_FILE, json.dumps({"to": to, "full_at": full_at, "files": files}).encode())
    except OSError:
        pass   # then the next restart sends everything once: no harm


def forget_sent(write_path: Path) -> None:
    (write_path / SENT_FILE).unlink(missing_ok=True)


def send_changed(cfg: configparser.ConfigParser, write_path: Path, to: str, files: list[Path],
                 dest: Any = None) -> tuple[Any, int]:
    """Send what changed since the last send to `to` (the timer's or "Send now"'s), and keep
    the record; on failure forget it, as what arrived is unknown. Returns (dest, files sent)."""
    try:
        dest = dest or upkeep.destination(cfg, "publish")
        was = sent_record(write_path, to)
        now, count = send(dest, files, was)
    except Exception as exc:
        forget_sent(write_path)
        iolog.report("publish", False, str(exc) or type(exc).__name__)
        raise
    keep_sent(write_path, to, now, was)
    iolog.report("publish", True, f"{count} of {len(files)} files changed, sent to {to}")
    return dest, count


def send(dest: Any, files: list[Path], sent: dict[str, str]) -> tuple[dict[str, str], int]:
    """Send the files whose contents differ from what was sent last (sent: {name: sha256}),
    and delete at the far end what was sent before and isn't composed now. Returns the new
    record and how many files went."""
    now = {f.name: hashlib.sha256(f.read_bytes()).hexdigest() for f in files}
    changed = [f for f in files if sent.get(f.name) != now[f.name]]
    if changed:
        # index.html last: a visitor arriving mid-sending gets the old page with old data,
        # or the new page with new data, but data first means the new page never waits on it.
        changed.sort(key=lambda f: (f.suffix == ".html", f.name))
        dest.put_all(changed)
    for gone in set(sent) - set(now):
        try:
            dest.delete(gone)
        except Exception as exc:   # already gone, or a server that won't: not worth failing for
            log.info("published %s not deleted: %s", gone, exc)
    return now, len(changed)


def run(cfg: configparser.ConfigParser, write_path: Path, own_dir: Path | None = None) -> None:
    """The timer: compose, send, wait the rest of `every`, forever. Off, it clears its record."""
    s = settings(cfg)
    record = upkeep.publish_record_path()
    if s is None:
        record.unlink(missing_ok=True)
        return
    out = write_path / "published"
    log.info("Publishing the %s every %g seconds%s", "dashboard and charts" if s["pages"] == "both" else s["pages"],
             s["every"], f" to {s['path']}" if s["path"] else f" into {out} (no [publish] path: not sent)")
    failures, said, slow = 0, "", False
    dest = None
    while True:
        began = time.monotonic()
        try:
            files = compose(cfg, write_path, out, s["pages"], own_dir)
            took = time.monotonic() - began
            if s["path"]:
                dest, count = send_changed(cfg, write_path, s["path"], files, dest)
                result = {"ok": True, "to": s["path"], "at": time.time(), "files": count,
                          "compose_s": round(took, 2), "unencrypted": getattr(dest, "encrypted", None) is False}
                if said:
                    log.info("Publishing to %s works again", s["path"])
                failures, said = 0, ""
                upkeep._write_json(record, result)
            if took > s["every"] and not slow:
                log.warning("Composing the pages took %.1f s, longer than every %g s; [publish] every could be longer",
                            took, s["every"])
                slow = True
        except Exception as exc:
            failures += 1
            problem = str(exc) or type(exc).__name__
            if problem != said:
                log.warning("Publishing to %s failed: %s", s["path"] or out, problem)
                said = problem
            dest = None          # log in afresh next time (send_changed forgot what was sent)
            upkeep._write_json(record, {"ok": False, "to": s["path"] or str(out), "at": time.time(),
                                        "problem": problem, "failures": failures})
        time.sleep(max(1.0, s["every"] - (time.monotonic() - began)))
