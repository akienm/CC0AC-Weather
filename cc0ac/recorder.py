"""Recording: folds each reading into current.json / current.js, history.csv and the database,
and keeps what the dashboard shows between readings (reception, strikes, pressure trend).
Every source hands its readings to record_reading(); nothing here knows which source a reading came from."""

from __future__ import annotations

import csv
import json
import logging
import sqlite3
import threading
import time
from collections import deque
from datetime import datetime, timezone
from pathlib import Path
from typing import NamedTuple, TypedDict
import dataclasses

from cc0ac import diagnostics, renames, sanity, upkeep, zambretti
from cc0ac.config import SensorNames, display_order
from cc0ac.fsutil import write_atomic
from cc0ac.source_plugins import OUTDOOR_TYPES, Reading
from cc0ac.store import (
    HISTORY_FIELDS,
    day_bounds,
    epoch_to_day,
    ignored,
    iso_to_epoch,
    open_db,
    roll_up,
    roll_up_slots,
    store_carried,
    store_reading,
    strike_rise,
)

log = logging.getLogger("acurite")

PRESSURE_TREND_S = 3 * 3600

HEARD_WINDOW_S = 3600
# One reading, many saddlebags (SPEC 5.13): a reading by another source plugin this soon after
# the one just kept for its sensor, its temperature and humidity agreeing, is that reading.
# 20 s held 96% of 16,027 hub posts against the radio's last hearing (akientiny, Dec 2026).
SAME_READING_S = 20.0
AGREE = (("temp_f", 0.5), ("humidity_pct", 1.0))


class Kept(NamedTuple):
    """What record() did with a reading: the sensor's current entry; and, when it joined
    the reading just kept (SPEC 5.13), that reading as it is now, and the fields it added."""
    entry: dict
    joined: Reading | None = None
    added: dict = {}


def _agree(a: dict, b: dict) -> bool:
    for name, within in AGREE:
        x, y = a.get(name), b.get(name)
        if isinstance(x, (int, float)) and isinstance(y, (int, float)) and abs(x - y) > within:
            return False
    return True

RECEIVERS = {"rtl_433": "radio", "acurite_access": "hub", "console": "console", "online": "online"}


def _receiver_of(source: str, receiver: str | None = None, names: dict[str, str] | None = None) -> str:
    """"radio", "hub", "console", "online", or with several hubs or dongles listed in
    config.ini the one it was: "hub 2", "radio 1" (config.receiver_names)."""
    r = receiver or ""
    named = (names or {}).get(r) or (names or {}).get(r.upper())
    if named:
        return named
    if source in RECEIVERS:
        return RECEIVERS[source]
    # A stored row knows only the receiver: "rtl_433 dongle 0", "api.weather.gov" or a hub's id.
    return "radio" if r.startswith("rtl_433") else "online" if r.startswith("api.") else "hub"


def _interval(times: list[float]) -> float | None:
    gaps = [b - a for a, b in zip(times, times[1:]) if b - a >= 2]
    if len(gaps) < 4:
        return None
    total = sum(gaps)

    def over(base: float) -> tuple[float, int]:
        # A missed reading makes a gap of two or three intervals; those still count,
        # and over many of them the whole-second rounding of the times averages out.
        steps = [(g, n) for g in gaps if 1 <= (n := round(g / base)) <= 8]
        return sum(g for g, _ in steps), sum(n for _, n in steps)

    base = sorted(gaps)[len(gaps) // 10]
    covered, n = over(base)
    long = [g for g in gaps if round(g / base) > 8]
    if len(long) >= 4 and sum(long) >= total / 2:
        # Gaps far longer than the short ones, many of them, and most of the time: a
        # rhythm of their own, after a receiver back from an outage sent its backlog
        # in a burst (the hub, 37 readings 4 s apart on 2026-11-11, then every 300 s;
        # the card said "hub 7%" for an hour). The rhythm is then the gap half the
        # time is spent in. (One long silence is not a rhythm: it stays a silence.)
        run = 0.0
        for g in sorted(gaps):
            run += g
            if run >= total / 2:
                covered, n = over(g)
                break
    return covered / n if n else None


class Reception(TypedDict, total=False):
    """How one receiver heard one sensor over the last window_s seconds (an hour unless
    [station] reception_minutes says). every_s, expected and percent need two or more
    messages; snr_db needs a radio that reports it."""
    window_s: float
    heard: int
    last: str
    every_s: float
    expected: int
    percent: int
    snr_db: float


class Recorder:
    """Everything the station remembers between readings: the latest reading of each
    sensor, how well each receiver hears each sensor, today's lightning strikes, the
    pressure trend and the open database. One lives for the whole run (run_daemon makes
    it); a test makes its own, so nothing carries over from one to the next."""

    def __init__(self, ignore_beyond_mi: float | None = None, heard_window_s: float = HEARD_WINDOW_S,
                 receivers: dict[str, str] | None = None, same_reading_s: float = SAME_READING_S) -> None:
        self._current: dict[str, dict] = {}
        # The reading just kept for each sensor, and its row, for the next source plugin's copy
        # of it to join (SPEC 5.13); [station] same_reading_seconds, 0 for never.
        self._latest: dict[str, tuple[Reading, int | None]] = {}
        self.same_reading_s = same_reading_s
        self.receivers = receivers or {}   # config.receiver_names: a hub's ID -> "hub 2"
        self.lock = threading.Lock()   # guards everything below

        # Pressure trend: the barometer is the hub's, so every sensor's reading carries
        # the same value. Forecasters read the change over 3 hours; we keep a little
        # more than that, seeded from history.csv so a restart doesn't blank the trend.
        self._pressure: deque = deque()   # (epoch seconds, inHg)
        self._pressure_seeded = False
        self._current_page: dict = {}     # derived values for the page, e.g. pressure_change_3h

        # Reception: when each receiver heard each sensor over the last hour, so the page
        # can show how many of the readings a sensor sent actually arrived. A sensor sends
        # at a steady interval of its own (an AcuRite tower about every 16 s, the hub
        # uploads every 5 min), so the interval is read from the gaps themselves: the
        # shortest common gap, refined over the gaps that are a few intervals long.
        self._heard: dict[str, dict[str, dict]] = {}   # sensor_id → receiver → {"at": deque, "snr": [..]}
        self.heard_window_s = heard_window_s           # [station] reception_minutes; an hour unset

        # Lightning: a sensor keeps a running count of the strikes it has heard, which
        # goes on from wherever it was (and starts again when its batteries come out), so
        # the number it sends is not today's strikes. The page shows the strikes counted
        # since local midnight: each rise in the count, and the whole count when it is
        # smaller than the last one (it started again). Seeded from the store, so a
        # restart doesn't lose the day's strikes. A count the source already keeps per
        # day comes out the same. A new time of the last strike counts as at least one
        # strike, whatever the count did. A rise also stamps last_strike_heard, our own
        # time for it, which the lightning alert reads (alerts.py). A strike farther than
        # ignore_beyond_mi ([lightning] in config.ini) is not counted, and the card keeps
        # showing the last one that was.
        self._strikes: dict[str, dict] = {}   # sensor_id → {"day", "today", "last", "at", "rose", "kept"}
        self.ignore_beyond_mi = ignore_beyond_mi

        self._db: sqlite3.Connection | None = None
        self._rolled_through: str | None = None   # local day daily summaries were last brought up to
        self._slotted_through: int | None = None  # half-hour (epoch // 1800) they were last brought up to

    def _note_heard(self, sensor_id: str, who: str, epoch: float, snr: float | None = None) -> None:
        h = self._heard.setdefault(sensor_id, {}).setdefault(who, {"at": deque(), "snr": deque(), "since": epoch})
        h["at"].append(epoch)
        if snr is not None:
            h["snr"].append((epoch, snr))

    def seed_heard(self, db_path: Path | None, now: float) -> None:
        """The last hour from the store, so a restart doesn't zero the counts. Two
        hours are read: a sensor heard before the hour began is not a new one."""
        if db_path is None or not db_path.exists():
            return
        since = datetime.fromtimestamp(now - 2 * self.heard_window_s, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        try:
            con = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True, timeout=10)
            rows = con.execute("SELECT sensor_id, hub_id, received_utc FROM readings WHERE received_utc >= ?"
                               " ORDER BY received_utc", (since,)).fetchall()
            try:   # the bags carried after a reading's first (SPEC 5.13): heard by those receivers too
                rows += con.execute("SELECT r.sensor_id, c.receiver, c.received_utc FROM carried c"
                                    " JOIN readings r ON r.rowid = c.reading_id WHERE c.received_utc >= ?",
                                    (since,)).fetchall()
                rows.sort(key=lambda r: r[2])
            except sqlite3.OperationalError:   # a database from before 1.8.21
                pass
            con.close()
        except sqlite3.Error as exc:
            log.warning("Reception counts start empty, the store is unreadable: %s", exc)
            return
        for sid, receiver, at in rows:
            self._note_heard(sid, _receiver_of("", receiver, self.receivers), iso_to_epoch(at))

    def reception(self, sensor_id: str, now: float) -> dict[str, Reception]:
        """{receiver: Reception} for the last hour."""
        out: dict[str, Reception] = {}
        for who, h in self._heard.get(sensor_id, {}).items():
            while h["at"] and h["at"][0] < now - self.heard_window_s:
                h["at"].popleft()
            while h["snr"] and h["snr"][0][0] < now - self.heard_window_s:
                h["snr"].popleft()
            if not h["at"]:
                continue
            times = list(h["at"])
            every = _interval(times)
            r: Reception = {"window_s": self.heard_window_s, "heard": len(times), "last": datetime.fromtimestamp(times[-1], timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}
            if every:
                # A sensor first heard less than an hour ago is expected only since then,
                # and that first reading is one more than the gaps after it.
                new = h["since"] > now - self.heard_window_s
                span = now - h["since"] if new else self.heard_window_s
                r["every_s"] = round(every, 1)
                r["expected"] = max(1, round(span / every) + (1 if new else 0))
                r["percent"] = min(100, round(100 * len(times) / r["expected"]))
            if h["snr"]:
                r["snr_db"] = round(sorted(s for _, s in h["snr"])[len(h["snr"]) // 2], 1)
            out[who] = r
        return out

    def _seed_pressure(self, history: Path, now: float) -> None:
        """Load the last few hours of pressure from the tail of history.csv."""
        if not history.exists():
            return
        # Read back until the tail reaches past the trend's window: with many sensors
        # 256 KB is only an hour or two, and the trend would be blank that long.
        size, chunk = history.stat().st_size, 256 * 1024
        while True:
            with history.open("rb") as f:
                f.seek(max(0, size - chunk))
                tail = f.read().decode("utf-8", errors="replace").splitlines()[1:]
            first = next((r["timestamp"] for r in csv.DictReader(tail[:5], fieldnames=HISTORY_FIELDS)), None)
            try:
                covered = first is not None and now - iso_to_epoch(first) > PRESSURE_TREND_S * 1.2
            except (TypeError, ValueError):
                covered = False
            if covered or chunk >= size or chunk >= 64 * 1024 * 1024:
                break
            chunk *= 4
        for row in csv.DictReader(tail, fieldnames=HISTORY_FIELDS):
            try:
                t, p = iso_to_epoch(row["timestamp"]), float(row["pressure_inhg"])
            except (TypeError, ValueError):
                continue
            if now - t <= PRESSURE_TREND_S * 1.2:
                self._pressure.append((t, p))

    def _pressure_change(self, now: float, value: float) -> float | None:
        """inHg change since about 3 hours ago, or None until we have that much."""
        self._pressure.append((now, value))
        while self._pressure and now - self._pressure[0][0] > PRESSURE_TREND_S * 1.2:
            self._pressure.popleft()
        then = [p for t, p in self._pressure if now - t >= PRESSURE_TREND_S * 0.9]
        return round(value - then[-1], 2) if then else None

    def _write_snapshot(self, write_path: Path, sensors: SensorNames, page: dict | None, written: str, hub: str) -> None:
        """current.json / current.js from self._current, less the sensors the pages
        leave out (sensors.hidden); the caller holds self.lock."""
        now = time.time()
        left_out = getattr(sensors, "hidden", frozenset())
        shown = [e for e in self._current.values() if str(e["sensor_id"]).lower() not in left_out]
        for e in shown:
            e["reception"] = self.reception(e["sensor_id"], now)
        snapshot = {"written": written, "hub": hub,
                    **{k: v for k, v in (page or {}).items() if v},
                    **{k: v for k, v in self._current_page.items() if v is not None},
                    "warnings": (warned := upkeep.problems(diagnostics.BOOT_ROOT) + upkeep.low_batteries(shown)),
                    # The same, each with what to do, and sensors mostly missed: the page's 🛠️ System advisories.
                    # The reception lines stay off "warnings", which the alerts send on (alerts.check_upkeep).
                    "advisories": upkeep.stamped(upkeep.advisories(
                        warned + upkeep.weak_reception(shown) + upkeep.publish_problems()), write_path),
                    "sensors": sorted(shown,
                                      key=lambda e: display_order(sensors, e["sensor_id"], e["name"]))}
        body = json.dumps(snapshot, indent=1)
        write_atomic(write_path / "current.json", body)
        # current.js lets the dashboard load the data with a <script> tag, which
        # works from a file:// URL and from any static host without CORS.
        write_atomic(write_path / "current.js", f"window.ACURITE_CURRENT = {body};\n")

    def refresh_snapshot(self, write_path: Path, sensors: SensorNames, page: dict | None) -> None:
        """At start, carry the last snapshot's sensors over and write it again with
        the settings just read. A change in config.ini (buttons, names, sensor
        order, title) then shows at once rather than at the next reading, and the
        first reading after a restart doesn't leave the other sensors off the page."""
        try:
            old = json.loads((write_path / "current.json").read_text())
        except (OSError, ValueError):
            return
        left_out = getattr(sensors, "hidden", frozenset())
        dropped = False
        had = {e.get("sensor_id") for e in old.get("sensors", []) if isinstance(e, dict)}
        with self.lock:
            for entry in old.get("sensors", []):
                sid = entry.get("sensor_id") if isinstance(entry, dict) else None
                if isinstance(sid, str) and renames.sensor_id(sid) != sid:
                    # A snapshot written before the 1.8.23 names (issue #16): carried under its
                    # new name, or not at all when the new name is there already.
                    dropped = True
                    if renames.sensor_id(sid) in had:
                        continue
                    sid = entry["sensor_id"] = renames.sensor_id(sid)
                if isinstance(sid, str) and sid.lower() in left_out:
                    dropped = True      # hidden since the last snapshot: written again without it
                    continue
                if sid and isinstance(entry.get("fields"), dict):
                    entry["name"] = sensors.get(sid, entry.get("name") or f"{entry.get('type', 'unknown')} {sid}")
                    self._current.setdefault(sid, entry)
            # The outlook comes from the barometer, which only the hub sends (about every
            # 5 minutes); without these the card would lack it until the hub is next heard.
            for key in ("pressure_change_3h", "zambretti"):
                if old.get(key) is not None:
                    self._current_page.setdefault(key, old[key])
            if self._current or dropped:
                self._write_snapshot(write_path, sensors, page, old.get("written", ""), old.get("hub", ""))

    def _count_strikes(self, sensor_id: str, count: int, day: str, struck_at: str | None = None,
                       mi: float | None = None) -> int:
        s = self._strikes.setdefault(sensor_id, {"day": day, "today": 0, "last": None, "at": None})
        if s["day"] != day:
            s["day"], s["today"] = day, 0
        grew = strike_rise(s["last"], count, s["at"], struck_at)
        if ignored(mi, self.ignore_beyond_mi):
            grew = 0
        elif grew:
            s["kept"] = {"last_strike_mi": mi, "last_strike_ts": struck_at}
        s["today"] += grew
        s["last"], s["rose"] = count, grew > 0
        if struck_at:
            s["at"] = struck_at
        return s["today"]

    def _seed_strikes(self, db_path: Path | None, sensor_id: str, now: float) -> None:
        """Today's counts for one sensor from the store, and the last one before midnight."""
        self._strikes.pop(sensor_id, None)
        if db_path is None or not db_path.exists():
            return
        day = epoch_to_day(now)
        midnight = day_bounds(day)[0]
        try:
            con = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True, timeout=10)
            before = con.execute("SELECT strike_count, last_strike_ts, last_strike_mi FROM readings WHERE sensor_id = ? AND strike_count IS NOT NULL"
                                 " AND received_utc < ? ORDER BY received_utc DESC LIMIT 1",
                                 (sensor_id, midnight)).fetchall()
            today = con.execute("SELECT strike_count, last_strike_ts, last_strike_mi FROM readings WHERE sensor_id = ? AND strike_count IS NOT NULL"
                                " AND received_utc >= ? ORDER BY received_utc", (sensor_id, midnight)).fetchall()
            con.close()
        except sqlite3.Error as exc:
            log.warning("Strikes today start at 0, the store is unreadable: %s", exc)
            return
        if before:
            self._strikes[sensor_id] = {"day": day, "today": 0, "last": before[0][0], "at": before[0][1]}
        for count, at, mi in today:
            self._count_strikes(sensor_id, count, day, at, mi)

    def _joins(self, reading: Reading) -> tuple[Reading, int | None] | None:
        """The reading just kept for this sensor, if this one is it, carried by another
        source plugin (SPEC 5.13); None when it is a reading of its own."""
        if self.same_reading_s <= 0:
            return None
        kept = self._latest.get(reading.sensor_id)
        if kept is None:
            return None
        before = kept[0]
        carried = {b.get("source_plugin") for b in before.saddlebags}
        if any(b.get("source_plugin") in carried for b in reading.saddlebags):
            return None
        if abs(iso_to_epoch(reading.received_utc) - iso_to_epoch(before.received_utc)) > self.same_reading_s:
            return None
        return kept if _agree(before.fields, reading.fields) else None

    def record_reading(self, reading: Reading, write_path: Path, sensors: SensorNames, page: dict | None = None,
                       db_path: Path | None = None) -> dict:
        """record(), the sensor's current entry only."""
        return self.record(reading, write_path, sensors, page, db_path).entry

    def record(self, reading: Reading, write_path: Path, sensors: SensorNames, page: dict | None = None,
               db_path: Path | None = None) -> Kept:
        """Fold one reading into current.json / current.js, append history.csv,
        and store it in the database at db_path. Returns the sensor's current entry,
        and, when it was a reading already kept, carried by another source plugin (SPEC
        5.13), that reading with this one's saddlebag added and the fields it added.

        page: settings the dashboard reads from the data file (it cannot read
        config.ini), e.g. {"lower_buttons": [{"label": ..., "url": ...}]}; empty values are left out."""
        sensor_id = reading.sensor_id
        kind = reading.type or "unknown"
        with self.lock:
            join = self._joins(reading)
            if join is None:
                now, fields, suspect, merged = reading.received_utc, reading.fields, reading.suspect, None
            else:
                kept, row = join
                had = set(kept.fields) | set(kept.suspect)
                fields = {k: v for k, v in reading.fields.items() if k not in had and v is not None}
                suspect = {k: v for k, v in reading.suspect.items() if k not in had}
                merged = dataclasses.replace(kept, fields={**kept.fields, **fields},
                                             suspect={**kept.suspect, **suspect},
                                             saddlebags=[*kept.saddlebags, *reading.saddlebags])
                now = kept.received_utc
                kind = kept.type or kind
            stored = self._fold(reading, sensor_id, kind, now, fields, suspect, write_path, sensors, page, db_path,
                                merged, join[1] if join else None)
            self._latest[sensor_id] = (merged, join[1]) if merged else (reading, stored)
            return Kept(self._current[sensor_id], merged, fields if merged else {})

    def _fold(self, reading: Reading, sensor_id: str, kind: str, now: str, fields: dict, suspect: dict,
              write_path: Path, sensors: SensorNames, page: dict | None, db_path: Path | None,
              merged: Reading | None, row: int | None) -> int | None:
        """record()'s work, under the lock: fields are the reading's own, or only those it
        added to the one it joined (merged). Returns the new row's id, if one was stored."""
        stored = None
        if not self._pressure_seeded:
            self._seed_pressure(write_path / "history.csv", iso_to_epoch(now))
            self._pressure_seeded = True
        if isinstance(fields.get("pressure_inhg"), (int, float)):
            self._current_page["pressure_change_3h"] = self._pressure_change(iso_to_epoch(now), float(fields["pressure_inhg"]))
        entry = self._current.setdefault(sensor_id, {"sensor_id": sensor_id, "type": kind, "fields": {}})
        entry["name"] = sensors.get(sensor_id) or reading.name or entry.get("name") or f"{kind} {sensor_id}"
        entry["type"] = kind
        entry["updated"] = now
        entry["fields"].update(fields)
        # What sanity.py held back: shown beside the last believed value until a
        # reading of that field is believed again.
        held = entry.setdefault("suspect", {})
        for name in fields:
            held.pop(name, None)
        for name, h in suspect.items():
            held[name] = {**h, "since": held.get(name, {}).get("since", now)}
        if not held:
            del entry["suspect"]
        if isinstance(fields.get("strike_count"), (int, float)):
            if sensor_id not in self._strikes:
                self._seed_strikes(db_path, sensor_id, iso_to_epoch(now))
            entry["fields"]["strikes_today"] = self._count_strikes(sensor_id, fields["strike_count"], epoch_to_day(iso_to_epoch(now)),
                                                             fields.get("last_strike_ts"), fields.get("last_strike_mi"))
            if self._strikes[sensor_id]["rose"]:
                entry["fields"]["last_strike_heard"] = now
            if ignored(fields.get("last_strike_mi"), self.ignore_beyond_mi):
                for name in ("last_strike_mi", "last_strike_ts"):
                    kept = (self._strikes[sensor_id].get("kept") or {}).get(name)
                    if kept is None:
                        entry["fields"].pop(name, None)
                    else:
                        entry["fields"][name] = kept
        if reading.channel:
            entry["channel"] = reading.channel
        # Reception, from the saddlebags (SPEC 5.2): each source plugin that carried
        # this reading heard it, through its own receiver.
        for bag in reading.saddlebags:
            self._note_heard(sensor_id, _receiver_of(bag["source_plugin"], bag["receiver"], self.receivers),
                             iso_to_epoch(bag["received_utc"]), bag.get("snr_db"))
        if isinstance(fields.get("pressure_inhg"), (int, float)):
            # Wind under 1 mph has no direction worth counting.
            calm = not (entry["fields"].get("wind_mph") or 0) >= 1
            self._current_page["zambretti"] = zambretti.outlook(
                float(fields["pressure_inhg"]), self._current_page.get("pressure_change_3h"),
                datetime.now().month, None if calm else entry["fields"].get("wind_dir_deg"),
                ((page or {}).get("station") or {}).get("latitude", 0) >= 0)
        self._write_snapshot(write_path, sensors, page, now, reading.receiver or "")
        history = write_path / "history.csv"
        exists = history.exists()
        if fields or merged is None:   # a joining copy that added nothing has nothing to add here
            with history.open("a", newline="", encoding="utf-8") as f:
                w = csv.DictWriter(f, fieldnames=HISTORY_FIELDS, extrasaction="ignore")
                if not exists:
                    w.writeheader()
                w.writerow({"timestamp": now, "sensor_id": sensor_id,
                            "sensor_name": entry["name"], "type": kind, **fields})
        if db_path is not None:
            try:
                if self._db is None:
                    self._db = open_db(db_path)
                if merged is None:
                    stored = store_reading(self._db, reading)
                elif row is not None:
                    store_carried(self._db, row, fields, merged.suspect, reading)
                # The first reading of a new day sums up the days just finished.
                day = epoch_to_day(iso_to_epoch(now))
                if day != self._rolled_through:
                    n = roll_up(self._db, iso_to_epoch(now))
                    if n:
                        log.info("Daily summaries: %d day(s) summed up", n)
                    self._rolled_through = day
                # Each finished half-hour, for the charts (store.slots); the first
                # time, the whole history a week per reading, so none waits long.
                slot = int(iso_to_epoch(now)) // 1800
                if slot != self._slotted_through:
                    if roll_up_slots(self._db, iso_to_epoch(now), most_s=7 * 86400):
                        self._slotted_through = slot
            except sqlite3.Error as exc:
                log.error("Store failed: %s (%s raw=%s)", exc, reading.source_plugin, reading.raw)
        return stored

    def close(self) -> None:
        """Let go of the database (a test removes its folder afterwards)."""
        with self.lock:
            if self._db is not None:
                self._db.close()
                self._db = None
            self._rolled_through = None

    def reference_temp(self, sensor_id: str, now: float) -> float | None:
        """The other outdoor sensors' temperature now, for sanity.py to compare with."""
        with self.lock:
            entries = [{**e, "epoch": iso_to_epoch(e["updated"]), "outdoor": e.get("type") in OUTDOOR_TYPES}
                       for e in self._current.values() if e.get("updated")]
        return sanity.reference(entries, sensor_id, now)
