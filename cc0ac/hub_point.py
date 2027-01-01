"""Find the AcuRite Access hubs on the house network and point one at this station, or
back at AcuRite: the setup page's "Point my hub at this computer" (README, "A. Change
the hub's server name", without the router, the port forward or the curl).

The hub has a page of its own (http://HUB/) with no password on it. Its "Server Name" is
where it sends every reading; a POST to its config.cgi changes it and restarts the hub.
That POST sets the Weather Underground ID, password, device and elevation too, so each is
read from the hub first and sent back as it was. The Weather Underground password is
never shown, logged or kept.

The hub takes only a name, not an address. The name used is this computer's address
spelled for sslip.io (10.0.0.5 -> 10-0-0-5.sslip.io), a public DNS service that answers
every such name with the address in it, so no router has to know this computer. Some
routers refuse a public name that answers with a house address (DNS rebinding
protection); point() checks the name first and says so.

A computer that gets a new address from the router would leave its hub talking to the
old one, so keep_pointed() re-points each hub it pointed, hourly, as long as the hub
still names the old address (a hub pointed elsewhere since, by anyone, is left alone).
"""
from __future__ import annotations

import ipaddress
import json
import logging
import re
import socket
import subprocess
import sys
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

log = logging.getLogger("acurite")

ACURITE_SERVER = "atlasapi.myacurite.com"
NAME_SERVICE = "sslip.io"
HUB_MAC_PREFIX = "24C86E"          # the hub's Device ID is its MAC; this prefix is AcuRite's maker's
STATE = Path.home() / ".cc0ac-weather" / "hub-pointed.json"
KEEP_EVERY_S = 3600
HUB_PORT = 80                      # the hub's own page and config.cgi
POLL_S = 3.0                       # while the hub restarts

_VALUE = re.compile(r"\$\('txt(Ver|Mac|Ser|ID|PS|Dev|Ele)'\)\.value\s*=\s*'([^']*)'")
_ROW = re.compile(r"<tr><td>\d+</td>")
_FORM = {"Ser": "ser", "ID": "id", "PS": "ps", "Dev": "dev1", "Ele": "ele"}   # config.cgi's five fields
_ARP_MAC = re.compile(r"(\d+\.\d+\.\d+\.\d+)\D.*?([0-9A-Fa-f]{2}(?:[:-][0-9A-Fa-f]{2}){5})")


def read(ip: str, timeout: float = 4.0) -> dict | None:
    """The hub at ip, from its page: {"ip", "hub_id", "firmware", "server", "sensors", "_form"},
    _form holding config.cgi's five fields as they stand (the WU password among them: never
    pass _form on). None if ip isn't an Access hub."""
    try:
        with urllib.request.urlopen(f"http://{ip}:{HUB_PORT}/", timeout=timeout) as r:
            html = r.read(200_000).decode("utf-8", "replace")
    except (OSError, ValueError):
        return None
    if "AcuRite Access" not in html:
        return None
    values = dict(_VALUE.findall(html))
    if not values.get("Mac"):
        return None
    return {"ip": ip, "hub_id": values["Mac"].upper(), "firmware": values.get("Ver", ""),
            "server": values.get("Ser", ""), "sensors": len(_ROW.findall(html)),
            "_form": {field: values.get(key, "") for key, field in _FORM.items()}}


def public(hub: dict) -> dict:
    """What the page may show of a hub: everything but the form (the WU password)."""
    return {k: v for k, v in hub.items() if not k.startswith("_")}


def local_addresses() -> list[str]:
    """This computer's private IPv4 addresses, the one it reaches the internet by first."""
    found: list[str] = []
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("192.0.2.1", 9))      # no packet is sent: this only picks the route
            found.append(s.getsockname()[0])
    except OSError:
        pass
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            found.append(str(info[4][0]))
    except OSError:
        pass
    out = []
    for a in found:
        try:
            ip = ipaddress.ip_address(a)
        except ValueError:
            continue
        if ip.is_private and not ip.is_loopback and not ip.is_link_local and a not in out:
            out.append(a)
    return out


def facing(hub_ip: str) -> str | None:
    """This computer's address on the way to the hub: the one the hub can reach it at."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect((hub_ip, 80))
            return s.getsockname()[0]
    except OSError:
        return None


def name_for(address: str) -> str:
    return address.replace(".", "-") + "." + NAME_SERVICE


def address_in(name: str) -> str | None:
    """The address a name made by name_for() spells, else None."""
    m = re.fullmatch(r"(\d+)-(\d+)-(\d+)-(\d+)\." + re.escape(NAME_SERVICE), name.strip().lower())
    return ".".join(m.groups()) if m else None


def resolves_to(name: str, address: str) -> bool:
    try:
        return any(info[4][0] == address for info in socket.getaddrinfo(name, 443, socket.AF_INET))
    except OSError:
        return False


def _arp_hubs() -> list[str]:
    """Addresses the computer's neighbour table shows with the hub maker's MAC prefix."""
    try:
        if sys.platform == "win32":
            text = subprocess.run(["arp", "-a"], capture_output=True, text=True, timeout=10).stdout
        else:
            text = Path("/proc/net/arp").read_text()
    except (OSError, subprocess.SubprocessError):
        return []
    return [ip for ip, mac in _ARP_MAC.findall(text)
            if re.sub(r"[:-]", "", mac).upper().startswith(HUB_MAC_PREFIX)]


def _port_open(ip: str, timeout: float) -> bool:
    try:
        with socket.create_connection((ip, HUB_PORT), timeout=timeout):
            return True
    except OSError:
        return False


def find(addresses: list[str] | None = None, timeout: float = 0.5) -> list[dict]:
    """Every Access hub on this computer's networks (each /24 it is on): the neighbour
    table's first, then every address that answers on port 80. A few seconds."""
    mine = addresses if addresses is not None else local_addresses()
    candidates = _arp_hubs()
    with ThreadPoolExecutor(max_workers=64) as pool:
        for a in mine:
            net = ipaddress.ip_network(f"{a}/24", strict=False)
            hosts = [str(h) for h in net.hosts() if str(h) != a and str(h) not in candidates]
            candidates += [h for h, up in zip(hosts, pool.map(lambda h: _port_open(h, timeout), hosts)) if up]
        hubs = [h for h in pool.map(read, candidates) if h]
    seen, out = set(), []
    for h in hubs:
        if h["hub_id"] not in seen:
            seen.add(h["hub_id"])
            out.append(h)
    return out


def _load() -> dict:
    try:
        got = json.loads(STATE.read_text())
        return got if isinstance(got, dict) else {}
    except (OSError, ValueError):
        return {}


def _save(state: dict) -> None:
    try:
        STATE.parent.mkdir(parents=True, exist_ok=True)
        STATE.write_text(json.dumps(state, indent=1))
    except OSError as e:
        log.warning("hub pointing: couldn't keep %s: %s", STATE, e)


def pointed_names() -> set[str]:
    return {was.get("name", "") for was in _load().values()}


def point(hub_ip: str, server: str, settle_s: float = 60.0) -> dict:
    """Set the hub's server name to `server` (keeping its four Weather Underground
    settings), then read it back once it has restarted.
    {"ok": True, "hub": public(hub)} or {"ok": False, "why": "..."} in plain words."""
    hub = read(hub_ip)
    if hub is None:
        return {"ok": False, "why": f"No AcuRite Access hub answered at {hub_ip}."}
    before = hub["_form"]
    body = urllib.parse.urlencode({**before, "ser": server}).encode()
    try:
        urllib.request.urlopen(urllib.request.Request(f"http://{hub_ip}:{HUB_PORT}/config.cgi", data=body), timeout=15).read()
    except OSError as e:
        # The hub restarts as it saves and may drop the answer: whether it took is read below.
        log.info("hub pointing: %s answered the change with %s", hub_ip, e)
    deadline = time.time() + settle_s
    after = None
    while time.time() < deadline:
        time.sleep(POLL_S)
        after = read(hub_ip)
        if after is not None:
            break
    if after is None:
        return {"ok": False, "why": f"The hub at {hub_ip} didn't come back within {settle_s:.0f} seconds "
                                    "of the change. Give it a minute and press Find again."}
    if after["server"] != server:
        return {"ok": False, "why": f"The hub still sends to {after['server'] or 'nothing'}: it didn't take the change."}
    kept = {k: after["_form"].get(k) == before.get(k) for k in ("id", "ps", "dev1", "ele")}
    if not all(kept.values()):
        changed = ", ".join({"id": "station ID", "ps": "password", "dev1": "device", "ele": "elevation"}[k]
                            for k, same in kept.items() if not same)
        log.error("hub pointing: %s changed the hub's Weather Underground %s", hub["hub_id"], changed)
        return {"ok": False, "hub": public(after),
                "why": f"The hub took the new server name, but its Weather Underground {changed} came back "
                       "different. Check them on the hub's own page, http://" + hub_ip + "/."}
    log.info("hub pointing: %s at %s now sends to %s", after["hub_id"], hub_ip, server)
    return {"ok": True, "hub": public(after)}


def point_here(hub_ip: str) -> dict:
    """Point the hub at this computer; remember it so a new address re-points it."""
    me = facing(hub_ip)
    if me is None:
        return {"ok": False, "why": f"This computer has no way to {hub_ip}."}
    name = name_for(me)
    if not resolves_to(name, me):
        return {"ok": False, "why": f"Your network won't look up {name} (it should answer {me}). Some routers "
                                    "refuse names that point inside the house. Your router's settings may call it "
                                    "\"DNS rebinding protection\"; or use the cable way (docs/setting-up.md, \"B. Plug the hub "
                                    "into the Pi\")."}
    done = point(hub_ip, name)
    if done.get("ok"):
        state = _load()
        state[done["hub"]["hub_id"]] = {"name": name, "ip": hub_ip}
        _save(state)
    return done


def point_back(hub_ip: str) -> dict:
    done = point(hub_ip, ACURITE_SERVER)
    if done.get("ok"):
        state = _load()
        state.pop(done["hub"]["hub_id"], None)
        _save(state)
    return done


def keep_pointed() -> list[str]:
    """Re-point each hub this station pointed, if this computer's address has changed since.
    A hub that names anything but our old name (pointed back, or elsewhere) is let go."""
    state = _load()
    said = []
    for hub_id, was in list(state.items()):
        hubs = [h for h in ([read(was.get("ip", ""))] if was.get("ip") else []) if h and h["hub_id"] == hub_id]
        if not hubs:
            hubs = [h for h in find() if h["hub_id"] == hub_id]
        if not hubs:
            continue                        # not found this time: try again next hour
        hub = hubs[0]
        if hub["server"] != was.get("name"):
            state.pop(hub_id)
            said.append(f"{hub_id} now sends to {hub['server']}; no longer kept pointed here")
            continue
        me = facing(hub["ip"])
        if me and name_for(me) != hub["server"]:
            done = point(hub["ip"], name_for(me))
            said.append(f"{hub_id}: this computer moved to {me}; " + ("re-pointed" if done.get("ok") else done["why"]))
            if done.get("ok"):
                state[hub_id] = {"name": name_for(me), "ip": hub["ip"]}
        elif hub["ip"] != was.get("ip"):
            state[hub_id] = {"name": hub["server"], "ip": hub["ip"]}
    _save(state)
    return said


def run() -> None:
    """The station's hourly keeper (capture.py), while any hub is pointed here."""
    while True:
        time.sleep(KEEP_EVERY_S)
        if not _load():
            continue
        try:
            for line in keep_pointed():
                log.info("hub pointing: %s", line)
        except Exception:   # noqa: BLE001 — a keeper must not die and leave a moved station unheard
            log.exception("hub pointing: the hourly check failed")
