"""Earthquakes near the station, from the USGS catalogue (quakes.json, quakes.js).

What this is for: "that was right beneath us, no wonder it was so strong". It is a
record of what already happened, never a warning: by the time USGS lists a quake,
its shaking is over.

The USGS FDSN event service (earthquake.usgs.gov/fdsnws/event/1/; public domain, no
key) answers for a circle around the station. On its first run the station fills in
BACKFILL_YEARS of the catalogue, a year a request, so the charts start full; after
that it asks every EVERY_S for what USGS added or revised since the newest it has
(a first magnitude is often revised within the hour). Each quake is kept once, by
its USGS id, in the quakes table beside readings (store.open_quakes).

The dashboard's line shows a quake that was likely felt here: Atkinson and Wald's
(2007) estimate of the shaking intensity (MMI) at the station, from the magnitude,
the distance and the depth, at FELT_MMI or more ("felt by a few people at rest").
"""

from __future__ import annotations

import json
import logging
import math
import sqlite3
import time
import urllib.parse
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from cc0ac import store
from cc0ac.fsutil import write_atomic

log = logging.getLogger("acurite")

USGS_API = "https://earthquake.usgs.gov/fdsnws/event/1/query"
EVERY_S = 120            # [quakes] every
FLOOR_S = 60
RETRY_S = 600
BACKFILL_YEARS = 10
MILES = 100.0            # [quakes] miles: the circle around the station
MIN_MAGNITUDE = 2.5      # [quakes] min_magnitude: about where people nearby notice one
FELT_MMI = 2.5           # the dashboard's line: likely felt here
LINE_HOURS = 24          # how long the line stays
CARD_DAYS = 7            # the card: the last week
KM_PER_MI = 1.609344
YEAR_S = 365.25 * 86400

COMPASS = ["N", "NNE", "NE", "ENE", "E", "ESE", "SE", "SSE", "S", "SSW", "SW", "WSW", "W", "WNW", "NW", "NNW"]


def distance_bearing(lat: float, lon: float, qlat: float, qlon: float) -> tuple[float, float]:
    """Great-circle km from the station to the quake, and the bearing to it (degrees from north)."""
    p1, p2 = math.radians(lat), math.radians(qlat)
    dl = math.radians(qlon - lon)
    a = math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    km = 2 * 6371.0088 * math.asin(min(1.0, math.sqrt(a)))
    y = math.sin(dl) * math.cos(p2)
    x = math.cos(p1) * math.sin(p2) - math.sin(p1) * math.cos(p2) * math.cos(dl)
    return km, (math.degrees(math.atan2(y, x)) + 360) % 360


def compass(bearing: float) -> str:
    return COMPASS[int((bearing + 11.25) // 22.5) % 16]


def intensity(mag: float, km: float, depth_km: float) -> float:
    """Atkinson & Wald (2007), California: the estimated shaking (MMI) at the station.
    R is the hypocentral distance with a 14 km near-source term; it is an estimate for
    a typical site, so soft ground shakes more and rock less."""
    hypo = math.sqrt(km * km + max(0.0, depth_km) ** 2)
    r = math.sqrt(hypo * hypo + 14.0 * 14.0)
    b = max(0.0, math.log10(r / 30.0))
    m = mag - 6.0
    return (12.27 + 2.270 * m + 0.1304 * m * m - 1.30 * math.log10(r) - 0.0007070 * r
            + 1.95 * b - 0.577 * mag * math.log10(r))


def query_url(lat: float, lon: float, miles: float, min_mag: float, start: float, end: float | None = None,
              updated_after: float | None = None) -> str:
    """The station's place to 2 decimals (about a kilometre): enough for a 100-mile circle, and no closer."""
    q = {"format": "geojson", "latitude": f"{lat:.2f}", "longitude": f"{lon:.2f}",
         "maxradiuskm": f"{miles * KM_PER_MI:.1f}", "minmagnitude": f"{min_mag:g}",
         "starttime": _iso(start), "orderby": "time-asc", "eventtype": "earthquake"}
    if end is not None:
        q["endtime"] = _iso(end)
    if updated_after is not None:
        q["updatedafter"] = _iso(updated_after)
    return USGS_API + "?" + urllib.parse.urlencode(q)


def _iso(t: float) -> str:
    return datetime.fromtimestamp(t, timezone.utc).strftime("%Y-%m-%dT%H:%M:%S")


def parse(doc: dict, lat: float, lon: float) -> list[dict]:
    """USGS's GeoJSON as rows for the quakes table, with distance, bearing and the estimate here."""
    rows = []
    for f in doc.get("features") or []:
        p, g = f.get("properties") or {}, (f.get("geometry") or {}).get("coordinates") or []
        if p.get("mag") is None or len(g) < 2 or p.get("time") is None:
            continue
        qlon, qlat = float(g[0]), float(g[1])
        depth = float(g[2]) if len(g) > 2 and g[2] is not None else 0.0
        km, bearing = distance_bearing(lat, lon, qlat, qlon)
        mag = float(p["mag"])
        rows.append({"id": str(f.get("id")), "time_utc": int(p["time"]) // 1000,
                     "updated_utc": int(p.get("updated") or p["time"]) // 1000, "mag": round(mag, 2),
                     "mag_type": p.get("magType") or "", "place": p.get("place") or "", "lat": qlat, "lon": qlon,
                     "depth_km": round(depth, 2), "url": p.get("url") or "", "status": p.get("status") or "",
                     "dist_km": round(km, 2), "bearing": round(bearing, 1),
                     "mmi": round(intensity(mag, km, depth), 2)})
    return rows


def signature(lat: float, lon: float, miles: float, min_mag: float) -> str:
    """What the quakes were asked for: a moved station or a new circle starts over."""
    return f"{lat:.2f},{lon:.2f},{miles:g},{min_mag:g}"


def ask(lat: float, lon: float, miles: float, min_mag: float, contact: str, memory: dict, now: float,
        get) -> tuple[list[dict], list[str], dict]:
    """One round of asking USGS (the source plugin's half, source_plugins/usgs_quakes.py): a year of
    the backfill if any is left, then what USGS added or revised since the last round.
    `memory` is how far the asking has got; a new circle starts it over. Returns the
    quakes, the addresses asked, and the memory after the round. Stores nothing."""
    sig = signature(lat, lon, miles, min_mag)
    if memory.get("signature") != sig:
        memory = {"signature": sig, "backfilled_to": now, "polled_to": now - 30 * 86400}
    memory = dict(memory)
    rows: list[dict] = []
    asked: list[str] = []
    back = float(memory["backfilled_to"])
    if back > now - BACKFILL_YEARS * YEAR_S:
        start = max(now - BACKFILL_YEARS * YEAR_S, back - YEAR_S)
        url = query_url(lat, lon, miles, min_mag, start, back)
        rows += parse(get(url, contact), lat, lon)
        asked.append(url)
        memory["backfilled_to"] = start
    # What USGS added or revised since the last poll; a revision of an older quake comes too.
    polled = float(memory["polled_to"])
    url = query_url(lat, lon, miles, min_mag, min(polled, now - 30 * 86400), updated_after=polled - 300)
    rows += parse(get(url, contact), lat, lon)
    asked.append(url)
    memory["polled_to"] = now
    return rows, asked, memory


def backfilling(memory: dict, now: float) -> bool:
    return float(memory.get("backfilled_to", 0)) > now - BACKFILL_YEARS * YEAR_S


def take(con: sqlite3.Connection, signature_: str, rows: list[dict]) -> int:
    """The database's half: keep each quake once, by its USGS id. Quakes asked for another
    circle than the stored ones were go first. Returns how many were stored."""
    store.open_quakes(con)
    if store.quake_state(con, "signature") != signature_:
        con.execute("DELETE FROM quakes")
        store.set_quake_state(con, "signature", signature_)
    n = store.store_quakes(con, rows)
    con.commit()
    return n


def summary(con: sqlite3.Connection, miles: float, min_mag: float, now: float) -> dict:
    """quakes.json: the circle, the likely-felt quakes of the last LINE_HOURS, the last CARD_DAYS."""
    def item(r):
        (qid, t, mag, mag_type, place, depth, url, km, bearing, mmi) = r
        return {"id": qid, "t": t, "mag": mag, "mag_type": mag_type, "place": place, "depth_km": depth, "url": url,
                "mi": round(km / KM_PER_MI, 1), "bearing": bearing, "dir": compass(bearing), "mmi": mmi}
    store.open_quakes(con)
    cols = "id, time_utc, mag, mag_type, place, depth_km, url, dist_km, bearing, mmi"
    week = [item(r) for r in con.execute(
        f"SELECT {cols} FROM quakes WHERE time_utc >= ? ORDER BY time_utc DESC LIMIT 200",
        [int(now - CARD_DAYS * 86400)])]
    felt = [q for q in week if q["t"] >= now - LINE_HOURS * 3600 and q["mmi"] >= FELT_MMI]
    total = con.execute("SELECT count(*), min(time_utc) FROM quakes").fetchone()
    return {"source": "USGS", "miles": miles, "min_magnitude": min_mag, "felt_mmi": FELT_MMI,
            "felt": felt, "week": week, "stored": total[0], "since": total[1]}


def write(write_path: Path, doc: dict) -> None:
    body = json.dumps(doc, indent=1)
    write_atomic(write_path / "quakes.json", body)
    write_atomic(write_path / "quakes.js", f"window.ACURITE_QUAKES = {body};\n")


# What quakes.json says besides the quakes: the last good round and the last error. The
# database subscriber keeps it while the station runs, one per folder written.
_OUT: dict[str, dict] = {}


def record(reading: Any, write_path: Path, db_path: Path | None, cfg: Any = None) -> None:
    """The database subscriber, handed a reading of the sensor `quakes` (SPEC 5.2): its
    quakes into the quakes table, then quakes.json. A reading whose source plugin failed
    (its saddlebag carries the error) stores nothing and the file says why."""
    doc = reading.doc or {}
    bag = (reading.saddlebags or [{}])[0]
    out = _OUT.setdefault(str(write_path), {"errors": {}})
    if db_path is None:
        log.warning("Earthquakes need the station's database ([storage]); none stored")
        return
    con = sqlite3.connect(db_path, timeout=30)
    try:
        error = bag.get("error")
        if error:
            out["errors"]["quakes"] = f"{bag.get('received_utc') or ''}: {error}"
        else:
            take(con, doc.get("signature", ""), doc.get("quakes") or [])
            out["errors"].pop("quakes", None)
            out["updated"] = bag.get("received_utc")
        miles, min_mag = doc.get("miles", MILES), doc.get("min_magnitude", MIN_MAGNITUDE)
        out.update(summary(con, miles, min_mag, time.time()))
    finally:
        con.close()
    out["written"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    write(write_path, out)
