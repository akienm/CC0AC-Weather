"""Where the station is, from a ZIP/postal code or a full address (Akien 2026-12-15: "most folks
won't know their longitude and latitude"). The setup page asks; this looks it up.

- A postal code goes to Open-Meteo's geocoder (free, no key; the station already uses
  Open-Meteo for the forecast and the air). Better privacy: a town, not a house.
- A full address goes to the US Census Bureau's geocoder (free, no key, US only), then, if
  it finds nothing, to OpenStreetMap's (worldwide; light use only, which a setup page is).
  The page says so beside the box before anything is sent.
- Either way the elevation and the time zone come from Open-Meteo at the point found: the
  height of that spot, not of the town's centre.

The address itself is never stored: the setup page keeps only a salted fingerprint of it
(so the same address isn't looked up again) and the day it was looked up."""
from __future__ import annotations

import hashlib
import json
import re
import secrets
import urllib.parse
import urllib.request
from datetime import date

GEOCODE = "https://geocoding-api.open-meteo.com/v1/search"
POINT = "https://api.open-meteo.com/v1/forecast"
CENSUS = "https://geocoding.geo.census.gov/geocoder/locations/onelineaddress"
OSM = "https://nominatim.openstreetmap.org/search"
AGENT = "CC0AC-Weather station (github.com/akienm/CC0AC-Weather)"
FT_PER_M = 3.28084
MAX_PLACES = 5


def _get(url: str, params: dict, timeout: float = 15) -> object:
    req = urllib.request.Request(f"{url}?{urllib.parse.urlencode(params)}", headers={"User-Agent": AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read())


def _feet(metres: object) -> int | None:
    try:
        return round(float(metres) * FT_PER_M)
    except (TypeError, ValueError):
        return None


def _place(label: str, lat: float, lon: float, elevation_m: object = None, timezone: str = "") -> dict:
    return {"label": label, "latitude": round(float(lat), 5), "longitude": round(float(lon), 5),
            "elevation_ft": _feet(elevation_m), "timezone": timezone or ""}


def at_point(place: dict, get=_get) -> dict:
    """The elevation and time zone at the place's exact point (Open-Meteo, 90 m terrain)."""
    try:
        got = get(POINT, {"latitude": place["latitude"], "longitude": place["longitude"], "timezone": "auto"})
    except (OSError, ValueError):
        return place
    if isinstance(got, dict):
        place = {**place, "elevation_ft": _feet(got.get("elevation")) or place["elevation_ft"],
                 "timezone": got.get("timezone") or place["timezone"]}
    return place


def by_postal(code: str, get=_get) -> list[dict]:
    """Places with this postal code (one, or a few when it is used in more than one country)."""
    code = code.strip()
    if not re.fullmatch(r"[0-9A-Za-z][0-9A-Za-z -]{1,11}", code):
        raise ValueError("That doesn't look like a ZIP or postal code.")
    got = get(GEOCODE, {"name": code, "count": MAX_PLACES, "format": "json"})
    places = []
    for r in (got.get("results") or []) if isinstance(got, dict) else []:
        label = ", ".join(x for x in (r.get("name"), r.get("admin1"), r.get("country")) if x)
        places.append(_place(label, r["latitude"], r["longitude"], r.get("elevation"), r.get("timezone", "")))
    return [at_point(p, get) for p in places]


def by_address(text: str, get=_get) -> list[dict]:
    """The US Census Bureau's matches for this address; if none, OpenStreetMap's."""
    text = " ".join(text.split())
    if not 5 <= len(text) <= 200:
        raise ValueError("Type the whole address: number, street, town, and ZIP or postal code.")
    places = []
    try:
        got = get(CENSUS, {"address": text, "benchmark": "Public_AR_Current", "format": "json"})
        for m in got["result"]["addressMatches"][:MAX_PLACES]:
            places.append(_place(m["matchedAddress"], m["coordinates"]["y"], m["coordinates"]["x"]))
    except (OSError, ValueError, KeyError, TypeError):
        pass
    if not places:
        got = get(OSM, {"q": text, "format": "jsonv2", "limit": MAX_PLACES})
        for r in got if isinstance(got, list) else []:
            places.append(_place(r.get("display_name", text), r["lat"], r["lon"]))
    return [at_point(p, get) for p in places]


def fingerprint(text: str, salt: str | None = None) -> str:
    """"salt:hash" of an address, so the same address is known again without keeping it.
    The salt is this station's own, so the hash can't be checked against a list of addresses
    made anywhere else."""
    salt = salt or secrets.token_hex(8)
    norm = " ".join(text.lower().split())
    return f"{salt}:{hashlib.sha256(f'{salt}:{norm}'.encode()).hexdigest()[:32]}"


def same_address(text: str, stored: str) -> bool:
    """Whether `text` is the address `stored` (fingerprint:YYYY-MM-DD) was made from."""
    salt, _, rest = stored.partition(":")
    digest = rest.split(":", 1)[0]
    return bool(salt and digest) and fingerprint(text, salt) == f"{salt}:{digest}"


def stamp(text: str, salt: str | None = None, today: date | None = None) -> str:
    """What config.ini keeps for a looked-up address: fingerprint and day."""
    return f"{fingerprint(text, salt)}:{(today or date.today()).isoformat()}"
