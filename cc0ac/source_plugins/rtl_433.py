"""
rtl_433 with a USB radio dongle (RTL-SDR) as a source.

rtl_433 (https://github.com/merbanan/rtl_433) decodes the sensors' radio
messages off the air and prints each one as a line of JSON. This source runs
it, turns each line into a Reading, and restarts it if it stops. rtl_433 knows
about 250 kinds of sensor, AcuRite's among them; fields are read by rtl_433's
own names, so most weather sensors it decodes come through, not only AcuRite's.

AcuRite sensors get the same sensor IDs and types the Access hub gives them
(an 8-digit ID; Atlas, tower, 5N1), so names in [sensors] work for either.
Any other brand's sensor gets <model>-<id>[-<channel>] as its ID, and the type
"outdoor" if it reports wind, rain, UV, light or lightning (so it gets an
outdoor card), or else its rtl_433 model name (a room card).

Tested with a real dongle on AcuRite sensors. Other brands are checked only
against the rtl_433 project's recorded outputs (tests/rtl_433_samples.jsonl);
see SUPPORTED.md.

Every line rtl_433 prints is kept in radio-raw/<date>.log beside config.ini
for 14 days, neighbours' sensors included, so a problem report can carry what
the radio actually heard (--diagnostics bundles it).

Rain: sensors send a running total that only goes up (and starts again from
zero when the batteries are changed). This source turns that into rain since
local midnight and rain in the last hour, the way the hub reports it, and keeps
what it needs for that in rtl_433-rain.json beside config.ini, so a restart
doesn't lose the day's rain.
"""

from __future__ import annotations

import configparser
import json
import logging
import os
import subprocess
import threading
import time
from collections import deque
from collections.abc import Collection, Iterable, Iterator
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from cc0ac import sensor_config
from cc0ac.config import dongles
from cc0ac.plugins import Setting
from cc0ac.source_plugins import FIELDS, Emit, Reading, derive, saddlebag

log = logging.getLogger("acurite")

NAME = "rtl_433"
SECTION = "capture"
SETTINGS = (Setting("device_index", "Which dongle"), Setting("protocols", "rtl_433 protocols"),
            Setting("frequency", "Radio band"), Setting("hop_seconds", "Seconds on each band"),
            Setting("read", "Recordings to decode instead"))
CONFIG_DIR = Path.home() / ".cc0ac-weather"
DEFAULT_PROTOCOLS = ["40", "74"]   # see config.ini.example (wizard.ACURITE_PROTOCOLS too); `rtl_433 -R help` lists them all
RAW_KEEP_DAYS = 14

# rtl_433's model names → the hub's names for the same sensors.
ACURITE_TYPES = {"Acurite-Atlas": "Atlas", "Acurite-Iris": "Iris", "Acurite-Tower": "tower",
                 "Acurite-5n1": "5N1"}

# What differs between a sensor's repeats of one message (raw_msg carries the
# sequence number), so isn't compared when dropping repeats. -M level adds the
# signal levels, which differ a little from one repeat to the next.
REPEAT_VARIES = ("time", "sequence_num", "raw_msg", "mic", "mod", "freq", "freq1", "freq2", "rssi", "snr", "noise")

# Fields that mean a sensor is outdoors, for brands whose type names we don't know.
OUTDOOR_FIELDS = ("wind_mph", "wind_gust_mph", "wind_dir_deg", "uv_index", "light_lux", "strike_count")


def enabled(cfg: configparser.ConfigParser) -> bool:
    return cfg.getboolean("capture", "enabled", fallback=False)


def command(cfg: configparser.ConfigParser, device: str | None = None) -> list[str]:
    """The rtl_433 command line. [capture] read = a recording (.cu8) or several,
    comma-separated, decodes those instead of the dongle: for testing.
    protocols = all leaves the choice to rtl_433 (its default decoders);
    frequency = one or more, comma-separated (e.g. 915M); with several, the
    radio hops between them every hop_seconds and misses what's sent elsewhere.
    device: one of several dongles in device_index (None: device_index as it is).
    As many frequencies as dongles gives each dongle its own, in order, no hopping."""
    protocols = DEFAULT_PROTOCOLS
    if cfg.has_option("capture", "protocols"):
        protocols = [p.strip() for p in cfg.get("capture", "protocols").split(",") if p.strip()]
    if [p.lower() for p in protocols] == ["all"]:
        protocols = []
    # -M level: each message carries how strongly it was heard (rssi, snr, noise).
    cmd = ["rtl_433", "-F", "json", "-M", "time:utc", "-M", "level"]
    files = [f.strip() for f in cfg.get("capture", "read", fallback="").split(",") if f.strip()]
    if files:
        for f in files:
            cmd += ["-r", str(Path(f).expanduser())]
    else:
        cmd += ["-d", device if device is not None else cfg.get("capture", "device_index", fallback="0")]
        freqs = [f.strip() for f in cfg.get("capture", "frequency", fallback="").split(",") if f.strip()]
        devices = dongles(cfg)
        if device is not None and len(devices) > 1 and len(freqs) == len(devices):
            freqs = [freqs[devices.index(device)]]
        for f in freqs:
            cmd += ["-f", f]
        if len(freqs) > 1:
            cmd += ["-H", cfg.get("capture", "hop_seconds", fallback="30")]
    for p in protocols:
        cmd += ["-R", p]
    return cmd


def _first(raw: dict, *keys: Any) -> Any:
    for k in keys:
        if raw.get(k) is not None:
            return raw[k]
    return None


def _scaled(raw: dict, units: dict, places: int = 1) -> float | None:
    """The first of several rtl_433 fields present, converted: units = {name: factor}."""
    for k, factor in units.items():
        if raw.get(k) is not None:
            return round(float(raw[k]) * factor, places)
    return None


def decode(raw: dict) -> tuple[str, str, dict, float | None] | None:
    """(sensor_id, type, fields, rain counter in inches) from one rtl_433 message,
    or None if it carries no sensor ID."""
    model = str(raw.get("model", ""))
    rid = raw.get("id")
    if not model or rid is None:
        return None
    acurite = model.lower().startswith("acurite")
    if acurite and str(rid).isdigit():
        sensor_id = f"{int(rid):08d}"
    else:
        # Lower case: config.ini's [sensors] names are read in lower case.
        sensor_id = (f"{model}-{rid}" + (f"-{raw['channel']}" if raw.get("channel") not in (None, "") else "")).lower()
    kind = ACURITE_TYPES.get(model, model.split("-", 1)[1] if acurite and "-" in model else model)

    fields = {
        "temp_f": _scaled(raw, {"temperature_F": 1}),
        "humidity_pct": _first(raw, "humidity"),
        "wind_mph": _scaled(raw, {"wind_avg_mi_h": 1, "wind_avg_km_h": 0.621371, "wind_avg_m_s": 2.236936}),
        "wind_gust_mph": _scaled(raw, {"wind_max_mi_h": 1, "wind_max_km_h": 0.621371, "wind_max_m_s": 2.236936,
                                       "wind_gust_km_h": 0.621371}),
        "wind_dir_deg": _first(raw, "wind_dir_deg"),
        "pressure_inhg": _scaled(raw, {"pressure_inHg": 1, "pressure_hPa": 0.0295300, "pressure_kPa": 0.295300}, 2),
        "uv_index": _first(raw, "uvi", "uv_index", "uv"),   # Fine Offset's "uv" is the raw sensor value
        "light_lux": _first(raw, "light_lux", "lux"),
        "strike_count": _first(raw, "strike_count"),
        # rtl_433 doesn't name the unit; AcuRite's own displays show miles.
        "last_strike_mi": _first(raw, "strike_distance", "storm_dist"),
    }
    if fields["temp_f"] is None and raw.get("temperature_C") is not None:
        fields["temp_f"] = round(float(raw["temperature_C"]) * 9 / 5 + 32, 1)
    battery = _first(raw, "battery_ok")
    if battery is not None:
        fields["battery"] = "normal" if battery else "low"
    fields = {k: v for k, v in fields.items() if v is not None and k in FIELDS}
    rain = _scaled(raw, {"rain_in": 1, "rain_mm": 1 / 25.4}, 4)
    if not acurite and (rain is not None or any(k in fields for k in OUTDOOR_FIELDS)):
        kind = "outdoor"
    return sensor_id, kind, fields, rain


class RainCounter:
    """Turns each sensor's running rain total into rain today and in the last hour."""

    def __init__(self, path: Path | None):
        self.path = path
        self.state: dict = {}
        if path is not None and path.exists():
            try:
                self.state = json.loads(path.read_text())
            except (OSError, ValueError) as exc:
                log.warning("rtl_433 rain state %s unreadable, starting over: %s", path, exc)

    def update(self, sensor_id: str, counter: float, now: float) -> dict:
        s = self.state.setdefault(sensor_id, {"day": None, "today": 0.0, "last": None, "total": 0.0, "hour": []})
        grew = 0.0
        if s["last"] is not None:
            # A smaller total means the counter started again from zero.
            grew = counter - s["last"] if counter >= s["last"] else counter
        s["last"] = counter
        day = datetime.fromtimestamp(now).astimezone().strftime("%Y-%m-%d")
        if s["day"] != day:
            s["day"], s["today"] = day, 0.0
        s["today"] += grew
        s["total"] += grew
        s["hour"] = [h for h in s["hour"] if now - h[0] <= 3600] + [[now, s["total"]]]
        self._save()
        return {"rain_day_in": round(s["today"], 2), "rain_hour_in": round(s["total"] - s["hour"][0][1], 2)}

    def _save(self) -> None:
        if self.path is None:
            return
        tmp = self.path.with_name(self.path.name + ".tmp")
        tmp.write_text(json.dumps(self.state))
        os.replace(tmp, self.path)


def _utc(stamp: Any) -> str | None:
    """rtl_433's time with -M time:utc, '2026-10-09 16:20:00', as ISO; None for a
    recording's offset ('@0.28s')."""
    s = str(stamp or "")
    return s.replace(" ", "T") + "Z" if len(s) == 19 and s[4] == "-" else None


class RawLog:
    """Every line rtl_433 prints, one file a day, the oldest dropped after RAW_KEEP_DAYS."""

    def __init__(self, folder: Path):
        self.folder = folder
        self.day: str | None = None

    def write(self, line: str) -> None:
        now = datetime.now(timezone.utc)
        day = f"{now:%Y-%m-%d}"
        try:
            if day != self.day:
                self.day = day
                self.folder.mkdir(parents=True, exist_ok=True)
                for old in sorted(self.folder.glob("*.log"))[:-RAW_KEEP_DAYS]:
                    old.unlink()
            with (self.folder / f"{day}.log").open("a", encoding="utf-8") as f:
                f.write(line + "\n")
        except OSError as exc:
            log.warning("rtl_433 raw log %s: %s", self.folder, exc)


# The radio's saddlebag (SPEC 5.2): how this message was heard, and the message as
# rtl_433 wrote it. A value rtl_433 didn't give (no -M level) is None.
SADDLEBAG = ("model", "frequency_mhz", "rssi_db", "snr_db", "noise_db", "line")


def readings(lines: Iterable[str], receiver: str, rain: RainCounter, sensors: Collection[str] | None = None, raw_log: RawLog | None = None) -> Iterator[Reading]:
    """Readings from rtl_433's JSON lines. sensors: if not empty, only these IDs
    are kept (neighbours' sensors are heard too). A sensor repeats each message
    two or three times in a row; the repeats are dropped."""
    recent: dict[str, tuple[str, float]] = {}
    for line in lines:
        line = line.strip()
        if raw_log is not None and line:
            raw_log.write(line)
        try:
            raw = json.loads(line)
        except json.JSONDecodeError:
            continue
        decoded = decode(raw) if isinstance(raw, dict) else None
        if decoded is None:
            continue
        sensor_id, kind, fields, counter = decoded
        if sensors and sensor_id not in sensors:
            log.debug("rtl_433: skipping sensor %s (not in [sensors])", sensor_id)
            continue
        now = time.time()
        same = json.dumps({k: v for k, v in raw.items() if k not in REPEAT_VARIES}, sort_keys=True)
        if recent.get(sensor_id, ("", 0))[0] == same and now - recent[sensor_id][1] < 5:
            continue
        recent[sensor_id] = (same, now)
        if counter is not None:
            fields.update(rain.update(sensor_id, counter, now))
        received = datetime.fromtimestamp(now, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        snr = _scaled(raw, {"snr": 1})
        bag = saddlebag(NAME, receiver, received, _utc(raw.get("time")), model=raw.get("model"),
                        frequency_mhz=_scaled(raw, {"freq": 1}, 3), rssi_db=_scaled(raw, {"rssi": 1}), snr_db=snr,
                        noise_db=_scaled(raw, {"noise": 1}), line=line)
        yield Reading(source_plugin=NAME, sensor_id=sensor_id, type=kind, received_utc=received,
                      raw=line, fields=derive(fields), receiver=receiver, sensor_utc=bag["sensor_utc"],
                      channel=str(raw["channel"]) if raw.get("channel") not in (None, "") else None,
                      snr_db=snr, saddlebags=[bag])


def _sensors(cfg: configparser.ConfigParser) -> set:
    return set(sensor_config.titles(cfg))


LAST_EXIT = CONFIG_DIR / "rtl_433-last-exit.txt"   # the alerts quote it (alerts.py)
STDERR_KEEP = 4

# Getting a failing radio going again, the way a person would, so it keeps on working
# (Akien 2026-11-11: "it's supposed to be an appliance ... like a maytag"). On 11-09 a
# restart left rtl_433 exiting within seconds, 11,161 times over 46 hours, until the
# whole station was restarted. A run that ends before STEADY_S counts as a failed start:
#   1-2 failed starts: start it again in 10 s;
#   RESET_AFTER: reset the dongle on its USB port too (it keeps its power);
#   REPLUG_AFTER: unplug it and plug it back in, in software (the kernel lets go of it
#     and finds it again; takes root, by the script and sudoers rule migration 0009
#     installs; skipped where they aren't);
#   RESTART_AFTER: end the whole station so its service starts it fresh, at most once
#     an hour (RESTARTED marks when), so a dongle that is gone can't keep the hub down;
#   after that: try again every minute. The receiver notice (alerts.py) has told by then.
STEADY_S = 120
RESET_AFTER = 3
REPLUG_AFTER = 5
RESTART_AFTER = 7
RESTART_GAP_S = 3600
RESTARTED = CONFIG_DIR / "rtl_433-restarted-station.txt"
USBDEVFS_RESET = 0x5514                    # _IO('U', 20), linux/usbdevice_fs.h
RTL_SDR_IDS = {("0bda", "2838"), ("0bda", "2832")}
REPLUG = Path("/usr/local/libexec/cc0ac-weather/replug-radio")   # migration 0009
USB_DEVICES = Path("/sys/bus/usb/devices")


def reset_dongles(devices: Path = USB_DEVICES) -> list[str]:
    """Reset every RTL-SDR dongle on its USB port (as if unplugged and plugged back in).
    Says what it did, one line each; nothing where there is no such dongle or no Linux."""
    import fcntl
    did = []
    for d in sorted(devices.glob("*")) if devices.is_dir() else []:
        try:
            ids = ((d / "idVendor").read_text().strip(), (d / "idProduct").read_text().strip())
            if ids not in RTL_SDR_IDS:
                continue
            node = Path(f"/dev/bus/usb/{int((d / 'busnum').read_text()):03d}/{int((d / 'devnum').read_text()):03d}")
            with open(node, "wb") as f:
                fcntl.ioctl(f, USBDEVFS_RESET, 0)
            did.append(f"reset {ids[0]}:{ids[1]} at {node}")
        except (OSError, ValueError) as exc:
            did.append(f"could not reset {d.name}: {exc}")
    return did


def next_step(failed: int, now: float, restarted_at: float | None) -> str:
    """What to do after `failed` failed starts in a row: retry, reset, restart or wait."""
    if failed >= RESTART_AFTER:
        if restarted_at is None or now - restarted_at >= RESTART_GAP_S:
            return "restart"
        return "wait"
    if failed == RESET_AFTER:
        return "reset"
    if failed == REPLUG_AFTER:
        return "replug"
    return "retry"


def replug_dongles(script: Path = REPLUG) -> list[str]:
    """Unplug and plug back in, in software, every RTL-SDR dongle: the root script migration
    0009 installs, through sudo without a password (never asks; says so if it can't)."""
    if not script.exists():
        return [f"can't replug: {script} isn't installed (an update installs it)"]
    cmd = [str(script)] if os.geteuid() == 0 else ["sudo", "-n", str(script)]
    try:
        out = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return [f"can't replug: {exc}"]
    said = (out.stdout + out.stderr).strip().splitlines()
    return said if out.returncode == 0 else [f"replug failed (exit {out.returncode})"] + said


def _restarted_at() -> float | None:
    try:
        return RESTARTED.stat().st_mtime
    except OSError:
        return None


def _keep_tail(stream) -> tuple[deque, threading.Thread]:
    """rtl_433's last few lines of messages, read as it runs so its pipe never fills."""
    tail: deque = deque(maxlen=STDERR_KEEP)

    def read() -> None:
        for line in stream:
            if line.strip():
                tail.append(line.strip())
    reader = threading.Thread(target=read, daemon=True, name="rtl_433-stderr")
    reader.start()
    return tail, reader


def run(cfg: configparser.ConfigParser, emit: Emit) -> None:
    """One rtl_433 per dongle in [capture] device_index, each a receiver of its own
    (config.receiver_names: "radio 1", "radio 2"); one dongle runs here as always."""
    devices = dongles(cfg)
    if len(devices) == 1 or cfg.get("capture", "read", fallback="").strip():
        _run_one(cfg, emit, None)
        return
    threads = [threading.Thread(target=_run_one, args=(cfg, emit, d), daemon=True, name=f"rtl_433-{d}")
               for d in devices]
    for t in threads:
        t.start()
    for t in threads:
        t.join()


def _run_one(cfg: configparser.ConfigParser, emit: Emit, device: str | None) -> None:
    cmd = command(cfg) if device is None else command(cfg, device)
    reading_files = "-r" in cmd
    receiver = "rtl_433 file" if reading_files else f"rtl_433 dongle {device if device is not None else cfg.get('capture', 'device_index', fallback='0')}"
    # Each dongle keeps its own rain counts, in its own file: two never write one file.
    rain_file = "rtl_433-rain.json" if device is None else f"rtl_433-rain-{device}.json"
    rain = RainCounter(CONFIG_DIR / rain_file if not reading_files else None)
    raw_log = RawLog(CONFIG_DIR / "radio-raw") if not reading_files else None
    sensors = _sensors(cfg)
    if not sensors:
        log.info("rtl_433: no [sensors] listed, so every sensor heard is recorded, neighbours' too")
    failed = 0
    while True:
        started = time.time()
        try:
            proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
            log.info("rtl_433 started (pid %d): %s", proc.pid, " ".join(cmd))
            said, reader = _keep_tail(proc.stderr)
            assert proc.stdout is not None   # PIPE
            for r in readings(proc.stdout, receiver, rain, sensors, raw_log):
                try:
                    e = emit(r)
                    log.info("RADIO %s %s %s", e["type"], e["name"],
                             {k: r.fields[k] for k in ("temp_f", "humidity_pct", "wind_mph", "rain_day_in") if k in r.fields})
                except Exception as exc:
                    log.error("RADIO record failed: %s (raw=%s)", exc, r.raw)
            ret = proc.wait()
            reader.join(timeout=2)    # its last lines, written as it exited
        except FileNotFoundError:
            log.error("rtl_433 is not installed (sudo apt install rtl-433); radio capture off")
            return
        except Exception as exc:
            log.error("rtl_433 source error: %s", exc)
            ret = -1
        if reading_files:
            log.info("rtl_433 finished reading %s", cfg.get("capture", "read"))
            return
        last = " | ".join(said) if ret != -1 else ""
        failed = 0 if time.time() - started >= STEADY_S else failed + 1
        step = next_step(failed, time.time(), _restarted_at())
        log.warning("rtl_433 exited (code %s)%s; %s", ret, f": {last}" if last else "",
                    {"retry": "restarting in 10s", "reset": "resetting the dongle, then restarting in 10s",
                     "replug": "unplugging and replugging the dongle, then restarting in 10s",
                     "restart": "restarting the whole station", "wait": "trying again in a minute"}[step])
        if last:
            try:
                LAST_EXIT.write_text(f"exit code {ret}: {last}\n")
            except OSError:
                pass
        if step == "reset":
            for line in reset_dongles() or ["no RTL-SDR dongle found on USB"]:
                log.warning("rtl_433: %s", line)
        elif step == "replug":
            for line in replug_dongles():
                log.warning("rtl_433: %s", line)
        elif step == "restart":
            try:
                RESTARTED.write_text(f"{time.strftime('%Y-%m-%d %H:%M:%S')} after {failed} failed starts\n")
            except OSError:
                pass
            log.error("rtl_433 failed to start %d times in a row; ending the station so it starts fresh", failed)
            for handler in logging.getLogger().handlers:
                handler.flush()
            os._exit(75)       # its service (systemd, the boot loader) starts it again
        time.sleep(60 if step == "wait" else 10)


def discover(cfg: configparser.ConfigParser, duration_s: int = 300) -> None:
    """Print every sensor heard for duration_s seconds, then exit."""
    cmd = command(cfg)
    print(f"\n{'─' * 60}\nDISCOVER: listening {duration_s}s for sensors\nrtl_433: {' '.join(cmd)}\n{'─' * 60}\n")
    seen: dict[str, Reading] = {}
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
    deadline = time.monotonic() + duration_s
    stdout = proc.stdout
    assert stdout is not None   # PIPE

    def lines() -> Iterator[str]:
        while time.monotonic() < deadline:
            line = stdout.readline()
            if not line:
                return
            yield line

    try:
        for r in readings(lines(), "discover", RainCounter(None)):
            if r.sensor_id not in seen:
                seen[r.sensor_id] = r
                shown = {k: r.fields[k] for k in ("temp_f", "humidity_pct", "wind_mph", "wind_dir_deg") if k in r.fields}
                print(f"  {r.sensor_id}  {r.type:<10} {json.loads(r.raw).get('model')}  {shown}")
    except KeyboardInterrupt:
        print("\n(stopped early)")
    finally:
        proc.terminate()
        proc.wait()
    print(f"\n{'─' * 60}\nFound {len(seen)} sensor(s). Name them in config.ini under [sensors]:\n")
    for sid, r in seen.items():
        print(f"  {sid} = My {r.type}")
    print(f"\n{'─' * 60}\n")
