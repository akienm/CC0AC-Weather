"""
How much snow today, when the station's own rain gauge can't say.

An Atlas's rain gauge has no heater: snow sits in its funnel, blows out of it, and counts
late or not at all as it melts. Akien 2026-12-22, the morning it snowed: "is there any way
we can check that against external sources and make a guesstimate as to what we actually
get today?" Two outside numbers, side by side under the station's rain:

  - the Weather Service's snowfall for today at your grid square (forecastGridData
    snowfallAmount, the same grid forecast_check keeps), hours already past included;
  - the water the nearest airport measured since midnight: its METAR's hourly precipitation
    group, from the Aviation Weather Center (also NOAA, current to the minute, where
    api.weather.gov's copy ran 45 minutes behind and dropped reports that morning).

An airport's reports between hours carry precipitation since its last hourly report, not
since the one before: KSVC that morning said 0.02, 0.06, then 0.07 at its hourly. So only
each hour's last word counts: the hourly ones, and the newest report of the hour under way.
That morning the hourly ones summed to 0.08, matching the airport's own 3-hour total.

Both are guesses about your yard (n=1, 12-22: the grid said 0.7 in, Open-Meteo's model 1.0,
the board on the porch 1.25), which is why what you measured yourself (measured.py) sits
beside them on the page.
"""

from __future__ import annotations

import json
import urllib.request
from datetime import date, datetime
from typing import Any

from cc0ac import forecast_check

AWC_METAR = "https://aviationweather.gov/api/data/metar?ids={station}&hours=26&format=json"


def forecast_today(props: dict, day: date) -> float | None:
    """Inches of snow the grid gives for the local day `day`; None if it has no snowfall layer."""
    layer = props.get("snowfallAmount")
    if not layer or not layer.get("values"):
        return None
    hourly = forecast_check._hourly(layer, spread=True)
    hours = forecast_check._hours(forecast_check._local(day), forecast_check._local(day, 24))
    return round(sum(hourly.get(h, 0.0) for h in hours), 2)


def _when(m: dict) -> float | None:
    t = m.get("obsTime")
    if isinstance(t, (int, float)):
        return float(t)
    try:
        return datetime.fromisoformat(str(m.get("reportTime", "")).replace("Z", "+00:00")).timestamp()
    except ValueError:
        return None


def _hourly_report(m: dict) -> bool:
    """A routine hourly METAR: its report time is on the hour (observed a few minutes before)."""
    return str(m.get("reportTime", ""))[14:16] == "00"


def airport_water(metars: list[dict], since: float) -> dict:
    """The METARs (Aviation Weather Center JSON) → {water_in, snowing, reports, latest}
    for precipitation observed after `since` (epoch: your local midnight)."""
    rows = sorted(((t, m) for m in metars if (t := _when(m)) is not None and t > since), key=lambda r: r[0])
    total, pending, snowing, wx = 0.0, None, False, ""
    for _t, m in rows:
        amount = m.get("precip")
        if _hourly_report(m):
            total += float(amount or 0)
            pending = None
        elif amount is not None:
            pending = float(amount)          # since the last hourly; a later one replaces it
        wx = m.get("wxString") or ""
        snowing |= "SN" in wx or "SG" in wx or "PL" in wx
    if pending is not None:
        total += pending
    return {"water_in": round(total, 2), "snowed": snowing, "now": wx,
            "reports": len(rows), "latest": rows[-1][1].get("reportTime") if rows else None}


def fetch_metars(station: str, contact: str) -> list[dict]:
    req = urllib.request.Request(AWC_METAR.format(station=station),
                                 headers={"User-Agent": f"CC0AC-Weather ({contact})", "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        body = resp.read()
    doc: Any = json.loads(body) if body.strip() else []
    if not isinstance(doc, list):
        raise ValueError("the Aviation Weather Center answered something other than a list of reports")
    return doc
