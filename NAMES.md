# NAMES — the dictionary

**Every name this system uses is here. Before you make a new name, look it up here.** If
it isn't here, add it in the same change that brings it in, with what it means. If a name
here already means the thing, use it; if it means something else, pick another.

`tests/test_names.py` holds this file to the code: it fails when the code uses a transport,
sensor, subscriber, channel, document, root, display element or display kind that isn't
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
| sensor | anything whose output we capture: a tower, the Atlas, the forecast, the quake feed, one day the truck. Every sensor is a source. | the radio that hears it |
| source | what emits. Every sensor is a source; the data a lookup brings back is a source. | the code that does the lookup |
| transport | what carries the sources into the system: the Access hub, the USB radio, a console's upload, the code that does a URL lookup. | the data it carries |
| reading | one sensor's values at one time. Heard through two transports, it is still one reading, with two saddlebags. | a row per transport |
| saddlebag | what one transport alone knows about a reading it carried: the hub's raw post, the radio's signal, what a lookup asked and how it went. A reading carries one per transport that carried it. | the reading's values |
| channel | one kind of value a sensor gives: `temperature`, `humidity` (section 7). | a radio channel (A/B/C), which is a sensor's `channel` |
| subscriber | what a sensor's readings are handed to: the database, Weather Underground, Windy, AcuRite. | a display |
| push / pull | how a subscriber gets values: handed them as they come (push), or asks when it wants them (pull). Displays pull from the database. | |
| database | the subscriber that keeps everything, and the one door displays read through: a display reads `database.*` and nothing else. | the weather.db file alone |
| document | a whole file of data under one name (`forecast`, `quakes`), as against a sensor's channels (section 8). | a filelet |
| process | what works things out from other values: dew point, the pressure outlook, alerts. | |
| station | the install itself, and the facts every part reads: its place, its name, its owner. | a weather station console |
| surface | a whole thing a display draws: the dashboard, the status page, the widget, a kiosk. | |
| display element (unit) | one named piece of a surface, set in a `.ini` section: a pane, a card, a row (section 10). | |
| filelet | a small HTML template a display element is drawn with (`pane_air.html`). | a whole page |
| kind | what sort of display element a unit is (`card`, `row`, `group`); a unit with no filelet of its own is drawn by its kind's (`kind.card.html`). | a sensor's type |
| slot | a place in a display element where others go, in order: a card's rows, the dashboard's panes (`children`, `panes`). | |
| pane | a block of the dashboard (`pane_air`); a group. | a card |
| card | a box with a title and rows, inside a pane. | a pane |
| row | one line in a card: a label, a value, a format. | |
| plugin | the code a thing's file names (`plugin = rtl_433`), loaded the first time it's needed; always a name from the shipped plugin folders or the owner's own, never a path. | |
| creds | a thing's credentials, alone in its own `<name>.<kind>.creds` file, never served and never shown back. | settings |
| pagelet | the small settings form one thing (a transport, a subscriber) gets in the editor, drawn from the fields its plugin publishes. | a filelet |
| display_name | what a surface shows in place of a name; changes any time. | the name |
| key | the name a sensor is given the first time the station sees it (`atlas`, `livingroom`), kept in names.json and never given to anything else. | its radio id |

## 2 Roots

Every full name starts with one of these, which says which side of a thing it is about
(SPEC 3.4.0). A sensor's key may not be a root.

| Root | What lives there |
|---|---|
| `source` | what emits: each sensor, and what only it knows about itself (`source.atlas.radio_id`) |
| `transport` | what carries sources in: its settings, its last fetch, its saddlebags (`transport.rtl_433.frequency`) |
| `database` | the channels as stored, and every value a display may read (`database.atlas.temperature`) |
| `process` | what works things out (`process.dewpoint`) |
| `display` | the surfaces and how each one shows things (`display.dashboard.atlas.temperature.color`) |
| `station` | facts every root reads (`station.location`, `station.owner.name`) |

## 3 Files

Where a thing's settings live. `<name>` is the thing's name from sections 4–6.

| File | Holds |
|---|---|
| `config.ini` | the station's settings, one section per part (the older form, read under the files below) |
| `secrets.env` | credentials, until each thing has its own `.creds` |
| `display.ini` | the station's own display settings: `[display.<unit>]`, a property at a time |
| `<name>.transport.ini`, `<name>.transport.creds` | one transport's settings, and its credentials |
| `<name>.sensor.ini` | one sensor's settings |
| `<name>.subscriber.ini`, `<name>.subscriber.creds` | one subscriber's settings, and its credentials |
| `names.json` | the keys given to sensors, and the keys retired |
| `sources.json` | the old source catalog, written for the status page (section 9) |
| `current.json`, `<document>.json` | what the station writes for the pages to read |
| `weather.db` | the database's history |

## 4 Transports

Each transport's `NAME`, as its file under `cc0ac/transports/` gives it.

| Name | Carries in |
|---|---|
| `acurite-access` | the AcuRite Access hub's posts: whatever sensors the hub hears |
| `rtl_433` | a USB radio dongle decoding the sensors off the air |
| `console` | a weather console's "custom server" uploads |
| `online` | readings from the Weather Service or Open-Meteo, for a station without sensors |
| `weather-service` | the forecast, the airport's weather now, and alerts, from api.weather.gov |
| `open-meteo-air` | air quality and pollen |
| `usgs-quakes` | earthquakes near the station, from USGS |

## 5 Sensors built in

The sensors a transport names itself (its `SENSORS`). The sensors a radio or the hub hears
are named when first heard (`atlas`, `tower2`) and aren't listed here.

| Name | Is | Carried by |
|---|---|---|
| `forecast` | the Weather Service's forecast for this spot | `weather-service` |
| `airport` | the nearest airport's weather now | `weather-service` |
| `weather_alerts` | the Weather Service's alerts for this spot | `weather-service` |
| `air` | air quality | `open-meteo-air` |
| `pollen` | pollen | `open-meteo-air` |
| `quakes` | earthquakes near the station | `usgs-quakes` |

## 6 Subscribers

Each subscriber's `NAME`, as its file under `cc0ac/subscribers/` gives it, and the database.

| Name | Is handed readings to |
|---|---|
| `database` | keep them: the store every display reads |
| `acurite` | pass the hub's posts on to AcuRite, for the My AcuRite app |
| `weather-underground` | upload to Weather Underground |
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

## 9 The old source catalog

The entries of `sources.json` (`cc0ac/catalog.py` `BUILT_IN`), which the status page and
`database.source.<name>.*` read. It is from before sensors and transports were told apart,
so it mixes transports, sensors and processes under one word: on the list in section 12.

| Name | Is really |
|---|---|
| `hub` | the `acurite-access` transport |
| `radio` | the `rtl_433` transport |
| `console` | the `console` transport |
| `online` | the `online` transport |
| `forecast` | the `weather-service` transport |
| `air` | the `open-meteo-air` transport |
| `quakes` | the `usgs-quakes` transport |
| `climate` | a process: records and normals |
| `measured` | the owner's own measurements |
| `derived` | a process: dew point, feels like, the outlook |
| `sky` | a process: sun and moon |
| `station` | a process: the station's own facts and checks |
| `status` | a process: how the station is doing |
| `maps` | a process: the Maps pane's pictures |

## 10 Display elements

Every shipped display element and filelet (`display/`), by kind. An element the editor
makes on a station is named there (`pane_<title>`, `card_<title>`, `row.<sensor>_<channel>`),
not here.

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
| `outdoor_card` | card | the outdoor sensor's card |
| `temperature_card` | card | a sensor's temperature card |
| `climate_card` | card | a sensor's records and normals |
| `room_card` | filelet | a room sensor's card |
| `rain_card` | filelet | the rain card |
| `chart.outdoor` | chart | the outdoor chart's lines |
| `row.dew_point` | row | dew point |
| `row.feels_like` | row | feels like |
| `row.gust` | row | gust |
| `row.humidity` | row | humidity |
| `row.light` | row | light |
| `row.lightning` | row | lightning |
| `row.last_strike` | row | the last lightning strike |
| `row.pressure` | row | pressure |
| `row.outlook` | row | the pressure outlook |
| `row.rain_rate` | row | rain rate |
| `row.rain_today` | row | rain today |
| `row.uv` | row | UV index |
| `row.wind` | row | wind |
| `row.airport_water` | row | the airport's rain and snow |
| `row.snow_forecast` | row | the snow forecast |
| `row.measured` | row | what you measured |
| `air_peak` | row | the air's worst hour ahead |
| `air_pollen` | row | pollen |
| `quake_item` | row | one earthquake |
| `quake_line` | row | one earthquake, short |
| `hour_cell` | filelet | one hour of the hourly forecast |
| `day_row` | filelet | one day of the 7-day forecast |
| `day_half` | filelet | a day's daytime or night half |
| `top_updated` | row | when the page was last written |
| `top_station_alerts` | row | the station's own alerts |
| `top_weather_alerts` | openable | the Weather Service's alerts |
| `top_system_advisories` | openable | the station's advisories |
| `status_station` | card | status: this station |
| `status_sensors` | card | status: sensors |
| `status_sources` | card | status: heard from |
| `status_sends` | card | status: sent to |
| `status_charts` | card | status: charts |
| `status_sensor` | filelet | status: one sensor |
| `status_sensor_log` | filelet | status: one sensor's log |
| `status_source` | filelet | status: one source |
| `status_send` | filelet | status: one send |
| `status_reception` | filelet | status: how a sensor was heard |
| `status_suspect` | filelet | status: a value held back |
| `status_period` | filelet | status: a period's figures |
| `status_log` | filelet | status: a log |
| `status_warning` | filelet | status: one warning |
| `status_warnings` | filelet | status: the warnings |
| `status_written` | filelet | status: when it was written |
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

A sensor's key may not be a root (section 2), a document (section 8), an entry of the old
catalog (section 9), or `outlook`, `sky`, `advisories`, `warnings`, `sensors`
(`cc0ac/names.py` `RESERVED`): those names are taken under `database`.

## 12 Goofy: the list for the last round

What has wound up goofy and isn't fixed yet. Each line: today's name, what it should say,
why. Fix one when the definitions settle; whatever is left is fixed in the last round.

- **`source.<transport>`** (`[source.hub]`, `[source.radio]`, `source.weather-service.*`,
  `sources.json`) → `transport.<transport>`: they name pipes, and a source is what emits.
- **The old catalog (section 9)** mixes transports, sensors and processes under "source",
  and names transports differently from their plugins: `hub` is `acurite-access`, `radio`
  is `rtl_433`, `forecast` is `weather-service`, `air` is `open-meteo-air`. One name each.
- **Hyphens in names:** `acurite-access`, `weather-service`, `open-meteo-air`,
  `usgs-quakes`, `weather-underground`, and the `online` transport's sensors `nws-<station>`
  and `open-meteo`. The shape of a name has no hyphens, so `transport.weather-service.last.ok`
  isn't a valid name by its own rule. `rtl_433` already has the right shape.
- **Creds examples that don't match their things:** SPEC writes `wu.subscriber.creds` and
  `nws.transport.creds`, for `weather-underground` and `weather-service`.
- **`Reading(source=...)`** in the transports names the transport → `transport=`.
- **Transport docstrings** say "as a source" (`acurite_access.py`, `rtl_433.py`,
  `console_upload.py`, `online.py`, `transports/__init__.py`): they are transports.
- **SPEC 3.4.3's heading, "Sources write channels":** its "sources" are transports, and its
  "fetched" sources are a transport doing a lookup.
- **Display elements' separators:** `row.wind` (dot), `pane_air` (underscore), `widget.days`
  (dot, but a part of the widget), `outdoor_card` (kind last) beside the editor's
  `card_soil` (kind first). One pattern: kind first, then a dot or an underscore, chosen once.
- **`status_sources`** shows the transports heard from ("Heard from"), and `status_source`
  one of them.
