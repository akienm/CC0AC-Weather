"""
An address the owner names, asked on a clock: a source plugin of many instances (SPEC 3.11).

Each `[source.<name>]` with a `url` (in source.ini or config.ini), or each
`<name>.source_plugin.ini` saying `plugin = url`, is one instance, and it carries one
sensor, `<name>`: whatever the address answers is a source. A round emits one document
reading of that sensor; the database subscriber keeps it as `<name>.json`, served as
`database.<name>.*` (documents.py). This file stores nothing.

    [source.river]
    url = https://waterservices.usgs.gov/nwis/iv/?format=json&sites=09430500
    every = 15m          ; never faster than every minute
    parser = json        ; the one parser there is, for now

A service that wants a key: put `{key}` in the address where it goes, and the key in
`<name>.source_plugin.creds` (`key = ...`). The key is never in a saddlebag, a log,
wiring.json or the page; only the address's host is.

A round that fails still emits its reading, with nothing in it and the error in its
saddlebag; the last good answer stays on the page.
"""

from __future__ import annotations

import configparser
import logging
import threading
import time
import urllib.parse
from datetime import datetime, timezone
from typing import Any, Callable

from cc0ac import catalog, iolog
from cc0ac.plugins import Setting
from cc0ac.source_plugins import Emit, Reading, saddlebag

log = logging.getLogger("acurite")

NAME = "url"
MANY = True            # one instance for each source it carries (plugins.overlay)
SETTINGS = (Setting("url", "Address ({key} where the key goes)"), Setting("every", "How often"),
            Setting("parser", "What it answers in (json)"), Setting("key", "Key", secret=True))
SADDLEBAG = ("asked", "bytes", "error")
DEFAULT_CONTACT = "github.com/akienm/CC0AC-Weather"

# Names a source can't take (sensors' keys, retired ones, the roots): the station sets it at start.
TAKEN: set[str] = set()


def section_for(name: str) -> str:
    """The settings section one instance reads."""
    return f"source.{name}"


def instances(cfg: configparser.ConfigParser) -> tuple[dict[str, dict], list[str]]:
    """Every instance (the owner's fetched sources, catalog.own) and what's wrong with any left out."""
    return catalog.own(cfg, TAKEN)


def enabled(cfg: configparser.ConfigParser) -> bool:
    return any(spec["enabled"] for spec in instances(cfg)[0].values())


def address(cfg: configparser.ConfigParser, name: str, url: str) -> str:
    """The address with its key put in where it says {key}."""
    if "{key}" not in url:
        return url
    key = cfg.get(section_for(name), "key", fallback="").strip()
    if not key:
        raise ValueError(f"its address has {{key}} but {name}.source_plugin.creds has no key")
    return url.replace("{key}", urllib.parse.quote(key, safe=""))


def round_reading(name: str, host: str, url: str, contact: str, now: float,
                  get: Callable[[str, str], Any] = catalog.fetch_json) -> Reading:
    """One round: the reading to emit. Its document is the answer; a failure leaves it empty."""
    received = datetime.fromtimestamp(now, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    doc: Any = {}
    try:
        doc = get(url, contact)
        bag = saddlebag(NAME, host, received, None, asked=host, bytes=len(repr(doc)), error=None)
    except Exception as exc:
        # An error can quote the address it failed on; the key never goes with it.
        text = str(exc).replace(url, host) if url else str(exc)
        bag = saddlebag(NAME, host, received, None, asked=host, bytes=None, error=text)
    return Reading(source_plugin=NAME, sensor_id=name, type=name, received_utc=received, raw="",
                   receiver=host, name=name, saddlebags=[bag], doc=doc)


def run_one(cfg: configparser.ConfigParser, name: str, spec: dict, contact: str, emit: Emit,
            get: Callable[[str, str], Any] = catalog.fetch_json, rounds: int | None = None,
            sleep: Callable[[float], None] = time.sleep) -> None:
    """Forever (or `rounds` times): a round, emit, wait `every`."""
    n = 0
    while rounds is None or n < rounds:
        n += 1
        try:
            url = address(cfg, name, spec["url"])
            reading = round_reading(name, spec["host"], url, contact, time.time(), get)
        except ValueError as exc:
            reading = round_reading(name, spec["host"], "", contact, time.time(),
                                    lambda *_: (_ for _ in ()).throw(exc))
        bag = reading.saddlebags[0]
        if bag["error"]:
            log.warning("Source %s failed: %s", name, bag["error"])
            iolog.report(spec["log"], False, bag["error"])
        else:
            iolog.report(spec["log"], True, f"{spec['host']}: {bag['bytes']} bytes")
        try:
            emit(reading)
        except Exception:
            log.exception("Source %s: the reading was not taken", name)
        sleep(spec["every"])


def run(cfg: configparser.ConfigParser, emit: Emit) -> None:
    """A thread for each instance switched on; never returns."""
    found, problems = instances(cfg)
    for problem in problems:
        log.error("Source left out: %s", problem)
    contact = cfg.get("forecast", "contact", fallback="").strip() or DEFAULT_CONTACT
    for name, spec in found.items():
        if spec["enabled"]:
            threading.Thread(target=run_one, args=(cfg, name, spec, contact, emit), daemon=True,
                             name=f"source-{name}").start()
    threading.Event().wait()
