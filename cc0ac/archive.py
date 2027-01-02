"""Earlier copies of the settings files (SPEC 3.12).

Before a save replaces or removes a settings file, its old self is copied into archive/
beside it, named when it was replaced, then what it was:

    archive/2027-01-01_20-05-14.wrangler.ini

so the names sort by date: everything from last week sits together, and tossing what is
older than a month is a comparison on the name ("<datetime>.<name>.<extension>", Akien,
Jan 1, 2027). The files one save replaced share one time. A file a save leaves as it was
is not copied. A copy keeps the permissions of the file it copies (a .creds file stays the
owner's alone), and the folder is the owner's alone.

How long they're kept is [wrangler.archive] keep_days, 30 unset ("we tell them by default
we only keep a month's worth, but they can set that in the setup"); 0 keeps none."""
from __future__ import annotations

import configparser
import logging
import os
import re
import shutil
from datetime import datetime, timedelta
from pathlib import Path

log = logging.getLogger(__name__)

FOLDER = "archive"
SECTION = "archive"          # the code's section; its heading is wrangler.archive
DEFAULT_DAYS = 30
STAMP = "%Y-%m-%d_%H-%M-%S"
NAMED = re.compile(r"^(\d{4}-\d{2}-\d{2}_\d{2}-\d{2}-\d{2})(?:-\d+)?\.(.+)$")


def stamp(now: datetime | None = None) -> str:
    """The time one save is filed under: local time, as the owner reads a clock."""
    return (now or datetime.now()).strftime(STAMP)


def _as_owner(path: Path, like: Path) -> None:
    """Run as root (the boot loader), what it makes belongs to whoever owns the settings."""
    if hasattr(os, "geteuid") and os.geteuid() == 0:
        st = like.stat()
        os.chown(path, st.st_uid, st.st_gid)


def keep(path: Path, new_text: str | None = None, when: str | None = None) -> Path | None:
    """Copy path into archive/ before it's replaced by new_text (None: before it's removed).
    Nothing when there's no file yet, or new_text is what it already says. The copy."""
    path = Path(path)
    if not path.is_file():
        return None
    if new_text is not None and path.read_bytes() == new_text.encode("utf-8"):
        return None
    folder = path.parent / FOLDER
    if not folder.exists():
        folder.mkdir(mode=0o700)
        _as_owner(folder, path.parent)
    when = when or stamp()
    out, n = folder / f"{when}.{path.name}", 2
    while out.exists():                      # two saves in one second: both kept
        out, n = folder / f"{when}-{n}.{path.name}", n + 1
    shutil.copy2(path, out)
    _as_owner(out, path)
    return out


def days(cfg: configparser.ConfigParser) -> int:
    """How many days of copies to keep: [archive] keep_days, DEFAULT_DAYS unset or unreadable."""
    raw = cfg.get(SECTION, "keep_days", fallback="").strip() if cfg.has_section(SECTION) else ""
    try:
        n = int(raw)
    except ValueError:
        return DEFAULT_DAYS
    return n if n >= 0 else DEFAULT_DAYS


def days_in(text: str) -> int:
    """days(), from settings text (code-named sections)."""
    cfg = configparser.ConfigParser(interpolation=None, strict=False)
    try:
        cfg.read_string(text)
    except configparser.Error:
        return DEFAULT_DAYS
    return days(cfg)


def prune(settings_folder: Path, keep_days: int, now: datetime | None = None) -> list[Path]:
    """Remove the copies older than keep_days. A file in archive/ whose name doesn't start
    with a time is someone's own and stays. The ones removed."""
    folder = Path(settings_folder) / FOLDER
    if not folder.is_dir():
        return []
    oldest = (now or datetime.now()) - timedelta(days=keep_days)
    gone = []
    for f in sorted(folder.iterdir()):
        m = NAMED.match(f.name)
        if not m or not f.is_file():
            continue
        try:
            when = datetime.strptime(m.group(1), STAMP)
        except ValueError:
            continue
        if keep_days == 0 or when < oldest:
            try:
                f.unlink()
                gone.append(f)
            except OSError as e:
                log.warning("Couldn't remove the old settings copy %s: %s", f, e)
    if gone:
        log.info("Removed %d settings cop%s older than %d days", len(gone), "y" if len(gone) == 1 else "ies", keep_days)
    return gone

