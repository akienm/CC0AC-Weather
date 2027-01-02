"""
Is there a newer version? For the setup page's "Update available" and its
Update now button.

The boot loader (updates/bootloader.py) installs updates; this only asks the same
place it does (GitHub's tags, or the folder it was installed from) and compares
with this copy's VERSION. Update now writes ~/.cc0ac-weather/update-now, which
the running boot loader picks up within a second and handles like `update` by
hand: it ignores [updates] automatic, since pressing the button is asking.
Without a boot loader (a copy run by hand, or from git) there is nothing to
install with, and the page says how instead.
"""

from __future__ import annotations

import json
import logging
import re
import time
import urllib.request
from pathlib import Path

from cc0ac.config import station_version
from cc0ac.diagnostics import BOOT_ROOT

log = logging.getLogger("acurite")

REPO = "akienm/CC0AC-Weather"
VERSION_TAG = re.compile(r"^v(\d+)\.(\d+)\.(\d+)$")
ASK_FILE = Path.home() / ".cc0ac-weather" / "update-now"
CACHE_S = 3600
_cache: dict = {}


def _tags(spec: str) -> list[str]:
    if spec.startswith("github:"):
        req = urllib.request.Request(f"https://api.github.com/repos/{spec[7:]}/tags?per_page=100",
                                     headers={"User-Agent": f"CC0AC-Weather station (github.com/{REPO})"})
        with urllib.request.urlopen(req, timeout=15) as r:
            return [t["name"] for t in json.loads(r.read())]
    return [p.name for p in Path(spec).iterdir() if p.is_dir()]


def _version(text: str) -> tuple[int, ...] | None:
    m = re.match(r"v?(\d+)\.(\d+)\.(\d+)", text.strip())
    return tuple(map(int, m.groups())) if m else None


def _spec(root: Path | None) -> str:
    """Where the releases are: the boot loader's own setting, else GitHub."""
    spec = f"github:{REPO}"
    if root is not None:
        try:
            spec = json.loads((root / "bootloader.json").read_text()).get("releases") or spec
        except (OSError, ValueError):
            pass
    return spec


def boot_loader_running(root: Path | None = BOOT_ROOT, now: float | None = None) -> bool:
    try:
        return root is not None and (time.time() if now is None else now) - (root / "running").stat().st_mtime < 150
    except OSError:
        return False


def newest(root: Path | None = BOOT_ROOT, current: str | None = None, now: float | None = None) -> dict:
    """{"current", "newest", "available", "can_update", "problem", "held"}; asked at most once an
    hour. "held": the version automatic updates wait at, because it was loaded by hand."""
    now = time.time() if now is None else now
    current = current or station_version()
    spec = _spec(root)
    out = {"current": current.split("/")[0], "newest": None, "available": False,
           "can_update": boot_loader_running(root, now), "problem": None, "held": held(root)}
    cached = _cache.get(spec)
    if cached and now - cached[0] < CACHE_S:
        tags = cached[1]
    else:
        try:
            tags = _tags(spec)
        except (OSError, ValueError, KeyError, TypeError) as e:
            out["problem"] = f"couldn't ask for the newest version ({e})"
            return out
        _cache[spec] = (now, tags)
    found = [(v, t) for t in tags if VERSION_TAG.match(t) and (v := _version(t))]
    mine = _version(current)
    if found:
        top_v, top = max(found)
        out["newest"] = top[1:]
        out["available"] = mine is not None and top_v > mine
    return out


# ── Loading an earlier version (SPEC 3.13 step 2) ─────────────────────────────

SINCE_FILE = Path(__file__).resolve().parents[1] / "updates" / "settings_since"


def settings_since(path: Path = SINCE_FILE) -> tuple[int, ...]:
    """The oldest version that reads the settings this one writes (measured, SPEC 3.13)."""
    try:
        return _version(path.read_text()) or (1, 8, 24)
    except OSError:
        return (1, 8, 24)


def _boot_state(root: Path | None) -> dict:
    try:
        got = json.loads((root / "state.json").read_text()) if root is not None else {}
        return got if isinstance(got, dict) else {}
    except (OSError, ValueError):
        return {}


def held(root: Path | None = BOOT_ROOT) -> str | None:
    """The version automatic updates are held at, because it was loaded by hand; else None."""
    return _boot_state(root).get("held")


def loads_versions(root: Path | None = BOOT_ROOT) -> bool:
    """Whether the boot loader can load a version by hand (it says so in its state, 1.8.39)."""
    return "load" in (_boot_state(root).get("can") or [])


def earlier(root: Path | None = BOOT_ROOT, current: str | None = None, now: float | None = None) -> dict:
    """{"current", "held", "since", "versions" (newest first, the running one included),
    "can_load", "problem"}: what the History page offers."""
    current = (current or station_version()).split("/")[0]
    since = settings_since()
    out = {"current": current, "held": held(root), "since": ".".join(map(str, since)), "offered": False,
           "versions": [], "can_load": False, "problem": None}
    if not loads_versions(root):              # a boot loader from before 1.8.39, or none
        return out
    top = newest(root, current, now)          # fills the cache of tags, at most once an hour
    out.update(offered=True, can_load=top["can_update"], problem=top["problem"])
    if _spec(root) in _cache:
        tags = _cache[_spec(root)][1]
        found = sorted({v for t in tags if VERSION_TAG.match(t) and (v := _version(t)) and v >= since}, reverse=True)
        out["versions"] = [".".join(map(str, v)) for v in found]
    return out


def load(version: str, root: Path | None = BOOT_ROOT, path: Path = ASK_FILE, current: str | None = None) -> str:
    """Ask the boot loader to load this version (ValueError: not one it can). What to say."""
    info = earlier(root, current)
    if not info["offered"]:
        raise ValueError("this station's boot loader can't load a version by hand yet")
    if not re.fullmatch(r"\d+\.\d+\.\d+", version or ""):
        raise ValueError(f"not a version: {version!r}")
    if version == info["current"]:
        raise ValueError(f"{version} is the one running")
    if _version(version) < settings_since():
        raise ValueError(f"{version} is older than {info['since']}, the oldest that reads today's settings")
    if version not in info["versions"]:
        raise ValueError(f"there's no release {version}" + (f" ({info['problem']})" if info["problem"] else ""))
    if not info["can_load"]:
        raise ValueError("only a station the boot loader runs can change version; this one was started by hand")
    ask(f"load {version}", path)
    return (f"Asked the boot loader for {version}. It fetches it, restarts the station on it, and "
            f"gives it 15 minutes to prove itself; if it doesn't, it goes back to {info['current']}. "
            f"Automatic updates are held until you press Update now.")


def ask(what: str = "all", path: Path = ASK_FILE) -> None:
    """Ask the running boot loader to update now."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(what)
    _cache.clear()     # the next look sees what it installed
    log.info("Update now: asked the boot loader (%s)", path)
