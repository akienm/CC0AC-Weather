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



# ── Loading an earlier copy (SPEC 3.13 step 1) ────────────────────────────────
# "you just have a file that doesn't have a date time prefix and that's the active one. And
# then you can also load any prior one and save it as the active one. But it will overwrite
# the active one and the old active one will become a new time-stamped one" (Akien, Jan 1).

SUFFIXES = (".ini", ".creds", ".env")        # what the writers above keep copies of


def _settings_file(name: str) -> bool:
    return "/" not in name and "\\" not in name and not name.startswith(".") and name.endswith(SUFFIXES)


def private(path: Path) -> bool:
    """A file of keys: its values are never shown, only whether they differ."""
    return path.name.endswith((".creds", ".env"))


def listing(settings_folder: Path) -> list[dict]:
    """Every settings file that is active or has copies: {"name", "active", "private",
    "copies": [{"file", "when"}] newest first}, by name."""
    folder = Path(settings_folder)
    files: dict[str, dict] = {}
    for f in folder.iterdir():
        if f.is_file() and _settings_file(f.name):
            files[f.name] = {"name": f.name, "active": True, "private": private(f), "copies": []}
    arch = folder / FOLDER
    if arch.is_dir():
        for f in arch.iterdir():
            m = NAMED.match(f.name)
            if not m or not f.is_file() or not _settings_file(m.group(2)):
                continue
            entry = files.setdefault(m.group(2), {"name": m.group(2), "active": False,
                                                  "private": private(Path(m.group(2))), "copies": []})
            entry["copies"].append({"file": f.name, "when": m.group(1)})
    for entry in files.values():
        entry["copies"].sort(key=lambda c: c["file"], reverse=True)
    return [files[k] for k in sorted(files)]


def copy_path(settings_folder: Path, copy: str) -> tuple[Path, Path]:
    """(the copy, the active file it names), or ValueError for anything that isn't a copy
    in archive/ (a name with a path in it, say)."""
    m = NAMED.match(copy or "")
    if not m or "/" in copy or "\\" in copy or not _settings_file(m.group(2)):
        raise ValueError(f"not a settings copy: {copy!r}")
    src = Path(settings_folder) / FOLDER / copy
    if not src.is_file():
        raise LookupError(f"no copy called {copy}")
    return src, Path(settings_folder) / m.group(2)


def _masked(a: str, b: str) -> tuple[str, str]:
    """A file of keys, with each value shown only as the same or not."""
    def pairs(text: str) -> dict[str, str]:
        out = {}
        for line in text.splitlines():
            k, eq, v = line.partition("=")
            if eq and not line.lstrip().startswith(("#", ";", "[")):
                out[k.strip()] = v.strip()
        return out
    pa, pb = pairs(a), pairs(b)

    def mask(text: str, mine: dict, theirs: dict, word: str) -> str:
        lines = []
        for line in text.splitlines():
            k, eq, v = line.partition("=")
            if eq and not line.lstrip().startswith(("#", ";", "[")):
                key = k.strip()
                same = key in theirs and theirs[key] == mine[key]
                line = f"{key} = {'(set)' if same else word}" if mine[key] else f"{key} ="
            lines.append(line)
        return "\n".join(lines) + "\n"
    return mask(a, pa, pb, "(the active one's)"), mask(b, pb, pa, "(this copy's)")


def difference(settings_folder: Path, copy: str) -> str:
    """What making the copy active would change, as a diff from the active file to the copy.
    A file of keys shows which keys differ, never a value."""
    import difflib
    src, active = copy_path(settings_folder, copy)
    now = active.read_text(encoding="utf-8", errors="replace") if active.is_file() else ""
    then = src.read_text(encoding="utf-8", errors="replace")
    if private(active):
        now, then = _masked(now, then)
    out = "".join(difflib.unified_diff(now.splitlines(True), then.splitlines(True),
                                       f"{active.name} (active now)", f"{active.name} ({copy})"))
    return out or "The same as the active one."


def restore(settings_folder: Path, copy: str, check=None) -> str:
    """Make the copy the active one; the active one goes into archive/ with the time first.
    check(): reads the settings as the station would, raising ValueError if they wouldn't;
    then the active one is put back, and nothing has changed. The file's name."""
    src, active = copy_path(settings_folder, copy)
    data = src.read_bytes()
    if active.suffix == ".ini":
        try:
            configparser.ConfigParser(interpolation=None, strict=False).read_string(data.decode("utf-8"))
        except (configparser.Error, UnicodeDecodeError) as e:
            raise ValueError(f"{copy} doesn't read as settings: {e}") from None
    if active.is_file() and active.read_bytes() == data:
        raise ValueError(f"{copy} is the same as the active {active.name}")
    before = active.read_bytes() if active.is_file() else None
    kept = keep(active)
    tmp = active.with_name(active.name + ".loading")
    tmp.write_bytes(data)
    shutil.copymode(src, tmp)
    _as_owner(tmp, src)
    tmp.replace(active)
    if check is not None:
        try:
            check()
        except ValueError:
            if kept is not None:                # put the active one back as it was
                shutil.copy2(kept, active)
                _as_owner(active, kept)
                kept.unlink(missing_ok=True)
            elif before is None:
                active.unlink(missing_ok=True)
            raise
    return active.name
