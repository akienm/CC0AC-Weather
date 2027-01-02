# Changelog


Each line says the version (or, before version numbers, the date) that added
it. **\*** marks what is written but not yet tested: run, that is, not just
read. [What it runs on](README.md#what-it-runs-on-and-whats-been-tested) says what each
tested part ran on.

**1.8.41** · Jan 1, 2027
- **A good update is no longer rolled back for being heard too soon.** The health check wants
  a new reading after the switch, but a reading's time is written to the second and the switch
  was taken to the fraction, so a reading in the switch's own second read as older. A station
  heard often never noticed; an online-only one (Open-Meteo, asked every 15 minutes) answered
  0.35 s after the switch, wasn't asked again until the deadline, and a good version was rolled
  back (measured on a test install). The boot loader now switches on a whole second. Old boot
  loaders still have it, so this covers the update after the one to 1.8.41.

**1.8.40** · Jan 1, 2027
- **A rollback puts the settings back too** (SPEC 3.13 step 3). Before any change of version
  (an update, before its migrations; a security fix; a load by hand) the boot loader copies
  the settings files aside into `archive/.before-update/`, beside them and as private; the
  station never prunes it, so keeping 0 days of copies still leaves a way back. If the new
  version fails its health check, the boot loader puts back the software and the settings as
  they were, removes a settings file the failed version added, and keeps what it changed in
  `archive/` under one time, where `/earlier` lists it. A healthy version keeps what it wrote.
  Past a `NO_ROLLBACK` migration nothing is put back, as before. A station updates to 1.8.40
  with 1.8.39's boot loader, so this covers the changes after that one.

**1.8.39** · Jan 1, 2027
- **Load an earlier version from a page** (SPEC 3.13 step 2). The Version part of
  **Earlier settings and versions** (`/earlier`) lists the releases from
  `updates/settings_since` on, newest first. **Load this version** asks the boot loader, the
  way Update now does (`load 1.8.38` in `update-now`). The boot loader fetches that release,
  switches to it and gives it the same health check as an update; if it isn't healthy it goes
  back to the version it came from. A loaded version **holds** automatic updates
  (`held` in `state.json`), so the weekly check doesn't undo it, and the setup page says
  "Held at 1.8.38". **Update now** lets go of the hold and updates. Security fixes still come
  while it's held. It refuses a version older than the running one's `settings_since`, a
  version when the running one doesn't say (nothing before 1.8.38), one without a migration
  marked `NO_ROLLBACK` that the running one has, and a tag that isn't a release. An earlier
  version runs no migration, and the boot loader stays the running one's. The boot loader
  says what it can in `state.json` (`can`), and the page offers versions only once it does,
  so a station updates to 1.8.39 once before the list appears.

**1.8.38** · Jan 1, 2027
- **Load earlier settings from a page** (SPEC 3.13 step 1). `/earlier`, "Earlier settings
  and versions", linked from the status and setup pages: each settings file with its copies
  in `archive/`, newest first. **What it changes** shows the difference from the active file;
  for a file of keys (`.creds`, `secrets.env`) only which keys differ, never a value. **Make
  this the active one** copies it over the active file, the active one going into `archive/`
  with the time first, then restarts the station. So going back is undone the same way. A
  copy that doesn't read as settings, or that the station would refuse, changes nothing. A
  key's copy stays readable only by the station's user. Your own network only, like setup.
- `updates/settings_since`: the oldest version that reads today's settings, 1.8.24,
  measured by running six older releases on 1.8.37's settings (SPEC 3.13). For step 2,
  loading an earlier version.

**1.8.37** · Jan 1, 2027
- **Earlier copies of the settings** (SPEC 3.12). Before a save replaces or removes a
  settings file, its old self is copied into `archive/` beside it, named by the time:
  `archive/2027-01-01_20-05-14.wrangler.ini`. Every writer does it (setup, the settings
  page, `/things` including a thing's keys and a removed source, the editor,
  `secrets.env`); a file a save leaves as it was isn't copied, and a copy keeps its file's
  permissions. A month is kept, set on the setup page (step 7, `[wrangler.archive]
  keep_days`; 0 keeps none), pruned at each save and start. The weekly backup carries
  them. Replaces the single `<name>.previous`, which the next save overwrote. Tested:
  setup saves in the browser on a test station (45 days set and read back, the two changed
  files copied under one time), a 2-month-old copy removed at start with a file of the
  owner's left alone.

**1.8.36** · Jan 1, 2027
- **One home for each setting** (SPEC 3.11, step 4). The setup page's step 10, "What the
  dashboard shows", no longer sets the dashboard's panes, the Outdoor chart's lines or the
  high and low: each is a display element's property (`page_dashboard.panes`,
  `chart_outdoor.lines`, `card_outdoor.high_low`) and the editor sets it. Step 10 links to
  each one in the editor (`/editor#unit=<element>`). What you chose before stands; an older
  `[layout]` section still reads, and a save from the editor moves it to its element.
- **A setting the setup page shows now reaches a plugin's own file.** Once `/things` had
  saved a plugin (`acurite_access.source_plugin.ini`, say), the station read that file over
  the settings, so switching the hub off on the setup page was saved where nothing read it:
  measured, setup said off and the hub stayed on. A setup save now writes a changed setting
  into the plugin's own file when it has one. Credentials stay where setup puts them.

**1.8.35** · Jan 1, 2027
- **From a new source to the dashboard, with links the whole way** (SPEC 3.11, step 3). On
  the editor's wiring map, a source plugin's box, or one of your own sources', leads to its
  card on `/things` (which opens with that card lit), and so does a sensor's group. Each of
  your own sources' cards, and each sensor's, leads to its names in the editor
  (`/editor#find=database.<name>.`).
- **Any name a source hands in can go on a page.** A web service's own names aren't always
  lower case (USGS writes `timeSeries`), and the editor made an element name from them that
  the station then refused to save. It now makes `row_gauge_value_time_series_…`, always a
  name the station takes, short enough to take a `_2`.
- Tested the whole way in Chrome on a test station: a new source asking a real USGS river
  gauge; its box on the wiring map; its card; its names; a new *River* pane with a card
  showing the gauge's height; the dashboard drew "Gauge | Value | 15.05".

**1.8.34** · Jan 1, 2027
- **Add and take away your own sources on `/things`** (SPEC 3.11, step 2). Under *Source
  plugins*, each source you fetch by address is its own card (where it asks, how often, the
  name its answer goes in), and a dashed *New source* card makes one: a name, the address,
  how often, a key if it needs one. It's saved as `<name>.source_plugin.ini`, the key in its
  `.creds` (readable only by the station); the station reads it back the way it would on
  start and refuses anything it would leave out, with the reason, before writing a thing.
  A name already taken, by a sensor, a source, a built-in part or one ever retired, is
  refused. *Remove* asks first, takes away the source's files (or its section in
  `source.ini`) and retires its name for good, so a later source never inherits its
  history; its last answer stays. Tested in Chrome on a test station: made a river-gauge
  source, refused a taken name, took one away.

**1.8.33** · Jan 1, 2027
- **Your own fetched sources are the URL source plugin** (SPEC 3.11, step 1). Each
  `[source.<name>]` you wrote, or a `<name>.source_plugin.ini` with `plugin = url`, is one
  instance of the new `url` source plugin carrying one sensor, `<name>`. It asks on its
  clock (`every`, a minute at the fastest) and emits a reading with a saddlebag (the host
  asked, how much came back, any error); the database keeps the answer as `<name>.json`,
  served as `database.<name>.*` as before, so nothing built on it changes. A failed round
  keeps the last good answer.
- **A key for a source** goes in `<name>.source_plugin.creds` as `key = ...`, and into the
  address where it says `{key}`. It never appears in a saddlebag, the log, an error or
  wiring.json.
- The separate thread that fetched these sources is gone; the station starts them with
  the other source plugins. A plugin may now have many instances (`MANY`), each file its
  own section.

**1.8.32** · Jan 1, 2027
- **Today's high and low for a sensor marked outdoor** (issue #14). An ordinary sensor
  marked `outdoor = yes` (a Tower hung outside, #11) now counts as outdoors in
  climate.json, so it has today's high and low and its records, like the outdoor kinds.
  `card_temperature` gets the `high_low` setting `card_outdoor` has; off to start with.
- **The Maps pane doesn't jump** when a map is picked for the first time (issue #14,
  Firefox). The picture isn't fetched until it's shown, so the card shrank until it
  loaded and the page scrolled. The card keeps its height until the picture is in.
  Tested in Chrome and Firefox with the pictures held back three seconds: the page kept
  its height and its place. Before, it shrank (Firefox: 1468 to 978 pixels) and stayed
  scrolled up after the picture came in, as reported.

**1.8.31** · Jan 1, 2027
- **The setup page saves again with an internet sensor on it** (issue #16). 1.8.23
  renamed the Weather Service and Open-Meteo sensors to `nws_<station>` and
  `open_meteo`, and the setup page's check on a sensor's ID didn't allow the
  underscore: "Not saved: not a sensor ID: 'nws_kagc'".
- **The Weather Service shows once, not twice** (issue #16). The sensors carried
  over a restart kept their old names beside the new ones (`nws-kagc` beside
  `nws_kagc`). Each is now carried under its new name, or left out when the new
  name is there already.
- **A backup taken away takes its advisory with it** (issue #15). Clearing the
  backup folder and saving left the last failure showing; the station now forgets a
  failed backup when none is set up.

**1.8.30** · Jan 1, 2027
- **Try now, on a System advisory the station can check again.** A failed backup's
  advisory has a **Try now** button: once the share is back, press it and the station
  backs up at once, and the advisory goes when it works. Your own network only, like
  the setup page. What asking again can't fix (a disk's errors, a low battery) has no
  button. Akien: *"we need a 'Try Now' button in system alerts for once something is
  fixed."*
- **A failed backup is tried again each day**, not left until the next week's backup
  day. Measured: a network down one night kept "backup failed" on the dashboard after
  the share was back.

**1.8.29** · Dec 31, 2026
- **The weekly backup carries what `/things` saves.** A plugin's own file and its keys
  (`windy.output_plugin.ini`, `windy.output_plugin.creds`, …) and a sensor's own file
  (`atlas.source.ini`) weren't in it, so a restore lost them. Now they are. A test
  fails on the old backup.
- **The guide is split into pages.** The README is the front page: what it is,
  installing it, troubleshooting. The rest moved into `docs/`: *Using it* (the
  dashboard, charts, alerts, settings), *Setting it up by hand*, *Connecting it to
  other things*, and *How it works*. This changelog moved to CHANGELOG.md. Every old
  link in these files, and every pointer in the pages and setup script, now lands
  on the new place.
- **The guide is brought up to 1.8.28:** a section on the page editor, the model
  (sources, source plugins, subscribers, saddlebags, one reading however many ways it
  arrives), the seven settings files, AcuRite forwarding being your choice, and
  wrangler names in the examples. *What's new* covers everything through 1.8.28.
- **A test that every link in the guide lands:** every relative link in every page
  finds its file and its heading. It found one dead link already (`#about-the-station`),
  now fixed.
- The status page's link to `/things` says *Source plugins, output plugins, sources*,
  as the page itself does.

**1.8.28** · Dec 31, 2026
- **A station started by hand on a Linux desktop restarts after a settings save.** A
  desktop's terminal (Konsole, measured) passes systemd's `INVOCATION_ID` down to every
  shell, and the station took that to mean a service would start it again: it saved,
  answered "Saved; restarting.", exited, and stayed down. It now counts as run by a service
  only when the boot loader started it, or when systemd's `SYSTEMD_EXEC_PID` is its own
  process (on older systemd, when its parent is PID 1). Tried both ways for real: by hand
  from a desktop shell it starts over in place; as a systemd service it exits and systemd
  starts it again.
- **A `[station]` section with no `folder`** means the default folder, `~/AcuRite` (as
  config.ini.example has it), instead of stopping at start with a traceback.

**1.8.27** · Dec 31, 2026
- **Names, last round done** ([NAMES.md](NAMES.md) section 12): the word "transport" is
  gone. The `/things` page's heading now matches its tabs (Source plugins · Output plugins ·
  Sources), and the SPEC says source plugin throughout, keeping the old word only inside
  Akien's own quotes. SPEC 3.4.0 no longer keeps its own copy of the roots: NAMES.md is the
  one list. Links into the SPEC's old section 5 heading still land. Nothing is left on the
  renames list; what was kept on purpose, and what is room left for later, is written
  there.

**1.8.26** · Dec 31, 2026
- **Names, fourth round: the display elements** ([NAMES.md](NAMES.md) section 10): every
  shipped element is named one way. A whole element is `<kind>_<name>` (`card_outdoor`,
  `row_wind`, `chart_outdoor`; were `outdoor_card`, `row.wind`, `chart.outdoor`), one item
  of a list is `item_<name>` (`item_day`, `item_quake`), and what a page draws above
  everything is `notice_<name>` (`notice_weather_alerts`; was `top_weather_alerts`). The
  status page's cards say what they list: `card_status_source_plugins`,
  `card_status_subscribers`. The dashboard lists what it draws above its panes (`top`), and
  the editor names a new row `row_<sensor>_<channel>`. Anything you made under the old
  names still works: your own files and units, an old name inside them, and a
  `[display.<old name>]` section in display.ini all mean the new one.

**1.8.25** · Dec 31, 2026
- **Names, third round: the values** ([NAMES.md](NAMES.md)): the station's own facts are
  `wrangler.*` (`wrangler.name`, `wrangler.latitude`, `wrangler.units.*`; were `station.*`).
  The old source catalog is gone: each part that writes the database is named under its own
  root, the source plugins as `source_plugin.acurite_access`, `source_plugin.rtl_433`,
  `source_plugin.weather_service` and so on, the owner's measurements as `source.measured`,
  and the climate records, sun and moon and the rest as `process.climate`, `process.sky`,
  `process.wrangler`. They are written to `wiring.json`, which replaces `sources.json`; the
  editor's wiring map and the status page read them from there.
- **Every old name still reads.** A page part of your own written `{{station.name}}` or
  `{{source.hub.enabled}}` shows the same as before, an old `sources.json` is read until the
  station writes `wiring.json`, and none of the old names can be given to a sensor.

**1.8.24** · Dec 31, 2026
- **Names, second round: the settings files** ([NAMES.md](NAMES.md)): the settings are now
  `wrangler.ini`, `database.ini`, `source_plugin.ini`, `source.ini`, `process.ini`,
  `output_plugin.ini` and `display.ini` ([Where your settings live](docs/using-it.md#where-your-settings-live)).
  The hub's settings are `[source_plugin.acurite_access]`, the radio's
  `[source_plugin.rtl_433]`, the uploads' `[output_plugin.<name>]`, the climate records
  `[process.climate]`. The station's folder is `folder` under `[wrangler]` (was `[device]
  write_path`), its database `[database] file` (was `[storage] database`). A station moves
  its four files on its first start, once: station.ini stays beside, marked as no longer
  read, and the old source.ini, process.ini and display.ini are kept as
  `<name>.before-1.8.24`. Every old heading and key still reads, and the boot loader reads
  both.

**1.8.23** · Dec 31, 2026
- **Names, first round: source plugins and output plugins** ([NAMES.md](NAMES.md)): the pipes
  readings arrive through (the hub, the radio, a console, the lookups) are *source plugins*,
  in `cc0ac/source_plugins/`, set in `<name>.source_plugin.ini`; the uploads are *output
  plugins*, in `cc0ac/output_plugins/`, set in `<name>.output_plugin.ini`; a sensor's own file
  is `<name>.source.ini`. A name has no hyphens: `acurite_access`, `weather_service`,
  `usgs_quakes`, `weather_underground`, and the internet's sensors `nws_<station>` and
  `open_meteo`. A station's own files move on its first start, once: the `.ini` and `.creds`
  files, the source plugins' memory, the send logs, and the names stored in the database;
  nothing already there is overwritten. The webhook's and InfluxDB's `source` now reads
  `acurite_access`, so a Grafana panel split by it starts a new series.

**1.8.22** · Dec 31, 2026
- **The editor makes panes and cards, and orders the dashboard** ([SPEC 3.10](SPEC.md#310-the-editor-187-on)):
  pick the dashboard in `/editor` and its panes are its slots: move them, take one off,
  put one back, as with any card's rows. *New pane* makes a pane of your own on the
  dashboard; in it, *New card* makes a card, and database names dragged into the card
  become its rows. The dashboard draws your pane like its own, and the setup page's pane
  list shows it by its title. A pane taken off is kept to put back; *Delete it* removes
  one you made. Nothing changes on a station that doesn't use them.

**1.8.21** · Dec 31, 2026
- **One reading heard by two transports is one reading** ([SPEC 5.13](SPEC.md#513-one-reading-many-saddlebags)):
  "one reading heard by both is still one reading at one time, it can just have more than
  one transport attaching saddle bags to it." When the hub posts what the radio heard a few
  seconds earlier (or the other way round), the second copy adds its saddlebag and any
  fields the first lacked (the hub's pressure) to the reading already kept; a field both
  have keeps the first value. A copy joins when it comes from another transport within
  `[station] same_reading_seconds` (20 unset, 0 for never) and its temperature and humidity
  agree. On the author's station 96% of a week's hub posts came within 20 s of the radio's
  last hearing. The database keeps one row and puts the added bag in a new `carried` table;
  the card's reception counts both receivers as before. Uploads are handed the reading again,
  whole, only when the copy added fields, and AcuRite forwarding is handed each hub post
  once (a subscriber names the transport it works from: `CARRIED_BY`).

**1.8.20** · Dec 31, 2026
- **The forecast is a sensor now** ([SPEC 5.2](SPEC.md#5-sensors-transports-and-subscribers),
  step 7), and so are the nearest airport's weather now and the Weather Service's alerts.
  The lookup is their transport (`cc0ac/transports/weather_service.py`): each part keeps
  its own clock as before, and each round emits a reading of `forecast`, `airport` or
  `weather_alerts`, with a saddlebag naming the parts asked and the error of any that
  failed. Outside the US the `forecast` reading comes from Open-Meteo. The database keeps
  the grid and the sky and writes `forecast.json`, so the cards, the alerts, the Maps
  pane's radar and the local corrections read what they always did. Uploads never get
  them. That finishes step 7: every online feed is a sensor carried by a transport.

**1.8.19** · Dec 31, 2026
- **Air quality and pollen are sensors now** ([SPEC 5.2](SPEC.md#5-sensors-transports-and-subscribers),
  step 7), as the earthquakes became in 1.8.18. The lookup is their transport
  (`cc0ac/transports/open_meteo_air.py`): it asks Open-Meteo for the air quality (and its
  past hours, for the charts), and Google or pollen.com for the pollen, and emits a reading
  of `air` or `pollen`, each with a saddlebag saying what was asked and which service
  answered. The database keeps the hours and days and writes `air.json`, so the card and
  the charts read what they always did; a failed fetch still names its error on the card
  and the last good copy stays. A Google key is never carried in a saddlebag. Uploads never
  get them. An updated station asks Open-Meteo for its 92 days of history once more, since
  the lookup now remembers how far it got on its own; nothing is stored twice.

**1.8.18** · Dec 31, 2026
- **Earthquakes are a sensor now** ([SPEC 5.2](SPEC.md#5-sensors-transports-and-subscribers),
  step 7). The USGS catalogue is the sensor and the lookup is its transport
  (`cc0ac/transports/usgs_quakes.py`): each round is one reading of the sensor `quakes`,
  carrying what USGS answered and a saddlebag saying what was asked. The lookup stores
  nothing; the database keeps the quakes and writes `quakes.json`, so the dashboard,
  the card and the charts read what they always did. A failed round says why on the
  card, as before. Uploads never get quakes. An updated station keeps its quake
  history; it asks USGS for the ten years again once (about two minutes), and nothing
  is stored twice.

**1.8.17** · Dec 31, 2026
- **Editors for transports, uploads and sensors** ([SPEC 5.8](SPEC.md#5-sensors-transports-and-subscribers)),
  the sixth step. `/things` draws each plugin's card from the settings the plugin publishes,
  so the page knows no plugin's fields; a credential is set or replaced, never shown back.
  A save goes into the thing's own file (and its `.creds`), checked through the station's own
  reader first, then the station restarts ([how](docs/connecting.md#weather-networks)).

**1.8.16** · Dec 31, 2026
- **Sensors** ([SPEC 5.2](SPEC.md#5-sensors-transports-and-subscribers)), the fifth step. A
  sensor can have a file of its own, `<name>.sensor.ini`, read over its section of the
  settings ([how](docs/connecting.md#weather-networks)). `also` names the same sensor under another ID on another
  transport, so one sensor is carried by many transports; `subscribers` chooses which uploads
  get it. The Status page's Sensors card lists the files.

**1.8.15** · Dec 31, 2026
- **Transports** ([SPEC 5.2](SPEC.md#5-sensors-transports-and-subscribers)), the fourth step.
  The pipes readings come out of (hub, radio, console, internet weather) are transport plugins
  in `cc0ac/transports/` (until now `cc0ac/sources/`), loaded by name. Each can have a file of
  its own, `<name>.transport.ini`, with any key in `<name>.transport.creds`
  ([how](docs/connecting.md#weather-networks)); the Status page has a Transports card.
- **Downloads wait when asked, too.** The forecast, air quality, pollen, earthquakes, climate
  normals, the snow check and internet weather now go through the same piece as the uploads
  ([SPEC 5.12](SPEC.md#512-talking-to-a-service-one-piece-for-both-directions)): a service that
  answers "too many requests" or names a time to come back isn't asked again by anything in
  the station until then. Nothing else about them changes.

**1.8.14** · Dec 31, 2026
- **AcuRite is a subscriber** ([SPEC 5.7](SPEC.md#5-sensors-transports-and-subscribers)), the third
  step. The station now answers the hub itself, at once, and passes the hub's post on to AcuRite
  afterwards, exactly as it came (`[acurite]`, until now `[hub] relay`). In a month of posts
  AcuRite only ever answered the time zone or `{}`, which is what the station answers; anything
  else it answers is logged. A station that passed posts on keeps doing so; a new one starts with
  it off, and setup's hub step has a box for it. Only readings of sensors you send on
  (Show or Hide) go to AcuRite now, as for every other upload.
- **Weather Underground asks, rather than knowing about AcuRite.** If AcuRite is on and also
  uploads your hub to Weather Underground, the Status page asks which of the two should
  (`[acurite] sends_to_weather_underground`); until you answer, the station leaves the hub's
  readings to AcuRite, so nothing arrives twice. Tests no longer write into your home folder.

**1.8.13** · Dec 31, 2026
- **Subscribers** ([SPEC 5.3](SPEC.md#5-sensors-transports-and-subscribers)), the second step
  of the new model. The uploads are now subscriber plugins, in `cc0ac/subscribers/` (until now
  `cc0ac/outputs/`), loaded by name; the database is the first subscriber, and each upload is
  handed what it records. An upload can have a file of its own, `<name>.subscriber.ini`, with
  its password or key in `<name>.subscriber.creds` ([how](docs/connecting.md#weather-networks)); a file that names
  anything but a shipped plugin is left out, and the Status page says why. Each plugin publishes
  its settings (which of them are secret) and its answer to "are you sending?", which another
  subscriber may ask; that is how AcuRite will ask Weather Underground, next. The Status page
  has a Subscribers card: each one, whether it is sending, where its settings come from, and
  anything it wants to ask you.

**1.8.12** · Dec 30, 2026
- **Uploads wait as long as the network asks, and remember across a restart**
  ([SPEC 5.12](SPEC.md#512-talking-to-a-service-one-piece-for-both-directions)). A restarted
  station used to upload at once, minutes after its last upload, and Windy refused it ("too
  many requests"): 23 of its 24 refusals in a week came right after a restart. Now each upload
  remembers when it last sent, and when a network says "wait" (a `Retry-After`, Windy's
  `retry_after`, Weathercloud's "429", a bare 429) it waits that long, at most a day. Weather
  Underground, Windy, PWSweather, Weathercloud and CWOP all use it. The memory is kept in
  `~/.cc0ac-weather/pace/`.

**1.8.11** · Dec 30, 2026
- **Saddlebags** ([SPEC 5.2](SPEC.md#5-sensors-transports-and-subscribers)), the first step of
  sensors, transports and subscribers. A sensor emits and a transport (the hub, the radio, a
  console, a web service) carries; each reading now carries a saddlebag from every transport
  that carried it, with what that transport alone knows: the hub's post as it came, the radio's
  frequency and signal. The cards' reception is counted from them. Nothing on the pages changes.

**1.8.10** · Dec 30, 2026
- **The editor, fourth step: the wiring.** `/editor` has a Wiring button: every source on the
  left, the database's groups of names in the middle, every display on the right, with an
  arrow wherever one feeds the next. Pick a box to follow it: a source lights everything it
  ends up on, a display lights everything it comes from. Sources that are turned off are
  dashed. A display's box leads back to the layout, to change it there.

**1.8.9** · Dec 30, 2026
- **The editor, third step: drag things into place.** In `/editor`, drag a name from the
  database column into a card (or onto the row it should go before) and it becomes a row
  there, made like its neighbours: a label, the value, a format guessed from the name. Drag
  rows to move them, or take one out; the preview shows the whole pane as you go. The phone
  widget works the same way: drop a name on it and it gets a line. Every slot also has a
  list with ↑ ↓ × and a box to type a name into, if dragging isn't handy. Save keeps it all.
- Rows you take out of every card wait in a "Not shown anywhere" list, to drag back in;
  rows the editor made for you go away once nothing shows them.

**1.8.8** · Dec 30, 2026
- **The editor, second step: change things.** In `/editor`, pick any element and change its
  settings: a card's title, whether the outdoor card shows the day's high and low, what a
  line of the phone widget says. The preview below follows as you type, mistakes in a
  template are pointed out before you save, and Save keeps every change at once (the station
  restarts, about ten seconds). ↺ puts a setting back to how it came. Your changes go in
  display.ini as `[display.<element>]` sections, the same place the setup page writes.
- A filelet with an `{{if}}` left open, an `{{end}}` or `{{else}}` with no `{{if}}`, or a
  format that doesn't exist now says so where it's drawn, instead of quietly drawing
  something else.

**1.8.7** · Dec 30, 2026
- **The editor, first step: look.** A new page on the station, `/editor` (linked from the
  dashboard's footer and the status page, from home only), shows every database name with
  its value and who shows it, and every surface (the dashboard, the status page, the phone
  widget, the charts) as a tree of its elements. Pick an element to see its settings, what
  it reads and a live preview; pick a name to see everything that shows it. It changes
  nothing yet: changing settings, then dragging names into place, come next (SPEC.md 3.10).

**1.8.6** · Dec 30, 2026
- **How things are shown is kept on the things shown.** Which panes the dashboard shows,
  the outdoor chart's lines, the outdoor card's high and low and the order of a card's rows
  are now settings of those display elements, in display.ini (`[display.outdoor_card]`
  `high_low = true`), and no longer travel with the readings. Your settings carry over as
  they are, and the setup page saves them the new way. This is what the editor will edit.

**1.8.5** · Dec 30, 2026
- **The pages read only from the database.** Everything a page or the phone's widget
  shows now comes through one door: the station hands them its values as `database.*`
  names (`database.atlas.temperature`), and the renderer takes in nothing else, so a
  display can never reach a source directly. This is the groundwork for the editor, whose
  palette will be exactly those names. Nothing you see changes, and your own display files
  keep working: a name written without a root, like `{{atlas.temperature}}`, means the
  database's. The Maps pane's pictures are now `maps.*` names (`maps.0.url`, `maps.radar`)
  rather than `station.maps.*`. SPEC.md 3.4.5 has the rule.
- **Saving settings sets the restart going before it answers.** It made no difference to
  a station, but the other order let the test suite end itself in the middle, now and then,
  reporting success.

**1.8.4** · Dec 30, 2026 · with the Android apps 3.4
- **The phone's widget works from a published copy too, `widget.ini` included.** The
  station fills in the widget, sensor by sensor, from `display/widget.ini` (yours, in your
  own `display/` folder in `[web] pages`, replaces the shipped one). A plain web server
  can't do that, so publishing now sends one `widget-<sensor>.json` per sensor, already
  filled in, and CC0AC Weather 3.4 reads it when its address is the published copy. Edit
  `widget.ini` on the station, never on the web server: the next sending carries it. One
  file covers every widget; to treat sensors differently, use
  `{{if .sensor_id = 00001234}}…{{else}}…{{end}}` or `.display_name`. An older app, or an
  older copy, draws the widget from `current.js` as before. Measured on the Android 16
  emulator against a published copy on a plain web server.

**1.8.3** · Dec 30, 2026
- **A Maps pane on the dashboard** (issue #14). In the US it shows, a tab for each: the
  Weather Service's radar loop from the radar nearest the station, the GOES satellite
  picture, the 12 to 48 hour forecast maps and the day 1 to 3 national forecast charts,
  all from NOAA, fetched by your browser straight from them. Tap one to open it at its
  source. Outside the US it shows nothing until you set your own: `[maps]` in display.ini
  takes `mapN = Label | picture URL`, with `{lat}`, `{lon}` and `{radar}` filled in (the
  settings file's example shows how). It is on for a station that left its pane list as it
  came; if you chose your own panes, tick **Maps** on the setup page.
- **Today's high and low beside the outdoor temperature,** small, with ▲ and ▼ (issue #14).
  Off unless you turn it on: the setup page's "What the dashboard shows", or
  `high_low = true` under `[layout]`.

**1.8.2** · Dec 28, 2026
- **Windows: a start-up task from another account no longer stops the install.** A
  CC0AC-Weather task made by another Windows account, or from an administrator
  window, is one this user can't see or replace, and the install stopped at
  "Access is denied". The installer now spots it (by Task Scheduler's code, so in any
  language) and asks Windows to replace it; say Yes. Measured on Windows 11 as a
  standard user up to that question; the question itself needs a person to answer
  it, so it is \* (not yet run with Yes).

**1.8.1** · Dec 28, 2026
- **Windows: a first install no longer needs an administrator.** It made its
  start-up task for every user's sign-in, which Windows refuses outside an
  administrator window ("Access is denied"). The task is now tied to the sign-in of
  the person who installs it, the same task updates already used. Measured on
  Windows 11: a standard user's first install now makes its task.
- **The forecast's opened days say more:** each half has its date, sky, high or low,
  and the NWS wind in your wind unit ("Sunday 2027-01-03: Sunny / High: 42°F; NE
  winds 3 mph"), above the NWS text.
- **The hourly button says what it does:** "show 48 h" or "show 24 h". A bare "48 h"
  read as what was showing.

**1.8.0** · Dec 28, 2026
- **The station carries qjs.** It uses [qjs](https://github.com/quickjs-ng/quickjs)
  (QuickJS-ng, MIT) to build its pages: the browser and the station run the same
  JavaScript file, `render.js`. It comes with the release, checked by its SHA-256;
  nothing is downloaded for it. Updating is the yes; to stay on 1.7, turn automatic
  updates off ([Install](README.md#install) says how).
- **Settings in four files:** station.ini, source.ini, process.ini and display.ini,
  each section headed by its full name (`[station.units]`, `[source.sensor.00001234]`).
  A station moves its config.ini across by itself on its first start and keeps it
  beside, no longer read; every setting means what it did. [Where your settings
  live](docs/using-it.md#where-your-settings-live).
- **Every value has a name** (`atlas.temperature`, `forecast.hourly`): the same names
  the pages draw from, the templates use and each source writes.
- **The pages are templates.** The dashboard, the status page, the charts page's
  layout and the phone widget are drawn from units and filelets in `display/`. A
  file of the same name in your pages folder's `display/` replaces the shipped one.
  The dashboard looks exactly as it did: each pane was checked screenshot for
  screenshot against 1.7.
- **Times in the station's clock:** every date and time is written in the station's
  time zone, so a visitor elsewhere sees your times. **12- or 24-hour:**
  `clock = 12 | 24` under `[station.units]`.
- **A new reading changes only what changed:** the dashboard updates in place
  instead of redrawing, keeping the hourly strip's scroll and an open day open.
- **A page left open picks up an update:** a kiosk reloads once when the station
  is updated or a template is edited.
- **The phone widget's lines come from the station** (`display/widget.ini`), in the
  station's units and clock; with the Android apps 3.3. A 1.7 station still works
  with the 3.3 app, which draws the widget itself as before.
- **Fixed:** a forecast arriving just before the station's readings could leave the
  hourly, 7-day and Sun & moon panes, and the advisories, up to an hour behind.
- \* qjs on Windows and on a Mac, and on a 32-bit Raspberry Pi (not covered by the
  build carried).

**1.7.40** · Dec 28, 2026
- **Records in your units:** on a station set to °C (or km), the Records &
  normals pane, and the quakes, could show °F and miles until their next update
  when they loaded before the station's readings. They now redraw as soon as the
  readings arrive.

**1.7.39** · Dec 28, 2026
- **Choose what the dashboard shows, and in what order:** the setup page's new
  **What the dashboard shows** (`[layout] dashboard` in config.ini) puts your own
  sensors above the forecast, for example, or leaves a pane off. From Daniel's
  [#11](https://github.com/akienm/CC0AC-Weather/issues/11).
- **The Outdoor temperature chart's lines:** tick which it draws (`[layout] outdoor_chart`);
  Dew point off leaves the temperature more room. A line left off still shows in the legend,
  struck through, and clicking its name there shows it until the page reloads. [#11](https://github.com/akienm/CC0AC-Weather/issues/11).
- `?panes=` on the dashboard's address now also sets the order, and knows `air` and `quakes`.
- [SPEC.md](SPEC.md): the plan this is the first step of, every surface (kiosk, widget,
  Kindle, the Travel Kit) laid out from one map.

**1.7.38** · Dec 28, 2026
- **A sensor that hangs outside \***: tick **Outdoor** beside it on the setup page
  (`outdoor = yes` in its section) and a Tower on the porch gets its own line on the
  Outdoor temperature and Humidity charts, beside the station's outdoor reading,
  and leaves the Indoor chart. From Daniel's
  [#11](https://github.com/akienm/CC0AC-Weather/issues/11).
- **Wider rain bars:** 5 minutes on Today, 15 on 24 hours, an hour on a week and
  longer (1.7.35 made them the chart's step, so 24 hours had 5-minute bars too thin
  to read). [#11](https://github.com/akienm/CC0AC-Weather/issues/11).
- **Windows: a start-up task left from before is replaced on a fresh install \***.
  With the station's folder deleted, the installer skipped the check and stopped
  at "Access is denied" when an older task had been made from an administrator
  window; now it offers to replace it whatever is in the folder. From Marian's
  [#9](https://github.com/akienm/CC0AC-Weather/issues/9).

**1.7.37** · Dec 27, 2026
- **Earthquakes near the station,** from USGS, as a record and never a warning: a line at
  the top of the dashboard when one was likely felt here, a card with a map and list for the
  last 7 days, and a chart of every quake by time and magnitude with 10 years filled in. Two
  setup options: how far, and how small. Off until you turn it on (setup, step 4).

**1.7.36** · Dec 27, 2026
- **An Access hub's pressure reaches the pressure chart** on a station with no outdoor sensor
  (#11). The hub has its own barometer and sends the pressure with every sensor's reading, a
  room's or a rain gauge's too; the chart only took it from outdoor sensors.

**1.7.35** · Dec 27, 2026
- **A rain gauge on its own** (AcuRite 00899) now counts toward the station's rain, and its card
  shows the rain today and in the last hour instead of "0 °F" (#11, Daniel E. Weeks). With more
  than one gauge, each is worked out on its own and the chart takes the most any of them caught.
- **Rain bars follow the chart's step**: 5 minutes on Today, 15 on 24 hours, instead of an hour
  at the finest (#11).
- **Sparse lines draw**: readings that come less often than the chart's step (the internet's
  weather, every 15 or 20 minutes, on Today's 5-minute steps) showed only as a dot under the
  cursor. They're joined now; a real outage still leaves a gap (#12).

**1.7.34** · Dec 27, 2026
- **Sun angles for each solstice and equinox**, under the daylight curve on the Sun & moon card:
  where the sun rises on a compass, and how high it stands at noon. Plus where true south is on a
  compass, for lining up a wall or a window (Akien, from Earthships). The compass correction is
  NOAA's World Magnetic Model 2025 (public domain), worked out in the page for the station's
  position; it matches all 100 of NOAA's test values. The model covers 2025-2029; after that the
  card shows true bearings until a station update brings the next model. Bearings are for a
  flat horizon.

**1.7.33** · Dec 26, 2026
- **Mac: the AcuRite Access source starts on the Python that comes with macOS** (issue #11, found
  and fixed by Daniel E. Weeks). That Python uses LibreSSL, which has no OpenSSL "security levels",
  so the hub's TLS setup stopped with "No cipher can be selected". It now falls back to LibreSSL's
  default ciphers. **\*** Tested with a simulated LibreSSL; on a Mac by Daniel, with his equivalent fix.

**1.7.32** · Dec 26, 2026
- **Windows: an install no longer stops on "certificate verify failed".** Windows fetches most
  trusted root certificates only the first time its own HTTPS needs one, and Python reads only
  those already fetched, so on some computers the install stopped on its first download with
  "unable to get local issuer certificate". The boot loader now has PowerShell visit the site once,
  which makes Windows fetch the certificate, and tries again; at install it also has Windows fetch
  the certificates for every site the station uses. **\*** Tested with a simulated failure only;
  not yet on a Windows computer missing the certificate.

**1.7.31** · Dec 25, 2026
- **Android 3.2: a kiosk can stay always on.** CC0AC Kiosk's first page has **Keep the screen on
  all the time**, and its five-tap menu switches between always on and going dark when idle, so a
  living-room display read from across the room stays lit while the bedroom's still goes dark.
  Going dark after 10 minutes stays the default. A kiosk locked with `setup-phone.sh` sets this
  with `--sleep-minutes 0`, as before. Tested on Android 16 (emulator).

**1.7.30** · Dec 25, 2026
- **📱 Android app link.** On an Android phone the dashboard's footer offers the apps, as two
  choices: **On this phone** (CC0AC Weather: the dashboard as an app, plus a widget) or **As a wall
  display** (CC0AC Kiosk). Not shown on other devices, nor inside the apps themselves. Checked in
  Chrome on Android 16 (emulator); installing from it on a real phone \*.
- **The dashboard installed as a web app can be left.** Chrome's "Install app" made it full screen
  with no bars, which on a phone left no clean way out. It now keeps the phone's own bars, and its
  ⛶ Full screen link still fills the screen when wanted.
- **Android 3.1** (both apps): **CC0AC Kiosk** opens a hidden menu on **five quick taps in the
  top-left corner**: leave kiosk mode, or **start over**, which forgets the station and opens the
  app's first page for a phone that's being repurposed. A kiosk locked with `setup-phone.sh` still
  asks for its PIN there (now 5 taps, was 7) \*. **CC0AC Weather** gets **Start over** in its ⋮ menu.
  Tested on Android 16 (emulator): the menu, start over in both apps, and the kiosk coming back by
  itself after a restart.

**1.7.29** · Dec 25, 2026
- **Uninstall.** `bootloader.py uninstall` on Linux and a Mac, and **uninstall.bat** in the Windows
  zip. It sends the hub back to AcuRite first, so the AcuRite app keeps working, and stops if a hub
  can't be reached rather than leave it sending to nothing. Then it removes the service, the files
  the installer wrote and the program; the readings and settings stay unless you ask
  ([Uninstall](README.md#uninstall)). Tested on Ubuntu: install, uninstall, install again over the kept
  readings, uninstall everything. Windows \* (built, not yet run) and Mac \*.
- **Install says up front how readings arrive** (the hub sends over your house network, so the
  computer has to be on the same router; no cable needed) and how to tell it's working.
- **Installing again after an uninstall could stop part way** on Linux: the service the installer
  starts wrote its record of what's installed at the same moment as the installer. The installer
  now holds the service back until it's done.

**1.7.28** · Dec 24, 2026
- **One answer per chart, shared by everyone looking.** Each period button's chart (Today through
  All time) is now worked out at most once every 5 minutes and kept, instead of afresh for every
  visitor: twenty people opening the Year chart at once cost the station one working-out, not
  twenty. While it is being worked out again, everyone else gets the copy from before at once. A
  Range can't be kept, so ranges are worked out one at a time. Publishing sends the same kept
  answers, and has no pace of its own any more. The Status page has a new Charts table: how often
  each period was asked for, how often worked out and how long that took, so the pace can be set
  from how the charts are used.
- The Month chart's rain bars are faster (3 s → under 1 s on a small computer).

**1.7.27** · Dec 24, 2026
- **The charts are much faster.** Each period button read every reading in its period, and the
  rain totals read every reading since the station began, even for Today: on a small computer
  with five years of readings, 20 seconds for Today and over a minute for Year. The station now
  keeps a summary of each finished half-hour per sensor, and the charts read those, with the
  readings themselves only at the two ends; the rain by day reads the daily summaries it already
  kept. On a copy of a real station's database every period gave the same answer as before, in
  a fraction of the time (Year 15 s → 0.3 s on a laptop). The first time it runs, the station
  sums up its history a week per incoming reading, so no reading waits long; until it has caught
  up, the charts read the readings as before. In a time zone not a whole half-hour from UTC
  (Nepal's, for one), the long periods still read the readings.

**1.7.26** · Dec 24, 2026
- A published dashboard installed as an app (Chrome's "Install") opened the web site's front page
  instead of the dashboard's own folder, e.g. `example.com/` for `example.com/weather/`. The app
  now opens the folder it was installed from; on the station itself nothing changes.

**1.7.25** · Dec 24, 2026
- **Only one boot loader runs at a time.** On a Windows computer two ran at once (an old one
  left running beside a new one), each restarting its own version of the station, and an update
  removed the folder of the version the other was running: the station answered "404" (issue
  #9). A second one now leaves, saying so in `updates.log`.
- The dashboard looks for the next readings before drawing these, so a drawing that fails no
  longer stops it fetching readings until a reload (issue #10, maybe; asked for more).
- **Publishing sends only what changed**, **Send now** and a restart included, and says how many
  of how many; once a day everything goes again. Each sending shows on the Status page under
  Sent to. A published dashboard's ages turn red only once they are older than its interval too.

**1.7.24** · Dec 23, 2026
- The forecast's "Here:" line about rain read as if it hadn't rained in 10 days. It counts the
  days the forecast gave about tonight's chance of rain, however long ago, and now says so: "of
  the 10 days the forecast gave a 0–20% chance of rain, it rained on none."

**1.7.23** · Dec 23, 2026
- **Every box at the top says when.** A 🔔 station alert shows when it began in its corner
  ("2:48 PM", or "Tue 2:48 PM" from another day). A weather alert shows its span, "Thu 12:48 PM
  – 10:48 PM", or "until Thu 9:48 AM" once it has begun, and the folded line shows the whole
  group's. Each system problem says "since" when the station first saw it, kept across restarts
  and updates.

**1.7.22** · Dec 23, 2026
- **Publishing to a web server.** The station can compose the dashboard, the charts or both on a
  timer and send them to a web server of your own over FTP, SFTP, a share or a folder, so it can be
  seen from anywhere without a port forward. Off by default; setup's new step 8 has it. Only what
  the station already shows outsiders goes, and only the files that changed. The charts are heavy
  to compose (150 s for all six periods on a small computer), so each period is made afresh at
  its own pace, from every 5 minutes for Today to every 6 hours for All time
  ([Publishing to a web server](docs/using-it.md#publishing-to-a-web-server)).
- The links between the dashboard and the charts no longer start at the server's root, so the
  pages work from any folder.

**1.7.21** · Dec 23, 2026
- **A % typed on the setup page saves.** An email password with a % in it stopped the save with
  an error, and so did a % in the station's name, the email addresses, or the backup's folder or
  user. Each is now written so it reads back exactly as typed.

**1.7.20** · Dec 22, 2026
- **Advisories take one line each.** Two or more weather alerts fold into one line naming them,
  "⚠️ Weather advisories (Wind, Cold Weather ×2)"; it opens to each, as before. It turns red when
  any of them is severe, and those come first. Things the station needs looked after fold the same
  way, "🛠️ System advisories (Atlas battery, disk sda)", and opening it shows each problem with what
  to do: fresh batteries (lithium for outdoors in the cold), back up and replace a disk that
  reports errors, check where a failed backup goes.
- **A sensor the station mostly misses is now an advisory**, with how to fix it: move the hub and
  sensor closer, with fewer walls and less metal between them. It shows when every receiver hears
  it less than 70% of the time over the last hour. It goes on the page only, not in alert emails.

**1.7.19** · Dec 22, 2026
- **Snow, when the rain gauge can't say.** An Atlas's rain gauge has no heater, so snow sits in
  it and counts late or not at all. On a day with snow, two outside numbers now sit under Rain
  today on the outdoor card: the Weather Service's snowfall for today at your spot ("❄️ Snow
  today, NWS · about 0.9 in"), and the water the nearest airport actually measured since midnight
  ("🛬 Water at KSVC · 0.08 in"). On other days they stay away.
- **Add what you measured yourself.** From your own network, the outdoor card has "📏 Measured
  something? Add it": new snow, snow on the ground, rain in your own gauge, or the largest
  hailstone, with when you measured it. It shows on the card marked as yours ("📏 New snow · yours
  1.25 in · 8:40 AM") and is kept in weather.db beside the station's readings, so a winter of them
  says which outside guess to trust where you live. ✕ in the same box takes one back. From outside
  your network the card shows them, but can't add any.
- `[outdoor_rows]` knows the new rows (`snow_forecast`, `airport_water`, `measured`) and `outlook`,
  which it had been calling misspelt.

**1.7.18** · Dec 20, 2026
- **The Sun & moon card shows a year of daylight.** A curve from January to December of how
  long the day is at your station, the equinoxes and solstices marked with their dates, a dot for
  today, and a line saying what comes next and how much daylight changed since yesterday
  ("Winter solstice tomorrow, Dec 21: the shortest day · 6 s less daylight than yesterday").
  South of the equator the seasons are named the other way round; near the equator they go by
  month. Worked out in the page from your station's position, like sunrise and sunset.

**Android apps 3.0** · Dec 18, 2026
- **Two apps.** **CC0AC Weather** (`cc0ac-weather.apk`, new) is for your own phone: it opens
  on your station's dashboard, links on the station's pages stay in the app, and its menu
  puts the widget on the home screen, already set up. Tapping the widget opens the app. When
  the station can't be reached it says why, with **Try again** and **Change the station's
  address**. **CC0AC Kiosk** (`cc0ac-kiosk.apk`, the old app renamed) is the wall display, from
  the phone or locked with `setup-phone.sh`; a kiosk set up with 2.x takes it as an update and
  stays locked. The kiosk no longer has the widget: install CC0AC Weather for that. Both on
  the [app release](https://github.com/akienm/CC0AC-Weather/releases/tag/android-v3.0). Tested on the Android 16 emulator with the live station, not yet
  on a real phone. **\***

**1.7.17** · Dec 18, 2026
- **An update on Windows no longer stops at the start-up task** (issue #8). Windows can refuse
  to replace the task that starts the station when you sign in, most likely when an earlier
  install ran from an administrator window, and every update stopped there and stayed on the old
  version. The update now goes on and keeps the old task, which still starts the station.
- **Running the installer again mends the start-up task.** A task an administrator window made is
  removed, after Windows asks you (say **Yes**), and made again for you; one that was switched
  off is switched back on. \*
- **The update log says what a failed step's program said**, not only its exit code.
- **The installer gets past a broken `python`.** One that only writes an error (as the
  Microsoft Store's stand-in does) stopped the installer before it installed Python.

**1.7.16** · Dec 16, 2026
- **The dashboard's buttons are on the setup page.** Its last step lists them: label,
  address and window name, with arrows to reorder, ✕ to remove and **Add a button**. Saving
  ones still filled in for the place, unchanged, keeps them following it; a change there makes
  them yours, even in the same save as a new location.
- **A weather network's first upload after a start carries the temperature.** It went with
  the first message heard, and an Atlas's first is often wind alone, so Windy listed the
  station as one that reports no temperature. It now waits for one (at most one upload
  interval).

**1.7.15** · Dec 15, 2026
- **The dashboard's buttons open their own windows; the pane below is gone.** Each button
  opens its page in a browser window of its own, where logging in to the site just works, and
  pressing it again reuses that window. The old shipped "Radar" button, a WunderMap that
  couldn't log in inside the pane, is no longer the default.
- **The buttons fill themselves in for the station's place.** Once the setup page knows where
  the station is, it sets the Weather Service (in the US), weather.com, Weather Underground
  and Windy for that spot. config.ini keeps no location for them (that stays in secrets.env);
  they follow the station when it moves, until you change one by hand.
- **The setup page saves the location to the full decimal.** A longitude past 100 was cut to
  two decimals (-108.2803 saved as -108.28, about 30 m off).

**1.7.14** · Dec 15, 2026
- **An update isn't rolled back because the internet's weather changed airport.** After an
  update, the boot loader waits to hear again from a sensor it heard before; for the internet's
  weather it took the airport as the sensor, so 1.7.13, reading Grant County where 1.7.12 read
  Deming, was rolled back on a station with no hub or radio. Any of the Weather Service's
  airports now counts (and Open-Meteo for Open-Meteo).

**1.7.13** · Dec 15, 2026
- **The internet's weather card keeps to the nearest airport.** In Silver City it showed
  Deming, 48 miles off, instead of Grant County, 12 miles off: Grant County's newest report had
  come back from the Weather Service without a temperature for a moment, and the station went
  to the next airport out. It now looks at each airport's last few reports, so a nearby report
  from an hour ago wins over a far one from now, and the log says what was missing.

**1.7.12** · Dec 15, 2026
- **The setup page's save messages named the wrong step**: the internet's weather moved to
  step 4 when the radio became step 2, but "Nothing to record yet" still said step 3. The
  messages now read the step numbers from the page, so they follow when steps move. And a
  radio on its own, with no sensor heard yet, can be saved: it was refused as "nothing to
  record".

**1.7.11** · Dec 15, 2026
- **The setup page finds where you are.** Type a ZIP or postal code (better privacy: it
  finds the town), or the full address (sent to the US Census Bureau, or to OpenStreetMap
  outside the US; the page says so first), and press Look it up. It fills in the latitude and
  longitude, the elevation at that spot and the time zone, from free services with no key;
  where more than one place matches, you pick. It looks up again only when the code or the
  address changes, and whatever you change by hand stays. The address itself is never kept:
  only a fingerprint of it, so the same address isn't sent twice, and the day it was looked up.

**1.7.10** · Dec 15, 2026
- **1.7.9 couldn't install over an install made from an administrator window**: the boot
  loader isn't allowed to re-register that task, so the step failed and stopped the update.
  The new description is now only tried; where Windows says no, the update goes on, and
  running the installer again changes the words.

**1.7.9** · Dec 15, 2026
- **Windows: the scheduled task says what it does.** Task Scheduler shows "At log on" beside
  it, and its old description ("keeps it patched") read as an update every sign-in. It starts
  the station when you sign in, and the station runs while the computer is on; updates are
  checked once a day at the setup page's time (6:00 unless changed).

**1.7.8** · Dec 15, 2026
- **A time zone set on Windows no longer fills the log.** Windows keeps its own zone (the
  computer's); the boot loader had complained once a second that it couldn't find the zone's
  file. A zone a Linux computer doesn't have is now said once, not every second.

**1.7.7** · Dec 15, 2026
- **No more window popping up every minute on Windows.** The boot loader checked the readings
  every minute with a program that opened a console window each time; everything the boot loader
  and the station start now runs without a window.\*

**1.7.6** · Dec 15, 2026
- **The setup page installs the radio software for you** on a Raspberry Pi or Debian: one
  button, no typing and no sudo password (the boot loader, which runs with administrator rights,
  installs rtl-433 and rtl-sdr, then restarts the station so it finds them).\* On Windows and
  macOS the page no longer shows the Debian command.

**1.7.5** · Dec 15, 2026
- **…and from an admin window too.** An admin can open the locked folder, so 1.7.4's installer
  didn't see the station couldn't; it now gives the installed version's folder its ordinary
  permissions back first. Tried on a folder locked the 1.7.2 way on Windows 11: after the
  reset, Users can read it again.

**1.7.4** · Dec 15, 2026
- **Running the installer again mends an install 1.7.3's bug left stuck.** The stuck boot
  loader couldn't read its own program either, so asking it to update failed; the installer now
  stops it and installs afresh.\*
- **"All set" waits for the station.** The installer said "All set. The station is running"
  once the boot loader ran, even with the station behind it failing every 10 seconds. It now
  waits (up to two minutes) for the station's page to answer, and otherwise says it didn't
  start and where its logs are.\*

**1.7.3** · Dec 15, 2026
- **Windows: the station starts after an install from an admin window.** With Python 3.13 or
  newer, the downloaded program landed in a folder only Administrators could open, so the
  station (which runs as you) couldn't read it and restarted every 10 seconds, its setup page
  never answering. The boot loader now unpacks a download beside where it goes, in an ordinary
  folder. Already caught by it? Run the install line again. Reinstalled on Windows 11 with
  Python 3.14 from an admin window.\*
- **install-windows.bat**: a file to download and double-click instead of pasting the line
  ([Start here on Windows](README.md#start-here-on-windows)). It runs that same line.\*

**1.7.2** · Dec 14, 2026
- **The setup page points the hub at the computer.** **Find my hub** looks for AcuRite Access
  hubs on the house network (a few seconds), and **Send its readings here** sets the hub's
  server name to this computer, keeping its Weather Underground settings, then waits for the
  first reading: "Your hub is talking to us". **Undo** sends it back to AcuRite. The name is the
  computer's address at sslip.io, so no router setup; if the computer's address changes, the
  station re-points the hub within the hour. Tried on the live station's own hub (firmware 051),
  there and back.
- **Windows, grandma-grade.** [Start here on Windows](README.md#start-here-on-windows): one pasted line.
  The installer asks once to let the hub and phones through the firewall (the house network
  only), installs Python from python.org where there's no winget, and opens the setup page.
- **A fresh Windows install works again.** The boot loader died in its first step on Windows
  (the settings' icons aren't in Windows' own text encoding); it now runs in UTF-8. Installed on
  Windows 11, and a hub-style upload over the house network was recorded.

**1.7.1** · Dec 14, 2026
- **Full screen without the app.** A **⛶ Full screen** link at the bottom of the dashboard
  fills the screen in any browser that allows a page to (not the iPhone's), and a reload
  takes the next touch to go back to full screen. Tried on an Android phone with the live
  station. Served over https, the dashboard can be
  installed as an app that opens full screen and keeps the screen on\*.

**1.7.0** · Dec 12, 2026
- **More than one hub.** `[hub] hub_id` takes a list, comma-separated; readings from every
  hub listed are kept, and any other hub's are not, as before. Each hub gets its own reception
  figure on the sensor cards ("hub 1 100% · hub 2 96%"), its own row on the status page, and its
  own notice if it goes quiet while another still sends. With several hubs, point each one's
  server name at this computer ([A. Change the hub's server name](docs/setting-up.md#a-change-the-hubs-server-name));
  the cable way is for one hub. One `hub_id` works exactly as before. Tested with requests from
  made-up hubs, not with two real ones; the card line for several hubs is not yet seen in a browser\*.
- **More than one radio dongle\*.** `[capture] device_index` takes a list too (`0, 1`): each
  dongle runs its own rtl_433 and is its own receiver ("radio 1", "radio 2"). As many
  frequencies as dongles gives each its own band, in order. The commands are tested; two
  dongles on one computer are not, for want of a second one.

**1.6.5** · Dec 12, 2026
- **On a phone, today's high against yesterday's shows under "Today"**: "as yesterday" or
  "5° cooler", as on the Kindle. A narrow screen hides the sky words, and 1.6.0 had put the
  comparison there, so phones never showed it. Tested in Chrome at phone width.

**1.6.4** · Dec 11, 2026
- **A tip jar.** The dashboard's bottom line links to [ko-fi.com/akien](https://ko-fi.com/akien),
  as does this README. Nothing else changes; it never asks.

**1.6.3** · Dec 11, 2026
- **Running the installer again starts a station that isn't running, and says so if it
  can't** (issue #7). Before, a station that had stopped stayed stopped while the
  installer printed "The station starts now". `bootloader.py update` starts it too.
  Tested on Windows 11; the Linux and macOS starts (`systemctl start`, `launchctl
  kickstart`) are written but not yet run.\*
- **`bootloader.py status` says whether it's running**: whether the boot loader is up,
  whether the web server answers on its port, and if not, the command that starts it.
- **Windows: the logon task no longer stops on battery or after 3 days.** The task
  Task Scheduler made for us took its defaults: it wouldn't start on a laptop running
  on battery, was ended when the charger came out, and was ended after 72 hours. It's
  now made from a full task definition with none of those, and Task Scheduler starts
  it again if it fails. Same name, CC0AC-Weather. Tested on Windows 11.
- [UPDATES.md](UPDATES.md#the-boot-loader) says what "the service" is on each platform
  (on Windows, a Task Scheduler task, not a Windows service), and how to start and stop it.

**1.6.2** · Dec 11, 2026
- **The Kindle screen shows the forecast fit to here.\*** Its highs and lows take the
  same correction as the dashboard's 7-day list, the footer says
  `Highs/lows fit to here` when one has changed a number, and Today says `5° cooler`
  or `as yesterday` beside its name. Runs on a Kindle 8th gen; the corrected numbers
  were drawn only on a computer so far, as the station has yet to learn any. To have
  it, copy the new `weather.lua` over the old one.

**1.6.1** · Dec 11, 2026
- **A forecast is only credited with what was still ahead of it.** 1.6.0 kept a
  late-evening forecast's numbers for the day that was ending, so the station
  compared the forecast with a day it had mostly watched happen. Now each number
  is kept only if its stretch of time hadn't begun at the issue. The rows 1.6.0
  kept are cleared once.

**1.6.0** · Dec 11, 2026
- **The station keeps the forecast and learns how it does here.** Each new
  Weather Service forecast's numbers for the next 7 days are kept, with the
  airport's cloud cover. The 7-day list corrects the highs and lows by how far the
  forecast has missed at this station (`58° / 27° (NWS 56°/31°)`), says how today
  compares with yesterday, and says how often it has rained here after a given
  chance. Zero to start; it learns as the days go by. See
  [How the forecast has done here](docs/using-it.md#how-the-forecast-has-done-here).

**1.5.9** · Dec 9, 2026
- **How often the station asks each service on the internet is a setting.**
  `forecast_every`, `observation_every` and `alerts_every` under `[forecast]`,
  `every` under `[online]`, `every` and `pollen_every` under `[air]`; written `6h`,
  `30m` and the like. Each has a floor it won't go below. Nothing changes for a
  station that doesn't set them. The table is under
  [How often it asks](docs/connecting.md#how-often-it-asks).
- **Google's pollen is asked every 6 hours, not every hour.** Its forecast is
  daily, and each call counts against the keeper's own key: about 125 calls a
  month now, against Google's free allowance. pollen.com is still asked hourly.

**1.5.8** · Dec 9, 2026
- **A diagnostics file leaves out the station's name.** Every alert starts with the
  station's name, and the file keeps a log of the alerts sent, so a station named by
  its street address put that address in the file. It's now replaced with `****`,
  like the sensor names.
- **When the pollen site is down, the air quality is still fetched once an hour.**
  pollen.com sometimes stops answering for a day or more. The station retried
  every 5 minutes, as it should, but fetched the air quality from Open-Meteo every
  5 minutes along with it. Now only the pollen is retried, and the last forecast
  keeps showing until pollen.com answers again.

**1.5.7** · Dec 8, 2026
- **Running the installer again takes the newest version** ([issue #7](https://github.com/akienm/CC0AC-Weather/issues/7)).
  It used to say "Already installed" and stop, so a new version waited for the
  station's weekly check however often the installer ran. Now it looks for a newer
  version first: a running station is asked to take it (and tries it, rolling back if
  it doesn't work); a stopped one takes it when it next starts. With no internet, the
  installed version stays.

**1.5.6** · Dec 4, 2026
- **The hub starts on Windows\*** ([issue #7](https://github.com/akienm/CC0AC-Weather/issues/7)).
  The AcuRite Access hub needs a certificate, and the station made one by running the
  `openssl` program, which Windows doesn't have. The hub stopped right at start, and
  the station restarted about once a second, forever. The station now makes the
  certificate itself, so nothing extra needs installing.
- **A part that stops on an error no longer restarts the station every second.** The
  boot loader read the station's exit as "settings saved, restart now". It now says
  which part stopped and why, and waits 10 seconds before starting it again.

**1.5.5** · Nov 24, 2026
- **A Weather Underground import waits out WU's limit instead of stopping.** WU allows
  30 requests a minute; the import asked about 46 times a minute, and after some
  hundreds of days WU answered "throttled" for about 5 minutes. The import read that
  as a bad API key and stopped. It now asks 30 times a minute, and when throttled
  waits a minute and asks again (for up to half an hour). WU also caps a key at
  about 1,500 requests a day (one per day imported); past that it stays throttled,
  and the import stops saying which `--from` day to run again tomorrow. Tested:
  1,100 days imported in one run at the new pace, then stopped as described at the
  day's cap.

**1.5.4** · Nov 24, 2026
- **Rain this year on the Records card\***, beside the normal year-to-date (NOAA's,
  or worked out from Open-Meteo's history). When the records begin after January 1
  it says since when, and the normal is for those same days only. Normals kept from
  before this version are fetched again once, to get the year's figure.
- **The Kindle screen has a Try now button** when the station isn't answering: touch it
  to try at once, or anywhere else to leave. Tested on a Kindle 8th gen.
- **The Kindle screen rejoins Wi-Fi after a drop.\*** The Kindle doesn't rejoin by itself
  while the weather shows, so one stayed off Wi-Fi for 75 minutes. Asked directly, it is
  back in about 5 seconds; the screen now asks whenever the station can't be reached,
  and says "Wi-Fi is down" if it stays down.

**1.5.3** · Nov 21, 2026
- **"The hub hasn't heard any sensor" no longer fires when a batch is a few seconds
  late.** The hub sends every 5 minutes and the alert also waited 5, so a batch that
  came a little late raised the alert, and it cleared a minute later. One station
  saw it 31 times in two days. A receiver now has to miss two of its own cycles
  before it counts as quiet: about 12 minutes for the hub (one missed batch is
  ordinary, and says nothing). The radio, which hears a
  sensor every few seconds, still alerts at 5. Your `receiver_quiet_minutes` still
  counts when it is longer, and the wait never goes past an hour.
- **A station on Ubuntu or Mint with the hub on its cable passes the hub's other
  names on.** There, the hub's network (dnsmasq) answered only the hub's server name
  and refused every other one. A hub that restarted couldn't look up its time server
  and sent nothing until the station was fixed by hand. The update adds the missing
  line on the stations it set up.
- **A dashboard banner has a cancel button**, a small ✕ in its upper right. It is
  handy for "station stopped" and "station started". Cancelling a banner takes it off
  every screen showing the dashboard on your own network. From outside your network,
  the banner goes only from that browser. Only the banner goes: the alert itself
  still stands, its "fine again" still comes, and if it starts again later it gets a
  new banner.
Tested on the station that had both faults (Linux Mint 22, AcuRite Access hub on a
USB adapter). The cancel button was tested in Chrome, and on that station.

**1.5.2** · Nov 19, 2026
- **The diagnostics file says more about alerts**: the `[alert_rules]` rows as the
  station reads them now (not as they were when it started), any it leaves out and
  why, and when each alert and dashboard banner came and went. It doesn't include
  their words, because a Weather Service alert names the county.
- **In Docker, the diagnostics file carries the station's log.** Docker keeps the
  log as the container's output, which the station can't read back, so it now also
  keeps `station.log` beside config.ini (2 MB at most, plus one older file).
- The diagnostics file no longer stars out an alert row named `station` or `key`,
  taking it for a password (the same fault 1.5.1 fixed in the setup page).
Tested in Docker Desktop (Windows 11): a file downloaded from `/status` seconds after
an alerts save.

**1.5.1** · Nov 19, 2026
- **The setup page saves again beside an `[alert_rules]` section, and keeps it.**
  1.5.0 took the section for a sensor: the page listed it among the sensors, so
  every save (backups included) said "not a sensor ID: 'alert_rules'", and a save
  from a page opened before the section existed deleted the whole section, as a
  sensor taken away.
- **Alert rows stay in config.ini.** The setup page moves private settings into
  secrets.env; it now leaves `[alert_rules]` alone, where `station` or `key` is a
  row's name, not a setting. A row found there anyway is read back.
- **A Station row's "stays on" is how long its banner stays on the dashboard**
  (`once`: an hour, as before). 1.5.0 said "Saved" and put `once` back. "until
  clears" is refused, with the reason, instead of quietly changed.
- A row of `[alert_rules]` that doesn't read is named in the station log when it
  starts, instead of doing nothing without a word.
Found by a station keeper running 1.5.0 in Docker, and tested the same way: each fault
shown on 1.5.0 in Docker Desktop (Windows 11), then gone after its "Update now" to 1.5.1.

**1.5.0** · Nov 18, 2026
- **The alert rules table**: what to alert on is one table on a new page,
  `/alerts` (`[alert_rules]`), a row per alert: kind, watching, trigger, how long
  it stays on, flags and target. So two lightning rows can differ (10 miles for
  30 minutes, 1 mile for 10), and flagged `replaces` they take turns: one message,
  then "lightning, closer", then one "over", instead of a pair from each. Replayed
  against a station's real storm day: four lightning start-and-over pairs became
  one alert and two "closer". Without the table, the older settings are the rows,
  so alerts go on as before. Asked for by Akien.
- **Weather Service alerts** as a kind\* (`nws`), from the forecast's alerts, at a
  severity or worse.
- **Targets**: each row goes to ntfy, email, the dashboard, or any of them. On the
  **dashboard**\*, a row targeting it is a banner while it stays on.
- **repeat**\*: a row can say itself again, every so often, while it stays on.
- A station in the middle of an alert while it updates may send that alert once
  more: the old alert record is not carried over.

**1.4.21** · Nov 18, 2026
- **Docker**\*: the image brings its root certificates up to date. The pinned base
  image's are from before Debian added the Sectigo root that pollen.com's
  certificate chains to, so pollen.com failed in Docker only ("unable to get local
  issuer certificate"), found by a station keeper. Rebuild the image to get it:
  `docker compose up -d --build` in `setup/docker` of a newer copy (git or zip);
  readings and settings stay in the volume.

**1.4.20** · Nov 17, 2026
- **Backups over FTP**: `[backup] path = ftp://user@server/folder`, with `[backup]
  user` and `password`, for a server that has no SFTP. Python's own `ftplib`, so
  nothing to install and no Docker rebuild. Encrypted (FTPS, AUTH TLS, the data
  connection too) when the server offers it, without checking its certificate
  (a NAS's is its own); plain FTP when it doesn't, and then "Copy now" and the
  record say "not encrypted". Tested against a real FTP server both ways (folders
  made, newest kept, a wrong password refused with the server's words); TLS
  session reuse, which vsftpd and FileZilla Server demand, is handled but untested\*.
  Asked for by a station keeper whose server has only FTP.

**1.4.19** · Nov 17, 2026
- The setup page says the hub is switched on to start with, and that a station
  with no hub unticks **"I have an AcuRite Access hub"** and saves. A station
  keeper with no hub couldn't find where to switch it off.

**1.4.18** · Nov 17, 2026
- The setup page has the minutes the hub or radio may stay quiet before you're told
  (`[alerts] receiver_quiet_minutes`, still 5 unless you change it), for a hub
  whose uploads have short gaps. Asked for by a station keeper. Both quiet-minutes
  boxes refuse anything that isn't a number.

**1.4.17** · Nov 17, 2026
- **Backups over SFTP**: `[backup] path = sftp://user@server/folder` (a port after
  the server name, `/~/folder` for a folder in the login's home) copies the weekly
  backup to another computer over SSH, using the system's own `sftp`. It logs in
  with a key in `~/.ssh` or the one `[backup] key_file` names, or with `[backup]
  password`\* (Linux and macOS; the password is handed over through `SSH_ASKPASS`,
  never on a command line). The server's key is learned the first time and must
  stay the same after. The Docker image now has `openssh-client`. Asked for by a
  station keeper who backs up to a share now.
- Tested with keys against a real OpenSSH server (folders made, newest kept, a wrong
  key refused with the server's reason); a password login is tested only against a
  stand-in `sftp`, and a refused one against a real server.

**1.4.16** · Nov 16, 2026
- **Installing again with a new hub port sets the port up**: the hub's network
  steps now run again whenever `--hub-network PORT` (or `--no-hub-network`) differs
  from the last time they ran. Before, a station installed without a hub and later
  re-installed with `--hub-network` skipped them as already done, and the hub got no
  network. Found moving the author's station to a new machine.
- The installer now says so after "All set" if the hub's port hasn't got 192.168.77.1
  or dnsmasq isn't running, instead of finishing quietly.

**1.4.15** · Nov 15, 2026
- **Air quality and pollen are kept, and charted over time**: with `[air] enabled =
  true` the station now stores Open-Meteo's hourly air quality (US AQI, PM2.5, PM10,
  ozone, nitrogen dioxide, dust, UV, haze) beside its own readings, and the first
  start backfills the last 92 days. Two new charts show it on every period: **Smoke
  and air quality** (AQI in its EPA bands, the worst hour dashed, and the particles;
  wildfire smoke reads as PM2.5 climbing while dust stays low) and **Ozone and
  haze**. Hourly model data, so Today and 24 hours have a point an hour. Tested on
  the author's station: 2,212 hours backfilled in 2.5 seconds.
- **A pollen calendar**: each day's pollen index as a coloured bar, and below it a
  lane per plant from the day it first turns up, coloured by family (trees green,
  grasses gold, weeds rust), so the season reads as a staircase: watch Year or All
  time to see trees give way to grasses and then weeds. pollen.com's last 30 days
  are backfilled as the index alone; the plants are named from the day you update
  on, since only the forecast names them. **\***
- The Air quality pane links to the charts (7 days, 30 days, pollen this year), and
  a sensor card can open them too: `link = air`, `ozone` or `pollen`.

**1.4.14** · Nov 11, 2026
- **A network profile found empty is put back**: every minute the station keeps a
  copy of each whole Wi-Fi and cable profile, readable only by root, and restores
  one a power cut left empty or broken (as two did to the author's Pi on Oct 23).
  Tested on the author's Pi: the hub's profile emptied by hand was back within a
  minute and the hub was heard again.

**1.4.13** · Nov 11, 2026
- **How far back reception counts is a setting**: `[station] reception_minutes`
  (60 unset, at least 5) for the "radio 98%" on each card; the hover says the span
  (Anthony's request).
- **A backlog is not a weak signal**: a receiver back from an outage sends what it
  missed in a burst, and the card took the burst's few seconds for the receiver's
  rhythm ("hub 7%" for an hour after). Checked against the author's hub after its
  three-hour outage: 100%.

**1.4.12** · Nov 11, 2026
- **Air quality**: with `[air] enabled = true`, an Air quality pane on the
  dashboard (`?panes=air`): the US AQI in its EPA colour, the pollutant behind it,
  PM2.5, PM10, ozone, UV, and the highest AQI today and tomorrow, from Open-Meteo
  (free, no key, worldwide). Running on the author's station.
- **Pollen**: today and tomorrow, with the plants behind it, from Google's Pollen
  API if `[air] google_api_key` is set, otherwise pollen.com for `[air]
  pollen_zip` (US). Both are private settings, kept in `secrets.env`. **\***
- **A receiver that goes quiet is told**: if the radio, the hub or the console
  hears nothing for 5 minutes (`[alerts] receiver_quiet_minutes`), one message
  says so, with a link to the status page, and one more when it's back, even
  while another receiver still hears the sensors. Born of a radio that was silent
  for two days while the hub carried on.
- **The checks run every minute**, from the boot loader, or from the station
  itself where it runs without one.
- **The radio gets itself going again**: when `rtl_433` keeps stopping, the
  station tries again, then resets the dongle, then unplugs and replugs it in
  software, then restarts itself, at most once an hour; see
  [UPDATES.md](UPDATES.md#when-the-radio-wont-start). The replug is installed by a
  new update step on a Pi or Debian (a root script and a one-line sudoers rule).
  Tested on the author's Pi 400 with its dongle.
- **The hub's network comes back**: on a station that is also the hub's network,
  `dnsmasq` is restarted whenever it stops (it could lose a race with the network
  port at boot and stay down, as it did for three hours). **\***
- **Lightning: one alert per storm**: a far strike after a close one no longer
  ends the lightning alert a minute later (the sensor sends only its latest
  strike's distance); the all-clear waits for `lightning_minutes` after the last
  close strike. Tested with a made-up storm, not yet a real one. **\***
- **Status page**: a receiver whose log has entries no longer says "last heard:
  never".

**Android app 2.2** · Nov 10, 2026
- **Its own icon**: a sun behind a cloud, in place of Android's plain default. On
  Android 8 and later it takes the shape your launcher gives icons. Checked on the
  Android 16 emulator.

**Android app 2.1** · Nov 10, 2026
- **Kiosk mode from the phone**: the app's page has a **Kiosk mode** switch. Give
  it the station's address and it becomes a full-screen wall display, asking
  Android to make it the home screen and to pin it; Back leaves it. No computer
  needed. `setup-phone.sh` still makes the same mode locked, with no way out.
  Tested on Android 14 and 16 emulators, not yet on a real phone. **\***
- **One build for GitHub and Google Play**: `build.sh` makes the `.apk` and the
  `.aab` Play takes from the same code, now targeting Android 16 (API 36), as
  Play requires. Tested on an Android 16 emulator. **\***
- **Says why it couldn't reach the station**: a certificate the phone doesn't
  trust, a certificate for another name, https at a port that speaks only http,
  nothing listening, or no such name, in the widget's settings and on the widget.
  Tested on the Android 16 emulator. **\***

**Android app 2.0** · Nov 10, 2026
- **The kiosk and a home-screen widget in one app** (`android/`, which was
  `kiosk/`). On an ordinary phone it's a widget: the temperature, feels-like,
  high and low, wind, the next hours and up to seven days, growing with its size,
  read from the station's own `current.js` and `forecast.js` with no account. On a
  phone `setup-phone.sh` sets up, it's the kiosk as before. It's
  `cc0ac-weather.apk` on the [app release](https://github.com/akienm/CC0AC-Weather/releases/tag/android-v2.0), and a version 1 kiosk takes it
  as an update and stays a kiosk. The widget is tested on a Pixel 8 Pro with the
  live station; the kiosk on the Android 14 emulator only. Not yet tested: the
  kiosk on a real phone, the smallest and widest widget sizes, °C, or the
  background refresh. **\***

**1.4.11** · Nov 10, 2026
- **Last strike says when**: the lightning card shows the time of the last
  strike before its distance, like `11/6/26 7:45 AM · 6 mi`, in the viewer's
  own time and date style (Anthony's request).
- **The wall-display app ready-built**: `weather-kiosk.apk` and `setup-phone.sh`
  are on the [kiosk release](https://github.com/akienm/CC0AC-Weather/releases/tag/kiosk-v1.0),
  so a phone can be set up without the Android SDK; see
  [the install section](README.md#on-android-the-weather-app-and-the-kiosk).

**1.4.10** · Nov 10, 2026
- **A USB radio from the setup page**: a new section, *A radio*, says whether an
  RTL-SDR dongle is plugged in (and whether the computer's TV driver has it),
  turns listening on, and picks the band: 433 MHz for AcuRite, 915 MHz for North
  American Ambient and Ecowitt (which also switches on rtl_433's own decoders),
  or 868 MHz. Asked on Reddit for the RTL-SDR Blog V3 on the card image.
- **The radio software comes with the install** on a Pi or Debian, the card image
  included; an older install gets it with its next update: rtl-433 and rtl-sdr,
  and a file that keeps the kernel's TV driver off the dongle. If the packages
  can't be installed, the station runs without them and the setup page says how. **\***
- The Docker image carries rtl-433, for a dongle passed in (`compose.yaml`). **\***

**1.4.9** · Nov 9, 2026
- **Rain bars fill their hour** (or day, or week): each bar now spans its whole
  bucket, with a thin seam between neighbours, instead of 90% of it with a gap.

**1.4.8** · Nov 9, 2026
- **Private values out of `config.ini`**: a setting can point into another file,
  `file:secrets.env#NAME`, instead of holding its value. What the setup page
  saves that is private (passwords, keys, station IDs, alert addresses, the
  location) goes into `secrets.env` beside `config.ini`, readable by you alone,
  so `config.ini` can be shown or sent with a problem report and carry nothing
  private. A setting that points at nothing says so in the log, naming the
  setting, never a value. Diagnostics still hides those values wherever they turn
  up, and the backup carries `secrets.env`. A config from before moves the next
  time the setup page saves it.

**1.4.7** · Nov 9, 2026
- **Each sensor's `disposition`** (setup page: Show, Hide, Record only, Ignore \*):
  `hide` records it and sends it to the networks but leaves it off every page;
  `record_only` records it and nothing else; `ignore` drops it, for a neighbor's
  sensor the hub hears. Hidden sensors are out of the cards, charts (the outdoor
  average too), summaries and reports. From yacko1975's
  [#6](https://github.com/akienm/CC0AC-Weather/pull/6).
- **Diagnostics on Windows and macOS** shows the boot loader's `station.log`, and
  in Docker says where the log is. From yacko1975's
  [#5](https://github.com/akienm/CC0AC-Weather/pull/5).

**1.4.6** · Nov 8, 2026
- **Update now \***: the setup page checks for a newer version when it opens and,
  if there is one, says 🟢 **Update available** with an **Update now** button. The
  boot loader installs it as it would on its weekly check, and goes back by itself
  if it doesn't work.
- **Notices about the station \***: it started (and on which version), it was
  stopped, or it started again after stopping without saying so; one sensor gone
  quiet while the rest report; a reading held back as impossible. `[alerts] notices`.
- **Reports by email are formatted** (HTML, with a table per sensor) \*, with the
  plain text inside too. `/report.html` shows the same.
- **`email_to` that isn't an address** (a note pasted after the `=`) is ignored
  with a warning in the log, so the reports fall back to the alerts address.
- **Setup page:** the hub says **Working: last heard N minutes ago** once it is
  sending, instead of "Not found yet" or the to-do for its server name; a saved
  mail or backup password shows as dots.

**1.4.5** · Nov 7, 2026
- **Rain bars** fill their hour on a wide screen. They were capped at 40 pixels, so on
  a 24-hour chart a bar covered only the first 20 minutes or so of its hour.

**1.4.4** · Nov 7, 2026
- **Charts:** Range takes a date and a time at each end, not just dates.
- **Lightning chart:** each strike at its time and distance, older ones fainter.
- **`[lightning] ignore_beyond_mi`**: strikes farther away are left out of the
  count, the chart, the reports and the alert, and still stored as heard.
- **Reports \***: a daily, weekly and monthly email of every sensor's lows,
  averages and highs, rain and lightning, beside the normals and earlier years
  (`[reports]`), and the same at `/report`. The page is tested on a copy of a
  real station's data; the email is tested only with made-up mail.
- A card can open the lightning chart (`link = lightning`).

**1.4.3** · Nov 6, 2026
- **Lightning** counts each step of the sensor's running total as one strike. 1.3.19
  read a rise of 256 as a single strike, a guess from one strike; a storm on Nov 6
  took one Atlas from 256 to 377 a strike at a time, so a rise of 256 now counts
  as 256.

**1.4.2** · Nov 4, 2026
- The **hub is on by default** everywhere, and an older station that records nothing
  gets it switched on.
- If **port 443** is busy or not allowed, the station says so in the log and tries again
  every minute. Before, the hub stopped listening for good.

**1.4.1** · Nov 4, 2026
- The **setup page switches the hub on**. Docker, Windows and macOS start with it off,
  and turning it on meant editing config.ini by hand.
- A hub sending by its **server name** gets its sensors listed on the setup page, and the
  log's "No source switched on" says how to switch one on.
- README: how to test the station before pointing the hub at it, and how to put it behind
  a reverse proxy.

**1.4.0** · Oct 31, 2026
- The code is a `cc0ac/` package in smaller files, fully annotated and `mypy`-clean.
- The Zambretti **outlook** stays on the dashboard after a restart.
- The **rain chart** no longer counts a wobble in the hub's daily total as new rain.

**1.3.20** · Oct 26, 2026: **Docker**\* images build from a Windows checkout too.

**1.3.19** · Oct 26, 2026
- A new station **waits for setup** instead of guessing.
- **Low batteries** warn: a sensor's, and the hub's own (which AcuRite's app never
  mentioned), on the dashboard, the status page and by alert.
- One lightning strike counts once.

**1.3.17–1.3.18** · Oct 24–25, 2026: **Names, icons and links** for each sensor, set in its own section of config.ini;
  a room card shows its icon beside the temperature.

**1.3.16** · Oct 24, 2026: New settings appear in a config.ini made before them.

**1.3.15** · Oct 24, 2026: **https** on the same port, with a free certificate and a free DuckDNS name kept
  pointed at your house.

**1.3.14** · Oct 24, 2026: **Degree days** and **evapotranspiration** on the Records card.

**1.3.13** · Oct 24, 2026
- **NOAA-style climate summaries** for a month or a year.
- Older readings brought in from **Cumulus**\*.

**1.3.12** · Oct 24, 2026: A **webhook**\* and **InfluxDB**\*.

**1.3.11** · Oct 24, 2026: Links to the station's own pages (setup, status, charts) on the dashboard, shown only inside your house.

**1.3.10** · Oct 24, 2026: Readings no weather could produce are **held back**, not recorded as weather.

**1.3.9** · Oct 24, 2026
- **Your units:** US, metric or UK, or any mix.
- **Calibration** for a sensor that reads a little off.

**1.3.8** · Oct 24, 2026
- A **status page**: every sensor's battery and signal, every receiver, the raw
  logs, uptime, disks and the last backup.
- A **diagnostics file** to attach when something reads wrong, with keys,
  addresses, names and location taken out.

**1.3.7** · Oct 24, 2026: A **lightning alert** when strikes come close.

**1.3.6** · Oct 24, 2026
- The station keeps **its own time zone**, wherever the computer thinks it is.
- **24 hours** on the charts; lightning strikes counted for today.

**1.3.4–1.3.5** · Oct 23, 2026: The hub's cable goes into **any wired port**, and the installer checks the way out before it takes one.

**1.3.2** · Oct 23, 2026: Each sensor's **channel, battery and reception** on its card.

**1.3.0** · Oct 21, 2026
- **Weather alerts** by phone (ntfy) for frost, heat and a falling barometer;
  by email\* too.
- **Records against the 1991-2020 normals.**
- An **outlook from your own barometer**, worked out with no internet.
- The dashboard **inside another page**, such as a home page or Home Assistant\*.
- **AI assistants** (MCP): ask "how cold did it get last night?" Claude Code
  connects directly; Claude Desktop through `mcp-remote`\*.
- Older readings brought in\* from **WeeWX, a CSV file or Weather Underground**.

**1.2.1** · Oct 21, 2026
- **Weather networks:** Windy\*, PWSweather\*, Weathercloud\* and CWOP\*.
- **Home Assistant** sets the sensors up for itself, checked end to end.

**1.2.0** · Oct 21, 2026
- **Installers:** a one-line installer for Linux\*, Mac\* and Windows\*, or
  Docker\*.
- **Updates** only if you say yes, each one tried and rolled back if it doesn't
  work\*.
- **Disk health** checked daily\*, and a **weekly backup** of the settings and every
  reading to a folder or a Windows share\*.
- **No station at all:** the National Weather Service or Open-Meteo as the only
  source\*.

**Oct 16, 2026** (before version numbers): **Other brands' consoles** uploading to it: Ambient Weather, Ecowitt, Fine Offset and anything in Wunderground format\*; their sensors by radio too: the 5-in-1, Iris and 200-odd other models, from recordings only\*.

**Oct 15, 2026**: **Wall displays:** an old Android phone turned into a locked-down weather kiosk\*.

**Oct 14, 2026**: The **order of the rows** on each card, set in config.

**Oct 12, 2026**
- The **setup page**, and **phone alerts** (ntfy) when readings stop.
- A **ready-made Raspberry Pi card**\*.

**Oct 9, 2026**
- An **RTL-SDR radio dongle** hearing the sensors itself, no hub needed: AcuRite
  Atlas and towers on real gear.
- **MQTT and Home Assistant.**
- **Settings in the browser**, checked before they're saved.
- Daily summaries.

**Oct 8, 2026**
- The Access hub **plugged straight into the Pi**, its settings untouched.
- Every reading kept for good, in files you own: **SQLite** and CSV, with each
  sensor's raw uploads and radio lines kept beside them.
- **Charts** of every reading: today, a week, a month, a year, all time or any
  range of dates. A room's card opens its own line.
- **Your own look:** one `theme.css` for the colors and font, a folder for pages of
  your own, buttons for radar maps or webcams, your station's name on every page.

**Oct 5, 2026**
- The **forecast**: hourly and 7-day, and alerts, from the National Weather Service.
- **Sun and moon**, worked out in the page.

**Oct 4, 2026**: the start
- An AcuRite **Access** hub pointed at it, and the smartHUB\*: each reading recorded, then passed on unchanged, so the AcuRite app
  and Weather Underground carry on.
- A **dashboard** in any browser, phone included.
