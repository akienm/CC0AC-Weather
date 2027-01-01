# How it works

*For tinkerers and contributors: how the pieces fit, and where the files are. Part of the [CC0AC-Weather](../README.md) guide.*

## Theory of operation

The AcuRite **Access** hub (or smartHUB) uploads each sensor reading over HTTPS
to a server named in its settings. CC0AC-Weather is that server:

    sensors ──radio──▶ Access hub ──HTTPS──▶ this program (port 443)
                                              ├─ weather.db / current.json / current.js / history.csv
                                              ├─ passes the post on to AcuRite (if you chose to)
                                              ├─ uploads to Weather Underground, Windy, … (optional)
                                              └─ web server ──▶ the dashboard, charts, status, editor

- One burst every 5 minutes, one request per sensor (Atlas, 5-in-1, Iris, towers, …).
- `current.js` loads with a plain `<script>` tag, so the dashboard also works
  opened as a file or from any static host — no web server required to view it.
- `weather.db` (SQLite) keeps every reading for good, one row per sensor reading,
  with each value in its own column and the hub's whole request kept beside it,
  so nothing the hub sends is lost. `history.csv` is the same record as plain text.
  Readings from before the database existed load from the raw hub logs:
  `python3 acurite-capture.py --import-raw` (safe to run again).

No hub? The older path still works: an RTL-SDR dongle and rtl_433 receive the
sensors directly (see [Radio capture](setting-up.md#radio-capture-no-hub)).

## The model: sources, plugins and subscribers

Since 1.8 the program is built from a few kinds of thing, each talking to the
others only through what it publishes. [NAMES.md](../NAMES.md) is the dictionary
of every word below, and [SPEC.md](../SPEC.md) has the design.

    sources ──(source plugins carry them in)──▶ the database ──▶ pages (they pull)
                                                     │
                                                     └──▶ output plugins (pushed to)

- **A source is what emits readings.** Every sensor is one: the Atlas in your
  yard, an indoor tower. So are the Weather Service's forecast, the USGS
  earthquake feed and Open-Meteo's air quality: each senses what another model or
  network worked out. What you measure yourself with a ruler (`source.measured`)
  is one too.
- **A source plugin carries sources in.** The Access hub, the USB radio, another
  brand's console and each lookup on the web are source plugins
  (`cc0ac/source_plugins/`). A plugin's job is to turn what it receives into one
  shape every subscriber understands, a *Reading*. The sensor emits; the plugin
  only gets the reading there.
- **Subscribers are handed readings.** The database is the first subscriber. The
  rest are **output plugins** (`cc0ac/output_plugins/`) that send readings outside:
  Weather Underground, Windy, PWSweather, Weathercloud, CWOP, MQTT, a webhook,
  InfluxDB, and AcuRite. Each subscriber chooses whether readings are pushed to it
  or it pulls them. A subscriber can ask another a question through what that one
  publishes, but never reaches inside it: that's how AcuRite asks Weather
  Underground whether it is sending too.
- **Pages read only from the database.** The dashboard, the status page, the
  charts and the phone widget read `database.*` names, and pull them; nothing is
  pushed to a page yet. No page reaches a sensor or a service directly, which is
  what lets the editor offer any value for any page.
- **Processes work things out** from what the database keeps: the climate records,
  sun and moon, alerts, reports, publishing.

### One reading, many ways in

A reading carries a **saddlebag** from every source plugin that carried it: what
that plugin alone knows. The hub's bag is its post exactly as it arrived; the
radio's has the frequency and signal strength; a lookup's says what was asked and
what came back. A saddlebag never carries a key.

If you have both a hub and a radio, they hear the same broadcast. The second copy
to arrive, within `same_reading_seconds` (20 unset) and agreeing on temperature
and humidity, joins the reading already kept: it adds its saddlebag, and any
fields the first lacked (the hub's pressure). One reading, one time, two bags. The
cards' reception figures are counted from the bags.

### Talking to a service

Every call to a service outside, download or upload, goes through one piece
(`cc0ac/service.py`). It remembers when each service was last called, across a
restart, and when a service says "wait" (a `Retry-After`, a 429) nothing in the
station asks it again until then.

### Words for what runs where

- A **wrangler** is the program that gathers, keeps and works things out: the
  sources, plugins, database and processes. Today there is one, `weather`, and it
  has one database.
- A **face** is what shows it to you: the web pages, or the Android app.
- A **device** is the physical box: a Raspberry Pi, a phone, a laptop. A device
  runs a wrangler, a face, or both.
- An **outfit** is everything one owner has.

The words are there so later wranglers (a vehicle's, a handheld's) fit without
renaming anything.

## Contributing and architecture

Contributions are welcome: open an issue or a pull request on GitHub. The most
useful thing you can send is a report from hardware we haven't seen:
`python3 acurite-capture.py --diagnostics` writes one file to attach, with keys,
addresses, sensor names and location taken out.

The shape is [the model above](#the-model-sources-plugins-and-subscribers):
source plugins turn whatever a station sends (the hub's uploads, a radio, a
console) into one kind of *Reading*, the database subscriber records it and keeps
`current.json` up to date, the pages read from it, and output plugins send
readings on (networks, MQTT). Adding a brand is a new file in `cc0ac/source_plugins/`, adding a
destination is a new file in `cc0ac/output_plugins/`; each folder's `__init__.py` says how.
Plain Python 3 standard library, no framework, so it runs on whatever Python the
computer already has.

Run the tests before a pull request: `python3 -m unittest discover -s tests`.
Check the types too: `python3 -m pip install mypy`, then `python3 -m mypy` from the top folder (settings are in `pyproject.toml`; every function is annotated and mypy is clean, so keep it that way).

## Files

| File | Purpose |
|---|---|
| `acurite-capture.py` | Starts the station (a two-line launcher; the service file and boot loader run it) |
| `cc0ac/capture.py` | The program's entry point: command-line options, the daemon, `--import` and `--noaa`; runs the sources and outputs |
| `cc0ac/recorder.py` | Recording: folds each reading into `current.json`, `history.csv` and the database; reception, lightning and pressure-trend state |
| `cc0ac/store.py` | The database: storing readings, daily summaries, the history and summary queries behind the charts |
| `cc0ac/config.py` | Reading and saving the settings (wrangler.ini, database.ini, source_plugin.ini, source.ini, process.ini, output_plugin.ini, display.ini; moving a config.ini, or 1.8.0–1.8.23's four files, across), and the options the pages and daemon share |
| `cc0ac/names.py` | The namespace: every value the station has, by name (`atlas.temperature`) |
| `cc0ac/display.py` | The display map: units and filelets from `display/`, the owner's over the shipped |
| `cc0ac/render.py` | Runs `render.js` with the qjs the station carries (`vendor/qjs`), checked by its hash |
| `render.js` | The renderer: units and filelets plus values in, HTML out; the same file in the browser and on the station |
| `display/` | The dashboard, status page, charts page and phone widget as units (`.ini`) and filelets (`.html`) |
| `vendor/qjs/` | QuickJS-ng's `qjs`, exactly as released (MIT) |
| `cc0ac/forecast.py` | The National Weather Service (or Open-Meteo) forecast, observation and alerts |
| `cc0ac/forecast_check.py` | Keeps the forecast's numbers and the airport's sky; how the forecast has done here |
| `cc0ac/status.py` | `/status.json`: uptime, history depth, each receiver and service |
| `cc0ac/web.py` | The web server: pages, data files, `/config.cgi`, `/status`, `/history.json` |
| `cc0ac/fsutil.py` | Small file helpers (atomic writes) |
| `upkeep.py` | Launcher for `cc0ac/upkeep.py`, which the boot loader runs: disk checks and backups |
| `cc0ac/source_plugins/__init__.py` | The Reading every source plugin produces, its fields and units, its saddlebag, and how to add one |
| `cc0ac/source_plugin.py` | Source plugins: loaded by name, `<name>.source_plugin.ini` and `.creds`, the Status page's list (1.8.15) |
| `cc0ac/sensor.py` | Sensors: `<name>.source.ini`, one sensor under many source plugins' IDs (`also`), who is handed its readings (1.8.16) |
| `cc0ac/things.py`, `things.html` | The editors for source plugins, output plugins and sources at `/things`: pagelets from each plugin's settings, saves into each thing's own files (1.8.17) |
| `cc0ac/subscriber.py` | Subscribers: loaded by name, `<name>.output_plugin.ini` and `.creds`, "are you sending?" (1.8.13) |
| `cc0ac/plugins.py` | What both share: a plugin by its name only, and reading its files and credentials |
| `cc0ac/service.py` | Talking to a service, both ways: how often, waiting when asked (429), remembered across restarts |
| `cc0ac/source_plugins/acurite_access.py` | The Access hub source: listener, its answer to the hub, raw log |
| `cc0ac/output_plugins/acurite.py` | Passes the hub's posts on to AcuRite (a subscriber, 1.8.14) |
| `cc0ac/source_plugins/rtl_433.py` | The radio source: runs rtl_433 and turns its messages into Readings |
| `cc0ac/source_plugins/console.py` | Console uploads: Ambient Weather, Ecowitt and Wunderground formats |
| `cc0ac/source_plugins/usgs_quakes.py` | Earthquakes: asks USGS and emits each round as a reading of the sensor `quakes` (1.8.18) |
| `cc0ac/source_plugins/open_meteo_air.py` | Air quality and pollen: asks Open-Meteo, Google and pollen.com, emits readings of `air` and `pollen` (1.8.19) |
| `cc0ac/source_plugins/weather_service.py` | The forecast, the airport's weather now and the alerts: asks the Weather Service (or Open-Meteo), emits readings of `forecast`, `airport` and `weather_alerts` (1.8.20) |
| `cc0ac/documents.py` | Where the database keeps a sensor whose reading is a document (quakes, air, pollen, the forecast), not measurements |
| `cc0ac/diagnostics.py` | `--diagnostics` and the status page's download: one file to attach to a problem report |
| `cc0ac/iolog.py` | The send logs: what was sent to each service and what came back |
| `cc0ac/units.py` | `[units]`: the units the pages and alert messages show readings in |
| `units.js` | The same for the pages: converts each stored reading for display |
| `sky.js` | The sun and the moon at the station: sunrise and sunset, the moon's phase, the year of daylight and the sun's angles; the dashboard and the station's renderer both run it |
| `cc0ac/sensor_config.py` | each sensor's own section: its title, icon, chart link and calibration |
| `cc0ac/calibration.py` | `[calibration]`: corrects a sensor that reads a little off |
| `cc0ac/secure_web.py` | `[web] certificate` and `[duckdns]`: https beside http on the same port, and keeping a DuckDNS name pointed home |
| `cc0ac/sanity.py` | `[sanity]`: holds back readings no weather could produce |
| `SUPPORTED.md` | Which brands work how, and how sure we are (made by `setup/supported.py`) |
| `tests/` | `python3 -m unittest discover tests`; `rtl_433_samples.jsonl` is one recorded line per radio model |
| `cc0ac/output_plugins/__init__.py` | How to add an output: somewhere readings are sent |
| `cc0ac/output_plugins/weather_underground.py` | Uploads readings heard by radio to Weather Underground |
| `cc0ac/output_plugins/mqtt.py` | Publishes readings to an MQTT broker, with Home Assistant discovery |
| `cc0ac/output_plugins/_station.py` | What the weather-network outputs share: the station, its latest values, how often |
| `cc0ac/output_plugins/windy.py` | Uploads the station to Windy |
| `cc0ac/output_plugins/pwsweather.py` | Uploads the station to PWSweather |
| `cc0ac/output_plugins/weathercloud.py` | Uploads the station to Weathercloud |
| `cc0ac/output_plugins/cwop.py` | Sends the station to CWOP as an APRS weather packet |
| `cc0ac/output_plugins/webhook.py` | POSTs each reading as JSON to a web address of your own |
| `cc0ac/output_plugins/influxdb.py` | Writes each reading to InfluxDB 1.x, 2 or 3 |
| `config.ini.example` | Configuration template, every option documented |
| `weather.html` | Dashboard; reads `current.js`, `forecast.js` and `climate.js` |
| `charts.html` | Charts over any period; reads `/history.json` |
| `config.html` | The settings page served at `/config.cgi` (your network only) |
| `setup.html` | The first-run setup page at `/setup` (your network only) |
| `alerts.html` | The alerts page at `/alerts` (your network only) |
| `status.html` | The status page at `/status` (your network only); reads `/status.json` |
| `cc0ac/wizard.py` | Finds the hub, reads its page, writes the setup page's answers into the settings |
| `cc0ac/alerts.py` | The alert check: readings stopped, the weather, sensors, upkeep, the station itself (`--check`, `--test-alert`) |
| `cc0ac/alert_rules.py` | The alert rules table, `[alert_rules]` |
| `cc0ac/climate.py` | Records, the 1991-2020 normals, degree days and ET0: `climate.json` and the dashboard's Records card |
| `cc0ac/zambretti.py` | The barometer outlook on the outdoor card |
| `cc0ac/mcp_server.py` | The read-only MCP server at `/mcp`, for AI assistants |
| `cc0ac/importer.py` | `--import`: older readings from WeeWX, Cumulus, CSV files or Weather Underground |
| `cc0ac/noaa.py` | `--noaa` and `/noaa.json`: NOAA-style month and year climate summaries |
| `cc0ac/release.py` | Is there a newer version? The setup page's Update available and Update now |
| `cc0ac/reports.py` | `[reports]` and `/report`: day, week and month summaries, by email and on the web |
| `noaa.html` | The NOAA summary page at `/noaa` (your network only) |
| `setup/install.sh` | Installs on a Pi, Debian, Ubuntu or a Mac (`install-pi.sh` is the old name and runs it) |
| `setup/install.ps1` | Installs on Windows |
| `setup/docker/` | The Docker image and `compose.yaml` |
| `updates/bootloader.py` | The boot loader: installs, starts the station, updates and rolls back ([UPDATES.md](../UPDATES.md)) |
| `updates/migrations/` | The install steps, numbered, each for the platforms it names |
| `upkeep.py` | The daily disk check and the weekly backup |
| `setup/build-image.sh` | Builds the ready-made SD card image |
| `SETUP-FOR-CLAUDE.md` | Setup notes for an AI assistant helping someone install it |
| `theme.css` | Colors and font for every page |
| `examples/my-page.html` | A short page of your own to start from |
| `cc0ac-weather@.service` | systemd unit |
