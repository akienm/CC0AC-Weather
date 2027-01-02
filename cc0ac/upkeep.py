"""
Looking after the computer the station runs on: its disks' health, and a backup.

    python3 upkeep.py disks --out <root>/disks.json      # as root: smartctl needs it
    python3 upkeep.py backup --config config.ini         # as the station's user

The boot loader runs `disks` once a day and `backup` once a week, at the update
time ([updates] time). The station reads what they found: a problem becomes one
message the way "no readings" is sent ([alerts]), and a line on the dashboard.

Disks: each disk smartctl can see (smartmontools). A problem is the disk saying
it is failing, an attribute its maker counts as failing, or sectors moved,
waiting to be moved, or unreadable (SMART 5, 197, 198); for NVMe a critical
warning or media errors. An SD card has no SMART, so a Pi on one reports nothing.

Backup ([backup] path): config.ini, the readings database (a consistent copy
taken while the station runs), and history.csv, in one file named
cc0ac-weather-<computer>-<date>.tar.gz. The newest `keep` (8) are kept and older
ones of this computer deleted. The path is a folder, or a Windows share,
\\\\server\\share\\folder, reached with smbclient on Linux and macOS (user and
password from [backup]) and directly on Windows, or another computer over SFTP,
sftp://user@server/folder, with the system's sftp program (a key in ~/.ssh, or
the [backup] password), or an FTP server, ftp://user@server/folder (encrypted
when the server offers it).
"""

from __future__ import annotations

import argparse
import configparser
import ftplib
import json
import logging
import os
import re
import shutil
import socket
import ssl
import sqlite3
import subprocess
import sys
import tarfile
import tempfile
import threading
import time
import urllib.parse
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from cc0ac import private, renames

log = logging.getLogger("cc0ac.upkeep")

KEEP = 8
WATCHED = {5: "sectors moved to spares", 197: "sectors waiting to be moved", 198: "unreadable sectors"}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _write_json(path: Path, doc: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(doc, indent=1))
    os.chmod(tmp, 0o644)
    tmp.replace(path)


# ── Disks ────────────────────────────────────────────────────────────────────

def _smartctl(*args: str) -> tuple[int, dict]:
    p = subprocess.run(["smartctl", "-j", *args], capture_output=True, text=True, timeout=120)
    try:
        return p.returncode, json.loads(p.stdout)
    except ValueError:
        return p.returncode, {}


def disk_problems(doc: dict, rc: int) -> list[str]:
    """What is wrong with one disk, from `smartctl -j -H -A -i` and its exit code."""
    problems = []
    if doc.get("smart_status", {}).get("passed") is False:
        problems.append("says it is failing")
    if rc & 16:
        problems.append("has an attribute its maker counts as failing")
    for a in doc.get("ata_smart_attributes", {}).get("table", []):
        raw = a.get("raw", {}).get("value") or 0
        if a.get("id") in WATCHED and raw > 0:
            problems.append(f"{raw} {WATCHED[a['id']]}")
    nvme = doc.get("nvme_smart_health_information_log") or {}
    if nvme.get("critical_warning"):
        problems.append(f"critical warning {nvme['critical_warning']}")
    if nvme.get("media_errors"):
        problems.append(f"{nvme['media_errors']} media errors")
    return problems


def check_disks() -> dict:
    if not shutil.which("smartctl"):
        return {"checked": _now(), "problems": [], "unchecked": "smartctl isn't installed (smartmontools)"}
    _, scan = _smartctl("--scan-open")
    disks, problems = [], []
    for d in scan.get("devices", []):
        rc, doc = _smartctl("-H", "-A", "-i", "-d", d.get("type", "auto"), d["name"])
        if rc & 3 or not doc:   # couldn't open it, or it doesn't do SMART
            continue
        model = doc.get("model_name") or doc.get("model_family") or "disk"
        name = f"{model} ({Path(d['name']).name})"
        found = disk_problems(doc, rc)
        disks.append({"name": name, "problems": found})
        problems += [f"Disk {name}: {p}" for p in found]
    out = {"checked": _now(), "disks": disks, "problems": problems}
    if not disks:
        out["unchecked"] = "no disk here reports SMART (an SD card can't)"
    return out


# ── Backup ───────────────────────────────────────────────────────────────────

def is_share(path: str) -> bool:
    return path.startswith(("\\\\", "//"))


def split_share(path: str) -> tuple[str, str]:
    r"""\\server\share\a\b -> ("//server/share", "a\b")"""
    parts = [p for p in re.split(r"[\\/]+", path) if p]
    if len(parts) < 2:
        raise ValueError(f"a share path looks like \\\\server\\share\\folder, not {path!r}")
    return f"//{parts[0]}/{parts[1]}", "\\".join(parts[2:])


def snapshot(cfg: configparser.ConfigParser, config_path: Path, dest: Path) -> Path:
    """The backup file, made in folder dest."""
    write_path = Path(renames.folder(cfg, renames.DEFAULT_FOLDER)).expanduser()
    db = Path(renames.database_file(cfg) or write_path / "weather.db").expanduser()
    name = f"cc0ac-weather-{socket.gethostname()}-{datetime.now():%Y%m%d-%H%M}.tar.gz"
    out = dest / name
    with tempfile.TemporaryDirectory(dir=dest) as tmp:
        files = {"config.ini": config_path} if config_path.exists() else {}
        from cc0ac import config as settings     # the station's own settings files, since 1.8
        for f in settings.namespace_files(config_path).values():
            if f.exists():
                files[f.name] = f
        folder = Path(config_path).parent   # each thing's own file and its keys, set up on /things (1.8.15-1.8.17)
        for pattern in ("*.source_plugin.ini", "*.source_plugin.creds", "*.output_plugin.ini",
                        "*.output_plugin.creds", "*.source.ini"):
            for f in sorted(folder.glob(pattern)):
                files.setdefault(f.name, f)
        for f in sorted((folder / "archive").glob("*")):   # the settings' earlier copies (SPEC 3.12)
            if f.is_file():
                files.setdefault(f"archive/{f.name}", f)
        for f in private.files(cfg):         # what config.ini points into: without it, a restore has no passwords
            files.setdefault(f.name, f)
        if db.exists():
            copy = Path(tmp) / "weather.db"
            with sqlite3.connect(f"file:{db}?mode=ro", uri=True) as src, sqlite3.connect(copy) as dst:
                src.backup(dst)
            files["weather.db"] = copy
        if (write_path / "history.csv").exists():
            files["history.csv"] = write_path / "history.csv"
        with tarfile.open(out, "w:gz") as tar:
            for arcname, path in files.items():
                tar.add(path, arcname=f"cc0ac-weather-backup/{arcname}")
    return out


def ours(name: str) -> bool:
    return re.fullmatch(rf"cc0ac-weather-{re.escape(socket.gethostname())}-\d{{8}}-\d{{4}}\.tar\.gz", name) is not None


class Folder:
    def __init__(self, path: str):
        self.path = Path(path)

    def put(self, file: Path) -> None:
        self.path.mkdir(parents=True, exist_ok=True)
        tmp = self.path / (file.name + ".part")
        shutil.copyfile(file, tmp)
        tmp.replace(self.path / file.name)

    def put_all(self, files: list[Path]) -> None:
        for file in files:
            self.put(file)

    def names(self) -> list[str]:
        return [p.name for p in self.path.iterdir()]

    def delete(self, name: str) -> None:
        (self.path / name).unlink()


class Share:
    """A Windows share through smbclient, nothing mounted. The password goes in a
    file only this user can read, never on the command line where ps shows it."""

    def __init__(self, path: str, user: str, password: str):
        if not shutil.which("smbclient"):
            raise RuntimeError("smbclient isn't installed")
        self.service, self.folder = split_share(path)
        self.user, self.password = user, password

    def _do(self, commands: str) -> str:
        with tempfile.NamedTemporaryFile("w", prefix="cc0ac-smb-", delete=False) as auth:
            os.chmod(auth.name, 0o600)
            domain, _, user = self.user.rpartition("\\")
            auth.write(f"username = {user}\npassword = {self.password}\n" + (f"domain = {domain}\n" if domain else ""))
        try:
            cmd = ["smbclient", self.service, "-A", auth.name] if self.user else ["smbclient", self.service, "-N"]
            p = subprocess.run(cmd + ["-c", commands], capture_output=True, text=True, timeout=600)
        finally:
            os.unlink(auth.name)
        text = p.stdout + p.stderr
        bad = re.findall(r"NT_STATUS_\w+", text)
        bad = [b for b in bad if b not in ("NT_STATUS_OBJECT_NAME_COLLISION", "NT_STATUS_NO_SUCH_FILE")]
        if bad:
            raise RuntimeError(f"{self.service}: {bad[0] if bad else text.strip()[-200:]}")
        return text

    def _cd(self) -> str:
        steps, path = [], ""
        for part in self.folder.split("\\") if self.folder else []:
            path = f"{path}\\{part}" if path else part
            steps.append(f'mkdir "{path}"')
        return "; ".join(steps + ([f'cd "{self.folder}"'] if self.folder else []))

    def put(self, file: Path) -> None:
        self._do(f'{self._cd()}; lcd "{file.parent}"; put "{file.name}"'.lstrip("; "))

    def put_all(self, files: list[Path]) -> None:
        """Several files, one login (publish.py sends a folder's worth every minute)."""
        puts = "; ".join(f'lcd "{f.parent}"; put "{f.name}"' for f in files)
        self._do(f'{self._cd()}; {puts}'.lstrip("; "))

    def names(self) -> list[str]:
        out = self._do(f'{self._cd()}; ls cc0ac-weather-*'.lstrip("; "))
        return re.findall(r"^\s+(cc0ac-weather-\S+\.tar\.gz)\s", out, re.M)

    def delete(self, name: str) -> None:
        self._do(f'{self._cd()}; del "{name}"'.lstrip("; "))


def is_sftp(path: str) -> bool:
    return path.lower().startswith("sftp://")


def is_ftp(path: str) -> bool:
    return path.lower().startswith("ftp://")


def split_sftp(path: str, user: str = "", default_port: int = 22) -> tuple[str, str, int, str]:
    """sftp://[user@]host[:port]/folder (or ftp://) -> (user, host, port, folder). The
    folder is absolute; /~/folder (or none) is under the login's home. [backup] user is
    used when the address names none. A password in the address is refused: it would
    show wherever the address does."""
    u = urllib.parse.urlsplit(path)
    scheme = u.scheme.lower() or "sftp"
    if u.password is not None:
        raise ValueError(f"put the password in [backup] password, not in the {scheme}:// address")
    if not u.hostname:
        raise ValueError(f"an {scheme} address looks like {scheme}://user@server/folder, not {path!r}")
    try:
        port = u.port or default_port
    except ValueError:
        raise ValueError(f"not a port number in {path!r}") from None
    folder = urllib.parse.unquote(u.path)
    if folder in ("", "/", "/~", "/~/"):
        folder = ""
    elif folder.startswith("/~/"):
        folder = folder[3:]
    return urllib.parse.unquote(u.username or "") or user, u.hostname, port, folder.rstrip("/") or folder


class Sftp:
    """Another computer over SFTP (SSH), with the system's own sftp program: nothing
    to install on Linux, macOS or Windows 10+. A key in ~/.ssh is used as ssh would;
    with [backup] password set, it is handed to sftp through SSH_ASKPASS from the
    environment, never on a command line where ps shows it. The server's key is
    learned the first time and must not change after (backup_known_hosts).
    [backup] key_file names a key to use instead of ~/.ssh's (a container's, say)."""

    def __init__(self, path: str, user: str, password: str, key_file: str = ""):
        if not shutil.which("sftp"):
            raise RuntimeError("sftp isn't installed (openssh-client)")
        self.user, self.host, self.port, self.folder = split_sftp(path, user)
        self.password = password
        self.key_file = str(Path(key_file).expanduser()) if key_file else ""
        if self.key_file and not Path(self.key_file).is_file():
            raise RuntimeError(f"[backup] key_file {self.key_file} isn't there")
        if password and os.name == "nt":
            raise RuntimeError("on Windows, sftp backups log in with a key (ssh-keygen), not a password")

    def _do(self, commands: list[str]) -> str:
        known = Path.home() / ".cc0ac-weather" / "backup_known_hosts"
        known.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="cc0ac-sftp-") as tmp:
            batch = Path(tmp) / "batch"
            batch.write_text("\n".join(commands) + "\n")
            cmd = ["sftp", "-o", "StrictHostKeyChecking=accept-new", "-o", f"UserKnownHostsFile={known}",
                   "-o", "ConnectTimeout=30", "-P", str(self.port)]
            if self.key_file:
                cmd += ["-i", self.key_file, "-o", "IdentitiesOnly=yes"]
            env = {k: v for k, v in os.environ.items() if k not in ("SSH_ASKPASS", "SSH_ASKPASS_REQUIRE")}
            if self.password:
                # BatchMode=no before -b, which would otherwise turn password logins off; the
                # password comes from our own askpass, so nothing else can be asked or shown.
                askpass = Path(tmp) / "askpass"
                askpass.write_text("#!/bin/sh\nprintf '%s\\n' \"$CC0AC_SFTP_PASSWORD\"\n")
                os.chmod(askpass, 0o700)
                env.update(SSH_ASKPASS=str(askpass), SSH_ASKPASS_REQUIRE="force", DISPLAY=env.get("DISPLAY", ":0"),
                           CC0AC_SFTP_PASSWORD=self.password)
                cmd += ["-o", "BatchMode=no", "-o", "NumberOfPasswordPrompts=1"]
            else:
                # Keys only (-b turns BatchMode on): no prompt of any kind, so a key with a
                # passphrase fails at once instead of waiting for someone to type it.
                cmd += ["-o", "PasswordAuthentication=no", "-o", "KbdInteractiveAuthentication=no"]
            cmd += ["-b", str(batch)]
            target = f"{self.user}@{self.host}" if self.user else self.host
            p = subprocess.run(cmd + [target], capture_output=True, text=True, timeout=600,
                               stdin=subprocess.DEVNULL, env=env)
        if p.returncode != 0:
            # sftp ends with "Connection closed"; the reason is the line before it.
            lines = [ln.strip() for ln in (p.stderr or p.stdout).splitlines() if ln.strip()
                     and not re.match(r"(Connection closed\.?|Warning: Permanently added .*)$", ln.strip())]
            raise RuntimeError(f"sftp {self.host}: {lines[-1] if lines else f'exit {p.returncode}'}")
        return p.stdout

    @staticmethod
    def _q(s: str) -> str:
        return '"' + s.replace("\\", "\\\\").replace('"', '\\"') + '"'

    def _cd(self) -> list[str]:
        steps, path = [], "/" if self.folder.startswith("/") else ""
        for part in [p for p in self.folder.split("/") if p]:
            path = f"{path}{part}" if path in ("", "/") else f"{path}/{part}"
            steps.append(f"-mkdir {self._q(path)}")   # '-': already there is fine
        return steps + ([f"cd {self._q(self.folder)}"] if self.folder else [])

    def put(self, file: Path) -> None:
        part = file.name + ".part"
        self._do(self._cd() + [f"put {self._q(str(file))} {self._q(part)}", f"-rm {self._q(file.name)}",
                               f"rename {self._q(part)} {self._q(file.name)}"])

    def put_all(self, files: list[Path]) -> None:
        """Several files, one login: each arrives as <name>.part and is renamed."""
        steps = []
        for file in files:
            part = file.name + ".part"
            steps += [f"put {self._q(str(file))} {self._q(part)}", f"-rm {self._q(file.name)}",
                      f"rename {self._q(part)} {self._q(file.name)}"]
        self._do(self._cd() + steps)

    def names(self) -> list[str]:
        out = self._do(self._cd() + ["ls -1"])
        return re.findall(r"^(cc0ac-weather-\S+\.tar\.gz)\s*$", out, re.M)

    def delete(self, name: str) -> None:
        self._do(self._cd() + [f"rm {self._q(name)}"])


class _ReusingFTP_TLS(ftplib.FTP_TLS):
    """FTP_TLS whose data connections resume the control connection's TLS session:
    vsftpd, FileZilla Server and many NAS servers refuse them otherwise ("522 SSL
    connection failed; session reuse required"), and ftplib doesn't on its own."""

    def ntransfercmd(self, cmd, rest=None):
        conn, size = ftplib.FTP.ntransfercmd(self, cmd, rest)
        if self._prot_p:
            conn = self.context.wrap_socket(conn, server_hostname=self.host, session=self.sock.session)
        return conn, size


class Ftp:
    """An FTP server, with Python's own ftplib: nothing to install, in Docker too.
    Encrypted (FTPS, AUTH TLS) when the server offers it, plain FTP when it doesn't;
    the record says which. The server's certificate isn't checked: a NAS's is almost
    always its own, and refusing it would mean falling back to sending the password
    in the clear. Each step is one short login; a file arrives as <name>.part and is
    renamed, so a copy cut off half-way never looks like a backup."""

    def __init__(self, path: str, user: str, password: str):
        self.user, self.host, self.port, self.folder = split_sftp(path, user, default_port=21)
        self.user = self.user or "anonymous"
        self.password = password
        self.encrypted: bool | None = None

    def _open(self) -> ftplib.FTP:
        context = ssl.create_default_context()
        context.check_hostname = False
        context.verify_mode = ssl.CERT_NONE
        if self.encrypted is not False:
            f = _ReusingFTP_TLS(context=context, timeout=60)
            try:
                f.connect(self.host, self.port)
                f.auth()
            except ftplib.error_perm:            # 5xx to AUTH TLS: the server has no TLS
                f.close()
                self.encrypted = False
            except (ssl.SSLError, ftplib.Error) as exc:
                f.close()
                raise RuntimeError(f"ftp {self.host}: {exc}") from None
            else:
                f.login(self.user, self.password)
                f.prot_p()
                self.encrypted = True
                return f
        f = ftplib.FTP(timeout=60)
        f.connect(self.host, self.port)
        f.login(self.user, self.password)
        return f

    def _do(self, step):
        try:
            f = self._open()
        except (ftplib.Error, EOFError, OSError) as exc:
            raise RuntimeError(f"ftp {self.host}: {str(exc).strip()}") from None
        try:
            f.set_pasv(True)
            self._cd(f)
            return step(f)
        except (ftplib.Error, EOFError) as exc:
            raise RuntimeError(f"ftp {self.host}: {str(exc).strip()}") from None
        finally:
            try:
                f.quit()
            except (OSError, ftplib.Error, EOFError):
                f.close()

    def _cd(self, f: ftplib.FTP) -> None:
        parts = [p for p in self.folder.split("/") if p]
        if self.folder.startswith("/"):
            f.cwd("/")
        for part in parts:
            try:
                f.cwd(part)
            except ftplib.error_perm:
                f.mkd(part)
                f.cwd(part)

    def put(self, file: Path) -> None:
        self.put_all([file])

    def put_all(self, files: list[Path]) -> None:
        """Several files, one login: each arrives as <name>.part and is renamed."""
        def step(f):
            for file in files:
                with open(file, "rb") as fh:
                    f.storbinary(f"STOR {file.name}.part", fh)
                try:
                    f.delete(file.name)
                except ftplib.error_perm:
                    pass
                f.rename(f"{file.name}.part", file.name)
        self._do(step)

    def names(self) -> list[str]:
        def step(f):
            try:
                return [n.rsplit("/", 1)[-1] for n in f.nlst()]
            except ftplib.error_perm as exc:   # some servers answer an empty folder with 550
                if str(exc).startswith("550"):
                    return []
                raise
        return self._do(step)

    def delete(self, name: str) -> None:
        self._do(lambda f: f.delete(name))


def destination(cfg: configparser.ConfigParser, section: str = "backup") -> Share | Folder | Sftp | Ftp:
    """Where [backup] (or [publish], publish.py) sends files: path, user, password, key_file."""
    path = cfg.get(section, "path", fallback="").strip()
    user = cfg.get(section, "user", fallback="").strip()
    password = private.get_raw(cfg, section, "password")
    if is_ftp(path):
        return Ftp(path, user, password)
    if is_sftp(path):
        return Sftp(path, user, password, cfg.get(section, "key_file", fallback="").strip())
    if is_share(path) and os.name != "nt":
        return Share(path, user, password)
    return Folder(path)


def backup(cfg: configparser.ConfigParser, config_path: Path) -> dict:
    """Make one backup, send it, keep the newest `keep`. Returns the record of it."""
    path = cfg.get("backup", "path", fallback="").strip()
    record = {"at": _now(), "to": path}
    if not path:
        return {**record, "ok": None, "problem": "no [backup] path"}
    keep = cfg.getint("backup", "keep", fallback=KEEP)
    try:
        with tempfile.TemporaryDirectory(prefix="cc0ac-backup-") as tmp:
            file = snapshot(cfg, config_path, Path(tmp))
            dest = destination(cfg)
            dest.put(file)
            mine = sorted(n for n in dest.names() if ours(n))
            if file.name not in mine:
                raise RuntimeError("the backup isn't there after copying it")
            for old in mine[:-keep] if keep > 0 else []:
                dest.delete(old)
            if getattr(dest, "encrypted", None) is False:
                record["unencrypted"] = True      # plain FTP: the password crossed the network as is
            return {**record, "ok": True, "file": file.name, "bytes": file.stat().st_size,
                    "kept": min(len(mine), keep) if keep > 0 else len(mine)}
    except (OSError, RuntimeError, ValueError, sqlite3.Error, subprocess.TimeoutExpired) as exc:
        return {**record, "ok": False, "problem": str(exc)}


def backup_record_path() -> Path:
    return Path.home() / ".cc0ac-weather" / "backup.json"


def publish_record_path() -> Path:
    return Path.home() / ".cc0ac-weather" / "publish.json"


def write_record(result: dict) -> None:
    _write_json(backup_record_path(), result)


# ── What the station shows ───────────────────────────────────────────────────

def low_batteries(sensors: Any) -> list[str]:
    """A line for each sensor whose battery reads low, and one for the hub's own.
    A sensor sends only normal or low; the Access hub sends hubbattery with every
    reading, though AcuRite's own app never said when it was low."""
    out, hub = [], False
    for e in sensors:
        f = e.get("fields") or {}
        if f.get("battery") and str(f["battery"]).lower() != "normal":
            out.append(f"The battery in {e.get('name') or e.get('sensor_id')} is low.")
        hub = hub or bool(f.get("hub_battery") and str(f["hub_battery"]).lower() != "normal")
    return (["The hub's batteries are low."] if hub else []) + out


WEAK_RECEPTION_PCT = 70      # the card turns its 📡 figure red under 90; this is a sensor mostly missed
WEAK_AFTER = 10              # readings expected before a percentage means anything

# A standing problem's line (upkeep.problems, low_batteries) → a short name for the
# dashboard's one-line summary, and what to do about it. Akien 2026-12-22: "System
# Advisories ... and remediation steps, like replace batteries, or move hub or sensor,
# or replace ssd because SMART error". The first pattern that matches wins.
REMEDIES: list[tuple[re.Pattern, str, str]] = [
    (re.compile(r"^The battery in (?P<who>.+) is low\.$"), "{who} battery",
     "Put fresh batteries in {who}. Outdoors in freezing weather, lithium AAs last far longer than alkaline."),
    (re.compile(r"^The hub's batteries are low\.$"), "hub batteries",
     "Put fresh batteries in the hub. They keep it going through a power cut."),
    (re.compile(r"^Disk (?P<who>\S+): "), "disk {who}",
     "This disk is reporting errors, and a disk that does that can stop without more warning. Make sure a backup "
     "is current (the Status page says when the last one ran; Setup names where it goes), then replace the disk, "
     "install the station on the new one and copy the backup's settings and readings onto it."),
    (re.compile(r"^The backup to (?P<who>.+?) failed: "), "backup",
     "Check that {who} is reachable and has room. Once it is, press Try now; the station also tries again "
     "each day until a backup works. The service log says more."),
    (re.compile(r"^Publishing to (?P<who>.+?) has failed "), "publishing",
     "Check that {who} is reachable, that the login under Setup's \"Publish to a web server\" is right, and that "
     "it has room. The station keeps trying; the service log says more."),
    (re.compile(r"^(?P<who>.+) is heard only "), "{who} reception",
     "The station misses much of what {who} sends. Move it and the hub (or radio) closer together, or put fewer "
     "walls and less metal between them, and keep the hub a few feet from Wi-Fi routers and other electronics. "
     "Fresh batteries in the sensor can help too."),
]


def publish_problems() -> list[str]:
    """A line when publishing (publish.py) has failed three times running: page only, like
    reception, so a web server that comes and goes doesn't send a stream of alert emails."""
    try:
        r = json.loads(publish_record_path().read_text())
    except (OSError, ValueError):
        return []
    if r.get("ok") is False and int(r.get("failures") or 0) >= 3:
        return [f"Publishing to {r.get('to')} has failed {r['failures']} times in a row: {r.get('problem')}"]
    return []


def weak_reception(sensors: Any) -> list[str]:
    """A line for each sensor heard well under its usual pace by every receiver that hears it
    (the reception the cards show, recorder.reception)."""
    out = []
    for e in sensors:
        best = [r.get("percent") for r in (e.get("reception") or {}).values()
                if r.get("percent") is not None and (r.get("expected") or 0) >= WEAK_AFTER]
        if best and max(best) < WEAK_RECEPTION_PCT:
            out.append(f"{e.get('name') or e.get('sensor_id')} is heard only {max(best)}% of the time.")
    return out


# An advisory the station can check again at once, by its short name: the page's Try now
# (retry.cgi) runs it, for when the thing is fixed (Akien 2027-01-01: "we need a 'Try Now'
# button in system alerts for once something is fixed"). Only what the station itself can
# redo: a disk's errors or a low battery don't go away by asking again.
RETRY = {"backup": "backup"}


def advisories(lines: list[str]) -> list[dict]:
    """Each problem line → {what, short, fix} for the dashboard's 🛠️ System advisories,
    and "retry" when the station can try it again now (RETRY)."""
    out = []
    for line in lines:
        for pattern, short, fix in REMEDIES:
            m = pattern.match(line)
            if m:
                a = {"what": line, "short": short.format(**m.groupdict()), "fix": fix.format(**m.groupdict())}
                if short in RETRY:
                    a["retry"] = RETRY[short]
                out.append(a)
                break
        else:
            out.append({"what": line, "short": line.rstrip("."), "fix": ""})
    return out


SINCE_FILE = "advisories-since.json"   # <write_path>/: when each advisory was first seen


def stamped(advs: list[dict], write_path: Path, now: float | None = None) -> list[dict]:
    """Each advisory with "since": when the station first saw it, kept by its short name (the
    line itself carries numbers that move, "heard only 63%"). Kept on disk, so a restart or an
    update doesn't make an old problem look new; a problem gone and back is new again."""
    now = time.time() if now is None else now
    path = write_path / SINCE_FILE
    try:
        seen = json.loads(path.read_text())
        seen = seen if isinstance(seen, dict) else {}
    except (OSError, ValueError):
        seen = {}
    kept = {a["short"]: seen.get(a["short"]) or now for a in advs}
    if kept != seen:
        try:
            tmp = path.with_name(path.name + ".tmp")
            tmp.write_text(json.dumps(kept))
            tmp.replace(path)
        except OSError:
            pass   # the page then shows each as new; nothing else depends on it
    return [{**a, "since": kept[a["short"]]} for a in advs]


def forget_backup_if_unset(cfg: configparser.ConfigParser) -> bool:
    """With no [backup] path, a failed backup is no longer a problem: the owner took the
    backup away (issue #15: cleared and saved, and the advisory stayed). Forgets the
    record; True if there was a failure to forget."""
    if cfg.get("backup", "path", fallback="").strip():
        return False
    path = backup_record_path()
    try:
        failed = json.loads(path.read_text()).get("ok") is False
    except (OSError, ValueError, AttributeError):
        return False
    if failed:
        try:
            path.unlink()
            log.info("No backup is set up: its last failure is forgotten")
        except OSError:
            return False
    return failed


def problems(boot_root: Path | None) -> list[str]:
    """Every standing problem, one line each, for the dashboard and the alerts."""
    out = []
    if boot_root is not None:
        try:
            out += json.loads((boot_root / "disks.json").read_text()).get("problems", [])
        except (OSError, ValueError):
            pass
    try:
        b = json.loads(backup_record_path().read_text())
        if b.get("ok") is False:
            out.append(f"The backup to {b.get('to')} failed: {b.get('problem')}")
    except (OSError, ValueError):
        pass
    return out


_retrying = threading.Lock()


def retry(what: str, config_path: Path) -> bool:
    """Try a failed check again now, in the background (the page's Try now). False when there
    is no such check or one is already running. The result lands where the scheduled run's
    does, so the advisory goes at the next page write once it works."""
    if what != "backup" or not _retrying.acquire(blocking=False):
        return False

    def run() -> None:
        try:
            from cc0ac import config as settings
            result = backup(settings.read_config(Path(config_path)), Path(config_path))
            if result["ok"] is not None:
                write_record(result)
            log.log(logging.INFO if result["ok"] else logging.WARNING, "Backup, tried again from the page: %s",
                    f"{result['file']} ({result['kept']} kept)" if result["ok"] else result.get("problem"))
        except Exception as exc:   # a thread's error is otherwise lost: say it, and leave the old record
            log.warning("Backup, tried again from the page: %s", exc)
        finally:
            _retrying.release()

    threading.Thread(target=run, name="retry-backup", daemon=True).start()
    return True


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    d = sub.add_parser("disks")
    d.add_argument("--out", required=True)
    b = sub.add_parser("backup")
    b.add_argument("--config", required=True)
    args = p.parse_args(argv)
    if args.cmd == "disks":
        result = check_disks()
        _write_json(Path(args.out), result)
        print("; ".join(result["problems"]) or result.get("unchecked") or f"{len(result['disks'])} disk(s) fine")
    else:
        from cc0ac import config as settings
        cfg = settings.read_config(Path(args.config))   # read as the station reads it
        result = backup(cfg, Path(args.config))
        if result["ok"] is not None:
            write_record(result)
        print(f"backed up: {result['file']} ({result['kept']} kept{', not encrypted' if result.get('unencrypted') else ''})" if result["ok"] else f"not backed up: {result['problem']}")
        sys.exit(0 if result["ok"] is not False else 1)


if __name__ == "__main__":
    main()
