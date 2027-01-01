"""
The first-run setup page (/setup): finds the hub, reads its page, and writes the
answers into config.ini.

With the hub plugged into the Pi (README, method B), the Pi hands the hub its
address, so the hub is whatever dnsmasq last leased. The hub's own page
(http://<hub>/) shows its ID, its Weather Underground station, its elevation and
every sensor it hears; the setup page fills itself in from that, and asks only
what the hub can't know: what to call each sensor, and where the station is.

The answers are written into config.ini as it stands, comments and all: a key
already there is replaced in place, a missing one is added to its section, and
[sensors] and [sensor_order] are rewritten whole.

The hub's Weather Underground password is on its page too. It is never read.
"""

from __future__ import annotations

import configparser
import json
import re
import shutil
import sys
import time
import urllib.request
from datetime import datetime
from collections.abc import Collection, Mapping
from pathlib import Path
from typing import Any

from cc0ac import place, renames, sensor_config
from cc0ac.layout import LAYOUT

LEASES = Path("/var/lib/misc/dnsmasq.leases")
USB = Path("/sys/bus/usb/devices")
# USB IDs of the RTL2832U radios rtl_433 reads: the RTL-SDR Blog V3 and V4, NooElec's,
# and most "TV stick" dongles are 0bda:2838; some older sticks are 0bda:2832.
RADIO_IDS = {("0bda", "2838"), ("0bda", "2832")}
TV_DRIVERS = ("dvb_usb_rtl28xxu", "rtl2832", "rtl2830")   # the kernel's TV driver, which holds the radio
BANDS = {"433.92M": "433 MHz: AcuRite, La Crosse, and most older or European sensors",
         "915M": "915 MHz: North American Ambient, Ecowitt and other Fine Offset sensors",
         "868M": "868 MHz: European Ecowitt and Fine Offset sensors"}
_FREQUENCY = re.compile(r"\d{2,4}(\.\d{1,6})?[MmKkGg]?(\s*,\s*\d{2,4}(\.\d{1,6})?[MmKkGg]?)*")
HUB_FIELDS = {"Mac": "hub_id", "Ver": "firmware", "Ser": "server", "ID": "wu_station",
              "Dev": "wu_sensor", "Ele": "elevation_ft"}       # never "PS": the WU password
_HUB_VALUE = re.compile(r"\$\('txt(Mac|Ver|Ser|ID|Dev|Ele)'\)\.value\s*=\s*'([^'<>]*)'")
_HUB_SENSOR = re.compile(r"<tr><td>\s*(\d+)\s*</td><td>\s*([^<]*?)\s*</td><td>\s*([0-9A-Fa-f]+)\s*</td>"
                         r"<td>\s*([^<]*?)\s*</td><td>\s*(\d*)\s*</td><td>\s*([^<]*?)\s*</td></tr>")
_HUB_PRESSURE = re.compile(r"PRESSURE:\s*([\d.]+)")


def hub_addresses(leases: Path = LEASES) -> list[dict]:
    """Everything dnsmasq has leased on the hub's cable, newest lease first."""
    try:
        lines = leases.read_text().splitlines()
    except OSError:
        return []
    found = []
    for line in lines:
        parts = line.split()
        if len(parts) >= 4:
            found.append({"expires": int(parts[0]) if parts[0].isdigit() else 0,
                          "mac": parts[1], "ip": parts[2], "name": "" if parts[3] == "*" else parts[3]})
    return sorted(found, key=lambda f: -f["expires"])


def parse_hub_page(html: str) -> dict:
    """The hub's settings and sensors from its local page."""
    hub = {HUB_FIELDS[k]: v for k, v in _HUB_VALUE.findall(html)}
    hub["sensors"] = [{"slot": int(n), "type": kind, "id": sid, "last_utc": last,
                       "signal": int(sig) if sig else None, "battery": batt}
                      for n, kind, sid, last, sig, batt in _HUB_SENSOR.findall(html)]
    m = _HUB_PRESSURE.search(html)
    if m:
        hub["pressure_inhg"] = float(m.group(1))
    return hub


def find_hub(leases: Path = LEASES, timeout: float = 5.0) -> dict:
    """The hub on the cable, read from its own page: {"found": True, "ip", ...}
    or {"found": False, "why": ...} saying what to check."""
    addresses = hub_addresses(leases)
    if not addresses:
        return {"found": False, "why": "Nothing on the cable port has asked the Pi for an address yet. "
                                       "Check the hub's cable is in the Pi's network port and the hub has power; "
                                       "it can take a minute after plugging in."}
    tried = []
    for lease in addresses:
        try:
            with urllib.request.urlopen(f"http://{lease['ip']}/", timeout=timeout) as r:
                html = r.read(200_000).decode("utf-8", "replace")
        except OSError as e:
            tried.append(f"{lease['ip']}: {e}")
            continue
        hub = parse_hub_page(html)
        if hub.get("hub_id") or hub["sensors"]:
            return {"found": True, "ip": lease["ip"], "lease_name": lease["name"], **hub}
        tried.append(f"{lease['ip']}: answered, but not with an AcuRite Access page")
    return {"found": False, "why": "Something is on the cable port but its page didn't open: " + "; ".join(tried)}


# ── Editing config.ini without losing its comments ────────────────────────────

_SECTION = re.compile(r"^\s*\[([^\]]+)\]\s*$")


def _key_of(line: str) -> str | None:
    s = line.strip()
    if not s or s[0] in ";#[" or "=" not in s:
        return None
    return s.split("=", 1)[0].strip().lower()


def _section_spans(lines: list[str]) -> dict[str, tuple[int, int]]:
    """section name -> (header line index, index after its last line)."""
    spans, name, start = {}, None, 0
    for i, line in enumerate(lines):
        m = _SECTION.match(line)
        if m:
            if name is not None:
                spans[name] = (start, i)
            name, start = m.group(1).strip(), i
    if name is not None:
        spans[name] = (start, len(lines))
    return spans


def _insert_at(lines: list[str], start: int, end: int) -> int:
    """Where a new key goes in a section: after its last non-blank line."""
    at = end
    while at - 1 > start and not lines[at - 1].strip():
        at -= 1
    return at


def _subscriber_sending(cfg: configparser.ConfigParser, name: str) -> bool:
    """A subscriber's own answer to "are you sending?" (things ask, never reach inside)."""
    from cc0ac import subscriber      # here: subscriber reads config, which reads this
    return subscriber.sending(subscriber.load(name), cfg)


def set_values(text: str, section: str, values: Mapping[str, str | None]) -> str:
    """Set keys in one section: replaced where they stand, else added at the end
    of the section (the section is added if missing). A value of None removes the key."""
    lines = text.splitlines()
    spans = _section_spans(lines)
    if section not in spans:
        if lines and lines[-1].strip():
            lines.append("")
        lines.append(f"[{section}]")
        spans[section] = (len(lines) - 1, len(lines))
    start, end = spans[section]
    todo = dict(values)
    out = lines[:start + 1]
    for line in lines[start + 1:end]:
        key = _key_of(line)
        if key is not None and key in {k.lower() for k in todo}:
            name = next(k for k in todo if k.lower() == key)
            value = todo.pop(name)
            if value is not None:
                out.append(f"{name} = {value}")
            continue
        out.append(line)
    at = _insert_at(out, start, len(out))
    out[at:at] = [f"{k} = {v}" for k, v in todo.items() if v is not None]
    out += lines[end:]
    return "\n".join(out) + "\n"


def replace_entries(text: str, section: str, values: dict[str, str]) -> str:
    """Make a section's keys exactly these (comments kept), e.g. [sensors]."""
    cfg = configparser.ConfigParser()
    cfg.optionxform = str  # type: ignore[assignment,method-assign]   # keep the keys' case
    try:
        cfg.read_string(text)
        old = list(cfg[section]) if cfg.has_section(section) else []
    except configparser.Error:
        old = []
    return set_values(text, section, {**{k: None for k in old}, **values})


_GROUP = re.compile(r"^\s*;\s*──")     # "; ── Weather networks ──": a heading over the sections below it


def missing_sections(text: str, example: str) -> tuple[str, list[str]]:
    """The example's sections this config doesn't have, as the example writes them
    (comments and all, so a new feature shows up at its default and explained), and
    their names. A heading over a group goes with the first of them that's missing. A section already here is left exactly as it is."""
    try:
        cfg = configparser.ConfigParser(interpolation=None)
        cfg.read_string(text)
        have = {s.lower() for s in cfg.sections()}
    except configparser.Error:
        return "", []       # a file it can't read is the user's to fix, not to add to
    lines = example.splitlines()
    starts = [i for i, line in enumerate(lines) if _SECTION.match(line)] + [len(lines)]
    blocks: list[str] = []
    names: list[str] = []
    lead: list[str] = []
    for start, end in zip(starts, starts[1:]):
        block = lines[start:end]
        heading = next((i for i, line in enumerate(block) if _GROUP.match(line)), len(block))
        block, below = block[:heading], block[heading:]
        named = _SECTION.match(lines[start])
        assert named   # starts are the lines it matched
        name = named.group(1).strip()
        if name.lower() not in have and not sensor_config.is_sensor(name):   # a sensor is the house's own
            while block and not block[-1].strip():
                block.pop()
            blocks.append("\n".join(lead + block))
            names.append(name)
            lead = []
        lead = below or lead
    return "\n\n".join(blocks) + "\n" if blocks else "", names


def _own_lines(lines: list[str], start: int, end: int) -> int:
    """Where a section's own lines stop: before a heading over the sections below it."""
    return next((i for i in range(start + 1, end) if _GROUP.match(lines[i])), end)


def order_sections(text: str, names: list[str]) -> str:
    """These sections in this order, where the first of them stands; everything else as it was."""
    lines = text.splitlines()
    spans = _section_spans(lines)
    present = [n for n in names if n in spans]
    if len(present) < 2:
        return text
    cut = {n: (spans[n][0], _own_lines(lines, *spans[n])) for n in present}
    blocks = []
    for n in present:
        block = lines[slice(*cut[n])]
        while block and not block[-1].strip():
            block.pop()
        blocks += block + [""]
    first = min(a for a, _ in cut.values())
    out, i = [], 0
    while i < len(lines):
        if i == first:
            out += blocks
        span = next((b for a, b in cut.values() if a == i), None)
        if span is not None:
            i = span
            continue
        out.append(lines[i])
        i += 1
    while out and not out[-1].strip():
        out.pop()
    return "\n".join(out) + "\n"


def write_sensors(text: str, names: dict[str, str], uses: dict[str, str] | None = None,
                  outdoor: set[str] | None = None) -> str:
    """Each sensor its own section with its title and, unless it is all, its disposition
    (uses, {ID: disposition}), and outdoor = yes for those in outdoor (None: left as they are),
    in this order; a sensor's section not among them removed; the older [sensors] and
    [sensor_order] emptied (their comments kept)."""
    uses = {sid.strip().lower(): u for sid, u in (uses or {}).items()}
    lines = text.splitlines()
    spans = _section_spans(lines)
    gone = [n for n in spans if sensor_config.is_sensor(n) and n.strip().lower() not in names]
    for n in sorted(gone, key=lambda n: -spans[n][0]):
        start, end = spans[n]
        del lines[start:_own_lines(lines, start, end)]
    text = "\n".join(lines) + "\n"
    spelled = {n.strip().lower(): n for n in _section_spans(text.splitlines())}
    for sid, name in names.items():
        values = {"title": name, "disposition": None if uses.get(sid, "all") == "all" else uses[sid],
                  "enabled": None}
        if outdoor is not None:
            values["outdoor"] = "yes" if sid in outdoor else None
        text = set_values(text, spelled.get(sid, sid), values)
    text = order_sections(text, [spelled.get(sid, sid) for sid in names])
    spans = _section_spans(text.splitlines())
    for older in ("sensors", "sensor_order"):
        if older in spans:
            text = replace_entries(text, older, {})
    return text


# The setup page's fields bound to names (SPEC.md 3.8, step 5): a field carries its name, the page
# sends {name: value}, and this says where config.ini keeps each one. A sensor's <key>.display_name
# (its key from names.json, made once and kept for ever) is its title.
BOUND: dict[str, tuple[str, str, tuple[str, ...]]] = {
    "wrangler.units.clock": ("units", "clock", ("", "12", "24")),
}
# 1.8.0-1.8.24's names for them (a page loaded before the update): read as today's.
OLD_BOUND = {"station.units.clock": "wrangler.units.clock"}


def sensor_keys(cfg: configparser.ConfigParser) -> dict[str, str]:
    """{sensor ID (lower case): its key}, as names.json has them; {} before the station has given any."""
    from cc0ac import names
    write_path = renames.folder(cfg, "")
    if not write_path:
        return {}
    return {sid.lower(): key for sid, key in names.Keys(Path(write_path).expanduser() / "names.json").sensors.items()}


def bound_values(cfg: configparser.ConfigParser, keys: Mapping[str, str]) -> dict[str, str]:
    """What the page's bound fields show: {name: value}."""
    out = {name: cfg.get(section, key, fallback="").strip().lower().removesuffix("h")
           for name, (section, key, _) in BOUND.items()}
    for sid, title in sensor_config.titles(cfg).items():
        if sid.lower() in keys:
            out[f"{keys[sid.lower()]}.display_name"] = title
    return out


def _bound(answers: dict, keys: Mapping[str, str]) -> tuple[dict[str, str], dict[str, str | None]]:
    """The page's {name: value} as ({sensor ID: display name}, {name: setting}); a name the page
    can't set is refused, not ignored."""
    by_key = {key: sid for sid, key in keys.items()}
    titles, settings = {}, {}
    for name, value in (answers.get("names") or {}).items():
        value = _one_line(value)
        name = OLD_BOUND.get(name, name)
        head, _, leaf = str(name).rpartition(".")
        if leaf == "display_name" and head in by_key:
            if value:   # left empty, the row's own default stands (an Atlas is "Outside")
                titles[by_key[head]] = value
        elif name in BOUND:
            allowed = BOUND[name][2]
            if value.lower().removesuffix("h") not in allowed:
                raise ValueError(f"{name}: one of {', '.join(a or '(blank)' for a in allowed)}, not {value!r}")
            settings[name] = value.lower().removesuffix("h") or None
        else:
            raise ValueError(f"the setup page can't set {name!r}")
    return titles, settings


def apply_setup(text: str, answers: dict, keys: Mapping[str, str] | None = None) -> str:
    """config.ini with the setup page's answers written in.

    answers: {"sensors": [{"id", "name", "disposition", "outdoor": bool}, ...] in display order,
              "station": {"name", "latitude", "longitude", "elevation_ft", "timezone",
                          "postal_code", "address_lookup"},
              "forecast": bool, "online": bool, "hub": bool, "acurite": bool, "alerts": {"ntfy_topic", "email_to", ...},
              "radio": {"enabled": bool, "frequency": "915M" or "" for 433.92M},
              "updates": {"automatic": bool, "time": "HH:MM"},
              "backup": {"path", "user", "password", "keep"},
              "publish": {"regen": bool, "pages": "dashboard|charts|both", "every", "path", "user", "password"},
              "buttons": [{"label", "url", "target"}, ...] in dashboard order}"""
    sensors = [s for s in answers.get("sensors", []) if str(s.get("id", "")).strip()]
    titles, settings = _bound(answers, keys or {})
    for s in sensors:
        if str(s["id"]).strip().lower() in titles:
            s["name"] = titles.pop(str(s["id"]).strip().lower())
    if titles:
        raise ValueError(f"no sensor {', '.join(sorted(titles))} on the page to name")
    for name, value in settings.items():
        section, key, _ = BOUND[name]
        text = set_values(text, section, {key: value})
    for s in sensors:
        if not re.fullmatch(r"[0-9A-Za-z_-]{1,24}", str(s["id"]).strip()) or not sensor_config.is_sensor(str(s["id"])):
            raise ValueError(f"not a sensor ID: {s['id']!r}")
    names = {str(s["id"]).strip().lower(): _one_line(s.get("name")) or f"Sensor {s['id']}" for s in sensors}
    uses = {}
    for s in sensors:
        use = str(s.get("disposition") or "all").strip().lower()
        if use not in sensor_config.DISPOSITIONS:
            raise ValueError(f"not a disposition: {use!r} (one of {', '.join(sensor_config.DISPOSITIONS)})")
        uses[str(s["id"]).strip().lower()] = use
    # "outdoor" on any row means the page sent the column; an older page's answers leave it alone.
    outdoor = ({str(s["id"]).strip().lower() for s in sensors if s.get("outdoor")}
               if any("outdoor" in s for s in sensors) else None)
    text = write_sensors(text, names, uses, outdoor)
    station = answers.get("station") or {}
    values = {"name": _typed(station.get("name")) or None}
    for key, lo, hi in (("latitude", -90, 90), ("longitude", -180, 180), ("elevation_ft", -1500, 30000)):
        v = station.get(key)
        if v in (None, ""):
            values[key] = None
            continue
        f = float(v)
        if not lo <= f <= hi:
            raise ValueError(f"{key} {v} is out of range")
        # Up to 6 decimals: "%g" kept 6 digits in all, and -108.2803 was saved as -108.28 (~30 m off).
        values[key] = f"{round(f, 6):.6f}".rstrip("0").rstrip(".")
    if "postal_code" in station:
        code = _one_line(station.get("postal_code"))
        if code and not re.fullmatch(r"[0-9A-Za-z][0-9A-Za-z -]{1,11}", code):
            raise ValueError(f"not a postal code: {code!r}")
        values["postal_code"] = code or None
    if "address_lookup" in station:   # a fingerprint and a day (place.stamp), never the address
        stamp = str(station.get("address_lookup") or "").strip()
        if stamp and not re.fullmatch(r"[0-9a-f]{16}:[0-9a-f]{32}:\d{4}-\d{2}-\d{2}", stamp):
            raise ValueError("not an address fingerprint")
        values["address_lookup"] = stamp or None
    if "timezone" in station:
        tz = str(station.get("timezone") or "").strip()
        if tz and not re.fullmatch(r"[A-Za-z0-9_+-]+(/[A-Za-z0-9_+-]+)*", tz):
            raise ValueError(f"not a time zone: {tz!r}")
        values["timezone"] = tz or None
    text = set_values(text, "station", values)
    if "forecast" in answers:
        text = set_values(text, "forecast", {"enabled": "true" if answers["forecast"] else "false"})
    if "online" in answers:
        text = set_values(text, "online", {"enabled": "true" if answers["online"] else "false"})
    quakes = answers.get("quakes")
    if quakes is not None:
        miles = str(quakes.get("miles") or "100").strip()
        mag = str(quakes.get("min_magnitude") or "2.5").strip()
        if not re.fullmatch(r"\d{1,3}(\.\d+)?", miles) or not 1 <= float(miles) <= 500:
            raise ValueError(f"earthquakes within: 1 to 500 miles, not {miles!r}")
        if not re.fullmatch(r"\d(\.\d+)?", mag):
            raise ValueError(f"earthquakes from magnitude: 0 to 9.9, not {mag!r}")
        text = set_values(text, "quakes", {"enabled": "true" if quakes.get("enabled") else "false",
                                           "miles": f"{float(miles):g}", "min_magnitude": f"{float(mag):g}"})
    if "hub" in answers:
        text = set_values(text, "hub", {"enabled": "true" if answers["hub"] else "false"})
    if "acurite" in answers:
        # The acurite subscriber's own switch (SPEC 5.7); the old [hub] relay goes with it, so one setting says.
        text = set_values(text, "acurite", {"enabled": "true" if answers["acurite"] else "false"})
        text = set_values(text, "hub", {"relay": None})
    radio = answers.get("radio")
    if radio is not None:
        band = str(radio.get("frequency") or "").strip()
        if band and not _FREQUENCY.fullmatch(band):
            raise ValueError(f"not a radio frequency: {band!r}")
        # 433.92M is rtl_433's own default, so it is left unset, as config.ini.example has it.
        values = {"enabled": "true" if radio.get("enabled") else "false",
                  "frequency": None if band in ("", "433.92M") else band}
        if band not in ("", "433.92M") and _protocols(text) in (None, ACURITE_PROTOCOLS):
            values["protocols"] = "all"   # AcuRite's decoders hear nothing on 915 or 868; rtl_433's own set does
        text = set_values(text, "capture", values)
    updates = answers.get("updates")
    if updates is not None:
        when = str(updates.get("time") or "06:00").strip()
        m = re.fullmatch(r"([01]?\d|2[0-3]):([0-5]\d)", when)
        if not m:
            raise ValueError(f"not a time of day: {when!r}")
        text = set_values(text, "updates", {"automatic": "yes" if updates.get("automatic", True) else "no",
                                            "time": f"{int(m[1]):02d}:{m[2]}"})
    backup = answers.get("backup")
    if backup is not None:
        keep = {k: (_one_line if k == "password" else _typed)(backup.get(k)) for k in ("path", "user", "password", "keep")
                if k in backup}
        if not keep.get("password"):   # the page never shows it; blank means keep it
            keep.pop("password", None)
        if keep.get("keep", "") != "" and not re.fullmatch(r"\d{1,3}", keep["keep"]):
            raise ValueError(f"not a number of backups: {keep['keep']!r}")
        text = set_values(text, "backup", {k: v or "" for k, v in keep.items()})
    publish = answers.get("publish")
    if publish is not None:
        sent = {k: (_one_line if k == "password" else _typed)(publish.get(k)) for k in ("path", "user", "password")
                if k in publish}
        if not sent.get("password"):   # the page never shows it; blank means keep it
            sent.pop("password", None)
        pages = str(publish.get("pages") or "dashboard").strip().lower()
        if pages not in ("dashboard", "charts", "both"):
            raise ValueError(f"not dashboard, charts or both: {pages!r}")
        every = str(publish.get("every") or "60").strip()
        if not re.fullmatch(r"\d{1,6}", every) or int(every) < 10:
            raise ValueError(f"publish every: a whole number of seconds, 10 or more, not {every!r}")
        text = set_values(text, "publish", {"regen": "yes" if publish.get("regen") else "no", "pages": pages,
                                            "every": every, **{k: v or "" for k, v in sent.items()}})
    buttons = answers.get("buttons")
    if buttons is not None:
        text = set_values(text, "buttons", button_values(text, buttons))
    laid = answers.get("layout")
    if laid is not None:
        text = layout_values(text, laid, made=made_panes(_display_units(text)))
    alerts = answers.get("alerts")
    if alerts is not None:
        kept: dict[str, str | None] = {k: _typed(alerts.get(k)) or None for k in ALERT_KEYS if k in alerts}
        if not kept.get("smtp_password"):   # the page never shows it; blank means keep it
            kept.pop("smtp_password", None)
        for k in ("quiet_minutes", "receiver_quiet_minutes"):
            if kept.get(k) and not re.fullmatch(r"\d{1,4}", kept[k]):
                raise ValueError(f"not a number of minutes for {k}: {kept[k]!r}")
        text = set_values(text, "alerts", kept)
        cfg = configparser.ConfigParser(interpolation=None)   # set or not: a reference counts as set
        cfg.read_string(text)
        on = any(cfg.get("alerts", k, fallback="").strip() for k in ("ntfy_topic", "email_to", "healthcheck_url"))
        keep = {"enabled": "true" if on else "false"}
        text = set_values(text, "alerts", keep)
    return text


# Where each of the setup page's layout choices is kept: a property of a display element
# (SPEC 3.4.5), [display.<unit>] in display.ini. The older [layout] keys are removed as it saves.
LAYOUT_HOMES = {"dashboard": ("display.page_dashboard", "panes"), "outdoor_chart": ("display.chart_outdoor", "lines"),
                "high_low": ("display.card_outdoor", "high_low")}


ELEMENT_PROP = re.compile(r"^[a-z][a-z0-9_]*$")
# An element's own name: row_atlas_uv, widget.name, card_outdoor (a dot: a part of something).
ELEMENT_NAME = re.compile(r"^[a-z][a-z0-9_]*(\.[a-z0-9_]+)*$")
ELEMENT_NAME_MAX = 80
ELEMENT_VALUE_MAX = 4000


def elements_values(text: str, asked: Mapping[str, Mapping[str, str | None]],
                    came: Mapping[str, Mapping[str, str]],
                    own: Mapping[str, Mapping[str, str]] | None = None, files: Collection[str] = ()) -> str:
    """The editor's save (SPEC 3.10): {element: {property: value, or None}} into display.ini,
    every element at once or none. An element the files don't have is the station's own: made
    with its kind, and gone when all it has is taken away. Its children (its slots) are elements
    that exist after this save (an element, or a filelet in files), and nothing ends up inside
    itself."""
    own = own or {}
    if not isinstance(asked, Mapping) or not asked:
        raise ValueError("nothing to save")
    after: dict[str, dict[str, str]] = {u: {**came.get(u, {}), **own.get(u, {})} for u in set(came) | set(own)}
    for unit, props in asked.items():
        if not isinstance(unit, str) or not ELEMENT_NAME.match(unit) or len(unit) > ELEMENT_NAME_MAX:
            raise ValueError(f"{unit!r} isn't an element name (lower case words joined by .)")
        if not isinstance(props, Mapping) or not props:
            raise ValueError(f"nothing to save for {unit}")
        if unit not in after and not (isinstance(props.get("kind"), str) and props["kind"].strip()):
            raise ValueError(f"no display element named {unit} (a new one needs its kind)")
        now = after.setdefault(unit, {})
        for key, value in props.items():
            if value is None:
                now.pop(key, None)
                if key in came.get(unit, {}):
                    now[key] = came[unit][key]
            elif isinstance(key, str) and isinstance(value, str):
                now[key] = value
    for unit, props in asked.items():
        if isinstance(props.get("children"), str):
            for child in props["children"].split():
                if not after.get(child) and child not in files:
                    raise ValueError(f"{unit} lists {child}, which isn't a display element")
    # The dashboard's slots are its panes, named short: air for pane_air.
    def slots(unit: str, props: Mapping[str, str]) -> list[str]:
        if unit == "page_dashboard":
            return ["pane_" + p for p in props.get("panes", "").split()]
        return props.get("children", "").split()
    if isinstance(asked.get("page_dashboard", {}).get("panes"), str):
        for pane in slots("page_dashboard", asked["page_dashboard"]):
            if not after.get(pane) and pane not in files:
                raise ValueError(f"the dashboard lists {pane[5:]}, which isn't a pane")
    gone = {u for u in asked if not after.get(u)}
    for unit, now in after.items():
        for child in slots(unit, now):
            if child in gone and child not in files:
                raise ValueError(f"{child} can't go while {unit} still shows it")

    def inside(unit: str, seen: tuple[str, ...]) -> None:
        if unit in seen:
            raise ValueError("an element can't be inside itself: " + " → ".join(seen + (unit,)))
        for child in after.get(unit, {}).get("children", "").split():
            inside(child, seen + (unit,))
    for unit in asked:
        inside(unit, ())
    for unit, props in asked.items():
        text = element_values(text, unit, props, came, made=unit not in came)
    return text


def element_values(text: str, unit: str, props: Mapping[str, str | None],
                   came: Mapping[str, Mapping[str, str]], made: bool = False) -> str:
    """Properties of one display element, into its [display.<unit>] section. A value that is
    the one the unit came with, or None, takes the station's own setting away, so the element
    is back to how it came. made: the element is the station's own (the files don't have it)."""
    from . import config as station_config
    if not isinstance(unit, str) or (unit not in came and not made):
        raise ValueError(f"no display element named {unit!r}")
    if station_config.internal_name("display." + unit) != "display." + unit:
        raise ValueError(f"{unit} is set in its own section, not as an element")
    if not isinstance(props, Mapping) or not props:
        raise ValueError("nothing to save")
    had = came.get(unit, {})
    values: dict[str, str | None] = {}
    for key, value in props.items():
        if not isinstance(key, str) or not ELEMENT_PROP.match(key):
            raise ValueError(f"{key!r} isn't a property name (lower case letters, digits and _)")
        if value is not None and not isinstance(value, str):
            raise ValueError(f"{key} should be text")
        # A list of names, however it is spaced (the shipped files put one per line).
        if key == "children" and value is not None:
            value = " ".join(value.split())
        if value is not None and ("\n" in value or "\r" in value or len(value) > ELEMENT_VALUE_MAX):
            raise ValueError(f"{key} should be one line, at most {ELEMENT_VALUE_MAX} characters")
        # What an element is, is what it came as: only one the station made itself has a kind here.
        if key == "kind" and not made and value is not None and value != had.get("kind"):
            raise ValueError(f"{unit} is a {had.get('kind') or 'filelet'}; its kind can't be changed")
        if key == "children" and value is not None and not all(ELEMENT_NAME.match(c) for c in value.split()):
            raise ValueError(f"{unit}'s children should be element names")
        same = value == had.get(key) or (key == "children" and value is not None
                                          and value.split() == had.get(key, "").split())
        values[key] = None if value is None or same else value
    # The older home of the same setting goes, or it would come back from there.
    for old, (section, prop) in LAYOUT_HOMES.items():
        if section == "display." + unit and prop in values and old in _layout_keys(text):
            text = set_values(text, "layout", {old: None})
    section = "display." + unit
    if any(v is not None for v in values.values()) or section in _section_spans(text.splitlines()):
        text = set_values(text, section, values)
    # A section left with nothing in it goes too: the element is wholly as it came.
    lines = text.splitlines()
    span = _section_spans(lines).get(section)
    if span and not any(_key_of(line) for line in lines[span[0] + 1:span[1]]):
        if all(not line.strip() for line in lines[span[0] + 1:span[1]]):
            del lines[span[0]:span[1]]
            while lines and not lines[-1].strip():
                lines.pop()
            text = "\n".join(lines) + "\n"
    return text


def _layout_keys(text: str) -> set[str]:
    cp = configparser.ConfigParser(interpolation=None)
    try:
        cp.read_string(text)
    except configparser.Error:
        return set()
    return set(cp["layout"]) if cp.has_section("layout") else set()


def made_panes(units: Mapping[str, Mapping[str, str]]) -> dict[str, str]:
    """The panes made in the editor (SPEC 3.10): a group named pane_<name> the shipped
    dashboard doesn't have. {name: title}. The dashboard lists them by name like its own."""
    return {u[5:]: (p.get("title") or u[5:]) for u, p in units.items()
            if u.startswith("pane_") and u[5:] not in LAYOUT["dashboard"] and p.get("kind") == "group"
            and re.fullmatch(r"[a-z0-9_]+", u[5:])}


def _display_units(text: str) -> dict:
    from . import display
    cfg = configparser.ConfigParser(interpolation=None)
    try:
        cfg.read_string(text)
    except configparser.Error:
        return {}
    return display.load(cfg=cfg)["units"]


def layout_values(text: str, laid: dict, made: Collection[str] = ()) -> str:
    """The setup page's layout: {"dashboard": [...], "outdoor_chart": [...]}, each the names shown,
    in order, and high_low, true or false. A list that is the usual one is removed, not written,
    so a station left as it came picks up any pane a later version adds."""
    if not isinstance(laid, dict):
        raise ValueError("layout should be an object")
    values: dict[str, str | None] = {}
    if "high_low" in laid:
        if not isinstance(laid["high_low"], bool):
            raise ValueError("layout high_low should be true or false")
        values["high_low"] = "true" if laid["high_low"] else None    # off is the usual: removed
    for key, names in LAYOUT.items():
        if key not in laid:
            continue
        picked = laid[key]
        if not isinstance(picked, list) or not all(isinstance(n, str) for n in picked):
            raise ValueError(f"layout {key} should be a list of names")
        picked = [n.strip().lower() for n in picked]
        unknown = [n for n in picked if n not in names and not (key == "dashboard" and n in made)]
        if unknown:
            raise ValueError(f"layout {key}: no such name {unknown[0]!r} (one of {', '.join(names)})")
        if not picked:
            raise ValueError(f"layout {key}: show at least one")
        if len(set(picked)) != len(picked):
            raise ValueError(f"layout {key}: a name is listed twice")
        values[key] = None if tuple(picked) == names else " ".join(picked)
    spans = _section_spans(text.splitlines())
    if "layout" in spans:
        text = set_values(text, "layout", dict.fromkeys(values))
    for key, value in values.items():
        section, prop = LAYOUT_HOMES[key]
        if value is not None or section in _section_spans(text.splitlines()):
            text = set_values(text, section, {prop: value})
    return text


def laid_out(cfg: configparser.ConfigParser) -> dict:
    """The layout as the setup page shows it: what the display map says, the station's settings in."""
    from . import display
    units = display.load(cfg=cfg)["units"]
    made = made_panes(units)
    out: dict = {"made": made}
    for key, names in LAYOUT.items():
        section, prop = LAYOUT_HOMES[key]
        listed = [n for n in units.get(section[len("display."):], {}).get(prop, "").split()
                  if n in names or (key == "dashboard" and n in made)]
        out[key] = listed or list(names)
    section, prop = LAYOUT_HOMES["high_low"]
    out["high_low"] = units.get(section[len("display."):], {}).get(prop, "").strip().lower() in ("true", "yes", "on", "1")
    return out


def button_values(text: str, buttons: list) -> dict[str, str | None]:
    """[buttons] as the setup page lists them: button1..N in its order, each
    Label | URL, plus | Target=<window> when it names one. Rows with neither label nor
    address are dropped; the buttonN keys past the list are removed."""
    if not isinstance(buttons, list):
        raise ValueError("buttons should be a list")
    values: dict[str, str | None] = {}
    cfg = configparser.ConfigParser(interpolation=None)
    try:
        cfg.read_string(text)
    except configparser.Error:
        pass
    if cfg.has_section("buttons"):
        values.update({k: None for k in cfg.options("buttons") if k.startswith("button") and k[6:].isdigit()})
    n = 0
    for b in buttons:
        if not isinstance(b, dict):
            raise ValueError("a button should be an object")
        label, url, target = (_one_line(b.get(k)) for k in ("label", "url", "target"))
        if not label and not url:
            continue
        if not label:
            raise ValueError(f"the button for {url} needs a label")
        if not re.fullmatch(r"https?://\S+", url):
            raise ValueError(f"the {label} button's address should start with http:// or https://")
        if "|" in label or "|" in target:
            raise ValueError(f"the {label} button can't have | in its label or window name")
        if target and not re.fullmatch(r"[A-Za-z0-9_-]{1,40}", target):
            raise ValueError(f"the {label} button's window name should be one word (letters, digits, _ or -)")
        n += 1
        values[f"button{n}"] = f"{label} | {url}" + (f" | Target={target}" if target else "")
    return values


def button_rows(cfg: configparser.ConfigParser) -> list[dict]:
    """[buttons] for the setup page, as written ({lat} and {lon} kept), in number order."""
    if not cfg.has_section("buttons"):
        return []
    rows = []
    for key, value in cfg.items("buttons", raw=True):
        if not (key.startswith("button") and key[6:].isdigit()) or not value.strip():
            continue
        label, url, *rest = [part.strip() for part in value.split("|")] + [""]
        target = ""
        for part in rest:
            name, eq, t = part.partition("=")
            if eq and name.strip().lower() == "target":
                target = t.strip()
        rows.append((int(key[6:]), {"label": label, "url": url, "target": target}))
    return [r for _, r in sorted(rows, key=lambda r: r[0])]


ALERT_KEYS = ("quiet_minutes", "receiver_quiet_minutes", "ntfy_topic", "ntfy_server", "email_to", "email_from",
              "smtp_host", "smtp_port", "smtp_user", "smtp_password", "healthcheck_url")


ACURITE_PROTOCOLS = ["40", "74"]   # source_plugins/rtl_433.py's default


def _protocols(text: str) -> list[str] | None:
    """[capture] protocols as config.ini has it, or None if unset."""
    cfg = configparser.ConfigParser(inline_comment_prefixes=("#", ";"), interpolation=None)
    try:
        cfg.read_string(text)
    except configparser.Error:
        return []
    if not cfg.has_option("capture", "protocols"):
        return None
    return [p.strip() for p in cfg.get("capture", "protocols").split(",") if p.strip()]


def _one_line(v: Any) -> str:
    return re.sub(r"[\r\n]+", " ", str(v or "")).strip()


def _typed(v: Any) -> str:
    """A setting typed on the setup page, for a key the station reads with %(name)s: a % in it
    is written %%, which reads back as the % that was typed (an email password "pw%1" had
    stopped the save). The backup password is the exception: it is read as written
    (private.RAW_READ), so it is written as typed."""
    return _one_line(v).replace("%", "%%")


def needs_setup(cfg: configparser.ConfigParser) -> bool:
    """No sensor named yet, and no internet weather: the first visit from home goes to /setup."""
    if cfg.getboolean("online", "enabled", fallback=False):
        return False
    return not sensor_config.titles(cfg)


def setup_state(cfg: configparser.ConfigParser, leases: Path = LEASES) -> dict:
    """What the setup page shows: the hub as found, and the settings now."""
    current = {
        "sensors": sensor_config.titles(cfg),
        "sensor_order": {str(n): sid for n, sid in enumerate(sensor_config.titles(cfg), 1)},
        "sensor_disposition": {sid: sensor_config.disposition(cfg, sid) for sid in sensor_config.titles(cfg)},
        "sensor_outdoor": sorted(sensor_config.outdoor(cfg)),
        "layout": laid_out(cfg),
        "station": {k: cfg.get("station", k, fallback="") for k in ("name", "latitude", "longitude", "elevation_ft", "timezone", "postal_code")},
        "address_looked_up": cfg.get("station", "address_lookup", fallback="").rpartition(":")[2],
        "forecast": cfg.getboolean("forecast", "enabled", fallback=False),
        "online": cfg.getboolean("online", "enabled", fallback=False),
        "quakes": {"enabled": cfg.getboolean("quakes", "enabled", fallback=False),
                   "miles": cfg.get("quakes", "miles", fallback="100").strip() or "100",
                   "min_magnitude": cfg.get("quakes", "min_magnitude", fallback="2.5").strip() or "2.5"},
        "updates": {"automatic": cfg.getboolean("updates", "automatic", fallback=True),
                    "time": cfg.get("updates", "time", fallback="06:00")},
        "alerts": {k: ("" if k == "smtp_password" else cfg.get("alerts", k, fallback="")) for k in ALERT_KEYS},
        "smtp_password_set": bool(cfg.get("alerts", "smtp_password", raw=True, fallback="").strip()),
        "backup": {"path": cfg.get("backup", "path", fallback=""), "user": cfg.get("backup", "user", fallback=""),
                   "keep": cfg.get("backup", "keep", fallback="8"),
                   "password_set": bool(cfg.get("backup", "password", raw=True, fallback="").strip())},
        "publish": {"regen": cfg.getboolean("publish", "regen", fallback=False),
                    "pages": cfg.get("publish", "pages", fallback="dashboard").strip().lower() or "dashboard",
                    "every": cfg.get("publish", "every", fallback="60").strip() or "60",
                    "path": cfg.get("publish", "path", fallback=""), "user": cfg.get("publish", "user", fallback=""),
                    "password_set": bool(cfg.get("publish", "password", raw=True, fallback="").strip())},
        "buttons": button_rows(cfg),
        "buttons_follow_place": bool(button_rows(cfg)) and place.buttons_are_ours(cfg),
        "keys": sensor_keys(cfg),
    }
    current["names"] = bound_values(cfg, current["keys"])
    hub_on = cfg.has_section("hub") and cfg.getboolean("hub", "enabled", fallback=True)
    current["hub"] = hub_on
    current["acurite"] = _subscriber_sending(cfg, "acurite")
    if not hub_on:
        hub = {"found": False, "off": True, "sensors": [], "why": "The hub isn't switched on here."}
    elif leases.exists():
        hub = find_hub(leases)
    else:
        # No cable port on this computer (Docker, Windows, a Mac): the hub reaches it by its
        # server name instead, so there is no hub page to read. What it has sent is in current.json.
        hub = {"found": False, "by_name": True, "sensors": [],
               "why": "The hub is switched on here, but nothing from it yet. Press Find my hub "
                      "to send its readings to this computer; its sensors show up below "
                      "once it sends, every few minutes. This computer has to be on the same "
                      "network (the same router) as the hub."}
    heard = hub_heard(cfg)
    if heard is not None:
        hub["heard_minutes"] = heard
    return {"hub": hub, "radio": radio_state(cfg), "current": current, "heard": heard_sensors(cfg)}


def radios(usb: Path = USB) -> list[dict] | None:
    """The RTL-SDR radios plugged in, read from the kernel's list of USB devices:
    [{"name", "tv_driver"}]; tv_driver is the kernel's TV driver if it holds the radio
    (rtl_433 can't open it then). None if this computer doesn't show its USB devices
    (a Mac, Windows, or a container not given them)."""
    if not usb.is_dir():
        return None
    found = []
    for dev in sorted(usb.iterdir()):
        try:
            ids = ((dev / "idVendor").read_text().strip().lower(), (dev / "idProduct").read_text().strip().lower())
        except OSError:
            continue
        if ids not in RADIO_IDS:
            continue
        name = " ".join(_read(dev / f) for f in ("manufacturer", "product") if _read(dev / f)) or "RTL-SDR radio"
        drivers = {link.resolve().name for link in dev.glob(f"{dev.name}:*/driver") if link.exists()}
        found.append({"name": name, "tv_driver": next((d for d in TV_DRIVERS if d in drivers), "")})
    return found


def _read(path: Path) -> str:
    try:
        return re.sub(r"[^ -~]", "", path.read_text()).strip()[:60]
    except OSError:
        return ""


def radio_can_install() -> bool:
    """On Linux under the boot loader, the boot loader (root) installs rtl_433 when asked."""
    from cc0ac import release
    return sys.platform.startswith("linux") and release.boot_loader_running()


def radio_state(cfg: configparser.ConfigParser, usb: Path = USB) -> dict:
    """What the setup page shows about the radio: is rtl_433 here, is a radio plugged
    in, is capture on, which band, and when the radio last heard a sensor."""
    state = {"installed": shutil.which("rtl_433") is not None, "radios": radios(usb),
             "enabled": cfg.getboolean("capture", "enabled", fallback=False),
             "frequency": cfg.get("capture", "frequency", fallback="").strip() or "433.92M",
             "bands": BANDS, "can_install": radio_can_install(),
             "system": "windows" if sys.platform == "win32" else "macos" if sys.platform == "darwin" else "linux"}
    heard = hub_heard(cfg, receiver="radio")
    if heard is not None:
        state["heard_minutes"] = heard
    return state


def _current_json(cfg: configparser.ConfigParser) -> dict:
    try:
        path = Path(renames.folder(cfg, renames.DEFAULT_FOLDER)).expanduser() / "current.json"
        got = json.loads(path.read_text())
        return got if isinstance(got, dict) else {}
    except (OSError, ValueError):
        return {}


def hub_heard(cfg: configparser.ConfigParser, now: float | None = None, receiver: str = "hub") -> float | None:
    """Minutes since the hub (or the radio: receiver="radio") last sent anything
    (current.json's reception), or None if never. With several hubs ("hub 1", "hub 2"),
    the one heard most lately."""
    newest = None
    for s in _current_json(cfg).get("sensors") or []:
        heard = (s.get("reception") or {}) if isinstance(s, dict) else {}
        for who, r in heard.items():
            if who.split(" ", 1)[0] != receiver:
                continue
            try:
                t = datetime.fromisoformat(str((r or {}).get("last")).replace("Z", "+00:00")).timestamp()
            except ValueError:
                continue
            newest = t if newest is None else max(newest, t)
    if newest is None:
        return None
    return max(0.0, round(((time.time() if now is None else now) - newest) / 60, 1))


def heard_sensors(cfg: configparser.ConfigParser) -> list[dict]:
    """Sensors in the latest readings, [{"id", "type"}], for naming ones the hub page can't list."""
    sensors = _current_json(cfg).get("sensors") or []
    if not isinstance(sensors, list):
        return []
    return [{"id": str(s["sensor_id"]), "type": str(s.get("type") or "")}
            for s in sensors if isinstance(s, dict)
            and re.fullmatch(r"[0-9A-Za-z_-]{1,24}", str(s.get("sensor_id") or ""))
            and sensor_config.is_sensor(str(s["sensor_id"]))]


if __name__ == "__main__":       # python3 wizard.py: what the setup page would find
    print(json.dumps(find_hub(), indent=1))
