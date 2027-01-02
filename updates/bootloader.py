#!/usr/bin/env python3
"""CC0AC-Weather's boot loader: installs the station, runs it, and keeps it patched.
UPDATES.md says why each part is the way it is.

  bootloader.py install --platform P --root DIR --config FILE --home DIR [--user U]
                        [--from DIR | --tag TAG] [--image] [--no-hub-network | --hub-interface IF]
  bootloader.py ports                          the wired ports that could take the hub's cable
  bootloader.py outside [--except PORT]        the ports that reach the internet
  bootloader.py run [--root DIR]               the service: run the station, check every 5 min, update
  bootloader.py update [--root DIR] [--security-only]   look for updates now
  bootloader.py status [--root DIR]

The operating system always starts `run`, never the station itself. It needs only
the Python standard library, so it works before anything else is installed.
"""
from __future__ import annotations

import argparse
import configparser
import hashlib
import importlib.util
import json
import logging
import logging.handlers
import os
import random
import re
import shutil
import signal
import ssl
import subprocess
import sys
import tarfile
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from typing import Any

PLATFORMS = ("pi", "debian", "docker", "windows", "macos")
REPO = "akienm/CC0AC-Weather"
CHECK_EVERY_S = 60             # the readings check (--check): a receiver quiet 5 minutes is told
HEALTH_WAIT_S = 15 * 60        # a new version has this long to prove itself
HEALTH_POLL_S = 10
ALIVE = "running"        # touched every minute by `run`
LAUNCHD_LABEL = "com.github.akienm.cc0ac-weather"   # migration 0002's
ACURITE_SERVER = "atlasapi.myacurite.com"   # where a hub sends when nobody has pointed it
ASKED = "update-now"     # `update` by hand, while `run` is running
ONLY_ONE = "run.lock"    # held by the one `run`, for as long as it runs (issue #9)
REPORTING_WINDOW_S = 30 * 60   # a sensor heard this recently counts as reporting
DEFAULT_TIME = "06:00"
ZONEINFO = Path("/usr/share/zoneinfo")
JITTER_MIN = 20                # a few random minutes past the update time
MARK_TEXT = "Written by CC0AC-Weather's boot loader; it rewrites this file when it runs again."
MARK = "# " + MARK_TEXT
VERSION_TAG = re.compile(r"^v(\d+)\.(\d+)\.(\d+)$")
SECURITY_TAG = re.compile(r"^s(\d+)$")
STEP = re.compile(r"^(\d{4})_[A-Za-z0-9_]+\.py$")
LOAD = re.compile(r"^load (\d+)\.(\d+)\.(\d+)$")   # "load 1.8.30": an earlier version asked for (SPEC 3.13)
CAN = ["load"]           # what this boot loader can be asked for, beyond updates: the station reads it

log = logging.getLogger("bootloader")


# ── Versions ──────────────────────────────────────────────────────────────────

def read_version(tree: Path) -> tuple[tuple[int, int, int], int]:
    """A release's VERSION file, "1.2.0/1" → ((1, 2, 0), 1)."""
    text = (tree / "VERSION").read_text().strip()
    m = re.fullmatch(r"(\d+)\.(\d+)\.(\d+)(?:/(\d+))?", text)
    if not m:
        raise ValueError(f"{tree / 'VERSION'} says {text!r}, not <major>.<minor>.<revision>/<security>")
    return (int(m[1]), int(m[2]), int(m[3])), int(m[4] or 0)


def vname(v: tuple[int, int, int], security: int = 0) -> str:
    """The folder a version lives in: 1.2.0, or 1.2.0-s2 once a security fix is laid over it."""
    return ".".join(map(str, v)) + (f"-s{security}" if security else "")


# ── Where releases come from ──────────────────────────────────────────────────

def _download(url: str, timeout: float = 60) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": f"CC0AC-Weather boot loader (github.com/{REPO})"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.read()
    except urllib.error.URLError as e:
        if not (sys.platform == "win32" and isinstance(e.reason, ssl.SSLCertVerificationError)):
            raise
        log.warning("Windows doesn't yet hold the certificate that %s needs; fetching it and trying again", url)
        hosts = [urllib.parse.urlsplit(url).hostname or ""]
        if hosts[0] == "github.com":
            hosts.append("codeload.github.com")   # where a tag's archive is sent on to
        prime_windows_roots(hosts)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


# Windows holds only some trusted root certificates to begin with, and fetches each of the
# rest the first time its own HTTPS (the one Edge and PowerShell use) meets a site that needs
# it. Python reads only the roots already held, so on a newer Windows its first visit to such
# a site fails "unable to get local issuer certificate" (Reddit, 2026-12-26). One visit from
# PowerShell has Windows fetch the root; from then on Python trusts the site too.
_PRIME = ("[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12; "
          "foreach ($h in $args) { try { Invoke-WebRequest -UseBasicParsing -Method Head -TimeoutSec 20 "
          "-Uri ('https://' + $h + '/') | Out-Null } catch {} }")
_HOST_IN_CODE = re.compile(r"https://([a-z0-9-]+(?:\.[a-z0-9-]+)+)")


def prime_windows_roots(hosts: list[str], wait: bool = True) -> subprocess.Popen | None:
    """Have PowerShell visit each host once, so Windows fetches the root certificates they need."""
    hosts = sorted({h for h in hosts if h})
    if sys.platform != "win32" or not hosts:
        return None
    proc = subprocess.Popen(["powershell", "-NoProfile", "-NonInteractive", "-Command", f"& {{ {_PRIME} }}", *hosts],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if wait:
        try:
            proc.wait(timeout=30 + 20 * len(hosts))
        except subprocess.TimeoutExpired:
            proc.kill()
    return proc


def hosts_in(tree: Path) -> list[str]:
    """Every site a release's code names, from the https:// addresses in it."""
    found: set[str] = set()
    for f in [f for d in ("cc0ac", "updates") for f in (tree / d).rglob("*.py")]:
        try:
            found.update(_HOST_IN_CODE.findall(f.read_text(encoding="utf-8", errors="replace")))
        except OSError:
            pass
    return sorted(h for h in found if not h.startswith(("localhost", "127.")) and "example" not in h)


def _safe_extract(archive: Path, into: Path) -> Path:
    """Unpack a release archive, refusing anything that would land outside `into`."""
    with tarfile.open(archive) as tar:
        if hasattr(tarfile, "data_filter"):
            tar.extractall(into, filter="data")
        else:
            root = into.resolve()
            for m in tar.getmembers():
                if m.issym() or m.islnk() or not (root / m.name).resolve().is_relative_to(root):
                    raise ValueError(f"refusing {m.name} in {archive.name}")
            tar.extractall(into)
    tops = [p for p in into.iterdir() if p.is_dir()]
    if len(tops) != 1:
        raise ValueError(f"{archive.name} should hold one folder, not {len(tops)}")
    return tops[0]


class GitHub:
    """Releases are tags on GitHub: vX.Y.Z is a version, sN is security revision N.
    A tag is downloaded as a plain archive, so no git is needed."""

    def __init__(self, repo: str = REPO):
        self.repo = repo

    def tags(self) -> list[str]:
        body = _download(f"https://api.github.com/repos/{self.repo}/tags?per_page=100", timeout=30)
        return [t["name"] for t in json.loads(body)]

    def fetch(self, tag: str, dest: Path) -> None:
        # Unpacked beside dest in a plain folder, never in a tempfile one: since Python 3.13
        # a temp folder on Windows is locked to its owner, the lock moves with the folder,
        # and an install from an admin window made the owner "Administrators" — so the
        # station, running as the user, couldn't read its own program (1.7.3).
        work = dest.parent / f"{dest.name}.download"
        shutil.rmtree(work, ignore_errors=True)
        (work / "x").mkdir(parents=True)
        try:
            archive = work / f"{tag}.tar.gz"
            archive.write_bytes(_download(f"https://github.com/{self.repo}/archive/refs/tags/{tag}.tar.gz"))
            _safe_extract(archive, work / "x").rename(dest)
        finally:
            shutil.rmtree(work, ignore_errors=True)


class Folder:
    """Releases in a folder, one subfolder per tag: for tests, and for a station with no internet."""

    def __init__(self, path: Path):
        self.path = Path(path)

    def tags(self) -> list[str]:
        return sorted(p.name for p in self.path.iterdir() if p.is_dir())

    def fetch(self, tag: str, dest: Path) -> None:
        _copy_tree(self.path / tag, dest)


def _copy_tree(src: Path, dest: Path) -> None:
    shutil.copytree(src, dest, ignore=shutil.ignore_patterns(".git", "__pycache__", "*.pyc", "CLAUDE.md"))


def release_source(spec: str) -> GitHub | Folder:
    return GitHub(spec[len("github:"):]) if spec.startswith("github:") else Folder(Path(spec))


def newest_version(tags: list[str], current: tuple[int, int, int]) -> str | None:
    """The newest vX.Y.Z past `current`. A new minor or major version is taken as readily
    as a revision (UPDATES.md: Yes houses cross them); 1.4.0 is the first to take a major."""
    found = [(tuple(map(int, m.groups())), t) for t in tags if (m := VERSION_TAG.match(t))]
    later = [(v, t) for v, t in found if v > current]
    return max(later)[1] if later else None


def newest_security(tags: list[str]) -> int:
    return max((int(m[1]) for t in tags if (m := SECURITY_TAG.match(t))), default=0)


# ── The boot loader's own files ───────────────────────────────────────────────

class Boot:
    """One install: ROOT/bootloader.json (how it was installed), ROOT/state.json (what it
    has done), ROOT/versions/<v>/ (the releases), ROOT/updates.log."""

    def __init__(self, root: Path):
        self.root = Path(root)
        self.settings = json.loads((self.root / "bootloader.json").read_text())
        self.state_path = self.root / "state.json"
        self.state = json.loads(self.state_path.read_text())
        self.lock = threading.Lock()   # one update at a time

    def save(self) -> None:
        tmp = self.state_path.with_suffix(".saving")
        tmp.write_text(json.dumps(self.state, indent=1))
        tmp.replace(self.state_path)

    def version_dir(self, name: str | None = None) -> Path:
        return self.root / "versions" / (name or self.state["current"])

    @property
    def platform(self) -> str:
        return self.settings["platform"]

    @property
    def config(self) -> Path:
        return Path(self.settings["config"])

    def cfg(self) -> configparser.ConfigParser:
        c = configparser.ConfigParser(inline_comment_prefixes=("#", ";"))
        try:
            c.read_string(self.settings_text(), source=str(self.config))
        except (configparser.Error, OSError) as exc:
            log.warning("Couldn't read %s (%s); using the defaults", self.config, exc)
        station_timezone(c)
        return c

    def settings_text(self) -> str:
        """The station's settings as one text. From 1.8.24 they live in wrangler.ini,
        database.ini, source_plugin.ini, source.ini, process.ini, output_plugin.ini and
        display.ini beside config.ini, headed by namespace names ([wrangler.updates],
        [process.backup]); 1.8.0-1.8.23 had station.ini, source.ini, process.ini and
        display.ini ([station.updates]). This reads them by the code's names ([updates],
        [backup], [station]), which is all the boot loader needs. Before the station has
        moved them (its first start of 1.8), config.ini. Never two of them."""
        folder = self.config.parent
        if (folder / "wrangler.ini").exists():
            roots = ("wrangler", "database", "source_plugin", "source", "process", "output_plugin", "display")
        elif (folder / "station.ini").exists():
            roots = ("station", "source", "process", "display")
        else:
            return self.config.read_text(encoding="utf-8") if self.config.exists() else ""
        parts = []
        for root in roots:
            f = folder / f"{root}.ini"
            if f.exists():
                text = re.sub(rf"^(\s*)\[{root}\.([^.\]]+)\]", r"\1[\2]", f.read_text(encoding="utf-8"), flags=re.M)
                parts.append(re.sub(r"^(\s*)\[wrangler\]", r"\1[station]", text, flags=re.M))
        return "\n".join(parts)

    def folder(self, c: configparser.ConfigParser) -> Path:
        """The station's folder: [wrangler] folder (1.8.24), [device] write_path before."""
        got = c.get("station", "folder", fallback="").strip() or c.get("device", "write_path", fallback="").strip()
        return self.expand(got or "~/AcuRite")

    def expand(self, path: str) -> Path:
        """A path from config.ini as the station sees it: ~ is its home (see station_env)."""
        if path.startswith("~"):
            return Path(self.settings["home"]) / path[1:].lstrip("/\\")
        return Path(path).expanduser()

    def as_station_user(self, cmd: list[str]) -> list[str]:
        """On Linux the boot loader runs as root and the station as its own user. It may
        open port 443 for the hub and 80 for the dashboard, and nothing else root can do."""
        user = self.settings.get("user")
        if not user or os.name != "posix" or os.geteuid() != 0:
            return cmd
        return ["setpriv", f"--reuid={user}", f"--regid={user}", "--init-groups",
                "--inh-caps=+net_bind_service", "--ambient-caps=+net_bind_service", "--"] + cmd

    def station_env(self) -> dict:
        """The station's ~ is its home, so its own folder (~/.cc0ac-weather: raw logs, the hub's
        certificate, alert state) is kept with the readings, whoever starts it."""
        env = dict(os.environ, CC0AC_BOOTLOADER_ROOT=str(self.root), HOME=self.settings["home"])
        if os.name == "nt":
            env["USERPROFILE"] = self.settings["home"]
        if self.as_station_user([]):
            env["USER"] = env["LOGNAME"] = self.settings["user"]
        return env

    def station_cmd(self, *extra: str) -> list[str]:
        script = self.version_dir() / "acurite-capture.py"
        return self.as_station_user([self.settings["python"], str(script), "--config", str(self.config), *extra])

    def ctx(self, version_dir: Path, image: bool = False) -> SimpleNamespace:
        """What a migration or a security fix is handed."""
        return SimpleNamespace(
            platform=self.platform, root=self.root, config=self.config, home=Path(self.settings["home"]),
            user=self.settings.get("user"), python=self.settings["python"], version_dir=version_dir,
            hub_network=self.settings.get("hub_network", False),
            hub_interface=self.settings.get("hub_interface", "eth0"), image=image, mark=MARK, log=log,
            bootloader_cmd=[self.settings["python"], str(self.root / "bootloader.py"), "run"],
            run=_run, write_ours=write_ours, ours_or_absent=ours_or_absent)


def _run(cmd: list[str], check: bool = True, **kw: Any) -> subprocess.CompletedProcess:
    log.info("  $ %s", " ".join(cmd))
    try:
        return subprocess.run(cmd, check=check, **kw)
    except subprocess.CalledProcessError as exc:
        # A captured error message is otherwise lost: issue #8's log said only "exit status 1".
        said = " ".join(_text(x) for x in (exc.stderr, exc.stdout) if x).strip()
        if said:
            log.error("  %s said: %s", cmd[0], said)
        raise


def _text(out: Any) -> str:
    if isinstance(out, bytes):
        for enc in ("utf-8", "cp437", "latin-1"):
            try:
                return out.decode(enc)
            except UnicodeDecodeError:
                continue
    return str(out)


def routed_ports() -> set[str]:
    """The ports a default route leaves by: this machine's ways to your network."""
    routed = set()
    for family in ("-4", "-6"):
        out = subprocess.run(["ip", family, "route", "show", "default"], capture_output=True, text=True).stdout
        routed |= set(re.findall(r"\bdev (\S+)", out))
    return routed


def reaches_outside(port: str, run: Any = subprocess.run) -> bool:
    """Does this port actually get out? A route only says it is set up. Google's DNS
    answering a ping says it works; where pings are blocked, GitHub answering (the
    installer has just downloaded from it) says the same."""
    for cmd in (["ping", "-c", "1", "-W", "3", "-I", port, "8.8.8.8"],
                ["curl", "-fsS", "-o", "/dev/null", "--max-time", "10", "--interface", port, "https://github.com"]):
        try:
            if run(cmd, capture_output=True).returncode == 0:
                return True
        except OSError:   # no ping on this machine: the next way
            continue
    return False


def hub_ports(sys_net: Path = Path("/sys/class/net"), routed: set[str] | None = None) -> list[dict]:
    """The wired ports that could take the hub's cable: real Ethernet hardware (a USB
    adapter counts), not Wi-Fi, and not the port this machine reaches your network by.
    A port names itself after its place on the board (enp1s0) or, a USB adapter, after
    its own address (enx...), so a laptop's port is seldom eth0."""
    if routed is None:
        routed = routed_ports()
    ports = []
    for d in sorted(Path(sys_net).iterdir()):
        try:
            wired = (d / "type").read_text().strip() == "1" and (d / "device").exists()
        except OSError:
            continue
        if not wired or (d / "wireless").exists() or (d / "phy80211").exists() or d.name in routed:
            continue
        try:
            cable = (d / "carrier").read_text().strip() == "1"
        except OSError:   # a port that is down can't say
            cable = False
        ports.append({"name": d.name, "usb": "/usb" in os.path.realpath(d / "device"), "cable": cable})
    return ports


def ours_or_absent(path: Path) -> bool:
    """A file the boot loader wrote, or none at all, may be rewritten. A file someone wrote
    by hand is kept, so a machine set up by hand is left alone."""
    path = Path(path)
    try:
        return not path.exists() or any(MARK_TEXT in line
                                        for line in path.read_text(errors="replace").splitlines()[:3])
    except OSError:
        return False


def write_ours(path: Path, text: str, mode: int = 0o644, comment: tuple[str, str] = ("#", "")) -> None:
    """Write a file with the mark on its first line, or its second after a #! or <?xml line."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    mark = f"{comment[0]} {MARK_TEXT}{(' ' + comment[1]) if comment[1] else ''}"
    lines = text.splitlines()
    at = 1 if lines and (lines[0].startswith("#!") or lines[0].startswith("<?xml")) else 0
    body = "\n".join(lines[:at] + [mark] + lines[at:]) + "\n"
    tmp = path.with_name(path.name + ".cc0ac-new")
    tmp.write_text(body)
    os.chmod(tmp, mode)
    tmp.replace(path)


# ── Migrations and security fixes ─────────────────────────────────────────────

def _load(path: Path) -> Any:
    spec = importlib.util.spec_from_file_location(f"cc0ac_step_{path.stem}", path)
    assert spec and spec.loader   # a path to a .py file
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def steps(version_dir: Path, kind: str = "migrations") -> list[Path]:
    folder = version_dir / "updates" / kind
    return sorted(p for p in folder.iterdir() if STEP.match(p.name)) if folder.is_dir() else []


def run_migrations(boot: Boot, version_dir: Path, image: bool = False) -> list[str]:
    """Run the release's migrations this install hasn't run yet, in number order. Each is
    safe to run twice and says which platforms it is for. Returns the names it ran.

    A migration that depends on install settings names them in RERUN_WHEN, and runs again
    whenever they differ from the ones it last ran with: installing again with a new
    --hub-network PORT sets up that port, though 0003 ran once before without a hub."""
    ran = []
    last_inputs = boot.state.setdefault("migration_inputs", {})
    for path in steps(version_dir):
        name = path.stem
        module = _load(path)
        keys = getattr(module, "RERUN_WHEN", ())
        inputs = {k: boot.settings.get(k) for k in keys}
        if name in boot.state["migrations"] and (not keys or last_inputs.get(name) == inputs):
            continue
        if boot.platform in getattr(module, "PLATFORMS", PLATFORMS):
            log.info("Migration %s", name)
            module.apply(boot.ctx(version_dir, image))
            ran.append(name)
            if getattr(module, "NO_ROLLBACK", False):
                boot.state.setdefault("no_rollback", []).append(name)
        if name not in boot.state["migrations"]:
            boot.state["migrations"].append(name)
        if keys:
            last_inputs[name] = inputs
        boot.save()
    return ran


def apply_security(boot: Boot, version_dir: Path, fixes_tree: Path, upto: int) -> list[int]:
    """Lay the security fixes from `fixes_tree` numbered past this install's security
    revision, up to `upto`, over `version_dir`. A fix only adds or overlays files."""
    done = []
    for path in steps(fixes_tree, "security"):
        n = int(path.name[:4])
        if n <= boot.state["security"] or n > upto:
            continue
        module = _load(path)
        applies = getattr(module, "applies", None)
        if applies is None or applies(boot.state["current"]):
            log.info("Security fix %s", path.stem)
            module.apply(boot.ctx(version_dir))
        else:
            log.info("Security fix %s isn't needed by %s", path.stem, boot.state["current"])
        done.append(n)
    return done


# ── The station, as a child process ───────────────────────────────────────────

class Station:
    def __init__(self, boot: Boot):
        self.boot = boot
        self.proc: subprocess.Popen | None = None
        self.started = 0.0
        self.wanted = True

    def _output(self) -> Any:
        """systemd and Docker keep the station's output; on Windows and macOS it goes to station.log."""
        if self.boot.platform not in ("windows", "macos"):
            return None
        path = self.boot.root / "station.log"
        if path.exists() and path.stat().st_size > 5_000_000:
            path.replace(path.with_suffix(".log.1"))
        return open(path, "ab")

    def start(self) -> None:
        env = self.boot.station_env()
        out = self._output()
        cmd = self.boot.station_cmd()
        log.info("Starting the station: %s", self.boot.state["current"])
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        self.proc = subprocess.Popen(cmd, env=env, stdout=out, stderr=subprocess.STDOUT if out else None,
                                     cwd=self.boot.version_dir(), creationflags=flags)
        self.started = time.time()
        if out:
            out.close()

    def stop(self) -> None:
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(20)
            except subprocess.TimeoutExpired:
                self.proc.kill()
                self.proc.wait()

    def alive(self) -> bool:
        return self.proc is not None and self.proc.poll() is None


# ── Health check ──────────────────────────────────────────────────────────────

def _current_json(boot: Boot) -> dict:
    write_path = boot.folder(boot.cfg())
    try:
        return json.loads((write_path / "current.json").read_text())
    except (OSError, ValueError):
        return {}


def _utc(stamp: str) -> float:
    return datetime.strptime(stamp, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc).timestamp()


def reporting(boot: Boot) -> list[str]:
    """The sensors heard in the last half hour: the ones a new version must hear again."""
    now = time.time()
    out = []
    for s in _current_json(boot).get("sensors", []):
        try:
            if now - _utc(s["updated"]) < REPORTING_WINDOW_S:
                out.append(s["sensor_id"])
        except (KeyError, ValueError):
            pass
    return out


def dashboard_port(boot: Boot) -> int | None:
    c = boot.cfg()
    if not c.getboolean("web", "enabled", fallback=False):
        return None
    ports = [p.strip() for p in c.get("web", "port", fallback="12345").split(",") if p.strip()]
    return int(ports[-1]) if ports else None


def dashboard_answers(port: int) -> bool:
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/current.json", timeout=10) as resp:
            return resp.status < 500
    except urllib.error.HTTPError as exc:
        return exc.code < 500
    except OSError:
        return False


def _source_of(sensor_id: str) -> str:
    """What a new version must hear again for this sensor: the sensor itself, but for the
    internet's weather the service, since the airport it reads may change between versions
    (Silver City went Deming -> Grant County in 1.7.13, and 1.7.13 failed its trial for it)."""
    for family, before_1_8_23 in (("nws_", "nws-"), ("open_meteo", "open-meteo")):
        if sensor_id.startswith((family, before_1_8_23)):
            return family
    return sensor_id


def healthy(boot: Boot, station: Station, before: list[str], since: float,
            wait_s: float = HEALTH_WAIT_S) -> tuple[bool, str]:
    """Within `wait_s`: the station is running, the dashboard answers, and a new reading has
    come from a sensor that was reporting before the switch. Returns (ok, what was missing)."""
    port = dashboard_port(boot)
    deadline = time.time() + wait_s
    while True:
        running = station.alive()
        answers = port is None or (running and dashboard_answers(port))
        wanted = {_source_of(b) for b in before}
        heard = not before or any(
            _source_of(s["sensor_id"]) in wanted and _utc(s["updated"]) >= since
            for s in _current_json(boot).get("sensors", []) if "updated" in s)
        if running and answers and heard:
            return True, ""
        if time.time() >= deadline:
            missing = [w for w, ok in (("the station isn't running", running),
                                       (f"the dashboard (port {port}) doesn't answer", answers),
                                       (f"no new reading from {', '.join(before)}", heard)) if not ok]
            return False, "; ".join(missing)
        time.sleep(HEALTH_POLL_S)


_TZ_SAID: set[str] = set()


def station_timezone(c: configparser.ConfigParser) -> None:
    """[station] timezone, so the update time is the station's own wherever the
    computer's clock is set (a container's is usually UTC). The program it starts
    inherits it, and sets it again itself."""
    tz = c.get("station", "timezone", fallback="").strip()
    if not tz or os.environ.get("TZ") == tz or not hasattr(time, "tzset"):   # Windows: its own zone
        return
    if not re.fullmatch(r"[A-Za-z0-9_+-]+(/[A-Za-z0-9_+-]+)*", tz) or not (ZONEINFO / tz).is_file():
        if tz in _TZ_SAID:   # read every second: said once
            return
        _TZ_SAID.add(tz)
        log.error("[station] timezone = %s is not a time zone this computer has (%s); "
                  "using the computer's own", tz, ZONEINFO)
        return
    os.environ["TZ"] = tz
    time.tzset()
    log.info("Time zone: %s", tz)


# ── Updating ──────────────────────────────────────────────────────────────────

def policy(boot: Boot) -> tuple[bool, str]:
    c = boot.cfg()
    automatic = c.getboolean("updates", "automatic", fallback=True)
    when = c.get("updates", "time", fallback=DEFAULT_TIME).strip() or DEFAULT_TIME
    if not re.fullmatch(r"\d{1,2}:\d{2}", when):
        log.warning("[updates] time = %s isn't HH:MM; using %s", when, DEFAULT_TIME)
        when = DEFAULT_TIME
    return automatic, when


def due(boot: Boot, now: datetime) -> str | None:
    """"security", "all" (on the station's own weekday) or None: what to check now."""
    automatic, when = policy(boot)
    if not automatic or boot.state.get("last_check") == now.date().isoformat():
        return None
    h, m = map(int, when.split(":"))
    at = now.replace(hour=h, minute=0, second=0, microsecond=0) + timedelta(minutes=m + boot.state["jitter_min"])
    if now < at:
        return None
    return "all" if now.weekday() == boot.state["weekday"] else "security"


def upkeep_due(boot: Boot, now: datetime) -> str | None:
    """"disks", "disks+backup" (on the station's weekday, or any day after a backup failed) or
    None. Daily, half an hour after the update time, so it never lands in a new version's
    trial; with updates off too. A failed backup is tried each day until one works, not left
    a week (1.8.30: a NAS down one night kept its advisory up for the week)."""
    if boot.state.get("upkeep_day") == now.date().isoformat():
        return None
    _, when = policy(boot)
    h, m = map(int, when.split(":"))
    at = now.replace(hour=h, minute=0, second=0, microsecond=0) + timedelta(minutes=m + boot.state["jitter_min"] + 30)
    if now < at:
        return None
    return "disks+backup" if now.weekday() == boot.state["weekday"] or boot.state.get("backup_failed") else "disks"


def upkeep(boot: Boot, what: str) -> list[tuple[str, bool]]:
    """Run upkeep.py from the current version: the disks as root, the backup as the station's
    user (it owns the files). Returns (line, worked) per job; a version without it does nothing."""
    script = boot.version_dir() / "upkeep.py"
    if not script.exists():
        return []
    jobs: list[tuple[str, list[str], dict | None]] = []
    if "disks" in what:
        jobs.append(("disks", [boot.settings["python"], str(script), "disks", "--out", str(boot.root / "disks.json")], None))
    if "backup" in what and boot.cfg().get("backup", "path", fallback="").strip():
        cmd = boot.as_station_user([boot.settings["python"], str(script), "backup", "--config", str(boot.config)])
        jobs.append(("backup", cmd, boot.station_env()))
    said = []
    for name, cmd, env in jobs:
        try:
            out = subprocess.run(cmd, env=env, cwd=boot.version_dir(), capture_output=True, text=True, timeout=1800)
            line = (out.stdout.strip() or out.stderr.strip()[-300:] or f"exit {out.returncode}")
            worked = out.returncode == 0
        except (OSError, subprocess.TimeoutExpired) as exc:
            line, worked = f"didn't run: {exc}", False
        log.log(logging.INFO if worked else logging.WARNING, "Upkeep, %s: %s", name, line)
        said.append((f"{name}: {line}", worked))
        if name == "backup" and bool(boot.state.get("backup_failed")) != (not worked):
            boot.state["backup_failed"] = not worked     # upkeep_due: try again tomorrow, not next week
            boot.save()
    return said


SETTINGS_SUFFIXES = (".ini", ".creds", ".env")   # the settings files: cc0ac/archive.py's SUFFIXES
BEFORE = "archive/.before-update"                 # beside the settings, as private; the station never prunes it


def _settings_files(folder: Path) -> dict[str, Path]:
    return {f.name: f for f in sorted(folder.iterdir())
            if f.is_file() and not f.name.startswith(".") and f.name.endswith(SETTINGS_SUFFIXES)}


def _owned_like(path: Path, like: Path) -> None:
    """Run as root, what the boot loader writes among the settings stays their owner's."""
    if hasattr(os, "geteuid") and os.geteuid() == 0:
        st = like.stat()
        os.chown(path, st.st_uid, st.st_gid)


def save_settings(boot: Boot) -> list[str] | None:
    """Before a change of version: copy every settings file aside, so a rollback can put the
    settings back as this version left them (SPEC 3.13 step 3; a new version may rewrite them
    as it starts, as 1.8.24 did). The names saved; None if they couldn't be (the change goes
    on, and a rollback then switches only the software, as before 1.8.40)."""
    folder = boot.config.parent
    try:
        aside = folder / BEFORE
        shutil.rmtree(aside, ignore_errors=True)
        for d in (aside.parent, aside):
            if not d.exists():
                d.mkdir(mode=0o700)
                _owned_like(d, folder)
        names = []
        for name, f in _settings_files(folder).items():
            shutil.copy2(f, aside / name)
            _owned_like(aside / name, f)
            names.append(name)
        return names
    except OSError as exc:
        log.warning("Couldn't save the settings before the change (%s); a rollback would leave them as "
                    "the new version makes them", exc)
        return None


def _drop_saved(boot: Boot) -> None:
    shutil.rmtree(boot.config.parent / BEFORE, ignore_errors=True)


def put_back_settings(boot: Boot, saved: list[str], new: str) -> None:
    """A rollback: the settings as they were before the change. What the failed version left
    that differs is kept in archive/ under one time first, as any save's is, so nothing is lost."""
    folder, aside = boot.config.parent, boot.config.parent / BEFORE
    when = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    kept = []
    try:
        for name, f in _settings_files(folder).items():
            was = aside / name
            if name in saved and was.is_file() and was.read_bytes() == f.read_bytes():
                continue
            out, n = folder / "archive" / f"{when}.{name}", 2
            while out.exists():
                out, n = folder / "archive" / f"{when}-{n}.{name}", n + 1
            shutil.copy2(f, out)
            _owned_like(out, f)
            kept.append(name)
            if name not in saved:
                f.unlink()                      # the failed version made it; the old one never had it
        for name in saved:
            if (aside / name).is_file():
                shutil.copy2(aside / name, folder / name)
                _owned_like(folder / name, aside / name)
    except OSError as exc:
        log.error("Couldn't put the settings back as they were before %s (%s); they're as it left them", new, exc)
        return
    log.info("Settings put back as they were before %s%s", new,
             f"; what it changed is kept in archive/ at {when} ({', '.join(kept)})" if kept else " (it changed none)")
    _drop_saved(boot)


def switch(boot: Boot, station: Station | None, new: str, why: str, ran: list[str],
           wait_s: float = HEALTH_WAIT_S, saved: list[str] | None = None) -> bool:
    """Move the station to versions/<new>, prove it, and roll back if it doesn't prove itself.
    saved: the settings save_settings() set aside before the change, put back on a rollback."""
    old = boot.state["current"]
    before = reporting(boot)
    trial = {"before": before, "ran": ran, "why": why, "settings": saved}
    if station is None:   # `update` run by hand: the service picks it up when it next starts
        boot.state.update(previous=old, current=new, trial=trial)
        boot.save()
        log.info("%s ready in versions/%s; restart the service to use it", why, new)
        return True
    log.info("%s: switching %s → %s (must hear again: %s)", why, old, new, ", ".join(before) or "no sensor yet")
    station.stop()
    boot.state.update(previous=old, current=new, trial=trial)
    boot.save()
    since = next_second()
    station.start()
    return judge(boot, station, since, wait_s)


def next_second(clock=time.time, sleep=time.sleep) -> float:
    """Wait for the next whole second and return it. The station writes a reading's time to the
    second, so with the switch on a whole second every reading the new version writes is at or
    after it, and every one the stopped version wrote is before it. Taken to the fraction, a
    reading written in the switch's own second read as older than the switch, and an
    online-only station, heard at its start and then not for 15 minutes, failed a good
    version (1.8.41)."""
    now = clock()
    whole = float(int(now) + 1)
    sleep(whole - now)
    return whole


def judge(boot: Boot, station: Station, since: float, wait_s: float = HEALTH_WAIT_S) -> bool:
    """The health check on the version on trial, and the rollback if it fails."""
    trial, new, old = boot.state["trial"], boot.state["current"], boot.state["previous"]
    ok, missing = healthy(boot, station, trial["before"], since, wait_s)
    if ok:
        log.info("%s is healthy", new)
        boot.state["trial"] = None
        boot.save()
        _prune(boot)
        _drop_saved(boot)
        return True
    blocked = [m for m in trial["ran"] if m in boot.state.get("no_rollback", [])]
    if blocked or not old:
        log.error("%s is NOT healthy (%s), and %s, so it stays", new, missing,
                  f"migration {', '.join(blocked)} can't be undone" if blocked else "there is nothing to go back to")
        boot.state["trial"] = None
        boot.save()
        _drop_saved(boot)
        return False
    log.error("%s is NOT healthy (%s); rolling back to %s", new, missing, old)
    station.stop()
    if trial.get("settings") is not None:
        put_back_settings(boot, trial["settings"], new)
    if boot.state.get("held") == new:      # a version loaded by hand that failed: nothing to hold
        boot.state["held"] = None
    boot.state.update(current=old, previous=None, trial=None, failed=boot.state.get("failed", []) + [new])
    boot.save()
    station.start()
    return False


def _prune(boot: Boot) -> None:
    keep = {boot.state["current"], boot.state.get("previous")}
    for d in (boot.root / "versions").iterdir():
        if d.name not in keep:
            shutil.rmtree(d, ignore_errors=True)


def settings_since(version_dir: Path) -> tuple[int, int, int] | None:
    """The oldest version that reads this version's settings (updates/settings_since, from
    1.8.38); None when the version doesn't say, so nothing older can be loaded."""
    try:
        m = re.fullmatch(r"(\d+)\.(\d+)\.(\d+)", (version_dir / "updates" / "settings_since").read_text().strip())
    except OSError:
        return None
    return tuple(map(int, m.groups())) if m else None   # type: ignore[return-value]


def load_version(boot: Boot, station: Station | None, source: Any, tags: list[str],
                 want: tuple[int, int, int], wait_s: float = HEALTH_WAIT_S) -> str:
    """An earlier (or any) version asked for by hand from the station's Earlier settings and
    versions page (SPEC 3.13). Fetched, switched to and proved like an update, and rolled back
    if it doesn't prove itself. Automatic updates are then held at it until Update now. Never
    older than the running version's settings_since: an older one can't read the settings.
    Its migrations aren't run (the ones it has ran already) and the boot loader stays this one."""
    tag = vname(want)
    current_v, _ = read_version(boot.version_dir())
    floor = settings_since(boot.version_dir())
    if want == current_v:
        return f"{tag}: already running"
    if floor is None or want < floor:
        return (f"{tag}: not loaded; the oldest version that reads these settings is "
                f"{vname(floor) if floor else 'not known (this version does not say)'}")
    if f"v{tag}" not in tags:
        return f"{tag}: not loaded; there is no such release"
    staging = boot.root / "versions" / f".v{tag}.new"
    shutil.rmtree(staging, ignore_errors=True)
    source.fetch(f"v{tag}", staging)
    one_way = sorted({p.stem for p in steps(boot.version_dir()) if getattr(_load(p), "NO_ROLLBACK", False)}
                     - {p.stem for p in steps(staging)})
    if one_way:     # as rollback: never back past a migration that can't be undone
        shutil.rmtree(staging, ignore_errors=True)
        return f"v{tag}: not loaded; migration {', '.join(one_way)} can't be undone"
    v, _ = read_version(staging)
    name = vname(v)
    target = boot.version_dir(name)
    shutil.rmtree(target, ignore_errors=True)
    staging.rename(target)
    boot.state["held"] = name       # judge lets go of it if the version fails
    ok = switch(boot, station, name, f"Version v{tag}, loaded by hand", [], wait_s, save_settings(boot))
    if ok:
        log.info("Automatic updates are held at %s until Update now", name)
    return f"v{tag}: {'loaded; automatic updates held at it' if ok else 'rolled back'}"


def check_for_updates(boot: Boot, station: Station | None, what: str = "all",
                      wait_s: float = HEALTH_WAIT_S, by_hand: bool = False) -> str:
    """One check, scheduled or asked for by hand. Returns a line for the log. An automatic
    one leaves a held version be (it was loaded by hand); one asked for by hand lets go."""
    with boot.lock:
        source = release_source(boot.settings["releases"])
        tags = source.tags()
        if (m := LOAD.match(what)):
            return load_version(boot, station, source, tags, tuple(map(int, m.groups())), wait_s)  # type: ignore[arg-type]
        current_v, _ = read_version(boot.version_dir())
        report = []
        if what == "all" and boot.state.get("held"):
            if by_hand:
                log.info("Update now: letting go of the hold at %s", boot.state["held"])
                boot.state["held"] = None
                boot.save()
            else:
                report.append(f"held at {boot.state['held']} (loaded by hand; Update now lets go)")
        if what == "all" and not boot.state.get("held"):
            tag = newest_version(tags, current_v)
            if tag:   # one that failed before is tried again: UPDATES.md, "Health check and rollback"
                staging = boot.root / "versions" / f".{tag}.new"
                shutil.rmtree(staging, ignore_errors=True)
                source.fetch(tag, staging)
                v, sec = read_version(staging)
                name = vname(v)
                target = boot.version_dir(name)
                shutil.rmtree(target, ignore_errors=True)
                staging.rename(target)
                saved = save_settings(boot)         # before the migrations: they write settings
                ran = run_migrations(boot, target)
                ok = switch(boot, station, name, f"Version {tag}", ran, wait_s, saved)
                if ok:
                    boot.state["security"] = max(boot.state["security"], sec)
                    boot.save()
                    _refresh_self(boot, station)
                report.append(f"{tag}: {'installed' if ok else 'rolled back'}")
        top = newest_security(tags)
        if top > boot.state["security"]:
            with tempfile.TemporaryDirectory() as tmp:
                fixes = Path(tmp) / "fixes"
                source.fetch(f"s{top}", fixes)
                v, _ = read_version(boot.version_dir())
                name = vname(v, top)
                target = boot.version_dir(name)
                shutil.rmtree(target, ignore_errors=True)
                _copy_tree(boot.version_dir(), target)   # the fix goes on a copy, so rolling back is a switch
                done = apply_security(boot, target, fixes, top)
            ok = switch(boot, station, name, f"Security revision {top}", [], wait_s, save_settings(boot))
            if ok:
                boot.state["security"] = top
                boot.save()
            report.append(f"s{top} ({len(done)} fix(es)): {'installed' if ok else 'rolled back'}")
        return "; ".join(report) or "up to date"


def _refresh_self(boot: Boot, station: Station | None) -> None:
    """A new version may carry a new boot loader: put it in place and start it."""
    new = boot.version_dir() / "updates" / "bootloader.py"
    mine = boot.root / "bootloader.py"
    if not new.exists() or (mine.exists() and _sha(new) == _sha(mine)):
        return
    shutil.copy2(new, mine)
    log.info("The boot loader itself was updated")
    if station is not None:
        station.wanted = False
        station.stop()
        only = getattr(boot, "only_lock", None)
        if only is not None:
            only.close()          # the new one takes it (it waits a little for this one to go)
        os.execv(sys.executable, [sys.executable, str(mine), "run", "--root", str(boot.root)])


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


# ── Commands ──────────────────────────────────────────────────────────────────

def setup_logging(root: Path | None) -> None:
    handlers: list[logging.Handler] = [logging.StreamHandler()]
    if root is not None:
        root.mkdir(parents=True, exist_ok=True)
        handlers.append(logging.handlers.RotatingFileHandler(root / "updates.log", maxBytes=1_000_000,
                                                             backupCount=1, encoding="utf-8"))
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s",
                        handlers=handlers, force=True)


def install(args: Any) -> Boot:
    root = Path(args.root).resolve()
    root.mkdir(parents=True, exist_ok=True)
    (root / "versions").mkdir(exist_ok=True)
    settings_path = root / "bootloader.json"
    settings = {"platform": args.platform, "config": str(Path(args.config)), "home": str(Path(args.home)),
                "user": args.user, "python": args.python or sys.executable,
                "releases": args.releases, "hub_network": args.hub_network,
                "hub_interface": getattr(args, "hub_interface", None) or "eth0"}
    settings_path.write_text(json.dumps(settings, indent=1))
    if not (root / "state.json").exists():
        (root / "state.json").write_text(json.dumps({
            "current": None, "previous": None, "migrations": [], "security": 0,
            "weekday": random.randrange(7), "jitter_min": random.randrange(JITTER_MIN),
            "last_check": date.today().isoformat(), "installed": datetime.now().isoformat(timespec="seconds")}))
    boot = Boot(root)
    if boot.platform == "windows" and boot.state["current"] and boot.version_dir().is_dir():
        reset_permissions(boot.version_dir())
    stuck = bool(boot.state["current"]) and boot.version_dir().is_dir() and not readable(boot.version_dir())
    if stuck:
        # The running boot loader can't read it either, so asking it to update fails: stop it,
        # and install afresh with this (newer) boot loader. The old folder stays; nothing uses it.
        log.warning("%s can't be read (an older boot loader unpacked it from an admin window); "
                    "installing afresh", boot.version_dir())
        stop_service(boot)
    if boot.state["current"] and boot.version_dir().is_dir() and not args.source and not args.tag and not stuck:
        # Running the installer again is asking for the newest version (issue #7): without
        # this, a revision waited for the station's weekly day however often it was run.
        log.info("Already installed (%s); looking for a newer version", boot.state["current"])
        try:
            log.info("%s", ask_for_update(boot, "all"))
        except Exception as exc:   # no network, say: the installed version still stands
            log.warning("Couldn't look for a newer version (%s); keeping %s", exc, boot.state["current"])
        tree = boot.version_dir()
    else:
        staging = root / "versions" / ".install.new"
        shutil.rmtree(staging, ignore_errors=True)
        if args.source:
            _copy_tree(Path(args.source), staging)
        else:
            source = release_source(args.releases)
            tag = args.tag or newest_version(source.tags(), (1, 0, 0)) or ""
            if not tag:
                raise SystemExit("No release is published yet; install with --from a copy of the program")
            source.fetch(tag, staging)
        v, sec = read_version(staging)
        # The station's own visits (forecast, alerts, updates...) meet the same Windows: have it
        # fetch their roots now, in the background, rather than on each one's first failure.
        prime_windows_roots(hosts_in(staging), wait=False)
        tree = boot.version_dir(vname(v))
        if tree.exists() and boot.state["current"] == tree.name:
            shutil.rmtree(staging)   # the running version stays; the copy given is the same version
        else:
            shutil.rmtree(tree, ignore_errors=True)
            if tree.exists():
                shutil.rmtree(staging, ignore_errors=True)
                raise SystemExit(f"{tree} can't be replaced from this window. Delete that folder from a "
                                 "PowerShell window opened with Run as administrator, then run this again.")
            staging.rename(tree)
        boot.state.update(current=tree.name, security=max(boot.state["security"], sec))
        boot.save()
    shutil.copy2(tree / "updates" / "bootloader.py", root / "bootloader.py")
    # Migration 0002 starts the service, whose `run` would write state.json beside this install
    # (they collided on a reinstall, 1.7.29). Holding the only lock keeps that `run` waiting
    # until the migrations are done; a boot loader already running holds it, and is left be.
    only = hold_the_only_lock(root)
    try:
        ran = run_migrations(boot, tree, image=args.image)
    finally:
        if only is not None:
            only.close()
    if boot.platform == "windows" and not args.image and "0012_windows_task" not in ran:
        # Running the installer again mends the logon task too: it may be one an admin window
        # registered (which install.ps1 has just removed, with the user's Yes), disabled, or gone.
        step = tree / "updates" / "migrations" / "0012_windows_task.py"
        if step.exists():
            log.info("The logon task, made again")
            _load(step).apply(boot.ctx(tree))
    log.info("Installed %s in %s (ran %d migration(s))", boot.state["current"], root, len(ran))
    return boot


def hide_child_windows() -> None:
    """On Windows, every program this one starts from now on gets no window. A program
    started from a windowless one (pythonw, a scheduled task) otherwise opens a console
    window of its own: the readings check flashed one up every minute (akiendell 2026-12-15)."""
    if sys.platform != "win32" or getattr(subprocess.Popen.__init__, "hides_windows", False):
        return
    plain = subprocess.Popen.__init__

    def quiet(self: subprocess.Popen, *args: Any, creationflags: int = 0, **kw: Any) -> None:
        plain(self, *args, creationflags=creationflags | subprocess.CREATE_NO_WINDOW, **kw)

    quiet.hides_windows = True   # type: ignore[attr-defined]
    subprocess.Popen.__init__ = quiet   # type: ignore[method-assign]


def hold_the_only_lock(root: Path, wait_s: float = 0) -> Any:
    """Take ROOT/run.lock for as long as this process lives, or None if another `run` holds it.
    Two boot loaders ran at once on a Windows computer (issue #9: an old task left running
    beside a new one): each restarted its own version of the station, and an update deleted
    the folder of the one it didn't know about from under it. The OS lets go of the lock when
    the process ends, however it ends, so a crash never leaves it held. `wait_s`: a boot loader
    that has just replaced itself (_refresh_self) may start before the old process is gone."""
    f = open(root / ONLY_ONE, "a+b")
    until = time.monotonic() + wait_s
    while True:
        try:
            if os.name == "nt":
                import msvcrt
                f.seek(0)
                msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            return f
        except OSError:
            if time.monotonic() >= until:
                f.close()
                return None
            time.sleep(0.5)


def run(boot: Boot) -> None:
    hide_child_windows()
    only = hold_the_only_lock(boot.root, wait_s=30)
    if only is None:
        log.warning("Another boot loader is already running in %s; this one leaves", boot.root)
        return
    boot.only_lock = only        # kept open while this runs; the OS lets go when it ends
    boot.state = json.loads(boot.state_path.read_text())   # an install held the lock, and wrote it meanwhile
    if boot.state.get("can") != CAN:   # the station offers what this boot loader can do (SPEC 3.13)
        boot.state["can"] = CAN
        boot.save()
    station = Station(boot)
    stopping = threading.Event()

    def on_signal(*_: Any) -> None:
        stopping.set()
    for sig in (signal.SIGTERM, signal.SIGINT):
        signal.signal(sig, on_signal)

    station.start()
    if boot.state.get("trial"):   # stopped part way through proving a version: prove it from now
        threading.Thread(target=_reprove, args=(boot, station, time.time()), daemon=True).start()
    last_check = time.time()
    last_alert_out = None
    alive_at = 0.0
    while not stopping.wait(1):
        if time.time() - alive_at >= 60:   # so `update` by hand knows to ask this loop instead
            alive_at = time.time()
            (boot.root / ALIVE).write_text(str(os.getpid()))
        if station.wanted and not station.alive():
            rc = station.proc.returncode if station.proc else None
            if rc == 0:
                log.info("The station stopped to restart (settings saved)")
                time.sleep(1)
            else:
                log.warning("The station stopped (exit %s); starting it again in 10 s", rc)
                if stopping.wait(10):
                    break
            if station.wanted and not station.alive():
                station.start()
        if time.time() - last_check >= CHECK_EVERY_S:
            last_check = time.time()
            try:
                out = subprocess.run(boot.station_cmd("--check"), env=boot.station_env(),
                                     capture_output=True, text=True, timeout=120)
                line = (out.stdout or out.stderr).strip()
                if line != last_alert_out:
                    log.info("Readings check: %s", line)
                    last_alert_out = line
            except (OSError, subprocess.TimeoutExpired) as exc:
                log.warning("Readings check didn't run: %s", exc)
        asked = asked_by_hand(boot) if not boot.lock.locked() else None
        if asked is not None:
            what = asked
            threading.Thread(target=_scheduled, args=(boot, station, what, True), daemon=True).start()
            continue
        chore = upkeep_due(boot, datetime.now())
        if chore and not boot.lock.locked():
            boot.state["upkeep_day"] = date.today().isoformat()
            boot.save()
            threading.Thread(target=upkeep, args=(boot, chore), daemon=True).start()
        check = due(boot, datetime.now())
        if check and not boot.lock.locked():
            boot.state["last_check"] = date.today().isoformat()
            boot.save()
            threading.Thread(target=_scheduled, args=(boot, station, check), daemon=True).start()
    log.info("Stopping")
    station.wanted = False
    station.stop()
    (boot.root / ALIVE).unlink(missing_ok=True)


def asked_by_hand(boot: Boot) -> str | None:
    """"all" or "security" if an update was asked for, "load X.Y.Z" if the Earlier settings
    and versions page asked for a version, or "radio" if the setup page asked for the radio
    software; the asking taken away. Else None.
    `update` by hand writes ROOT/update-now; the setup page's Update now button runs as
    the station's user, which can't write here, so it writes ~/.cc0ac-weather/update-now
    in the station's home."""
    for asked in (boot.root / ASKED, Path(boot.settings["home"]) / ".cc0ac-weather" / ASKED):
        try:
            what = asked.read_text()[:64].strip()
            asked.unlink()
        except OSError:
            continue
        what = what if what in ("all", "security", "radio") or LOAD.match(what) else "all"
        log.info("Asked by hand to check for updates (%s, %s)", what, asked)
        return what
    return None


def ask_for_update(boot: Boot, what: str) -> str:
    """An update asked for by hand (`update`, or the installer run again). A running boot
    loader owns state.json and the station, so it is asked to do the work; else it's done here
    and the service takes the new version when it next starts."""
    alive = boot.root / ALIVE
    if alive.exists() and time.time() - alive.stat().st_mtime < 150:
        (boot.root / ASKED).write_text(what)
        return f"Asked the running boot loader to check; see {boot.root / 'updates.log'}"
    return check_for_updates(boot, None, what, by_hand=True)


def readable(tree: Path) -> bool:
    """False for a version folder this user can't open: Python 3.13+ on Windows made an older
    boot loader's download folder owner-only, and from an admin window the owner was
    Administrators (1.7.3)."""
    try:
        (tree / "VERSION").read_bytes()
        return True
    except PermissionError:
        return False


def reset_permissions(tree: Path) -> None:
    """Give a version folder its parent's ordinary permissions again (Windows). Mends 1.7.3's
    bug in place when the installer runs from an admin window — which, as an admin, would
    read the folder fine and never see that the station, running as the user, can't."""
    try:
        out = subprocess.run(["icacls", str(tree), "/reset", "/T", "/C", "/Q"],
                             capture_output=True, text=True, timeout=300)
        log.info("Reset the permissions of %s: %s", tree, (out.stdout or out.stderr).strip() or out.returncode)
    except (OSError, subprocess.TimeoutExpired) as exc:
        log.warning("Couldn't reset the permissions of %s: %s", tree, exc)


def stop_service(boot: Boot) -> None:
    """Stop the service that runs the boot loader, and forget that one was running."""
    how = {"windows": ["schtasks", "/End", "/TN", "CC0AC-Weather"],
           "pi": ["systemctl", "stop", "cc0ac-weather.service"],
           "debian": ["systemctl", "stop", "cc0ac-weather.service"]}
    cmd = how.get(boot.platform)
    if cmd:
        try:
            out = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
            log.info("Stopped the boot loader (%s): %s", " ".join(cmd), (out.stdout or out.stderr).strip())
        except (OSError, subprocess.TimeoutExpired) as exc:
            log.warning("Couldn't stop the boot loader (%s): %s", " ".join(cmd), exc)
    (boot.root / ALIVE).unlink(missing_ok=True)


def loader_running(boot: Boot) -> bool:
    """A boot loader's `run` touches ROOT/running every minute while it runs."""
    alive = boot.root / ALIVE
    return alive.exists() and time.time() - alive.stat().st_mtime < 150


def start_service(boot: Boot, wait_s: float = 30) -> str:
    """Start the service that runs the boot loader, if no boot loader is running, and say
    whether it came up. Running the installer again, or `update`, used to leave a stopped
    station stopped while saying it starts now (issue #7)."""
    if loader_running(boot):
        return "The boot loader is running."
    how = {"windows": ["schtasks", "/Run", "/TN", "CC0AC-Weather"],
           "pi": ["systemctl", "start", "cc0ac-weather.service"],
           "debian": ["systemctl", "start", "cc0ac-weather.service"],
           "macos": ["launchctl", "kickstart", f"gui/{os.getuid() if hasattr(os, 'getuid') else 0}/{LAUNCHD_LABEL}"]}
    cmd = how.get(boot.platform)
    if not cmd:
        return "Start the container to run the station."
    try:
        out = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return f"Couldn't start the service ({' '.join(cmd)}): {exc}"
    if out.returncode != 0:
        return f"Couldn't start the service ({' '.join(cmd)}): {(out.stderr or out.stdout).strip()}"
    deadline = time.time() + wait_s
    while time.time() < deadline:
        if loader_running(boot):
            log.info("Started the service; the boot loader is running")
            return "Started the station."
        time.sleep(1)
    return (f"Asked the service to start ({' '.join(cmd)}), but no boot loader answered within "
            f"{wait_s:.0f} s; see {boot.root / 'updates.log'}")


def web_ports(boot: Boot) -> list[str]:
    return [p.strip() for p in boot.cfg().get("web", "port", fallback="12345").split(",") if p.strip()]


def web_answering(boot: Boot) -> list[str]:
    """The station's web ports that take a connection on this computer."""
    import socket
    answering = []
    for port in web_ports(boot):
        try:
            with socket.create_connection(("127.0.0.1", int(port)), timeout=2):
                answering.append(port)
        except (OSError, ValueError):
            pass
    return answering


def station_answers(boot: Boot, wait_s: float = 120) -> bool:
    """Wait for the station's web server. A running boot loader isn't a running station: on
    2026-12-15 the installer said "All set" over a station failing every 10 s."""
    deadline = time.time() + wait_s
    while True:
        if web_answering(boot):
            return True
        if time.time() >= deadline:
            return False
        time.sleep(2)


def running_line(boot: Boot) -> str:
    """For `status`: is the boot loader running, and is the station's web server answering?"""
    if not loader_running(boot):
        alive = boot.root / ALIVE
        since = (f" (last seen {datetime.fromtimestamp(alive.stat().st_mtime).isoformat(timespec='minutes')})"
                 if alive.exists() else "")
        start = {"windows": 'schtasks /Run /TN CC0AC-Weather',
                 "pi": "sudo systemctl start cc0ac-weather", "debian": "sudo systemctl start cc0ac-weather",
                 "macos": f"launchctl kickstart gui/$(id -u)/{LAUNCHD_LABEL}"}.get(boot.platform)
        return f"running: NO, the boot loader isn't running{since}" + (f"; start it: {start}" if start else "")
    ports = web_ports(boot)
    answering = web_answering(boot)
    web = (f"web server answering on port(s) {', '.join(answering)}" if answering
           else f"web server NOT answering on port(s) {', '.join(ports)}; see {boot.root / 'station.log'}"
           if boot.platform in ("windows", "macos") else
           f"web server NOT answering on port(s) {', '.join(ports)}")
    return f"running: yes, boot loader running; {web}"


RADIO_STEP = "0007_radio"


def install_radio(boot: Boot, station: Station | None) -> str:
    """The setup page's Install the radio software: the radio step again, run by the boot
    loader (root on a Pi or Debian, so the user is never asked for sudo), then the station
    restarted so it finds rtl_433."""
    with boot.lock:
        if boot.platform not in ("pi", "debian"):
            return f"not on {boot.platform}: nothing done"
        path = next((p for p in steps(boot.version_dir()) if p.stem == RADIO_STEP), None)
        if path is None:
            return "this version has no radio step"
        _load(path).apply(boot.ctx(boot.version_dir()))
        if station is not None:
            station.stop()     # the run loop starts it again, and it looks for rtl_433 afresh
        return "installed" if shutil.which("rtl_433") else "rtl_433 still isn't there (see the lines above)"


def _scheduled(boot: Boot, station: Station, what: str, by_hand: bool = False) -> None:
    if what == "radio":
        try:
            log.info("Radio software asked for by the setup page: %s", install_radio(boot, station))
        except Exception as exc:
            log.error("Radio software didn't install: %s", exc)
        return
    try:
        log.info("%s (%s): %s", "Asked by hand" if by_hand else "Scheduled check", what,
                 check_for_updates(boot, station, what, by_hand=by_hand))
    except Exception as exc:   # the next scheduled check tries again
        log.error("Scheduled check (%s) failed: %s", what, exc)


def _reprove(boot: Boot, station: Station, since: float) -> None:
    with boot.lock:
        judge(boot, station, since)


def utf8_mode() -> int | None:
    """Windows opens text files in its own code page (cp1252) unless Python is in UTF-8
    mode, and config.ini.example (an icon) and readings aren't cp1252: a fresh install died
    in its first migration (measured 2026-12-14). So on Windows the boot loader runs itself
    again in UTF-8 mode, and the station it starts inherits PYTHONUTF8. The exit code to
    leave with, or None to carry on here."""
    if sys.platform != "win32" or sys.flags.utf8_mode:
        return None
    os.environ["PYTHONUTF8"] = "1"
    return subprocess.call([sys.executable, "-X", "utf8", *sys.argv])


# ── Uninstall ─────────────────────────────────────────────────────────────────

# Files the boot loader's steps wrote outside ROOT on a Pi or Debian computer. Each goes
# only while it still carries the mark: a file someone has since written by hand stays.
SYSTEM_FILES = ("/etc/systemd/system/cc0ac-weather.service",
                "/etc/systemd/system/cc0ac-keep-network.service", "/etc/systemd/system/cc0ac-keep-network.timer",
                "/usr/local/libexec/cc0ac-weather/keep-network", "/usr/local/libexec/cc0ac-weather/replug-radio",
                "/etc/sudoers.d/cc0ac-weather-radio", "/etc/modprobe.d/cc0ac-weather-radio.conf",
                "/etc/systemd/system/dnsmasq.service.d/cc0ac-restart.conf", "/etc/dnsmasq.d/cc0ac-hub.conf",
                "/etc/NetworkManager/system-connections/cc0ac-hub.nmconnection",
                "/etc/sysctl.d/90-cc0ac-forward.conf")
NFTABLES = "/etc/nftables.conf"
HUB_PORT_FILES = (NFTABLES, "/etc/dnsmasq.d/cc0ac-hub.conf", "/etc/sysctl.d/90-cc0ac-forward.conf",
                  "/etc/NetworkManager/system-connections/cc0ac-hub.nmconnection")
NFTABLES_STOCK = """#!/usr/sbin/nft -f

flush ruleset

table inet filter {
	chain input {
		type filter hook input priority filter;
	}
	chain forward {
		type filter hook forward priority filter;
	}
	chain output {
		type filter hook output priority filter;
	}
}
"""
NEEDS_ADMIN = 5   # Windows: the task was made from an administrator window; uninstall.ps1 asks


def hubs_back(boot: Boot) -> list[str]:
    """Send each hub this station pointed at itself back to AcuRite, with the running
    version's own hub_point (the setup page's Undo). What's left pointed here comes back."""
    state = Path(boot.settings["home"]) / ".cc0ac-weather" / "hub-pointed.json"
    try:
        pointed = json.loads(state.read_text())
    except (OSError, ValueError):
        return []
    if not pointed:
        return []
    code = boot.version_dir() / "cc0ac" / "hub_point.py" if boot.state.get("current") else None
    if code is None or not code.exists():
        return [f"{h} at {w.get('ip')}" for h, w in pointed.items()]
    hub_point = _load(code)
    hub_point.STATE = state
    left = []
    for hub_id, was in pointed.items():
        ip = was.get("ip", "")
        print(f"Sending hub {hub_id} at {ip} back to AcuRite (it restarts; up to a minute)...", flush=True)
        done = hub_point.point_back(ip) if ip else {"ok": False, "why": "no address kept for it"}
        if done.get("ok"):
            log.info("uninstall: hub %s at %s sends to AcuRite again", hub_id, ip)
        else:
            log.warning("uninstall: hub %s at %s: %s", hub_id, ip, done.get("why"))
            left.append(f"{hub_id} at {ip}: {done.get('why')}")
    return left


def remove_service(boot: Boot) -> bool:
    """Stop the station and take away what starts it. False: Windows wouldn't let this
    window remove the task (made from an administrator window)."""
    stop_service(boot)
    if boot.platform == "windows":
        task = ["schtasks", "/Query", "/TN", "CC0AC-Weather"]
        if subprocess.run(task, capture_output=True).returncode == 0:
            out = subprocess.run(["schtasks", "/Delete", "/TN", "CC0AC-Weather", "/F"], capture_output=True, text=True)
            log.info("uninstall: schtasks /Delete: %s", (out.stdout or out.stderr).strip())
            if subprocess.run(task, capture_output=True).returncode == 0:
                return False
    elif boot.platform == "macos":
        uid = str(os.getuid()) if hasattr(os, "getuid") else "0"
        subprocess.run(["launchctl", "bootout", f"gui/{uid}/{LAUNCHD_LABEL}"], capture_output=True)
        (Path.home() / "Library" / "LaunchAgents" / f"{LAUNCHD_LABEL}.plist").unlink(missing_ok=True)
    elif boot.platform in ("pi", "debian"):
        subprocess.run(["systemctl", "disable", "--now", "cc0ac-weather.service", "cc0ac-keep-network.timer"],
                       capture_output=True)
    return True


def remove_system_files(prefix: Path = Path("/")) -> list[str]:
    """Pi and Debian: the files the steps wrote, and the hub port's network and firewall."""
    at = lambda f: prefix / f.lstrip("/")   # noqa: E731
    gone = []
    for f in SYSTEM_FILES:
        path = at(f)
        if path.exists() and MARK_TEXT in path.read_text(errors="replace"):
            path.unlink()
            gone.append(f)
    for folder in ("/usr/local/libexec/cc0ac-weather", "/etc/systemd/system/dnsmasq.service.d"):
        try:
            at(folder).rmdir()
        except OSError:
            pass
    nft = at(NFTABLES)
    if nft.exists() and MARK_TEXT in nft.read_text(errors="replace"):
        before = Path(str(nft) + ".before-cc0ac")
        if before.exists():
            before.replace(nft)
        else:
            nft.write_text(NFTABLES_STOCK)
        gone.append(NFTABLES)
    return gone


def settle_system(gone: list[str], prefix: Path = Path("/")) -> None:
    """Tell systemd, NetworkManager, nftables and dnsmasq what changed under them."""
    subprocess.run(["systemctl", "daemon-reload"], capture_output=True)
    if "/etc/NetworkManager/system-connections/cc0ac-hub.nmconnection" in gone:
        subprocess.run(["nmcli", "connection", "reload"], capture_output=True)
    if NFTABLES in gone:
        subprocess.run(["systemctl", "restart", "nftables"], capture_output=True)
    if "/etc/dnsmasq.d/cc0ac-hub.conf" in gone:
        others = [f for f in (prefix / "etc/dnsmasq.d").glob("*") if not f.name.startswith("README")]
        subprocess.run(["systemctl", "restart" if others else "disable", *([] if others else ["--now"]), "dnsmasq"],
                       capture_output=True)


def remove_tree(root: Path, keep: Path | None) -> list[str]:
    """Delete ROOT, all but `keep` when it lies inside ROOT. What couldn't go comes back."""
    stuck: list[str] = []
    note = lambda _f, path, _e: stuck.append(str(path))   # noqa: E731
    if not root.exists():
        return stuck
    inside = keep is not None and keep.resolve().is_relative_to(root.resolve()) and keep.resolve() != root.resolve()
    if not inside:
        shutil.rmtree(root, onerror=note)
        return stuck
    top = root.resolve() / keep.resolve().relative_to(root.resolve()).parts[0]
    for child in root.resolve().iterdir():
        if child == top:
            continue
        if child.is_dir() and not child.is_symlink():
            shutil.rmtree(child, onerror=note)
        else:
            try:
                child.unlink()
            except OSError:
                stuck.append(str(child))
    return stuck


def uninstall(boot: Boot, everything: bool = False, leave_hub: bool = False) -> int:
    """Hubs back to AcuRite first (else the AcuRite app goes quiet with the station), then
    the service, the system files, and the program. The readings and settings stay unless
    `everything`, so installing again carries on where it left off."""
    if boot.platform == "docker":
        print("In Docker: press Undo under 1 The hub on the setup page first, then\n"
              "  docker compose down          (in setup/docker)\n"
              "  docker volume rm cc0ac-weather-data   (only to delete the readings and settings too)")
        return 0
    if not leave_hub:
        left = hubs_back(boot)
        if left:
            print("These hubs still send to this station, and would go quiet if it went:\n  " + "\n  ".join(left) +
                  "\nOn the setup page, 1 The hub, press Undo; or set the hub's Server Name back to "
                  f"{ACURITE_SERVER} on its own page (http://HUB/). Then run this again, or add --leave-hub.")
            return 1
    if not remove_service(boot):
        print("Windows wouldn't let this window remove the CC0AC-Weather task: it was made from an "
              "administrator window. uninstall.bat asks Windows for that.")
        return NEEDS_ADMIN
    gone: list[str] = []
    if boot.platform in ("pi", "debian"):
        gone = remove_system_files()
        settle_system(gone)
    home = Path(boot.settings["home"])
    log.info("uninstall: removed %s; deleting %s%s", ", ".join(gone) or "no system files", boot.root,
             f" and {home}" if everything else f" (keeping {home})")
    logging.shutdown()   # updates.log is in ROOT
    for h in logging.getLogger().handlers[:]:
        logging.getLogger().removeHandler(h)
    os.chdir(home.parent if home.exists() else Path.home())
    stuck = remove_tree(boot.root, None if everything else home)
    if everything:
        stuck += remove_tree(home, None)
        if boot.platform in ("pi", "debian") and boot.settings.get("user"):
            subprocess.run(["userdel", boot.settings["user"]], capture_output=True)
    print("CC0AC-Weather is uninstalled.")
    if not everything and home.exists():
        print(f"Your readings and settings are kept in {home}: installing again carries on from them. "
              "To delete them too, delete that folder.")
    if boot.settings.get("hub_network") and boot.platform in ("pi", "debian"):
        print("If the hub's cable is plugged into this computer, plug it back into your router.")
    if any(f in gone for f in HUB_PORT_FILES):
        print("Restart the computer to finish undoing the hub port's network settings.")
    if stuck:
        print("Couldn't delete (close anything using them, then delete by hand):\n  " + "\n  ".join(stuck[:10]))
        return 2
    return 0


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description="CC0AC-Weather's boot loader (UPDATES.md)")
    sub = p.add_subparsers(dest="cmd", required=True)
    here = Path(__file__).resolve().parent
    i = sub.add_parser("install", help="install the station, or finish an install that stopped")
    i.add_argument("--platform", required=True, choices=PLATFORMS)
    i.add_argument("--root", required=True, help="where the boot loader and the versions live")
    i.add_argument("--config", required=True, help="config.ini")
    i.add_argument("--home", required=True, help="the station's own folder (readings and settings)")
    i.add_argument("--user", help="Linux: the user the station runs as")
    i.add_argument("--python", help="the Python that runs the station (default: this one)")
    i.add_argument("--from", dest="source", help="install this copy of the program, not a download")
    i.add_argument("--tag", help="install this release tag, not the newest")
    i.add_argument("--releases", default=f"github:{REPO}", help="github:<owner>/<repo>, or a folder of releases")
    i.add_argument("--image", action="store_true", help="building an SD card image: write, start nothing")
    i.add_argument("--no-hub-network", dest="hub_network", action="store_false",
                   help="Pi/Debian: leave the network port alone (no AcuRite hub on the cable)")
    i.add_argument("--hub-interface", help="Pi/Debian: the port the hub's cable plugs into (default eth0)")
    i.add_argument("--then-run", action="store_true", help="Docker: install if needed, then run")
    for name, text in (("run", "the service"), ("update", "look for updates now"), ("status", "say what's installed"),
                       ("diagnostics", "make the file to attach to a problem report"),
                       ("backup", "back up now"), ("disks", "check the disks now")):
        s = sub.add_parser(name, help=text)
        s.add_argument("--root", default=str(here))
        if name == "update":
            s.add_argument("--security-only", action="store_true")
    u = sub.add_parser("uninstall", help="send the hub back to AcuRite, then remove the station (readings kept)")
    u.add_argument("--root", default=str(here))
    u.add_argument("--everything", action="store_true", help="delete the readings and settings too")
    u.add_argument("--leave-hub", action="store_true", help="remove it even if a hub still sends to it")
    sub.add_parser("ports", help="the wired ports that could take the hub's cable, for the installer")
    o = sub.add_parser("outside", help="the ports that reach the internet, besides the hub's; for the installer")
    o.add_argument("--except", dest="hub", help="the hub's port, never counted")
    args = p.parse_args(argv)
    if args.cmd == "outside":   # one per line; none at all exits 1
        found = [port for port in sorted(routed_ports() - {args.hub}) if reaches_outside(port)]
        print("\n".join(found))
        sys.exit(0 if found else 1)
    if args.cmd == "ports":   # one per line: name, usb or board, cable or none
        for port in hub_ports():
            print(port["name"], "usb" if port["usb"] else "board", "cable" if port["cable"] else "none")
        return
    root = Path(args.root).resolve()
    setup_logging(root)
    if args.cmd == "install":
        if args.platform != "windows" and sys.platform == "win32":
            raise SystemExit("On Windows use --platform windows")
        boot = install(args)
        if args.then_run:
            run(boot)
        elif not args.image:
            said = start_service(boot)
            log.info("%s", said)
            print(said)
            if not loader_running(boot):
                raise SystemExit(3)   # the installer says it didn't start, not "starts now"
            if boot.platform != "docker" and not station_answers(boot):
                log.warning("The boot loader runs, but the station's web server hasn't answered; see %s",
                            boot.root / "station.log")
                raise SystemExit(3)
        return
    boot = Boot(root)
    if args.cmd == "uninstall":
        sys.exit(uninstall(boot, args.everything, args.leave_hub))
    if args.cmd == "run":
        run(boot)
    elif args.cmd == "update":
        print(ask_for_update(boot, "security" if args.security_only else "all"))
        if not loader_running(boot):
            print(start_service(boot))
    elif args.cmd in ("backup", "disks"):
        said = upkeep(boot, args.cmd)
        if not said:
            said = [("this version has no upkeep.py" if not (boot.version_dir() / "upkeep.py").exists()
                     else "no [backup] path in config.ini", False)]
        print("\n".join(line for line, _ in said))
        sys.exit(0 if all(worked for _, worked in said) else 1)
    elif args.cmd == "diagnostics":
        out = subprocess.run(boot.station_cmd("--diagnostics"), env=boot.station_env(),
                             cwd=boot.version_dir(), capture_output=True, text=True)
        print((out.stdout + out.stderr).strip())
        raise SystemExit(out.returncode)
    elif args.cmd == "status":
        s = boot.state
        automatic, when = policy(boot)
        day = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"][s["weekday"]]
        print(f"version {s['current']} (security revision {s['security']}), previous {s['previous'] or 'none'}\n" +
              (f"updates: yes, daily at {when} + {s['jitter_min']} min, new versions on {day}s; "
               f"last checked {s.get('last_check')}\n" if automatic else "updates: no\n") +
              (f"held at {s['held']}: loaded by hand, so new versions wait for Update now\n" if s.get("held") else "") +
              f"migrations run: {len(s['migrations'])}; platform {boot.platform}; log {root / 'updates.log'}\n" +
              running_line(boot))


if __name__ == "__main__":
    again = utf8_mode()
    if again is not None:
        sys.exit(again)
    main()
