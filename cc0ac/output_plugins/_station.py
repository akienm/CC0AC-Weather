"""
What the weather-network outputs share: which sensor is the station, its latest
values, and how often to upload.

A network wants one station, every few minutes, not every reading. Readings
from the station's sensor are merged as they come (a hub and a radio can both
hear it), and an upload is due once `every_minutes` have passed since the last.

The station is `sensor = <ID>` in the output's section, or else the first
outdoor sensor heard. The first upload after a start waits for a temperature (an
Atlas sends its values a few at a time, and its first message is often wind alone,
so Windy read the station as one that reports no temperature), or for one
`every_minutes`, whichever comes first. Internet weather (the online source) is never a station:
it is someone else's measurement, or a model's.

How often is the station's pace (cc0ac.service.Pace, SPEC 5.12): it remembers the
last upload across a restart, so a restarted station waits out the rest of the
interval, and it holds off as long as the network asked when it says "too many".
"""

from __future__ import annotations

import configparser
import logging
import threading
import time
from datetime import datetime, timezone

from cc0ac import service
from cc0ac.service import SOFTWARE, VERSION  # noqa: F401  (outputs import them from here)
from cc0ac.source_plugins import OUTDOOR_TYPES, Reading

log = logging.getLogger("acurite")


class Station:
    def __init__(self, section: str, every_minutes: int):
        self.section, self.every_minutes = section, every_minutes
        self.sensor_id: str | None = None
        self.fields: dict = {}
        self.when: datetime | None = None   # the latest reading's time, UTC
        self.pace = service.Pace(section)
        self.first_heard: float | None = None
        self.lock = threading.Lock()

    def every(self, cfg: configparser.ConfigParser) -> float:
        return 60 * cfg.getint(self.section, "every_minutes", fallback=self.every_minutes)

    def take(self, cfg: configparser.ConfigParser, reading: Reading) -> tuple[dict, datetime] | None:
        """Add a reading; the station's fields and their time if an upload is due now."""
        if reading.source_plugin == "online" or reading.type not in OUTDOOR_TYPES:
            return None
        with self.lock:
            wanted = cfg.get(self.section, "sensor", fallback="").strip().lower()
            if self.sensor_id is None:
                if wanted and reading.sensor_id.lower() != wanted:
                    return None
                self.sensor_id = reading.sensor_id
            if reading.sensor_id != self.sensor_id:
                return None
            self.fields.update({k: v for k, v in reading.fields.items() if v is not None})
            self.when = _utc(reading.sensor_utc or reading.received_utc)
            every = self.every(cfg)
            now = time.monotonic()
            if self.first_heard is None:
                self.first_heard = now
            if not self.pace.due(every):
                return None
            # Since this start, wait for a temperature or one interval, whichever is first.
            if "temp_f" not in self.fields and now - self.first_heard < every:
                return None
            self.pace.mark()
            return dict(self.fields), self.when

    def answered(self, cfg: configparser.ConfigParser, answer) -> None:
        """What the network said back; a "too many" holds the next upload off."""
        self.pace.answered(answer, self.every(cfg))


def _utc(text: str) -> datetime:
    try:
        return datetime.strptime(text, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    except (TypeError, ValueError):
        return datetime.now(timezone.utc)


def number(fields: dict, name: str) -> float | None:
    v = fields.get(name)
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else None


def wu_format(fields: dict, when: datetime) -> dict:
    """The fields in Weather Underground's upload format, which Windy and
    PWSweather take too: their names, US units, and dateutc."""
    from cc0ac.output_plugins.weather_underground import WU_FIELDS
    out = {"dateutc": when.strftime("%Y-%m-%d %H:%M:%S"), "softwaretype": SOFTWARE}
    for field, (name, places) in WU_FIELDS.items():
        v = number(fields, field)
        if v is not None:
            out[name] = str(round(v, places) if places else int(round(v)))
    return out


def needs(cfg: configparser.ConfigParser, section: str, *keys: str) -> bool:
    """Is the output switched on, with every key it needs set? Logs what's missing."""
    if not cfg.getboolean(section, "enabled", fallback=False):
        return False
    missing = [k for k in keys if not cfg.get(section, k, fallback="").strip()]
    if missing:
        log.warning("[%s] is enabled but %s not set in config", section, " / ".join(missing))
    return not missing


def get(url: str, params: dict) -> service.Answer:
    """GET url?params; the status and body, errors included (they say why)."""
    return service.call(url, params)


def post(url: str, body: bytes, headers: dict) -> service.Answer:
    """POST body to url; the status and body. A server that can't be reached is
    status 0 with the reason, so it is reported like any other failure."""
    return service.call(url, body=body, headers=headers)
