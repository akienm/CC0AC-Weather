"""
The database subscriber's half for sensors whose output is a document (SPEC 5.2,
step 7): a reading with `doc` set goes to its sensor's store here, not into the
readings table. Each sensor names the module that keeps it.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Callable

from cc0ac import air, quakes

KEEPERS: dict[str, Callable[[Any, Path, Path | None], None]] = {
    "quakes": quakes.record,
    "air": air.record,          # transports/open_meteo_air.py
    "pollen": air.record,
}


def record(reading: Any, write_path: Path, db_path: Path | None) -> bool:
    """Store a document reading for its sensor. False if no keeper knows the sensor."""
    keeper = KEEPERS.get(reading.sensor_id.lower())
    if keeper is None:
        return False
    keeper(reading, write_path, db_path)
    return True
