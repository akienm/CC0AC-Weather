# Connecting it to other things

*Weather networks, Home Assistant, a webhook or InfluxDB, AI assistants, and exactly what leaves your house. Part of the [CC0AC-Weather](../README.md) guide.*

## Weather networks

Besides Weather Underground, readings can go to four more networks, each
switched on in its own section of `config.ini` with the ID and key the network
gives you:

| Section | Network | Every |
|---|---|---|
| `[windy]` | [Windy](https://stations.windy.com) | 5 min |
| `[pwsweather]` | [PWSweather](https://www.pwsweather.com) | 5 min |
| `[weathercloud]` | [Weathercloud](https://weathercloud.net) | 10 min |
| `[cwop]` | [CWOP](https://weather.gladstonefamily.net/cwop_signup.html), which feeds the US National Weather Service | 10 min |

Each uploads one station: `sensor = <ID>` in its section, or else the first
outdoor sensor heard. Readings from the hub and from a radio both count;
internet weather never does. CWOP needs `[station] latitude` and `longitude`.
A failed upload is logged with the network's reason.

**A file of its own (1.8.13).** Any upload (these, Weather Underground, MQTT,
webhook, InfluxDB) can instead be set in a file beside `config.ini` named
`<name>.output_plugin.ini`, with its password or key in `<name>.output_plugin.creds`,
which only you need read:

    ; windy.output_plugin.ini
    [output_plugin]
    plugin = windy
    station_id = abc123
    every_minutes = 5

    ; windy.output_plugin.creds
    password = your-windy-password

What the file says is used over that section of `config.ini`, and a file of its
own switches the upload on (`enabled = false` in it switches it off). `plugin`
names one of the uploads in `cc0ac/output_plugins/`, never a path. The station
never serves a `.creds` file, and the Status page shows where each upload's
settings come from, never what they are. A station without these files goes on
as before.

**Source plugins too (1.8.15).** The pipes readings arrive through (the Access hub,
the USB radio, a console's upload, internet weather) can be set the same way:
`<name>.source_plugin.ini` with a `[source_plugin]` section and `plugin =` one of
`cc0ac/source_plugins/` (`acurite_access`, `rtl_433`, `console`, `online`, `usgs_quakes`,
`open_meteo_air`, `weather_service`), and any key it needs in `<name>.source_plugin.creds`. What the file says is used
over that source plugin's own section of `config.ini` (`[hub]`, `[capture]`,
`[console]`, `[online]`, `[quakes]`, `[air]`, `[forecast]`):

    ; rtl_433.source_plugin.ini
    [source_plugin]
    plugin = rtl_433
    frequency = 915M

The Status page's Source plugins card shows each one, whether it is on, and where
its settings come from.

**And sensors (1.8.16).** A sensor can have a file of its own too,
`<name>.source.ini`, with a `[source]` section and `id =` the sensor's ID. What
it says is used over that sensor's section of `config.ini` (title, icon, link,
calibration, disposition, outdoor), and two lines are new:

    ; atlas.source.ini
    [source]
    id = 00001234
    title = Atlas
    also = rtl_433:1234             ; the radio hears it as 1234
    subscribers = windy, cwop       ; only these uploads get its readings

- `also`: the same sensor under another ID on another source plugin (a source plugin's
  plugin name, a colon, its ID there). A reading that arrives that way is this
  sensor's, recorded, shown and sent as one sensor, so the radio can stand in
  for the hub and the other way round. When both hear the same broadcast, it's
  kept as one reading, with a saddlebag from each (1.8.21; see
  [How it works](how-it-works.md#one-reading-many-ways-in)).
- `subscribers`: which uploads are handed its readings. Left out, every upload
  you have on; empty, none. The station always records them as its disposition says.

A sensor has no keys, so there is no `.creds` for one. While a file sets a
sensor, its line on the setup page still saves into `config.ini`, but the file
wins. The Sensors card on the Status page says which sensors come from a file,
and why a file was left out if one was.

**Editing them in the browser (1.8.17).** You don't have to write these files by
hand. Open **`/things`** on the station (linked from the Status page and the page
editor as "Source plugins, output plugins, sources"). It has one tab per kind:

- **Source plugins** and **Output plugins**: a card for each plugin, with exactly the settings
  that plugin publishes, an **On** box and, for an upload, push or pull. A password
  or key is never shown back: its box says *set* or *not set*, and typing in it
  replaces it.
- **Sources**: each sensor's name, icon, link, calibration, what its readings are
  for, outdoors or not, `also`, and which uploads get its readings.

**Save** writes only the fields you changed, into that thing's own file beside
`config.ini` (`windy.output_plugin.ini`, `atlas.source.ini`, …), and a password or key into
its `.creds` file, readable only by the station's user. The station first reads the
file back the way it will on start; if it would leave the file out, nothing is
written and the card says why. Then the station restarts. Anyone who can reach the
setup page can use this page: there are no separate logins yet.

**Status:** the formats were checked 2026-10-21 against each network's live
endpoint (each answers a wrong key with its own refusal) and, for CWOP, by an
APRS parser; an accepted upload with a real account is not yet measured.

## MQTT and Home Assistant

With `[mqtt] enabled = true` and a broker's `host` (and `username` and
`password` if it wants them), every reading is published, one topic per field,
retained:

```
cc0ac-weather/00001234/temp_f        61.2
cc0ac-weather/00001234/wind_mph      3.4
cc0ac-weather/00005678/humidity_pct  44
```

Home Assistant's MQTT integration finds the sensors by itself (MQTT
discovery): each one appears as a device named by its `title`, with an
entity per field in the right units (Home Assistant converts them for a metric
house). Batteries show as battery problem sensors, on when low. A sensor not
heard for `stale_after_minutes` (60) shows as unavailable rather than its last
value. Set `discovery = false` to publish only the values. Plain MQTT 3.1.1 on
your own network; there is no TLS.

Checked 2026-10-21 against Home Assistant 2026.10 and Mosquitto 2.0: every
sensor appeared with its entities, units and classes, and no warnings.

**Apple Home, Google Home, Alexa:** through Home Assistant. Its HomeKit Bridge
integration puts the sensors in Apple's Home app, and its Google Assistant and
Alexa integrations (or Home Assistant Cloud) do the same for theirs. openHAB,
Node-RED and Homebridge can read the MQTT topics directly.

## Webhook and InfluxDB

**Webhook:** with `[webhook] enabled = true` and a `url`, every reading from
every sensor is POSTed there as JSON as it is recorded, for Node-RED, n8n, Home
Assistant's webhook trigger or a script of your own:

```json
{"sensor_id": "00001234", "name": "Yard", "type": "Atlas", "outdoor": true,
 "source": "acurite_access", "time": "2026-10-24T18:00:00Z",
 "fields": {"temp_f": 61.2, "humidity_pct": 44, "wind_mph": 3.4},
 "units": {"temp_f": "°F", "humidity_pct": "%", "wind_mph": "mph"},
 "held_back": {}, "software": "CC0AC-Weather-1.3.12"}
```

The fields are in the stored units, whichever units the pages show. A value
the sanity checks didn't believe is in `held_back` with the reason, not in
`fields`. `header = Authorization: Bearer abc123` sends a token with each one;
`every_minutes = 10` sends each sensor's latest once in ten minutes rather than
every reading.

**InfluxDB**, for Grafana: `[influxdb]` with the `url` (such as
`http://192.168.1.20:8086`), then for InfluxDB 2 or 3 (or InfluxDB Cloud) the
`org`, `bucket` and a `token` that may write to it, or for InfluxDB 1.x the
`database` (and `username` and `password` if it has users). Each reading is one
point in the measurement `weather`, tagged by `sensor_id`, `name`, `type` and
`source`, with a field per value in the stored units, every number a float.
Held-back values are left out.

Both show on the status page under "Sent to", each send ok or failed with the
answer that came back. A failed send is not retried: the next reading goes as
usual.

**Status:** both are checked by the tests against a small web server in the
test itself. Measured 2026-10-24 against InfluxDB 2.7.11: points written through
the 2.x API and through its 1.x API read back with their tags and values, and a
wrong token showed as failed. Not yet measured on InfluxDB 1.x or 3 themselves,
or with Node-RED.

## Asking an AI assistant (MCP)

The station speaks MCP, the Model Context Protocol, at `/mcp` on the dashboard's
port. An AI assistant connected to it can read the station when you ask it
things like "how cold did it get last night?", "is this October wetter than
usual?" or "will I need a coat this afternoon?". Claude Code:

    claude mcp add --transport http weather http://THIS_BOX:12345/mcp

Any other program that speaks MCP over HTTP ("Streamable HTTP") takes the same
address. Claude Desktop runs its MCP servers as programs, so give it the
`mcp-remote` bridge in its `claude_desktop_config.json` (needs Node.js):

```json
{ "mcpServers": { "weather": { "command": "npx",
    "args": ["mcp-remote", "http://THIS_BOX:12345/mcp", "--allow-http"] } } }
```

The assistant gets seven tools:

| Tool | Reads |
|---|---|
| `current_conditions` | every sensor's latest readings, the 3-hour pressure change and the barometer outlook |
| `list_sensors` | the sensors: id, name, type, outdoor or not, when last heard |
| `forecast` | the forecast, alerts and nearest-airport observation, as on the dashboard |
| `outlook` | the barometer outlook, and how it is worked out |
| `records_and_normals` | today against normal, and the records, as on the Records card |
| `history` | outdoor readings over a period or between two dates, plus room temperatures and rain totals |
| `daily_summary` | per sensor, per day (or week, month, year): lows, highs, rain, gusts, pressure |

It can only read: nothing an assistant asks for can change a setting or a
reading. Like the settings page it answers only your own network, and a web
page from another site cannot use your browser to read it.
`[web] mcp = false` turns it off. An assistant that connects from the cloud
(claude.ai's connectors, ChatGPT's) cannot reach a box on your home network,
and is refused even through a port forward; one running on a computer in the
house can.

**Status:** checked 2026-10-21 by a test client over the network against this
station's own data: the handshake, the tool list, and every tool answering.
Not yet measured from Claude Desktop through mcp-remote.

## What leaves your house

Nothing is sent to us: there is no account, no analytics, no "phone home". What
does go out, and only when it's switched on:

- each reading the hub sends to **AcuRite**, if you choose it, so their app keeps working (`[acurite]`);
- the station's readings to the **weather networks**, **MQTT broker**, **webhook**
  and **InfluxDB** you set up (`[weather_underground]`, `[windy]`, `[cwop]`, `[mqtt]`, `[webhook]` and the rest);
- your **location** to the National Weather Service or Open-Meteo for the
  forecast and the internet's weather, and to NOAA (or Open-Meteo outside the
  US) for the normals;
- **alerts** to ntfy, your email server or healthchecks.io;
- a look at **GitHub** for a new version, daily or weekly, if you said yes to updates;
- if the setup page pointed your hub here, the hub (and the station, to check) looks up
  this computer's name at **sslip.io**: the name is the computer's house address, and
  nothing else goes with it.

The dashboard and charts, with the readings they show, are open to anyone who
can reach the computer; the settings page, `/mcp` and the raw files (the database,
`history.csv`) answer only your own network.

### How often it asks

Each service on the internet is asked at a pace that suits it. A setting in
config.ini (the settings page, `/config`) changes it: `6h`, `30m`, `90s`, `2d`, or
a bare number of minutes. Slower is always allowed. Faster than the floor is used at
the floor, and the log says so: the free services ask callers not to hammer them.

| What | Setting | Default | Floor |
|---|---|---|---|
| Forecast (the words, and the numbers kept) | `[forecast] forecast_every` | 1h | 15m |
| Airport visibility and clouds | `[forecast] observation_every` | 20m | 10m |
| Weather alerts | `[forecast] alerts_every` | 10m | 2m |
| Readings from the internet | `[online] every` | 20m (Weather Service), 15m (Open-Meteo) | 10m, 15m |
| Air quality | `[air] every` | 1h | 1h |
| Pollen | `[air] pollen_every` | 6h (Google), 1h (pollen.com) | 1h |

A fetch that fails is tried again in 5 minutes whatever the setting. Slowing the
alerts saves little and costs a lot: past 30 minutes, the log says how late a
tornado or flood warning could reach the page.
