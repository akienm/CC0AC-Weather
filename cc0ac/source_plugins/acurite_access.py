"""
The AcuRite Access hub (09155M) as a source.

The Access sends one HTTPS request per sensor reading to the server named on
its local page (Server Name, default atlasapi.myacurite.com):
  /weatherstation/updateweatherstation?id=<MAC>&mt=<Atlas|tower|...>&sensor=<id>&tempf=...
We record the reading, then pass the request on to AcuRite unchanged and hand
AcuRite's answer back to the hub, so AcuRite keeps working while we listen.
The hub uploads to Weather Underground on its own; nothing here touches that.
"""

from __future__ import annotations

import configparser
import json
import logging
import ssl
import sys
import time
import urllib.parse
from collections.abc import Iterator
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from cc0ac import selfsigned
from cc0ac.config import hub_ids
from cc0ac.plugins import Setting
from cc0ac.source_plugins import Emit, Reading, saddlebag

log = logging.getLogger("acurite")

NAME = "acurite_access"
SECTION = "hub"
SETTINGS = (Setting("port", "Port the hub sends to"), Setting("tls", "HTTPS (the hub's own way)"),
            Setting("hub_id", "Only this hub (its Device ID)"), Setting("cert_dir", "Certificate folder"),
            Setting("raw_dir", "Raw log folder"))
BIND_RETRY_S = 60   # a busy or forbidden port 443 is tried again this often
CONFIG_DIR = Path.home() / ".cc0ac-weather"
HUB_UPDATE_PATH = "/weatherstation/updateweatherstation"

# Hub query keys → reading fields. Every key also lands in the raw log.
HUB_FIELDS = {
    "tempf": "temp_f", "indoortempf": "temp_f",
    "humidity": "humidity_pct", "indoorhumidity": "humidity_pct",
    "dewptf": "dew_point_f", "heatindex": "heat_index_f",
    "feelslike": "feels_like_f", "windchill": "wind_chill_f",
    "windspeedmph": "wind_mph", "windspeedavgmph": "wind_avg_mph",
    "windgustmph": "wind_gust_mph", "winddir": "wind_dir_deg",
    "windgustdir": "wind_gust_dir_deg",
    "rainin": "rain_hour_in", "dailyrainin": "rain_day_in",
    "baromin": "pressure_inhg", "uvindex": "uv_index",
    "lightintensity": "light_lux", "measured_light_seconds": "light_seconds",
    "strikecount": "strike_count", "last_strike_distance": "last_strike_mi",
    "last_strike_ts": "last_strike_ts", "interference": "interference",
    "sensorbattery": "battery", "rssi": "signal", "hubbattery": "hub_battery",
}

CONNECTION_TIMEOUT = 15  # seconds a client may stall before its connection is dropped


def enabled(cfg: configparser.ConfigParser) -> bool:
    return cfg.has_section("hub") and cfg.getboolean("hub", "enabled", fallback=True)


def _hub_value(v: str) -> Any:
    """Numbers as numbers; anything else (battery 'normal'/'low', timestamps) as text."""
    try:
        f = float(v)
    except ValueError:
        return v
    return int(f) if f.is_integer() and "." not in v else f


# The hub's saddlebag (SPEC 5.2): its post, as it came, so it can be passed on
# unchanged (to AcuRite). path is the path and query string as sent; body is a
# POST's body as text (firmware 051), None for a GET.
SADDLEBAG = ("method", "path", "body", "content_type", "user_agent")


def reading(query: str, received_utc: str, method: str = "GET", path: str | None = None, body: str | None = None,
            content_type: str | None = None, user_agent: str | None = None) -> Reading:
    """One hub reading, from the query string the hub sent (a POST's form body
    joined on). The rest is the post as it came, for the hub's saddlebag; a reading
    read back from the raw logs knows only the method and the path."""
    params = dict(urllib.parse.parse_qsl(query))
    hub_utc = params.get("dateutc", "")
    sensor_utc = hub_utc + "Z" if len(hub_utc) == 19 else (hub_utc or None)
    bag = saddlebag(NAME, params.get("id"), received_utc, sensor_utc, method=method,
                    path=path if path is not None else f"{HUB_UPDATE_PATH}?{query}", body=body,
                    content_type=content_type, user_agent=user_agent)
    return Reading(
        source_plugin=NAME, sensor_id=params.get("sensor", ""), type=params.get("mt"),
        received_utc=received_utc, raw=query, receiver=params.get("id"), sensor_utc=sensor_utc,
        fields={HUB_FIELDS[k]: _hub_value(v) for k, v in params.items() if k in HUB_FIELDS and v != ""},
        saddlebags=[bag])


def _raw_dir(cfg: configparser.ConfigParser) -> Path:
    return Path(cfg.get("hub", "raw_dir", fallback=str(CONFIG_DIR / "hub-raw"))).expanduser()


def raw_readings(cfg: configparser.ConfigParser) -> Iterator[Any]:
    """Every request in the raw hub logs: a Reading for each one from our hub,
    None for anything else (other paths, other hubs)."""
    hubs = hub_ids(cfg)
    for log_file in sorted(_raw_dir(cfg).glob("*.log")):
        for line in log_file.read_text(encoding="utf-8", errors="replace").splitlines():
            stamp, _, request = line.partition("\t")
            target = request.split(" ")[1] if request.count(" ") else ""
            path, _, query = target.partition("?")
            params = dict(urllib.parse.parse_qsl(query))
            # The same test the live listener applies before it records a reading.
            if path != HUB_UPDATE_PATH or (hubs and params.get("id", "").upper() not in hubs):
                yield None
            else:
                yield reading(query, stamp, method=request.split(" ")[0], path=target)


def _log_raw(raw_dir: Path, path_and_query: str) -> None:
    raw_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc)
    with (raw_dir / f"{stamp:%Y-%m-%d}.log").open("a", encoding="utf-8") as f:
        f.write(f"{stamp:%Y-%m-%dT%H:%M:%SZ}\t{path_and_query}\n")


def without(query: str, fields: Any) -> str:
    """The hub's query string with the keys of these reading fields taken out."""
    keep = [(k, v) for k, v in urllib.parse.parse_qsl(query, keep_blank_values=True)
            if HUB_FIELDS.get(k) not in fields]
    return urllib.parse.urlencode(keep)


def hub_answer() -> tuple[int, str, bytes]:
    """What the station says to every hub post: the timezone, which is what AcuRite says
    (61,168 of 70,085 answers in a month, SPEC 5.7; the rest were {}), per acuparse too."""
    offset = datetime.now().astimezone().strftime("%z")
    return 200, "application/json", json.dumps({"timezone": f"{offset[:3]}:{offset[3:]}"}).encode()


def _make_hub_handler(cfg: configparser.ConfigParser, emit: Emit) -> type[BaseHTTPRequestHandler]:
    # If set, only readings from these hubs (each one's Device ID / MAC, comma-separated)
    # are recorded; anything else is refused. Matters once 443 faces the internet.
    hubs = hub_ids(cfg)
    raw_dir = _raw_dir(cfg)
    # The station answers the hub itself, at once; passing the post on to AcuRite is
    # the acurite subscriber's, from this reading's saddlebag, after (SPEC 5.7).

    class HubHandler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, fmt: str, *args: Any) -> None:  # silence default access log
            pass

        def _answer(self, status: int, ctype: str, body: bytes) -> None:
            self.send_response(status)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _handle(self, method: str, body: bytes | None) -> None:
            # The Access sends its readings in the query string; firmware 051 uses POST.
            _log_raw(raw_dir, f"{method} {self.path}" + (f" {body[:500]!r}" if body else ""))
            parsed = urllib.parse.urlparse(self.path)
            if parsed.path == HUB_UPDATE_PATH:
                query = parsed.query
                if body and "form-urlencoded" in self.headers.get("Content-Type", ""):
                    query += "&" + body.decode(errors="replace")
                params = dict(urllib.parse.parse_qsl(query))
                if hubs and params.get("id", "").upper() not in hubs:
                    log.warning("HUB reading from unknown id %r not recorded", params.get("id"))
                    self._answer(403, "application/json", b'{"error":"unknown hub"}')
                    return
                try:
                    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
                    r = reading(query, now, method, self.path,
                                body.decode(errors="replace") if body else None,
                                self.headers.get("Content-Type"), self.headers.get("User-Agent"))
                    e = emit(r)
                    log.info("HUB %s %s %s", e["type"], e["name"],
                             {k: e["fields"].get(k) for k in ("temp_f", "humidity_pct", "wind_mph") if k in e["fields"]})
                except Exception as exc:
                    log.error("HUB record failed: %s (query=%s)", exc, parsed.query)
            else:
                # Only the upload path is the hub's; with 443 open to the internet,
                # everything else is scanners and gets nothing, not a relay.
                log.info("HUB other path refused: %s %s from %s", method, self.path, self.client_address[0])
                self._answer(404, "text/plain", b"not found")
                return

            self._answer(*hub_answer())

        def do_GET(self) -> None:
            self._handle("GET", None)

        def do_POST(self) -> None:
            length = int(self.headers.get("Content-Length", 0))
            self._handle("POST", self.rfile.read(length) if length else b"")

    return HubHandler


def _hub_tls_context(cfg: configparser.ConfigParser) -> ssl.SSLContext:
    cert_dir = Path(cfg.get("hub", "cert_dir", fallback=str(CONFIG_DIR))).expanduser()
    crt, key = cert_dir / "hub.crt", cert_dir / "hub.key"
    if not crt.exists() or not key.exists():
        log.info("Generating self-signed hub certificate in %s", cert_dir)
        # No `openssl` program: Windows has none, and the hub source died there (issue #7).
        selfsigned.write(crt, key, "atlasapi.myacurite.com")
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    # The Access speaks TLS 1.1; modern OpenSSL refuses that by default.
    ctx.minimum_version = ssl.TLSVersion.TLSv1
    try:
        ctx.set_ciphers("DEFAULT:@SECLEVEL=0")
    except ssl.SSLError:
        # LibreSSL (the Python that comes with macOS) has no security levels to lower, and
        # refuses the "@SECLEVEL" word; its defaults already include what the Access speaks
        # (issue #11).
        log.info("This Python's TLS (%s) has no security levels; using its default ciphers", ssl.OPENSSL_VERSION)
        ctx.set_ciphers("DEFAULT")
    ctx.load_cert_chain(crt, key)
    return ctx


class _HubServer(ThreadingHTTPServer):
    """Does the TLS handshake in each connection's own thread, under a timeout.

    Wrapping the listening socket instead puts the handshake inside accept(),
    in the one serving thread: a single client that connects and says nothing
    stalls every connection after it. Internet scanners do exactly that, and
    the hub went unheard for an hour (2026-10-04).
    """
    request_queue_size = 64
    tls_context: ssl.SSLContext | None = None

    def finish_request(self, request: Any, client_address: Any) -> None:
        request.settimeout(CONNECTION_TIMEOUT)
        if self.tls_context is not None:
            request = self.tls_context.wrap_socket(request, server_side=True)
        super().finish_request(request, client_address)

    def handle_error(self, request: Any, client_address: Any) -> None:
        log.debug("Hub connection from %s dropped: %s", client_address[0], sys.exc_info()[1])


def run(cfg: configparser.ConfigParser, emit: Emit) -> None:
    port = cfg.getint("hub", "port", fallback=443)
    handler = _make_hub_handler(cfg, emit)
    while True:
        try:
            server = _HubServer(("", port), handler)
            break
        except PermissionError:
            log.error("Hub listener: not allowed to open port %d. Run with CAP_NET_BIND_SERVICE "
                      "(the boot loader grants it on Linux) or set [hub] port above 1024. "
                      "Trying again in %d s.", port, BIND_RETRY_S)
        except OSError as e:
            # Something else has the port (a web server, another copy of the station). The
            # rest of the station keeps running; the hub is heard once the port is free.
            log.error("Hub listener: port %d can't be opened (%s). Is something else using it? "
                      "Trying again in %d s.", port, e, BIND_RETRY_S)
        time.sleep(BIND_RETRY_S)
    if cfg.getboolean("hub", "tls", fallback=True):
        server.tls_context = _hub_tls_context(cfg)
    log.info("Hub listener on port %d (tls=%s)", port, cfg.getboolean("hub", "tls", fallback=True))
    server.serve_forever()
