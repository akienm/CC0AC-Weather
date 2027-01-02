# What's new since you last heard from us

Covers everything from **1.5.3 (Nov 21, 2026) through 1.8.41 (Jan 1, 2027)**: over 80
releases in six weeks. Newest first, grouped by month. For the full list of what
CC0AC-Weather does, see [What it does, alpha order](README.md#what-it-does)
in the README. Every release, with the details, is in the
[changelog](CHANGELOG.md).

A **\*** marks something built but not yet tested on real hardware of that kind.
We'd love to hear from you if you have that kind of hardware.

---

## January 2027

### Fixed: a good update rolled back on a station with only online sensors *(1.8.41)*

- If the only sensor was an online one, the first reading after an update could be counted as
  too early, and the update was undone for no reason.

### A failed update puts your settings back too *(1.8.40)*

- When a new version doesn't pass its health check, the station already went back to the
  version before. Now it also puts back the settings as they were, in case the new version
  had changed them. What it changed is kept, so you can look at it on **Earlier settings and
  versions**.

### Load an earlier version from a page *(1.8.39)*

- **Earlier settings and versions** now lists the station's earlier releases too. Pick one
  and **Load this version**: the station switches to it and checks it's healthy, going back
  by itself if not. Automatic updates then wait until you press **Update now**, so it stays
  on the version you chose. Only versions that can read today's settings are listed.

### Load earlier settings from a page *(1.8.38)*

- **Earlier settings and versions** (linked from the status and setup pages) lists each
  settings file with its earlier copies. Pick one to see what it would change, then make it
  the active one. The one it replaces is kept too, so you can always come back. Passwords
  and keys are never shown, only whether they differ.

### Earlier settings are kept *(1.8.37)*

- **Every save keeps what it replaced.** The settings files a save changes are first copied
  into the `archive` folder, named by the time, so you can find what you had last week and
  put it back. A month is kept; the setup page says how long.

### One place for each setting *(1.8.36)*

- **What the dashboard shows is set in the editor.** The setup page's "What the dashboard
  shows" now links to the dashboard's panes, the Outdoor chart's lines and the Outdoor card
  in the editor, instead of setting them itself. Your choices stay as they are.
- **A setting on the setup page reaches the station even after you've saved it on the
  Things page.** Before, once the Things page had saved the hub (or an upload), switching it
  off on the setup page did nothing.

### From a new source to your dashboard *(1.8.35)*

- **Links the whole way:** the editor's wiring map leads from a source to its card on the
  Things page, and the card leads to its values in the editor, ready to drag onto a page.
- **Any value a source brings in can go on a page,** even when the service names it oddly.

### Add your own sources from the Things page *(1.8.34)*

- **New source:** on the Things page, under *Source plugins*, fill in a name and a web
  address (plus how often, and a key if the service needs one) and save. Its answers show
  up as `database.<name>.*`, ready to put on a page.
- **Each of your sources is a card** you can change, or take away with *Remove*. A name
  you've used once is never given to anything else, so old history never gets mixed up.

### Your own sources can carry a key *(1.8.33)*

- **A source you add by address** (`[source.river]` with a `url`) now runs the same way as
  the built-in feeds: it's a source plugin, each answer comes with a note of where it came
  from and whether it worked, and a failed try keeps the last good answer on your pages.
- **If the service wants a key**, put `key = ...` in `river.source_plugin.creds` and write
  `{key}` where it goes in the address. The key is never shown, logged or put in a file a
  page can read.
- Next: adding and removing these sources from the `/things` page, no file editing needed.

### Today's high and low on any sensor outdoors *(1.8.32)*

Asked for in [issue #14](https://github.com/akienm/CC0AC-Weather/issues/14).

- **A sensor you've marked as outdoors** on the setup page (a Tower hung outside, say) now
  gets today's high and low, and its records on the Records pane, like the station's own
  outdoor sensor. To show the high and low beside its temperature, switch on `high_low` for
  `card_temperature` in the editor. It's off to start with.
- **The Maps pane no longer jumps** when you pick a map you haven't opened yet. It keeps its
  height while the new picture loads.

### A failed backup you can try again *(1.8.30, 1.8.31)*

- **A Try now button** on a failed backup's advisory. Once the folder or share is back, press
  it and the station backs up straight away.
- **A failed backup is tried again every day**, not just at the next weekly backup.
- **Taking the backup settings away clears the advisory** ([issue #15](https://github.com/akienm/CC0AC-Weather/issues/15)).

### Setup saves again with an internet sensor *(1.8.31)*

Reported in [issue #16](https://github.com/akienm/CC0AC-Weather/issues/16): since 1.8.23 the
setup page refused to save on a station with a Weather Service or Open-Meteo sensor, and
those sensors showed twice on the Now page. Both are fixed.

## The last days of December 2026

### Maps, and today's high and low *(1.8.3, Dec 30)*

Both were asked for in [issue #14](https://github.com/akienm/CC0AC-Weather/issues/14).

- **A Maps pane on the dashboard.** In the US it has a tab each for the Weather
  Service's radar loop from the radar nearest you, the GOES satellite picture, the
  12 to 48 hour forecast maps and the national forecast charts for the next three
  days. They come from NOAA, and your browser fetches them straight from there. Tap
  one to open it at its source. Outside the US, add your own pictures under `[maps]`;
  the settings file shows how.
  *To do:* if you chose your own panes, put **Maps** back on the dashboard in the editor.
- **Today's high and low beside the outdoor temperature,** small, with ▲ and ▼. It's
  off until you turn it on: the Outdoor card's `high_low` in the editor.

### The editor: change the dashboard in your browser *(1.8.7–1.8.10, 1.8.22)*

A new page on the station, `/editor`, linked from the dashboard's footer. It only
works from your own network.

- **Look:** every value the station keeps, with what it reads now and where it's
  shown, and every page as a tree of its parts with a live preview.
- **Change:** pick a card and change its title, its rows, or whether it shows the
  day's high and low. The preview follows as you type. ↺ puts a setting back the
  way it came.
- **Drag:** drag a value into a card and it becomes a row there, made like its
  neighbours. Drag rows to move them, or take them out. The phone widget's lines
  work the same way.
- **Make your own:** *New pane* puts a pane of your own on the dashboard, and *New
  card* adds a card to it. Drag the dashboard's panes into the order you want.
- **See the wiring:** which sources feed which values, and which pages show them.

Your changes are kept in your own settings, so an update never overwrites them.

### Settings for each service, in one place *(1.8.17)*

A second new page, `/things`, has a card for every way readings come in (the hub,
the radio, a console, the Weather Service and the other lookups) and every place
they go (Weather Underground, Windy, PWSweather, Weathercloud, CWOP, MQTT, a
webhook, InfluxDB, AcuRite). Each card has that service's settings. Passwords and
keys are kept in a file of their own, and once set they're never shown back.

### Sending to AcuRite is now your choice *(1.8.14)*

The station now answers your hub itself, straight away, and sends the hub's
readings on to AcuRite only if you want it to. A station that already sent them
keeps doing so, and a new one starts with it off.

If AcuRite also uploads your hub to Weather Underground while the station uploads
there too, every reading would arrive twice. So the Status page asks which of the
two should do it. Until you answer, the station leaves that job to AcuRite.

### Uploads that don't get refused *(1.8.12, 1.8.15)*

Windy had been refusing some uploads for coming too soon: 23 of its 24 refusals in
one week came right after the station restarted. Every upload now remembers when it
last sent, even across a restart. When a service says "wait", the station waits as
long as it asks. The downloads (forecast, air, pollen, earthquakes) do the same.

### One reading, however many ways it arrives *(1.8.11, 1.8.21)*

If you have both a hub and a radio dongle, they hear the same broadcast from your
sensors. The station now keeps one reading, with a note from each of them (a
*saddlebag*): the hub's post exactly as it came, and the radio's signal strength.
The reception figures on the cards are counted from those notes.

### Under the hood: one way of working, one set of names *(1.8.5–1.8.28)*

None of this changes what you see. It's what makes the editor possible, and it
makes new kinds of weather sources much easier to add.

- **Everything is a source.** A sensor in your yard is one, and so are the forecast,
  the earthquake feed and the air quality: each of those senses what another model
  or network worked out. What carries a source in (the hub, the radio, a lookup on
  the web) is a *source plugin*. The uploads are *output plugins*.
- **The pages read only from the database.** No page reaches past it to a sensor or
  a service, so any page can show anything the station keeps.
- **Every name is in one dictionary,** [NAMES.md](NAMES.md), checked by the tests. We
  tidied the names up once, at the end: the settings are now in `wrangler.ini`,
  `source_plugin.ini`, `output_plugin.ini`, `source.ini`, `process.ini`,
  `database.ini` and `display.ini`. Your old settings moved across by themselves,
  and every old name still works.
- *If you send readings to Grafana through the webhook or InfluxDB:* the hub's
  readings are now labelled `acurite_access`, so a panel split by source starts a
  new line *(1.8.23)*.

### Fixes

- **A station started by hand on a Linux desktop** now restarts after you save
  settings, instead of stopping *(1.8.28)*.

## Earlier in December 2026

### A new foundation: 1.8 *(Dec 28)*

This is the biggest change since the start. It doesn't look different, and that
was the point: every pane was checked screenshot for screenshot against 1.7.
Underneath, it is now a different machine:

- **Every value has a name.** `atlas.temperature`, `forecast.hourly`,
  `quakes.week.count`: each source writes these names and each page reads them. A
  new source or a new screen plugs into the same names. Nothing has to be wired up
  by hand.
- **The pages are templates.** The dashboard, the status page, the charts page's
  layout and the phone widget are built from small template files in `display/`.
  To change how a pane looks, put a file with the same name in your own pages
  folder. Updates won't touch your copy.
- **The browser and the station draw with the same code.** The station builds its
  pages with the same JavaScript (`render.js`) the browser runs, through
  [qjs](https://github.com/quickjs-ng/quickjs) (QuickJS-ng, MIT, about 1 MB, ships
  with the release). The station, your phone, a kiosk and a published copy all
  show the same page.
- **Settings in four files by kind:** `station.ini`, `source.ini`, `process.ini`
  and `display.ini`. Your old `config.ini` moves across by itself on the first
  start, and the old file is kept beside the new ones.
- **The page updates only what changed.** A new reading changes just that number,
  without redrawing the page. The hourly strip keeps its scroll position and an
  open day stays open.
- **Kiosks pick up updates by themselves.** A page left open reloads once when the
  station updates or you edit a template.
- **Times in the station's own clock**, so a visitor in Sydney sees your times. The
  clock can be **12- or 24-hour**.
- **The phone widget's lines come from the station**, in your units and clock
  (Android apps 3.3).

*If you'd rather not run qjs:* turn off automatic updates and stay on 1.7. It
keeps working, but it won't get further updates.

### New things to look at

- **Earthquakes near you** *(1.7.37)*, from USGS. This is a record of what already
  happened, never a warning.
  - **On the dashboard:** a line at the top when one was likely felt at your house,
    and a map and list of the last 7 days.
  - **On the charts:** every quake by time and magnitude, with 10 years filled in
    the first time it runs.
  - **On the setup page:** you choose how far away to look and the smallest
    magnitude to keep.
- **Sun angles for each solstice and equinox** *(1.7.34)*: where the sun rises on
  your compass, how high it stands at noon, and where true south is. It's for
  lining up a window, a wall or a solar panel. The magnetic correction is NOAA's
  World Magnetic Model, and it matches all 100 of NOAA's test values.
- **A year of daylight** *(1.7.18)*: a curve of day length from January to
  December, with the solstices and equinoxes marked and "6 s less daylight than
  yesterday".
- **Snow, when the rain gauge can't tell you** *(1.7.19)*. An unheated gauge misses
  snow, so on snowy days the outdoor card adds two numbers: the Weather Service's
  snowfall estimate for your spot, and the water the nearest airport measured.
- **Add what you measured yourself** *(1.7.19)*: new snow, snow on the ground, your
  own rain gauge, or hail size. Each shows on the card marked as yours, and is kept
  with your readings. After a winter of them you'll know which outside guess to
  trust where you live.
- **The forecast learns your yard** *(1.6.0, Dec 11)*. The station keeps every
  Weather Service forecast and checks it against what actually happened here.
  - **Corrected numbers:** the 7-day highs and lows come out adjusted by how far
    the forecast usually misses at your house.
  - **Rain odds:** it says how often it really rained here after a given chance of
    rain.
  - **Compared with yesterday:** "5° cooler", or "as yesterday".
- **Richer forecast days** *(1.8.1)*: an opened day shows its date, sky, high or
  low, and wind in your units.

### Your dashboard, your way

- **Choose what the dashboard shows, and in what order** *(1.7.39)*. For example,
  put your own sensors above the forecast, or leave a pane off.
- **Pick the lines on the temperature chart** *(1.7.39)*, and give a sensor that
  hangs outdoors its own line *(1.7.38)*.
- **Advisories fold into one line each** *(1.7.20)*. "⚠️ Weather advisories (Wind,
  Cold ×2)" opens to the details. "🛠️ System advisories" explains how to fix each
  problem: change batteries (lithium for outdoors), replace a failing disk, or move
  a hub that hears a sensor badly.
- **Every alert says when** *(1.7.23)*: when it started, or when it runs from and
  until.
- **The dashboard's buttons are set up on the setup page** *(1.7.15–16)*. Each
  opens in its own window, and they fill themselves in for your location (Weather
  Service, weather.com, Weather Underground, Windy).

### Faster, and ready for more visitors

- **The charts are dramatically faster** *(1.7.27)*. The station keeps a summary of
  each half-hour, so on a laptop a Year chart went from 15 s to 0.3 s. On a small
  computer with five years of readings it used to take over a minute.
- **Each chart is worked out once and shared** *(1.7.28)*. Twenty people opening
  the Year chart cost the station one working-out, not twenty. The status page
  shows how often each chart is asked for.
- **Publish to your own web server** *(1.7.22)* over FTP, SFTP, a share or a
  folder, so people can see your weather from anywhere with no port forwarding. It
  sends only what changed.

### Android: two apps

- **CC0AC Weather** *(apps 3.0–3.3)*: the dashboard as an app on your phone, plus a
  home-screen widget. Tapping the widget opens the app.
- **CC0AC Kiosk**: turns an old phone into a wall display. It starts by itself when
  the phone is switched on.
  - **The hidden menu:** five quick taps in the top-left corner open it. From there
    you can leave the kiosk, or start over to repurpose the phone.
  - **Sleep or stay lit:** keep the screen on all the time (the living room, read
    from across the room), or let it go dark when idle (the bedroom).
- **On an Android phone the dashboard offers the apps** itself: one is for this
  phone, the other for a wall display. Both are free to sideload from the
  [releases page](https://github.com/akienm/CC0AC-Weather/releases).

### Easier to install, and to set up

- **Windows, grandma-grade** *(1.7.2 onward)*. Download a zip, double-click
  `install.bat`, and you're done.
  - **It does the rest itself:** installs Python if it's missing, asks once about
    the firewall, starts when you sign in, and opens the setup page.
  - **No administrator needed** *(1.8.1–1.8.2)*.
  - **Fixed along the way,** thanks to people who reported them: certificate
    errors, a console window popping up, the task stopping on battery, and update
    snags.
- **The setup page finds your hub and points it at the computer** *(1.7.2)*, with
  no router setup and no cable. "Your hub is talking to us." **Undo** sends it back
  to AcuRite.
- **The setup page finds where you are** *(1.7.11)*. Type a ZIP code or an address,
  and it fills in your latitude, longitude, elevation and time zone.
- **The radio software installs from one button** on a Pi or Debian *(1.7.6)*.
- **More than one hub, or more than one radio dongle** *(1.7.0)* \*.
- **Mac:** it runs on the Python that comes with macOS *(1.7.33)*. The fix came
  from a station keeper.
- **A proper uninstall** *(1.7.29)*. It sends your hub back to AcuRite first, so
  the AcuRite app keeps working. Your readings stay unless you ask for them to go.
  On Windows it is \*.
- **Rain gauges on their own** (the AcuRite 00899) now count *(1.7.35)*. An Access
  hub's own barometer reaches the pressure chart *(1.7.36)*.

### And a tip jar

- *(1.6.4)* A link at the bottom of the dashboard to
  [ko-fi.com/akien](https://ko-fi.com/akien). It never asks.

---

## Late November 2026

- **The Kindle screen rejoins Wi-Fi after a drop** \*, has a **Try now** button,
  and shows the forecast corrected for your yard.
- **Rain this year on the Records card**, beside the normal for the same days.
- **A Weather Underground history import** waits out WU's rate limit instead of
  stopping, so you can bring in years of old readings.
- **A dashboard banner has a ✕**, and the "hub hasn't heard any sensor" alert no
  longer goes off when a batch is a few seconds late.

---

**How it's built:** Akien writes the requirements, does the hardware and tests
it. Claude Code (AI) writes the code. Most of what's above began as a question or
a bug report from someone running it. Bug reports, "does it work with my
station?" reports and pull requests are all welcome on
[GitHub](https://github.com/akienm/CC0AC-Weather/issues).
