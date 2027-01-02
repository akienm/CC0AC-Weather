# Using it

*Day to day: the dashboard, the charts, the editor, settings, and making it yours. Part of the [CC0AC-Weather](../README.md) guide.*

## The dashboard

`http://THIS_BOX:12345/` (port set by `[web] port`; several comma-separated
ports allowed). To share it, forward that port on your router. Visitors from
outside your network get the dashboard and the charts and nothing else (see
[Settings in the browser](#settings-in-the-browser)). The
`[buttons]` section puts a row of buttons at the bottom, each opening its page in a
browser window of its own, where logging in to the site works as usual; pressing it
again reuses that window: `buttonN = Label | URL`, and `| Target=name` to name the
window (`Target=_blank`: a new tab every time). Blank buttons are not shown, and with
none set there is no row. Once the setup page knows where the station is, it fills
them in for that spot: the Weather Service (in the US), weather.com, Weather
Underground and Windy. They follow the location until you change one by hand.
The setup page's last step lists them to change, add, remove and reorder.

**The pictures are emoji.** Every icon on the dashboard (sky, moon phase, wind,
the buttons) is an emoji character, not an image, so it looks like whatever
your phone, tablet or computer draws for that emoji. The same page looks a bit
different on an iPhone, an Android phone and Windows, and a very old device may
show an empty box where its fonts have no such emoji.

Set `[station] latitude` and `longitude` (and optionally `elevation_ft`) and a
Sun & moon card appears: sunrise, sunset, daylight and the moon phase, computed
in the page with no outside service. The outdoor card shows everything the
Atlas sends (feels-like, dew point, wind with direction arrow, gusts, rain, UV
with its level, light, lightning) plus the 3-hour pressure trend. Lightning
is the strikes since midnight, counted from the sensor's running total and the
time of its last strike. Each step of the total is one strike.

In the US, set `[forecast] enabled = true` (with `[station]` latitude and
longitude) and the program also fetches from the National Weather Service
(api.weather.gov, free, no key): an hourly strip for the next 24 hours (48 on
request) with sky, temperature, rain chance and wind; a 7-day list (tap a day
for the full forecast); visibility and cloud layers from the nearest airport on
the Sun & moon card; and a banner while any alert is active. Forecasts refresh
hourly, the airport every 20 minutes, alerts every 10. A failed fetch keeps
the last good copy and says so on the page.

## How the forecast has done here

With the Weather Service forecast on, the station keeps the forecast's numbers
for each of the next 7 days, every time a new one is issued: high, low, rain
chance and amount, wind, gusts, and cloud cover by day and by night (percent of
sky, as the Weather Service's own grid gives it). It keeps the nearest airport's
cloud cover beside them, the thickest layer as a percent (few 19, scattered 44,
broken 75, overcast 100). Airport sensors see cloud only below 12,000 feet. All
of it goes in `weather.db` (`forecast_days`, `sky_obs`); the words of the
forecast are not kept. A number is kept only if its stretch of time hadn't begun
when the forecast was issued, so the forecast is never credited with what had
already happened.

Each finished day is then set against what the station measured, and the
7-day list uses what it learns:

- **The highs and lows are corrected** by how far the forecast has missed here,
  for each day ahead: `58° / 27° (NWS 56°/31°)`. The days just gone count most,
  halving each week, and the same weeks in other years count too. A new station
  has nothing to go on and shows the forecast as it is; a correction grows as the
  days do, and never passes 8°. Worked out only when a new forecast arrives.
- **Today says how it compares with yesterday**: `5° cooler than yesterday`, or
  `about the same as yesterday` within 2°F. Forecast against forecast, so a cold
  morning doesn't decide it.
- **A day's detail says how often it has rained here after that chance**, once
  there are 5 days to go on: `after a 20–40% chance, it rained on 1 of 6 days`.

The station's outdoor sensor with a wind reading is the one compared. To choose
another, set `[forecast] compare_sensor` to its id.

## Charts

`📈 Charts` on the dashboard opens `charts.html`: every reading from
`weather.db` on one page — outdoor temperature (with dew point, feels-like and
the low–high band), wind speed, gusts and direction, pressure, rain, UV and
light, lightning, and temperature and humidity for every room. One row of buttons sets the
period for all of them: Today, 24 hours (this time yesterday to now), Week,
Month, Year, All time, or a Range: a date and time to a date and time, so a
single storm can fill the chart. Today starts at the station's
midnight: set `[station] timezone` (the setup page fills it in) when the
computer's clock isn't the station's, as in Docker, whose clock is UTC.
The period sits in the address (`charts.html#week`), so a view can be
bookmarked; a range reads `charts.html#range:2026-11-06T14:00/2026-11-06T18:30`.
Rain also shows totals for today, this week, month and year, and
since recording began.

With a lightning sensor there is a **lightning** chart: one dot for each time
the sensor heard strikes, at its time and distance. The older a dot, the fainter
it is, and a bigger dot is several strikes. A sensor sends only the distance of
its last strike, so strikes heard between two readings share one dot and one
distance. Strikes farther than `[lightning] ignore_beyond_mi` are left out (see
[Weather alerts](#weather-alerts)).

The page asks `/history.json?period=week` (or `?from=YYYY-MM-DD&to=YYYY-MM-DD`,
each a date or a date and time, `YYYY-MM-DDTHH:MM`)
and the server averages the readings into a few hundred points for whatever
the period is: 5-minute averages for a day, daily ones across years. The charts
use [uPlot](https://github.com/leeoniya/uPlot), loaded from jsDelivr.

## Records and normals

A Records card on the dashboard sets today against normal: the high and low
beside the 1991-2020 normals for the date, and the month's and the year's rain so
far beside the normal month-to-date and year-to-date. A station whose records
begin partway through the year says "since" the day they begin, and its year's
rain is set against the normal for those same days, so a station new in October
isn't shown as dry. Readings brought in with `--import` fill the year out. Below that come the station's records for this month,
this year and all time: hottest, coldest, highest gust, wettest day and the
pressure range, each with its date. Records count from the station's first
reading here, or from older readings brought in with `--import` (see
[Bringing in older readings](setting-up.md#bringing-in-older-readings)), and the card says
since when.

The normals need `[station] latitude` and `longitude`. In the US they are
NOAA's official 1991-2020 daily normals from the nearest weather station within
35 miles that has them (the card names it). Elsewhere, or with no such
station, they are averages of Open-Meteo's history for the exact spot over the
same 30 years. They are fetched once, kept in `normals.json` and refreshed
twice a year; `[climate] normals = false` keeps records only and fetches
nothing. Everything is rewritten hourly to `climate.json` and `climate.js`.

The same card counts **degree days** and **evapotranspiration**, both worked
out from each day's high and low, so no extra sensor is needed:

- Heating degree days measure how far a day's middle temperature (halfway
  between its high and low) is below `[climate] heating_base_f`, and cooling
  degree days how far it is above `cooling_base_f`. Both bases are 65°F unless
  you change them. The card shows this month and the season so far, and leaves off a season with none yet. The
  heating season runs from July 1 and the cooling season from January 1, as the
  Weather Service counts them; south of the equator the two swap. Heating
  degree days track the heating bill, and cooling degree days the air
  conditioning. The NOAA summaries count them the same way.
- **ET0** (reference evapotranspiration) is how much water a well-watered lawn
  gives up in a day, the usual guide to how much to water. Rain minus ET0 is
  roughly what the garden is short. It is worked out from the temperatures and
  `[station] latitude` by Hargreaves and Samani's formula (FAO Irrigation Paper
  56, equation 52). That formula is a little rougher than the full
  Penman-Monteith, which needs sunshine readings the sensors don't take well.
  The card shows it in your rain units, for today so far and this month. With
  no latitude it is left off.

*Status: measured 2026-10-24. The sun's energy matches FAO-56's worked example
8, and a day's ET0 matches equation 52 worked by hand. On one station over 20
October days, it came to 2.30 in against 3.21 in from Open-Meteo's
Penman-Monteith ET0 for the same spot. The full Penman-Monteith, worked from
the station's own humidity and wind, gave 2.28 in, so the formula is not the
gap. The likely causes are the yard's lighter wind (1-4 mph most days) and the
model's own sunshine. Read it as this yard's figure, a little below an open
field's. Not yet compared with an agricultural weather station's published ET0.*

## Barometer outlook

The outdoor card has an **Outlook** row: a short forecast such as "Fine,
becoming less settled" worked out on the spot, with no internet, from the
barometer, its 3-hour trend, the wind direction and the season. This is the
Zambretti forecaster, a dial for barometers from the 1910s. It is roughly
right three times in four for the next 12 hours, and it is often less right
than a real forecast. It appears once there are 3 hours of pressure readings,
and south of the equator it reverses the wind and the seasons.

## Choosing what the dashboard shows

The **editor** (`/editor`) sets everything a page shows; the setup page's
**What the dashboard shows** links straight to each of these. Pick the
dashboard (`/editor#unit=page_dashboard`) and drag its panes into order, take
one off, or make your own. Your own sensors can come first, above the
forecast. Warnings and advisories always stay at the top. Pick the **Outdoor
temperature** chart (`/editor#unit=chart_outdoor`) for the lines it draws:
Dew point off, for example, leaves the temperature more room. Today's high
and low beside the outdoor temperature is the Outdoor card's `high_low`
(`/editor#unit=card_outdoor`). A line left off
still shows in the chart's legend, struck through; click its name there to
see it until the page reloads. Any line on any chart can be hidden that way.

In display.ini it is the `[display.layout]` section (shown here by its short name):

```ini
[layout]
dashboard = rooms, outdoor, hourly, daily, sky, climate, air, quakes
outdoor_chart = temp, low, high, feels_like, sensors
```

Unset, the dashboard and the chart show everything, in the usual order. The
[editor](#the-editor-change-the-pages-in-your-browser) writes the same setting, and
can also put panes of your own on the dashboard.

## The editor: change the pages in your browser

Open `http://THIS_BOX:12345/editor`, or follow **Editor** in the dashboard's footer
or on the status page. Like the setup page, it answers only your own network, and
it's never published.

The left column lists **every value the station keeps**, under the names the pages
read them by (`database.atlas.temperature`), with what each reads now. The middle
shows **every page as a tree of its parts**: the dashboard's panes, the cards in a
pane, the rows in a card, the phone widget's lines. Pick a value to see everything
that shows it; pick a part to see its settings, what it reads, and a live preview
of the page it's on.

- **Change a part.** Its title, the rows a card has, whether the outdoor card shows
  the day's high and low, what a line of the widget says. The preview follows as you
  type, and a mistake in a template is pointed out before you save. ↺ puts a setting
  back the way it came.
- **Drag a value into place.** Drop a value into a card (or onto the row it should
  come before) and it becomes a row there, made like the rows around it: a label,
  the value, a format guessed from the name. You can change any of those after.
  Drag rows to move them, or take them out. The widget works the same way. If
  dragging isn't handy, every part also has a list with ↑ ↓ × and a box to type a
  name into.
- **Put the dashboard's panes in order.** Pick the dashboard and its panes are the
  parts to move, take off or put back.
- **Make your own pane.** With the dashboard picked, *New pane* and a title (say
  "Garden") puts a pane of your own on it. Pick that pane and *New card* adds a
  card; drag values into the card to give it rows. A pane you take off waits in
  **Not shown anywhere**, to put back; *Delete it* removes one you made, with
  everything in it.
- **See the wiring.** **Wiring** draws every source on the left, the groups of
  values in the middle and every page on the right, with an arrow wherever one
  feeds the next. Pick a box to light up everything it feeds, or everything it
  comes from. Sources that are off are dashed.

**Save** keeps every change at once, in display.ini, and the station restarts
(about ten seconds). It refuses a change that would break a page, a row left
pointing at a part that's gone for example, and nothing is saved. The pages only
ever read values the station keeps, never a sensor or a service directly, so
anything in the left column can go on any page ([SPEC.md](../SPEC.md#310-the-editor-187-on)
has the design).

## Putting the dashboard in another page

`weather.html?embed` is the dashboard without the button pane and the charts
link, made to sit in an `<iframe>` on another page: a home page, a Home
Assistant dashboard (its Webpage card), a family wiki. Add `&panes=` to show
only some cards, in the order listed, from `outdoor`, `hourly`, `daily`, `sky`,
`rooms`, `climate`, `air` and `quakes`. It overrides the station's own
[dashboard layout](#choosing-what-the-dashboard-shows) for that one page:

```html
<iframe src="http://THIS_BOX:12345/weather.html?embed&panes=outdoor,climate"
        width="420" height="640" style="border:0"></iframe>
```

A page on the internet can frame it only through your router's port forward
(see [The dashboard](#the-dashboard)), and then anyone can see what the
dashboard shows, room temperatures included; `panes=` hides cards, it does not
keep their readings private.

## Publishing to a web server

The station can publish itself: compose the dashboard, the charts or both as
plain files every so often and send them to a web server you already have (a
hosting account, a NAS's web folder), so anyone can see them there without a
port forward to this computer. Setup's step 8, **Publish to a web server**:

- **Compose the pages on a timer**: off by default, and off means it never happens.
- **Which pages**: the dashboard, the charts, or both.
- **Every this many seconds**: 60 by default, 10 at the least.
- **Send them to**: a folder a web server serves, a Windows share,
  `sftp://me@example.com/public_html/weather` or
  `ftp://me@example.com/public_html/weather`, with a user and password as the
  backup's. Blank means the pages are composed into `published` in the
  station's data folder and never sent anywhere. **Send now** tries it once.

Only what the station already shows from outside goes: the pages, their data
files, and for the charts one `history-<period>.json` per period button. After
the first sending only the files that changed go, all in one login, **Send now**
and a restart included; everything goes again once a day, so a file lost at the
far end comes back. Each sending shows on the Status page under Sent to. The
dashboard's data is a few small files, so every minute or less is fine. **The
charts are the heavy part**, read from the readings database, so they take the
answers the station keeps for its own visitors: each period
button's is worked out at most once every 5 minutes, which on a small computer
with five years of readings takes under a second per period (since 1.7.27), so
a chart file changes, and is sent, at most every 5 minutes whatever the interval
says. The service log says so if a composition takes longer than the interval. A published copy of the charts has no
Range button, since a plain web server can't answer its questions, and it has
none of the pages that answer only on your own network (Status, Setup and the
rest). If sending fails three times running, the dashboard's 🛠️ System
advisories say so (on the page only, not by email). The published dashboard's
ages ("3 min ago") turn red only once they are older than the interval as well,
since the copy is that old by design.

In process.ini it is `[process.publish]`: `regen`, `pages`, `every`, `path`, `user`,
`password`, `key_file`.

## Settings in the browser

`http://THIS_BOX:12345/config.cgi` shows all the settings in one large pane, with
Save and Revert. Save checks the text still reads as an ini file (a missing
section header, a repeated section or option, a heading that isn't under one of
the roots in [Where your settings live](#where-your-settings-live), or a broken `%(name)s` is refused
with the line it's on), puts each section back in its file, keeps each file it
changes as it was in the `archive` folder (see [Earlier settings](#earlier-settings)), and restarts the service, so a change takes effect at once.
Revert throws away edits you haven't saved.

The page answers only addresses on your own network and the box itself; there
is **no password yet**, so anyone on your network can open it, and it shows
every password in the file. From outside (through the router's port forward)
it, like everything but the dashboard and the charts, is a 404. Outside
visitors get `/`, `weather.html`, `charts.html`, `theme.css` and the data those
pages load (`current.js`, `forecast.js`, `/history.json`); your own pages,
`/current.json`, `/summaries.json` and `history.csv` are for your network only.
Use the box's own address (`http://10.0.0.x:12345/`), not your outside name: a
router that loops your outside name back to you makes you look like a visitor.


## Earlier settings

Every save (the setup page, this page, `/things`, the editor) first copies each
settings file it changes into the `archive` folder beside them, named by the time
it was saved over, for example `archive/2027-01-01_20-05-14.wrangler.ini`. So the
copies sort by date: what you changed last week sits together. To go back, open
**Earlier settings and versions** (`/earlier`, linked from the status and setup
pages), pick the file and the copy, look at **What it changes**, then **Make this
the active one**. The file you had is kept in `archive/` the same way, so you can
come back to it. Passwords and keys are never shown there, only whether they
differ. A month of copies is kept; the setup page's step 7 says how
many days (0 keeps none). The weekly backup carries them too.

The same page loads an **earlier version** of the station. Pick it under
**Version** and **Load this version**: the boot loader fetches it, restarts the
station on it and checks it's healthy, going back by itself if it isn't. Automatic
updates then wait at that version (the setup page says "Held at …") until you press
**Update now**, which goes to the newest. Only versions that read today's settings
are listed, so nothing older than 1.8.24, and only a station the boot loader runs
can change version.

## Where your settings live

The settings are files in the station's folder (`~/.cc0ac-weather/`, or wherever
config.ini was), split by what they are about, and each section is headed by its
full name ([NAMES.md](../NAMES.md) is the dictionary of every name):

| File | Holds | For example |
|---|---|---|
| `wrangler.ini` | the wrangler (the station) itself | `[wrangler]` (its name, place and `folder`), `[wrangler.units]`, `[wrangler.web]`, `[wrangler.updates]` |
| `database.ini` | its one database | `[database]` `file` (unset: weather.db in the folder) |
| `source_plugin.ini` | the source plugins, which carry readings in | `[source_plugin.acurite_access]` (the hub), `[source_plugin.rtl_433]` (the radio), `[source_plugin.weather_service]`, `[source_plugin.usgs_quakes]` |
| `source.ini` | the sources, what emits | each sensor: `[source.sensor.00001234]`, `[source.sensors]`, your own `[source.river]` fetches |
| `process.ini` | what works things out | `[process.alerts]`, `[process.alert_rules]`, `[process.calibration]`, `[process.climate]`, `[process.publish]`, `[process.backup]` |
| `output_plugin.ini` | the output plugins, which send readings out | `[output_plugin.weather_underground]`, `[output_plugin.windy]`, `[output_plugin.mqtt]` |
| `display.ini` | how they're shown | `[display.layout]`, `[display.outdoor_rows]`, `[display.buttons]` |

Every setting inside means what it did. This guide, and older notes, often name a
section by its short name: `[units]` is `[wrangler.units]`, `[layout]` is
`[display.layout]`, `[hub]` is `[source_plugin.acurite_access]`, a sensor's
`[00001234]` is `[source.sensor.00001234]`. Older headings still read: a
`[station.units]` or `[process.windy]` pasted into the settings page is taken.

**A station that already had a config.ini** moves it across by itself on its first
start of 1.8. config.ini stays beside the new files, untouched except for a note at
the top saying it is no longer read, so going back to 1.7 still finds your
settings. Changing config.ini after the move does nothing. **One of 1.8.0–1.8.23**
had four files, station.ini, source.ini, process.ini and display.ini; its first
start of 1.8.24 moves them into the files above the same way. station.ini stays
beside, marked as no longer read, and the old source.ini, process.ini and
display.ini are kept as `<name>.before-1.8.24`.

**The 12- or 24-hour clock** is `clock = 12` or `clock = 24` under
`[wrangler.units]`. Unset, US units read 12-hour and metric or UK units 24-hour.

## The status page

`http://THIS_BOX:12345/status` shows how the station itself is doing, and the
dashboard links to it at the bottom (from your own network only). It shows:

- how long the program and the computer have been up, the newest reading, how
  far back the history goes and how big it is, and the last backup;
- anything that needs looking after: a failing disk, a failed backup, a low
  battery in a sensor or the hub;
- each sensor: when it was last heard, its battery, how well each receiver
  hears it, and links to that sensor's own lines in each raw log;
- each receiver (the hub, the radio, a console) and its raw logs by day;
- everything the station sends to other services (weather networks, MQTT,
  AcuRite if you pass the hub's posts on to it, the forecast and alert fetches, your alerts): when it last
  went, whether it worked, what came back, and a log of each try by day.

Anything unheard for 15 minutes shows in red. Every log opens as it is on disk,
in a new window. The send logs (`sent/<service>/<date>.log` beside config.ini)
keep a month; they hold the answer each service gave, never the keys sent.

## NOAA climate summaries

`http://THIS_BOX:12345/noaa` (linked from the dashboard as **NOAA summary**, from
your own network only) shows a month or a year as the plain-text climate summary
the National Weather Service publishes, and WeeWX and Cumulus print:

- **a month:** each day's mean temperature, its high and low and when they
  came, heating and cooling degree days, rain, average wind, the highest gust
  and when, and the direction the wind blew from most; then the month's
  totals, and how many days were hot, freezing or wet;
- **a year:** the same by month, in three tables (temperature, rain, wind),
  with the whole year under each.

The arrows step back and forward, and **Download as text** saves it as
`NOAA-2026-10.txt`. It sums up the outdoor sensor with the most readings in
that period; the menu picks another. It shows the units the pages show (see
[Units](#units)). Degree days are worked out from the middle of each day's high
and low, against 65 °F unless `[climate] heating_base_f` and `cooling_base_f`
say otherwise. From the command line:

```
python3 acurite-capture.py --noaa 2026-10      # a month
python3 acurite-capture.py --noaa 2026         # a year
python3 acurite-capture.py --noaa 2026 --sensor <ID>
```

A day without readings is listed empty, and a month or year counts only the
days it has. A year comes from the daily summaries the charts use, so a month
and its year agree.

**Status:** measured 2026-10-24 on a Raspberry Pi 400 against three weeks of a
real station: a month takes about 2 seconds and a year 1.5; the
tests check every column on made-up readings.

## Daily, weekly and monthly reports

The station can email a summary of each day, week (Sunday to Saturday) and
month. For every sensor it lists the low, average and high of temperature,
feels-like, dew point, humidity, pressure, wind, UV and light, and the rain and
lightning. An outdoor sensor is then compared with what is usual: the NOAA
normals for those days (set `[station] latitude` and `longitude`), and the same
days in earlier years, once the station has some. In `[reports]`:

```ini
send = daily, weekly, monthly   ; any of them; blank sends none
email_to =                      ; blank: the alerts email_to
hour = 7                        ; sent after this hour (0-23) the day after the period ends
```

Each report is sent once, through the mail server set up for
[alerts](#weather-alerts), on the same 5-minute timer.

The same report is a web page on your own network, for any period:
`http://THIS_BOX:12345/report?period=day&date=2026-11-06` (or `period=week`, or
`period=month&date=2026-10`; with no date, the last whole one).
`/report.json` gives the title and text as JSON, and `/report.html` the report
as the email shows it. A period not yet over is reported "so far".

The email is formatted (HTML), with a table for each sensor, and carries the
plain text inside too, for mail programs that don't show HTML. Leave
`email_to` blank to use the alerts address. Write nothing else after the `=`:
the whole rest of the line is taken as the address, so anything without an @ is
ignored, and the log says so.

## Sensors: names, icons and links

Each sensor has its own section in source.ini, `[source.sensor.<its ID>]`; shown
here by its short name, the ID alone, as config.ini had it:

```ini
[00001234]
title = Living Room
icon = 🛋️

[00005678]
title = Atlas
icon = sky
link = outdoor
```

`title` is the name every page shows. `icon` is an emoji shown beside the temperature, or a
live icon that changes by itself, worked out on the station from `[station]`
latitude and longitude: `sky` (the sun while it's up, else the moon in its
phase) or `moon` (the moon in its phase). An outdoor card shows `sky` unless you
say otherwise, and `[sun_moon] icon` sets the Sun & moon card's, `moon` unless you
say otherwise. Tap a card and it opens its chart: an outdoor card the outdoor
temperature, the rest the indoor temperature with that sensor's line picked out.
`link =` chooses another (`outdoor`, `wind`, `pressure`, `rain`, `light`, `air`,
`ozone`, `pollen`, `lightning`, `indoor`, `humidity`) or `none`. A sensor's corrections can go here too, as
`calibration =` (see [Calibration](#calibration)).

The cards show in the order the sections come in; move a section to move its
card. A sensor first heard from the hub (or a console) gets a bare section at
the end, its ID for a title, until you fill it in; one a radio dongle hears
doesn't, since it hears the neighbours' too. The setup page writes this form. The older one, names under
`[sensors]` and their order under `[sensor_order]`, still reads.

## Making it yours

**Name.** `[wrangler] name = Hilltop Weather` puts your station's name in the
heading and the browser tab of every page.

**Colors.** All the colors and the font are in `theme.css`: background, cards,
text, the accent color, warnings, and one color per chart line. Make a folder
for your own files, name it in the settings (`pages` under `[wrangler.web]`), copy
the theme there and edit the copy:

```bash
mkdir -p ~/.cc0ac-weather/pages
cp theme.css ~/.cc0ac-weather/pages/
```
```ini
[web]
pages = ~/.cc0ac-weather/pages
```

Restart the service, then edit as often as you like: the pages pick up a
change on reload. Anything in that folder with the same name as a shipped file
(`theme.css`, `weather.html`, `charts.html`) is served in its place, so you can
also copy a whole page there and change its layout. Updating the program never
touches the folder. A copied page does not get later fixes to the original, so
copy only what you mean to change.

**What the cards say, and the widget (since 1.8).** The dashboard, the status
page and the phone widget are drawn from small template files in the program's
`display/` folder: `.ini` files list the parts (a pane, a card, its rows, in
order) and each `.html` file is one part's look, with the values it shows named
inside `{{ }}`. To change one, make a `display/` folder in your pages folder and
copy the file there; yours is used in its place, and updates keep working. A page
left open, such as a wall kiosk, reloads itself when you save one.
`display/widget.ini` is the phone widget's lines.

**Pages of your own.** Any `.html`, `.css`, `.js` or image (`.png`, `.jpg`,
`.svg`, `.webp`, `.ico`) in that folder is served by its name. The server
serves nothing else: no folder listings, no subfolders, no other files.
`examples/my-page.html` is a short page to start from. It shows each sensor's
temperature and humidity and today's high, low and rain, in a few dozen lines of
JavaScript. Copy it into the folder and open `http://THIS_BOX:12345/my-page.html`.

A page gets everything from two addresses on the same server:

- **`/current.json`**: the latest reading from every sensor. Main fields:
  - `title` and `written`, the time of the last reading;
  - `station`: latitude, longitude, elevation_ft;
  - `pressure_change_3h`;
  - `sensors`: a list. Each sensor has `sensor_id`, `name`, `type` (`Atlas`,
    `tower`, …), `updated` and `fields`. Fields include `temp_f`,
    `humidity_pct`, `dew_point_f` and `battery`. The Atlas also sends
    `feels_like_f`, `wind_mph`, `wind_gust_mph`, `wind_dir_deg`,
    `pressure_inhg`, `rain_day_in`, `rain_hour_in`, `uv_index` and
    `light_lux`. With a lightning sensor, `strike_count` is its running count
    and `strikes_today` the strikes since midnight.

  `/forecast.json` holds the Weather Service data (`hourly`, `daily`,
  `observation`, `alerts`) when `[forecast]` is on. Both are also written as
  `.js` files, for pages opened from a file or a cloud folder.
- **`/history.json`**: readings averaged over a period.
  - Ask for `?period=today` (or `week`, `month`, `year`, `all`), or
    `?from=YYYY-MM-DD&to=YYYY-MM-DD`. Either can carry a time,
    `2026-11-06T14:30`; a date alone is the whole day.
  - The answer has `t`, a list of times in Unix seconds, and lists of the same
    length under:
    - `outdoor`: `temp_f`, `temp_min`, `temp_max`, `dew_point_f`,
      `feels_like_f`, `humidity_pct`, `wind_mph`, `wind_gust_mph`,
      `wind_dir_deg`, `pressure_inhg`, `uv_index`, `light_lux`;
    - `rooms`: one entry per indoor sensor, with `name`, `temp_f` and
      `humidity_pct`.
  - A slot with no readings holds `null`.
  - `rain` is a separate list per hour, day or week (`t`, `in`).
  - `rain_totals` has `today`, `week`, `month`, `year`, `all` and `since`.
  - `strikes` has `t`, `mi` and `n`: for each reading that heard new strikes, its
    time, the last strike's distance and how many. `sensors` counts the lightning
    sensors (0: none), and `ignore_beyond_mi` is the limit, or `null`.
- **`/report`** and **`/report.json`**: a day, week or month summed up (see
  [Reports](#daily-weekly-and-monthly-reports)); your own network only.
- **`/summaries.json`**: each sensor's days, weeks, months and years.
  - `sensors` lists each sensor (in display order) with `id`, `name`, `type`,
    `outdoor`, and lists `days` (each with `day`), and `weeks`, `months` and
    `years` (each with `start`, and `days`: how many days it has readings for).
  - Every entry has `readings`, `temp_min`, `temp_max`, `temp_avg`,
    `humidity_min`, `humidity_max`, `humidity_avg`, `dew_point_avg`,
    `feels_like_min`, `feels_like_max`, `wind_avg`, `wind_gust_max`, `rain_in`,
    `pressure_min`, `pressure_max`, `pressure_avg`, `uv_max` and `light_max`.
    A longer period's average is the average of its days'; its rain, their sum.
  - The latest 400 days are listed; ask `?days=N` for more or fewer. Today is
    included, up to the latest reading. Weeks start on Sunday.
  - Finished days are kept in the database's `daily` table.

## Units

The pages and the alert messages show readings in US units unless `[units]`
(`[wrangler.units]` in wrangler.ini) says otherwise:

    [units]
    system = metric       ; us, metric (°C, km/h, hPa, mm, km) or uk (°C, mph, hPa, mm, miles)
    wind = knots          ; any one kind can differ: temperature f|c, wind mph|kmh|ms|knots,
                          ; pressure inhg|hpa|mmhg, rain in|mm, distance mi|km
    clock = 24            ; 12 or 24; unset, 12 with US units, 24 with metric or UK

Heights (elevation, cloud bases) follow the distance: feet with miles, metres
with kilometres. This changes only what is shown. The station stores, uploads
and publishes every reading in one set of units (°F, mph, inHg, inches, miles),
so it can be changed at any time and the history stays whole. The data files
(`current.json`, `/history.json`, `/summaries.json`) stay in those units too and
carry the choice as `units`; MQTT, the MCP server and the weather networks are
unchanged. Settings that name a unit, such as `frost_f` or `lightning_mi`, stay
in it.

## Calibration

A sensor that reads a little off can be corrected, as `calibration =` in its
own section or one line per sensor here, by its ID:

    [calibration]
    00001234 = temp_f -1.5, humidity_pct +3
    00005678 = wind_mph x1.1, wind_dir_deg +20, rain_day_in x0.95

Each part is a field and an amount to add (`+` or `-`) or a number to multiply
by (`x`). A field can be named in the unit you measured the error in:
`temp_c -0.8`, `pressure_hpa +1.2`, `rain_day_mm`, `wind_kmh`, `wind_ms`. Rain
takes only `x`, since an amount added would rain on every reading. The fields:
`temp_f`, `humidity_pct`, `wind_mph`, `wind_avg_mph`, `wind_gust_mph`,
`wind_dir_deg`, `wind_gust_dir_deg`, `rain_hour_in`, `rain_day_in`,
`pressure_inhg`, `uv_index`, `light_lux`, `last_strike_mi`.

The correction is made as each reading arrives, before it is stored, shown or
sent, so the database, the records and every upload hold the corrected value.
Dew point, heat index, wind chill and feels-like are worked out again from the
corrected temperature, humidity and wind. What the sensor actually sent stays in
the raw logs and the database's `query` column. A change applies from then on;
readings already stored stay as they were. The status page shows each sensor's
line, and a part that can't be read is named in the service log and left out.
A good way to find the amount: set a trusted thermometer beside the sensor, in
the shade, for an hour, and compare.

## Readings that can't be right

Sensors fail in ways that look like weather. A dying one, pushed by heat or
cold, can report far too high or too low for a while, and a glitch somewhere
between a station and its server has shown 200 mph of wind in a calm night.
Each reading is checked as it arrives (after calibration), and a value that
fails is **held back**:

- **Past what any station reads**: wind over 120 mph, a gust over 160, a
  temperature below -80°F or above 150°F, humidity outside 0–100, and so on.
- **A jump faster than weather moves**: a temperature may move 4°F at once, 1°F
  a minute for ten minutes, then 15°F an hour; humidity and pressure have their
  own pace, and rain may only rise so fast (it goes back to nothing at midnight,
  which is fine). Once held, a field stays held until it reads near the last
  value believed again, or enough time has passed for weather to have got there.
- **Far from the other outdoor sensors**: an outdoor temperature more than
  `reference_f` from the middle of the others'. It needs at least two others
  (the online weather counts as one), since with one there is no telling which
  is wrong.
- **Frozen**: an outdoor temperature that hasn't changed at all in
  `stuck_hours`.

A held-back value is kept, not deleted: the database keeps it in the
`suspect` column with the reason, and the raw logs keep what was sent. Nothing
counts it: the records, daily summaries, alerts, uploads and MQTT all skip it.
The dashboard shows the last value believed and says, in red on the card, what
was held back and why. The charts show held-back values as faded points, kept
inside the range of the believed ones so one wild value can't flatten the
chart. The status page counts each sensor's held-back readings over the last
day, and the service log notes when a field is held and when it's believed again.

    [sanity]
    enabled = yes
    reference_f = 20
    stuck_hours = 4
    hold_back_from_acurite = no

With `hold_back_from_acurite = yes`, a held-back value is also taken out of the
reading passed on to AcuRite, so the AcuRite app and anything AcuRite sends it
on to never show it. Off by default: AcuRite gets what the hub sent.

## Earthquakes

Turn on **Earthquakes near the station** in setup (step 4) and the station keeps a
record of quakes from the U.S. Geological Survey: everything within a distance you
choose (100 miles to start) at or above a magnitude you choose (2.5 to start, about
where people notice a quake close by).

- **On the dashboard:** a line at the top when a quake was likely felt where the
  station is, for a day afterwards: *"🫨 Earthquake M2.9 · 7 mi NNW · 6 mi deep · 4 h
  ago"*, tapping through to USGS's page for it. "Likely felt" is the shaking USGS's
  formula expects here (intensity 2.5 or more), not just the magnitude: a deep or
  distant quake can be big and still gentle by the time it arrives.
- **A card for the last 7 days:** a map centred on the station, rings at a tenth,
  half and the whole distance, dots sized by magnitude and shaded by depth, and the
  list. ✋ marks the ones likely felt.
- **On the charts page:** every stored quake by time and magnitude. On its first
  day the station fills in 10 years of history, a year at a time, so All time starts
  full; after that it checks every 2 minutes.

**It is not a warning.** Quakes arrive at USGS seconds to minutes after the shaking
stops, so this tells you what that was, never what's coming. It never sends an
alert or an email.

Changing the distance or magnitude starts the record over and fills it in again.
The station sends USGS its location rounded to about a kilometre.

## Weather alerts

Besides telling you when readings stop, the station can warn about the weather
and about itself, by ntfy, email, or a banner on the dashboard. What it warns
about is a table, one row per alert, on the **alerts page** (`/alerts`, your
network only; linked from the setup page). Saved rows take effect at the next
check, within a minute, with no restart. A banner's ✕ (upper right) cancels that
banner on every screen; the alert itself carries on.

| Alert | Kind | Watching | Trigger | Stays on | Flags | Target |
|---|---|---|---|---|---|---|
| lightning | lightning | any | 10 mi | 00:30:00 | replaces, over | all |
| lightning close | lightning | any | 1 mi | 00:10:00 | replaces, over | ntfy |
| weather service | nws | any | severe | until clears | new, over | ntfy, dashboard |
| attic battery | battery | Attic | any | until clears | new, over | dashboard |

- **Kind**: lightning, frost, heat, storm (the barometer falling in 3 hours),
  nws (a Weather Service alert), readings (none from any sensor), sensor (one
  quiet while the others report), receiver (the radio, hub or console hearing
  nothing), held_back ([readings that can't be right](#readings-that-cant-be-right)),
  battery, upkeep (disk, backup), service (the station started, stopped, updated).
- **Watching**: `any`, or one sensor's name or id.
- **Trigger**: the line it crosses, in the dashboard's units; for nws, `any`,
  `minor`, `moderate`, `severe` or `extreme` (that or worse).
- **Stays on**: `until clears` (while it is so), `hh:mm:ss` or minutes (that long
  after the last time it was so: for lightning, the last strike that close), or
  `once` (a message each time, never "over"). A `service` (Station) row is always
  once: its `hh:mm:ss` is how long the dashboard shows the message (`once`: an hour).
- **Flags**: `new`, the default, is a row on its own. `replaces`: the rows of one
  kind take turns, so a storm coming closer sends one message when the first row
  starts, one "lightning, closer" when a stricter row starts, and one "over" when
  the last one ends. `over`: say when it ends. `repeat:hh:mm:ss`: say it again that
  often while it stays on. `off`: kept, but does nothing.
- **Target**: `all`, or any of `ntfy`, `email`, `dashboard`. Where ntfy and email
  go is set on the setup page.

In process.ini the table is `[process.alert_rules]`, one row per line,
`name = kind | watching | trigger | stays on | flags | target`. Until it is
saved, the older `[alerts]` settings (`weather`, `frost_f`, `heat_f`,
`pressure_drop_inhg`, `lightning_mi`, `lightning_minutes`, `notices`,
`receiver_quiet_minutes`) still say what to alert on, and the alerts page shows
them as rows; saving replaces them.

Lightning needs a lightning sensor (the Atlas's add-on, or a tower such as the
6045M). It gives the distance to the storm, not its direction. If you can hear
thunder you are within about 10 miles of it, and the usual advice is to wait 30
minutes after the last one before going back outside; those are the defaults.

A sensor can hear storms far away. To leave those out, set a limit:

```ini
[lightning]
ignore_beyond_mi = 20
```

Strikes farther than that are not counted today, not drawn on the lightning
chart, not in the reports, and don't set off the alert. They are still stored
as the sensor sent them. Blank, the default, counts every strike.

The station's own outdoor sensor is used when it has been heard lately, and an
internet one (`[online]`) only when it hasn't. Each alert has a little room
before it says "over" (2° for frost, 3° for heat, half the drop for a storm),
so a reading hovering at the line doesn't send a message every few minutes.
Checked every minute. Saving on the setup page restarts the station and sends
nothing.

## When something reads wrong

Asking for help starts with a **diagnostics file**: this is a free project with
no support staff, and a report with one attached is one we can actually answer.
Make it with the button on the status page (`/status`, "Download the diagnostics
file"), or with

    python3 acurite-capture.py --diagnostics

It holds the raw uploads and radio lines of the last three days, the send logs,
the service log, and the radio and console settings. Passwords, station keys and
IDs, MACs, public IP addresses, sensor names and your location are left out.
Attach it to an [issue](https://github.com/akienm/CC0AC-Weather/issues), and say
what you expected to see and what you saw instead.

### A phone says the page can't be reached

Android 17 asks before an app may reach anything on your home network, and a
browser that was never asked is quietly refused: Chrome shows *This site can't be
reached* (`ERR_TOO_MANY_RETRIES`) for the station's home address while every
other computer in the house opens it. Allow it under Settings → Apps → Chrome →
Permissions (local network, or nearby devices). With the phone on a USB cable and
developer options on, the same thing from a computer:

    adb shell cmd appops set --uid com.android.chrome ACCESS_LOCAL_NETWORK allow
