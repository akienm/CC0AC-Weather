# NAMES — the dictionary

**Every name this system uses is here. Before you make a new name, look it up here.** If
it isn't here, add it in the same change that brings it in, with what it means. If a name
here already means the thing, use it; if it means something else, pick another.

`tests/test_names.py` holds this file to the code: it fails when the code uses a source plugin,
source, subscriber, channel, document, root, display element or display kind that isn't
listed here, and when this file lists one the code doesn't have. The words in section 1
and the file forms in section 3 aren't checked by code. The SPEC says how each thing
works; this file says what each name means, and is where a name is decided.

**Names change while this piece of work is being built** (Akien, Dec 31: *"in this
development process as we refine these definitions, we can keep updating"*). When it is
done there is one last round, which fixes what's still on the list in section 12, and from
then on a name is for ever (SPEC 3.4.1). A thing's `display_name`, what surfaces show, can
change any time.

**The shape of a name:** dotted segments, each lower case letters, digits and underscores,
starting with a letter (`database.atlas.dew_point`); a number as a segment is a list's
item (`forecast.daily.periods.0`). No hyphens: section 12 lists the names that still have
them.

## 1 Words

What the words mean when we use them about this system.

| Word | Means | Not |
|---|---|---|
| source | what emits: anything whose output we capture. A tower, the Atlas, the forecast, the quake feed, a GPS, one day the truck. The data a lookup brings back is a source. The word in the model and in names. | the code that does the lookup; a query |
| sensor | plain English for a source that measures something; not a separate idea (Akien, Dec 31: "you're right"). | |
| query | asking a database for values (a face reading `database.atlas.temperature` is one). Not a source, and shaped differently. | a source |
| source plugin | what carries the sources into the system: the Access hub, the USB radio, a console's upload, the code that does a URL lookup. Its job is to standardize and package what a source gives so every subscriber can understand it. Was called a transport while the model was worked out (Akien, Dec 31: "we can drop transport and make them all plugins", and "make it sensor plugins or source plugins for input. just 'input' is too vague for my taste"). | the data it carries |
| plugin | a piece of code a thing loads by name (`plugin = rtl_433`), the first time it's needed: always a name from the shipped plugin folders or the owner's own, never a path. | |
| reading | one source's values at one time. Carried in by two source plugins, it is still one reading, with two saddlebags. | a row per source plugin |
| receiver | the one box a reading came through, as a person reads it on the cards and the status page: radio, hub, hub 2 (named in config.ini when there are several). A label, not a name in the namespace. | the source plugin, which is `acurite_access` or `rtl_433` |
| saddlebag | what one source plugin alone knows about a reading it carried: the hub's raw post, the radio's signal, what a lookup asked and how it went. A reading carries one per source plugin that carried it. | the reading's values |
| channel | one kind of value a sensor gives: `temperature`, `humidity` (section 7). | a radio channel (A/B/C), which is a sensor's `channel` |
| output plugin | a subscriber that sends outside: Weather Underground, Windy, MQTT, a webhook. Pairs with the source plugins coming in (Akien, Dec 31: "good way to build it"). | the database, the subscriber that stays inside |
| subscriber | what a sensor's readings are handed to: the database, Weather Underground, Windy, AcuRite. | a display |
| push / pull | how a subscriber gets values: handed them as they come (push), or asks when it wants them (pull). Displays pull from the database. | |
| database | the subscriber that keeps everything, and the one door faces read through: a face reads `database.*` and nothing else. One per wrangler; its file is named by a setting read first, so it can be called anything (`weather.db` on a house). | the file alone |
| document | a whole file of data under one name (`forecast`, `quakes`), as against a sensor's channels (section 8). | a filelet |
| process | what works things out from other values: dew point, the pressure outlook, alerts. | |
| wrangler | what gathers, keeps and works things out: its source plugins, sources, database and processes. A weather wrangler, a truck wrangler, a trailer wrangler. | a server; the box it runs on |
| face | the side of a wrangler you look at: the dashboard in a browser, the phone widget, a kiosk, the tricorder's screen. One wrangler has many faces. | a surface, which is what a face shows |
| device | a physical box: the Pi, a phone, the truck's computer, the tricorder. It runs a wrangler, a face, or both, and has settings of its own (screen, Wi-Fi, battery, which wrangler a face talks to). | a sensor on it (a GPS is a sensor) |
| outfit | everything one owner has: their wranglers, faces and devices. The owner belongs to the outfit (`outfit.owner`), not to any one wrangler. | |
| location | where a wrangler is: read from whichever source says so, a GPS on a mobile device, the place typed in at setup on a house. | a setting |
| station | no longer names a part of the system: what it named is the wrangler (section 12). Still the ordinary word for a weather station. | |
| surface | a whole thing a face shows: the dashboard, the status page, the charts. | a face |
| display element (unit) | one named piece of a surface, set in a `.ini` section: a pane, a card, a row (section 10). | |
| filelet | a small HTML template a display element is drawn with (`pane_air.html`). | a whole page |
| kind | what sort of display element a unit is (`card`, `row`, `group`); a unit with no filelet of its own is drawn by its kind's (`kind.card.html`). | a sensor's type |
| slot | a place in a display element where others go, in order: a card's rows, the dashboard's panes (`children`, `panes`). | |
| pane | a block of the dashboard (`pane_air`); a group. | a card |
| card | a box with a title and rows, inside a pane. | a pane |
| row | one line in a card: a label, a value, a format. | |
| creds | a thing's credentials, alone in its own `<name>.<kind>.creds` file, never served and never shown back. | settings |
| pagelet | the small settings form one thing (a source plugin, a subscriber) gets in the editor, drawn from the fields its plugin publishes. | a filelet |
| display_name | what a surface shows in place of a name; changes any time. | the name |
| key | the name a sensor is given the first time the station sees it (`atlas`, `livingroom`), kept in names.json and never given to anything else. | its radio id |

## 2 Roots

Every full name starts with one of these, which says which side of a thing it is about
(SPEC 3.4.0). A sensor's key may not be a root.

| Root | What lives there |
|---|---|
| `source` | what emits: each sensor, and what only it knows about itself (`source.atlas.radio_id`) |
| `source_plugin` | the source plugins: each one's settings, its last fetch, its saddlebags (`source_plugin.rtl_433.frequency`) |
| `database` | the channels as stored, and every value a display may read (`database.atlas.temperature`) |
| `process` | what works things out (`process.derived`, `process.climate`) |
| `output_plugin` | the output plugins: each one's settings and its last send (`output_plugin.windy.every`) |
| `display` | the surfaces and how each one shows things (`display.dashboard.atlas.temperature.color`) |
| `wrangler` | the wrangler's own facts, which every root reads (`wrangler.name`, `wrangler.latitude`, `wrangler.units.temperature`, `wrangler.written`) |
| `outfit` | everything one owner has, and the owner (`outfit.owner.name`): room left, not built |
| `device` | a box's own settings (`device.<name>.brightness`): room left, not built |

1.8.0–1.8.24 called the wrangler's facts `station.*`. That name is still read: a filelet
or a value written `station.latitude` means `wrangler.latitude` (render.js `RENAMED`).

## 3 Files

Where a thing's settings live. `<name>` is the thing's name from sections 4–6.

| File | Holds |
|---|---|
| `config.ini` | the settings before 1.8, one section per part; moved into the files below and kept, no longer read |
| `wrangler.ini` | the wrangler's own settings: `[wrangler]` (its name, place, `folder`), `[wrangler.units]`, `[wrangler.web]`, `[wrangler.updates]`, `[wrangler.archive]` (`keep_days`) |
| `database.ini` | `[database]`: `file`, the wrangler's one database (unset: `weather.db` in its folder) |
| `source_plugin.ini` | the source plugins' settings: `[source_plugin.<name>]` |
| `source.ini` | the sources' settings: `[source.sensor.<id>]`, `[source.<name>]` |
| `process.ini` | the processes' settings: `[process.<name>]` |
| `output_plugin.ini` | the output plugins' settings: `[output_plugin.<name>]` |
| `display.ini` | the station's own display settings: `[display.<unit>]`, a property at a time |
| `station.ini` | 1.8.0–1.8.23's file for the wrangler; moved into the files above and kept, no longer read |
| `secrets.env` | credentials, until each thing has its own `.creds` |
| `<name>.source_plugin.ini`, `<name>.source_plugin.creds` | one source plugin's settings, and its credentials |
| `<name>.source.ini` | one source's settings |
| `<name>.output_plugin.ini`, `<name>.output_plugin.creds` | one output plugin's settings, and its credentials |
| `archive/<datetime>.<file>` | a settings file as it was before a save replaced it (`archive/2027-01-01_20-05-14.wrangler.ini`; SPEC 3.12). The file without a time is the active one; `/earlier` makes a copy active (SPEC 3.13) |
| `held` (boot loader `state.json`) | the version loaded by hand; automatic updates wait at it until Update now |
| `can` (boot loader `state.json`) | what this boot loader can be asked for beyond updating, e.g. `load` |
| `updates/settings_since` | the oldest version that reads this release's settings; older ones aren't offered for loading (SPEC 3.13) |
| `names.json` | the keys given to sensors, and the keys retired |
| `wiring.json` | the wiring: what each source plugin, source and process says it writes (section 9) |
| `sources.json` | 1.8.0–1.8.24's catalog; read if `wiring.json` is not there yet, removed when it is written |
| `current.json`, `<document>.json` | what the station writes for the pages to read |
| `weather.db` | the database's history |

## 4 Source plugins

Each source plugin's `NAME`, as its file under `cc0ac/source_plugins/` gives it.

| Name | Carries in |
|---|---|
| `acurite_access` | the AcuRite Access hub's posts: whatever sensors the hub hears |
| `rtl_433` | a USB radio dongle decoding the sensors off the air |
| `console` | a weather console's "custom server" uploads |
| `online` | readings from the Weather Service or Open-Meteo, for a station without sensors |
| `weather_service` | the forecast, the airport's weather now, and alerts, from api.weather.gov |
| `open_meteo_air` | air quality and pollen |
| `usgs_quakes` | earthquakes near the station, from USGS |
| `url` | an address the owner names, asked on a clock: one instance for each source it carries (`[source.<name>]`, SPEC 3.11) |

## 5 Sources built in

The sources a source plugin names itself (its `SENSORS`). The sources a radio or the hub hears
are named when first heard (`atlas`, `tower2`) and aren't listed here.

| Name | Is | Carried in by |
|---|---|---|
| `forecast` | the Weather Service's forecast for this spot | `weather_service` |
| `airport` | the nearest airport's weather now | `weather_service` |
| `weather_alerts` | the Weather Service's alerts for this spot | `weather_service` |
| `air` | air quality | `open_meteo_air` |
| `pollen` | pollen | `open_meteo_air` |
| `quakes` | earthquakes near the station | `usgs_quakes` |

## 6 Subscribers

Each output plugin's `NAME`, as its file under `cc0ac/output_plugins/` gives it, and the database, the subscriber that isn't one.

| Name | Is handed readings to |
|---|---|
| `database` | keep them: the store every display reads |
| `acurite` | pass the hub's posts on to AcuRite, for the My AcuRite app |
| `weather_underground` | upload to Weather Underground |
| `windy` | upload to Windy |
| `pwsweather` | upload to PWSweather |
| `weathercloud` | upload to Weathercloud |
| `cwop` | send to CWOP, which feeds the US Weather Service |
| `mqtt` | publish to an MQTT broker (Home Assistant) |
| `influxdb` | write to InfluxDB (Grafana) |
| `webhook` | send to a web address of your own, as JSON |

## 7 Channels

A sensor's channels: `database.<sensor>.<channel>`. Each is kept in a column of the
readings table, and has a kind of unit the owner's units apply to (`cc0ac/names.py`
`CHANNELS`).

| Channel | Stored as | Unit kind |
|---|---|---|
| `temperature` | `temp_f` | temperature |
| `humidity` | `humidity_pct` | |
| `dew_point` | `dew_point_f` | temperature |
| `heat_index` | `heat_index_f` | temperature |
| `feels_like` | `feels_like_f` | temperature |
| `wind_chill` | `wind_chill_f` | temperature |
| `wind` | `wind_mph` | wind |
| `wind_average` | `wind_avg_mph` | wind |
| `gust` | `wind_gust_mph` | wind |
| `wind_direction` | `wind_dir_deg` | |
| `gust_direction` | `wind_gust_dir_deg` | |
| `rain_hour` | `rain_hour_in` | rain |
| `rain_today` | `rain_day_in` | rain |
| `pressure` | `pressure_inhg` | pressure |
| `uv` | `uv_index` | |
| `light` | `light_lux` | |
| `light_seconds` | `light_seconds` | |
| `strikes` | `strike_count` | |
| `strikes_today` | `strikes_today` | |
| `last_strike_distance` | `last_strike_mi` | distance |
| `last_strike_time` | `last_strike_ts` | |
| `interference` | `interference` | |
| `battery` | `battery` | |
| `signal` | `signal` | |
| `hub_battery` | `hub_battery` | |

## 8 Documents

The data files the station writes, each read under its own name: `database.forecast.*`
from `forecast.json` (`cc0ac/names.py` `DOCUMENTS`).

| Name | Holds |
|---|---|
| `forecast` | the forecast, the airport, the radar |
| `air` | air quality and pollen, now and their history |
| `alerts` | the Weather Service's alerts |
| `climate` | records and normals, and today's highs and lows |
| `measured` | what the owner measured by hand (snow, rain) |
| `quakes` | earthquakes this week |

## 9 The wiring

The parts that write the database, each under its own root (`cc0ac/catalog.py` `BUILT_IN`).
Written to `wiring.json`, served as `database.<root>.<name>.*`, read by the status page and
the editor's wiring map. An owner's own fetched sources join them as `source.<name>`.

| Name | Root | What it is |
|---|---|---|
| `acurite_access` | `source_plugin` | the AcuRite Access hub's posts |
| `rtl_433` | `source_plugin` | the USB radio |
| `console` | `source_plugin` | a console's own uploads |
| `online` | `source_plugin` | current conditions from Open-Meteo |
| `weather_service` | `source_plugin` | the forecast, alerts and the airport, from the weather service |
| `open_meteo_air` | `source_plugin` | air quality and pollen |
| `usgs_quakes` | `source_plugin` | earthquakes from USGS |
| `measured` | `source` | the owner's own measurements |
| `climate` | `process` | records and normals |
| `derived` | `process` | dew point, feels like, the outlook |
| `sky` | `process` | sun and moon |
| `wrangler` | `process` | the wrangler's own facts and checks |
| `status` | `process` | how the wrangler is doing |
| `maps` | `process` | the Maps pane's pictures |

1.8.0–1.8.24 called these `hub`, `radio`, `forecast`, `air`, `quakes` and `station`, all
under `source.`; an old `sources.json` and old filelet names are still read (`catalog.OLD_NAME`,
render.js `RENAMED`). None of the old names can be a sensor's key.

## 10 Display elements

Every shipped display element and filelet (`display/`), by kind. One pattern names them
(Akien: "all of the things in q9 makes sense"): a whole element is `<kind>_<name>`
(`pane_air`, `card_outdoor`, `row_wind`, `chart_outdoor`, `page_dashboard`); a filelet that
draws one item of a list is `item_<name>` (`item_day`, `item_quake`); what a page draws above
everything else is `notice_<name>`; a dot means a part of something (`widget.days`). An
element the editor makes on a station is named there by the same pattern (`pane_<title>`,
`card_<title>`, `row_<sensor>_<channel>`), not here.

1.8.0–1.8.25 named them otherwise (`outdoor_card`, `row.wind`, `top_updated`,
`status_sources`). An owner's own file, unit or `[display.<unit>]` section under an old name,
and an old name inside their filelets, still mean the new one (`cc0ac/display.py`
`OLD_ELEMENT`).

### 10.1 Kinds

| Kind | Is |
|---|---|
| `group` | holds others in its slots (a page, a pane) |
| `card` | a box with a title and rows |
| `row` | a line: label, value, format |
| `chart` | a chart's lines |
| `openable` | a notice that opens to show more |
| `widget` | the phone widget |
| `line` | a line of the widget |
| `text` | text the widget's lines use |
| `tile` | the widget's big value |
| `hours` | the widget's hours strip |
| `days` | the widget's days strip |

### 10.2 Elements

| Name | Kind | Is |
|---|---|---|
| `page_dashboard` | group | the dashboard; its slots are its panes |
| `page_charts` | group | the charts page |
| `page_status` | group | the status page |
| `pane_outdoor` | group | Outdoor |
| `pane_hourly` | group | the hourly forecast |
| `pane_daily` | group | the 7-day forecast |
| `pane_sky` | group | sun and moon |
| `pane_rooms` | group | your sensors |
| `pane_climate` | group | records and normals |
| `pane_air` | group | air quality |
| `pane_quakes` | group | earthquakes this week |
| `pane_maps` | group | maps |
| `card_outdoor` | card | the outdoor sensor's card |
| `card_temperature` | card | a sensor's temperature card |
| `card_climate` | card | a sensor's records and normals |
| `card_room` | filelet | a room sensor's card |
| `card_rain` | filelet | the rain card |
| `chart_outdoor` | chart | the outdoor chart's lines |
| `row_dew_point` | row | dew point |
| `row_feels_like` | row | feels like |
| `row_gust` | row | gust |
| `row_humidity` | row | humidity |
| `row_light` | row | light |
| `row_lightning` | row | lightning |
| `row_last_strike` | row | the last lightning strike |
| `row_pressure` | row | pressure |
| `row_outlook` | row | the pressure outlook |
| `row_rain_rate` | row | rain rate |
| `row_rain_today` | row | rain today |
| `row_uv` | row | UV index |
| `row_wind` | row | wind |
| `row_airport_water` | row | the airport's rain and snow |
| `row_snow_forecast` | row | the snow forecast |
| `row_measured` | row | what you measured |
| `item_air_peak` | row | the air's worst hour ahead |
| `item_pollen` | row | pollen |
| `item_quake` | row | one earthquake |
| `row_quakes_felt` | row | the quakes likely felt today, in one line |
| `item_hour` | filelet | one hour of the hourly forecast |
| `item_day` | filelet | one day of the 7-day forecast |
| `item_day_half` | filelet | a day's daytime or night half |
| `row_updated` | row | when the page was last written |
| `notice_station_alerts` | row | the station's own alerts |
| `notice_weather_alerts` | openable | the Weather Service's alerts |
| `notice_system_advisories` | openable | the station's advisories |
| `card_status_station` | card | status: this station |
| `card_status_sensors` | card | status: sensors |
| `card_status_source_plugins` | card | status: heard from (the source plugins) |
| `card_status_subscribers` | card | status: sent to (the subscribers) |
| `card_status_charts` | card | status: charts |
| `item_status_sensor` | filelet | status: one sensor |
| `item_status_sensor_log` | filelet | status: one sensor's log |
| `item_status_source_plugin` | filelet | status: one source plugin |
| `item_status_subscriber` | filelet | status: one subscriber |
| `item_status_reception` | filelet | status: how a sensor was heard |
| `item_status_suspect` | filelet | status: a value held back |
| `item_status_period` | filelet | status: a period's figures |
| `item_status_log` | filelet | status: a log |
| `item_status_warning` | filelet | status: one warning |
| `notice_status_warnings` | filelet | status: the warnings, at the top |
| `row_status_written` | filelet | status: when it was written |
| `widget` | widget | the phone widget |
| `widget.name` | line | the widget's sensor name |
| `widget.temperature` | tile | the widget's temperature |
| `widget.feels` | line | the widget's feels like |
| `widget.today` | line | the widget's today line |
| `widget.wind` | line | the widget's wind line |
| `widget.wind_text` | text | the wind, as words |
| `widget.hilo` | text | today's high and low |
| `widget.hours` | hours | the widget's hours |
| `widget.days` | days | the widget's days |

## 11 Reserved

A sensor's key may not be a root (section 2) or an old root (`station`), a document
(section 8), a part of the wiring or its old name (section 9), or `outlook`, `sky`, `advisories`, `warnings`, `sensors`
(`cc0ac/names.py` `RESERVED`): those names are taken under `database`.

## 12 Goofy: the list for the last round

What has wound up goofy and isn't fixed yet. Each line: today's name → what it becomes,
and why. **Q** marks a fix that waits on a question to Akien.

**Nothing is left to rename** (1.8.27). The round ran in five releases:

- 1.8.23: source plugins and output plugins (were transports and subscribers), their files
  and folders; `<name>.sensor.ini` → `<name>.source.ini`; no hyphens in plugin names.
- 1.8.24: the settings files: `wrangler.ini`, `source_plugin.ini`, `output_plugin.ini`,
  `database.ini`, each heading under its own root.
- 1.8.25: the values: `station.*` → `wrangler.*`; the old catalog dissolved into source
  plugins, sources and processes (section 9); `sources.json` → `wiring.json`.
- 1.8.26: the display elements follow one pattern (section 10).
- 1.8.27: the word "transport" is gone from the pages, the SPEC and the code's comments
  (kept only inside Akien's own words, and in the code that moves old names to new).

Every old name still reads, so nothing an owner wrote stops working.

**Kept as they are, on purpose** (CC's call; Akien may overrule):

- **`sensor_id`** (the column in the readings, `[source.sensor.<id>]`): the ID is a sensor's
  own, printed on it or sent by it, and a sensor is a source that measures (section 1), so
  the plain-English word is the right one there. Renaming the column would move every
  station's history for no change in meaning.
- **The receivers `hub`, `radio`, `hub 2`** on the cards and the status page are labels a
  person reads (section 1, receiver), set in config.ini, not names in the namespace.

**Room left: built when they're needed, not renames**

- **`wrangler.location` reads a source** (a GPS, or the place typed in), never a setting of
  its own. Today it is the latitude and longitude typed in at setup.
- **Faces as a layer:** `display.<face>.<surface>.…`, with faces `cc0ac_weather` (the one
  the others inherit from), `cc0ac_weather_web` and `cc0ac_weather_android`; where a copy
  runs is a device, `device.<name>.*` (Akien, Dec 31). Today every face draws the same
  surfaces (`display.<surface>.…`), and no `display.kiosk.<room>` name was ever written
  (measured: none in the code or the shipped files), so there is nothing to rename; the
  face layer comes when one face first needs to differ.
- **The other wranglers** (truck, trailer, phone) and the outfit's name, set on the
  wrangler, never in this public file.
