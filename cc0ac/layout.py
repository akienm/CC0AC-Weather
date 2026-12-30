"""What each surface shows, in what order: the display map (SPEC.md section 1).

Step 1 (1.7.39) is [layout] in config.ini: the dashboard's panes and the Outdoor
temperature chart's lines. Steps 2 and 3, every surface and the widget, grow here."""

from __future__ import annotations

import configparser
import logging

log = logging.getLogger(__name__)

# [layout] (SPEC.md section 2): what the dashboard shows, in what order, and the
# Outdoor temperature chart's lines. The first, simplest form of the display map.
LAYOUT = {
    "dashboard": ("outdoor", "hourly", "daily", "sky", "rooms", "climate", "air", "quakes", "maps"),
    "outdoor_chart": ("temp", "low", "high", "dew_point", "feels_like", "sensors"),
}


def high_low(cfg: configparser.ConfigParser) -> bool:
    """[layout] high_low = true: today's high and low beside the outdoor card's temperature
    (issue #14). Off unless asked for."""
    try:
        return cfg.getboolean("layout", "high_low", fallback=False)
    except ValueError:
        log.warning("[layout] high_low: true or false, not %r", cfg.get("layout", "high_low"))
        return False


def layout(cfg: configparser.ConfigParser) -> dict[str, list[str]]:
    """[layout] dashboard / outdoor_chart: comma lists. Listed is shown, in that order;
    left out is not shown. Unset or blank is the usual layout. A name it doesn't know
    is skipped and logged, so a list written for a newer station still works here."""
    shown = {}
    for key, names in LAYOUT.items():
        raw = cfg.get("layout", key, fallback="").strip()
        picked = []
        for name in (n.strip().lower() for n in raw.split(",")):
            if not name or name in picked:
                continue
            if name not in names:
                log.warning("[layout] %s: no such name %r; the names are %s", key, name, ", ".join(names))
                continue
            picked.append(name)
        shown[key] = picked or list(names)
    return shown
