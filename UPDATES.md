# How CC0AC-Weather installs and keeps itself up to date (1.5.2)

This station is an appliance, like a fridge: once it works it should just keep
working without anyone looking after it. This page describes the small program
that installs it and, if you let it, keeps it patched.

## The one question

Setup asks one thing about updates:

- **Yes** (the default): it installs security fixes and small repairs by itself.
- **No**: it's an appliance, so leave it alone. Nothing is ever downloaded.

You can change the answer later on the settings page (`/config`, `automatic` under
`[station.updates]`; `[updates]` before 1.8).

## Versions

A version number looks like **`1.2.0/1`**: `<major>.<minor>.<revision>/<security revision>`.

- The **revision** (`1.2.0` → `1.2.1`) is a small repair.
- The **minor** version (`1.2` → `1.3`) is a bigger change. The new version is
  installed beside the old one, and your settings and readings are kept.
- The **major** version (`1.4` → `2.0`) is taken the same way. 1.4.0 is the first
  to take one; a house on an older 1.x moves to 1.4.0 first.
- The **security revision** (`/1` → `/2`) is numbered on its own. A security fix
  is the smallest change that closes the hole: it adds or overlays files and
  never removes anything, so the same `/N` fix applies to every version still in
  use. When a fix can't be made that small, because it has to remove things or
  change the code a lot, it ships as a new minor version that carries **only
  that fix**. New features come in a later release.

Releases are git tags: `v1.2.0` is a version, and `s2` is security revision 2.
The update program reads the list of tags from GitHub and downloads a release as
a plain archive, so it doesn't need git.

1.2.0 added this installer and internet weather (below); 1.2.1, shipped before
any station had installed 1.2.0, added Home Assistant and four weather networks.
1.3.0 added weather alerts, records and normals, the barometer outlook, an
embeddable dashboard, an MCP server for AI assistants, and `--import` for older
readings. A house that answered Yes takes it at its weekly check.

1.3.1 is a repair: after a restart the barometer outlook stayed blank until it
had three new hours of readings. It also shows the version at the foot of the
dashboard.

1.3.2 adds a line under each sensor card: the sensor's channel switch (A, B or
C, as the radio hears it), its battery (a sensor sends only ok or low), and for
each receiver how many of the last hour's readings arrived, with the radio's
signal over noise in dB and the hub's own signal bars. A sensor heard less
than 90% of the time shows in the warning colour.

1.3.3 is a repair to that line: over a full hour it expected one reading too
many, so a sensor that missed nothing read as 92% from the hub.

1.3.4 lets the hub's cable go into any wired port, not only `eth0`. A laptop or
PC names its ports by their place (`enp1s0`) or, a USB network adapter, by its
own address (`enx...`), so the old installer would have set up a port that
wasn't there. Now it lists the wired ports your network isn't on and asks which
one is the hub's (Enter for none); `--hub-network PORT` answers without asking.
The boot loader keeps the answer as `hub_interface`. A Pi still uses `eth0`, and
a station already set up keeps the network it has.

1.3.5 checks the way out before it takes a port for the hub. A route only says
a port is set up, so the installer asks each other port to reach Google's DNS
(8.8.8.8) by ping, or GitHub where pings are blocked. If nothing answers, it
stops: making the hub's port of the only working line would cut the machine off
from your network.

1.3.6 gives the station its own day. A new setting, `[station] timezone`, says
where its midnight is; the setup page fills it in from your browser. "Today" on
the charts, each day's rain and the records followed the computer's clock, and
a Docker container's clock is UTC, so in Denver "today" began at 6 in the
evening. Lightning shows the strikes counted since midnight: the hub sends the
sensor's running count, so one strike could show as 256. The charts gain a 24
hours period, from this time yesterday to now.

1.3.7 adds a lightning alert. With `lightning` in `[alerts] weather`, a strike
your lightning sensor hears within 10 miles sends a message, and another goes
out once 30 minutes pass with none that close (`lightning_mi`,
`lightning_minutes`). The station stamps each strike when it hears the count
rise, so the alert doesn't depend on the sensor's clock.

1.3.8 adds a status page, `/status`, linked from the bottom of the dashboard on
your own network: how long the station has been up, how deep its history is,
each sensor with its battery, reception and its own raw log lines, and every
service it sends to, with the last answer and a month of logs. Its button
downloads the diagnostics file, which is what to attach when asking for help.
The diagnostics file now also leaves out station IDs and the position inside a
CWOP packet; before this, a CWOP upload's position could reach the service log
it includes.

1.3.9 shows readings in the units you choose: `[units] system = metric` (or
`uk`), with any one kind changed on its own, on the dashboard, the charts and
in alert messages. What is stored and uploaded is unchanged, so the history
stays whole. It also adds `[calibration]`, a fixed correction for a sensor that
reads a little off, made before a reading is stored, shown or sent on; the raw
logs keep what the sensor sent, and the status page shows each sensor's line.

1.3.10 holds back readings no weather could produce: values past what any
station reads (a 200 mph gust), jumps faster than weather moves, an outdoor
temperature far from the other outdoor sensors', or one frozen for hours. A
held-back value is kept in the database's new `suspect` column, but the
records, summaries, alerts, uploads and MQTT all skip it; the dashboard says
what was held back and why, the charts show it faded, and the status page
counts it. `[sanity]` in config.ini sets it; the README explains each check.

1.3.11 puts a row of links above the version line on the dashboard: Charts,
and, only when the page is opened from your own network, Status, Config,
Setup, the service log and the diagnostics file.

1.3.12 adds two places to send readings: a webhook (each reading POSTed as
JSON to a web address of your own, for Node-RED, n8n or Home Assistant) and
InfluxDB 1.x, 2 or 3, for Grafana. `[webhook]` and `[influxdb]` in config.ini;
the README's "Webhook and InfluxDB" explains them.

1.3.13 adds NOAA-style climate summaries: a month's days or a year's months as
the National Weather Service's plain-text table, with degree days, at `/noaa`
on your own network, as a text file, or by `--noaa`. And `--import` now reads
Cumulus's month logs. The README's "NOAA climate summaries" and "Bringing in
older readings" explain them.

1.3.14 adds degree days and evapotranspiration to the dashboard's Records card:
heating and cooling degree days for today, the month and the season, and ET0,
the water a lawn gives up, for today and the month. Both come from the highs
and lows, so no new sensor is needed. The README's "Records and normals"
explains them.

1.3.15 lets the web server answer `https://` beside `http://` on the same port,
given a certificate in `[web]`, and re-reads the certificate when it is renewed.
`[duckdns]` keeps a free DuckDNS name pointed at your house. Both are off until
you set them; the README's "https and a name of your own" walks through it. It
also stops logging a full error each time a browser drops a connection.

1.3.16 brings new settings into a config.ini made before them. At start, any
section of `config.ini.example` the file doesn't have is added at its end,
comments and all, at its default: every upload (Windy, PWSweather, Weathercloud,
CWOP, MQTT, a webhook, InfluxDB) stays off until you fill it in and turn it on,
so nothing about the station changes. What is already in the file is never
touched, and the log says which sections were added.

1.3.17 gives each sensor its own section in config.ini, named by its ID, with a
`title`, an `icon` (an emoji, or `sky` or `moon`, which change by themselves) and
the chart its card opens when tapped. A sensor first heard from the hub is added as a
bare section, titled by its ID until you name it. The older `[sensors]` and
`[sensor_order]` still read, so an existing config shows exactly as before; the
setup page writes the new form when next saved. The outdoor card's sun-and-moon
icon works as it always has; it is now the `sky` icon, and can be set in the config.

1.3.18 moves a room card's icon from beside its name to beside its temperature, larger.

1.3.19 is a repair, from a Docker station's first week:
- A new station, with no source switched on yet, ended at once, and the boot
  loader restarted it every two seconds, so the setup page never stayed up. It
  now keeps running until setup switches a source on. Docker's `compose.yaml`
  also opens port 443, where the Access hub sends its readings.
- One lightning strike counted as 256: that hub's running total went from 0 to
  256 for it. A new time of the last strike now counts as a strike, and a rise
  of a whole number of 256s counts as that many.
- Low batteries, a sensor's or the hub's own, show on the dashboard and the
  status page, and send one alert.

1.3.20 lets the Docker image build from a Windows checkout. Git for Windows gave
the container's start script Windows line endings, which the container's shell
can't run, so it restarted forever. The repository now keeps Unix line endings
everywhere, and the image strips Windows ones from its scripts besides. Tested
with Docker Desktop on Windows 11: one start, and the setup page answers.

1.4.0 reorganizes the code and repairs two things. The Python now lives in a `cc0ac/`
package, split into smaller files, and every function says what it takes and returns
(`mypy` passes). Nothing you configure or see changes: `config.ini`, the readings, the
pages and the service are as they were, and `acurite-capture.py` and `upkeep.py` still
start it. The repairs: after a restart the dashboard's Outlook row stayed blank until
the hub next sent a pressure reading, and the rain chart counted a one-reading wobble
in the hub's daily total as new rain, drawing a bar twice what fell. It also lets a
station take a new major version (2.0 and on); before, it stopped at 1.x.

1.4.1 lets the setup page switch the hub on. A station installed with Docker, or on
Windows or a Mac, starts with the hub off because only a Pi or Debian box can take
the hub's cable. A hub pointed at the station by its server name works anywhere,
but the only way to turn it on was to edit config.ini by hand. The setup page now has
a box for it, and lists the sensors such a hub has sent. Pi and Debian houses
see no change.

1.4.2 turns the hub on by default on every platform. A station that records nothing
(the hub off and no radio dongle) gets it switched on when it updates. One with
the radio on is left as it is. If port 443 can't be opened, the log says why and the
station tries again every minute.

1.4.3 counts lightning one for one. 1.3.19 read a rise of 256 in the sensor's running
total as one strike, a guess from a single strike. A storm's worth of readings showed
the total climbing by one at each strike, so the guess is gone.

1.4.4 adds three things a lightning watcher asked for, and one more. The charts' Range
takes a time as well as a date. A lightning chart shows each strike's time and
distance. `[lightning] ignore_beyond_mi` leaves far strikes out. `[reports]` emails a
daily, weekly or monthly summary, also at `/report`. All are off or blank until set, so
an updated station looks and sends exactly as before, apart from the new chart.

1.4.5 widens the rain bars: each fills its hour on a wide screen, where before it was
capped at 40 pixels.

1.4.6 adds an **Update now** button. The setup page asks for the newest version
when it opens, and when there is a newer one it says so with a green dot and the
button, so a house needn't wait for its weekly day. Its new boot loader is what
listens for the button, so the button works from the first update after 1.4.6 is
installed. It also adds notices about the station itself (started, stopped, a
sensor quiet, a reading held back), formatted report emails, and two setup-page
fixes. All of it is on only where alerts or reports already are.

## 1.8: the settings move, and qjs

1.8 moves config.ini's settings into station.ini, source.ini, process.ini and
display.ini on its first start ([Where your settings live](docs/using-it.md#where-your-settings-live)). config.ini
is kept, with a note at the top, so if 1.8 doesn't prove healthy and the station rolls
back, 1.7 still finds every setting. One thing doesn't carry: a setting changed while
back on 1.7 is not in the four files when 1.8 is tried again. Change it again on 1.8's
settings page.

1.8.24 splits those four into seven, named for what they hold: wrangler.ini,
database.ini, source_plugin.ini, source.ini, process.ini, output_plugin.ini and
display.ini. It does that by itself on first start, and keeps the old files beside
them, marked as no longer read. Every setting means what it did.

1.8 also brings [qjs](https://github.com/quickjs-ng/quickjs) (QuickJS-ng, MIT) in
`vendor/qjs`, which the station uses to build its pages. It is part of the release,
checked by its SHA-256; nothing is downloaded for it. Taking the update is agreeing to
it; to stay on 1.7, answer No above before 1.8 arrives.

## When it checks

At install the station picks a time to check, 06:00 unless you choose another,
and adds a few random minutes. It also picks one random day of the week. Both
are kept, so a house's updates always come at the same time, and not every
house asks GitHub at the same moment.

- **Security fixes**: checked every day at that time.
- **Repairs and new versions**: checked once a week, at that time on that day.

With **No**, it never checks by itself.

**Update now.** The setup page asks the same place for the newest version each
time it opens (at most once an hour) and, if one is newer than this copy, shows
🟢 **Update available** and an **Update now** button. The button asks the running
boot loader, through `update-now` in the station's own `~/.cc0ac-weather/` (the
station's user can't write in the boot loader's folder), and the boot loader
handles it exactly as `bootloader.py update` by hand: download, migrations,
health check, rollback if it fails. Being asked, it does this with **No** too. A
copy run without the boot loader (from git, or by hand) says it can't update
itself.

## The boot loader

Every way of installing (the Pi image, the bash one-liner on Debian or macOS,
the Windows PowerShell line, the Docker image) starts the same small program,
`updates/bootloader.py`. It uses only the Python standard library, and does
this:

1. It downloads the newest release into `versions/<version>/`, beside any older
   ones.
2. It runs that release's **migrations**: numbered steps in `updates/migrations/`,
   such as writing the service file, setting up the hub's network port, or
   hardening the Pi's firewall. A fresh install runs them all, starting from
   `0001`. An update runs only the ones it hasn't run before, and a step that
   depends on an install setting (the hub's port) runs again when that setting
   changes. Each step is safe to run twice, and each one says which platforms it is for (`pi`, `debian`,
   `docker`, `windows`, `macos`), so a step for the Pi never runs on Windows.
3. It starts the station program from the chosen version, and restarts it if it
   stops.
4. It runs the reading-stopped check (`--check`) every minute, from outside
   the station program, so the check still happens if the station has died.

The service that the operating system starts (systemd, launchd, a Windows
scheduled task, or the container) is always the boot loader. It is never the
station program directly. That way updating, health-checking and rolling back
work the same way on every platform.

"The service" means this, by platform:

| Platform | What starts the boot loader | Start it | Stop it |
|---|---|---|---|
| Windows | a task named **CC0AC-Weather** in Task Scheduler, run at your logon, no window. It is not a Windows service, so it isn't in services.msc. | `schtasks /Run /TN CC0AC-Weather` | `schtasks /End /TN CC0AC-Weather` |
| Pi, Debian | the systemd unit `cc0ac-weather.service` | `sudo systemctl start cc0ac-weather` | `sudo systemctl stop cc0ac-weather` |
| macOS | the launchd agent `com.github.akienm.cc0ac-weather` | `launchctl kickstart gui/$(id -u)/com.github.akienm.cc0ac-weather` | `launchctl bootout gui/$(id -u)/com.github.akienm.cc0ac-weather` |
| Docker | the container | `docker start` | `docker stop` |

`bootloader.py status` says whether the boot loader is running and whether the
station's web server answers. To watch it run in a terminal instead, stop the
service and run `bootloader.py run` (on Windows: `& python.exe
"$env:LOCALAPPDATA\CC0AC-Weather\bootloader.py" run` in PowerShell); Ctrl+C stops it. On
Windows and macOS the station's own output goes to `station.log` beside
`updates.log`.

## Health check and rollback

After it switches to a new version, the boot loader waits up to 15 minutes for
all three of these:

- the station program is running;
- the dashboard answers;
- a new reading has arrived from at least one sensor that was reporting
  **before** the update.

If any of them fails, it switches back to the previous version, writes down why
in `updates.log` (which the diagnostics bundle includes), and tries again at the
next scheduled check.

It puts the **settings** back too (from 1.8.40). Before any change of version it
copies the settings files (`*.ini`, `*.creds`, `*.env`) aside into
`archive/.before-update/`, before an update's migrations run. On a rollback it puts
them back, removes a settings file the failed version added, and keeps what that
version changed in `archive/` under one time ("Settings put back as they were before
…" in `updates.log`), where **Earlier settings and versions** shows it. A healthy
version keeps what it wrote.

When the new version proves itself and it carries a changed boot loader (1.5.7
did), the boot loader puts its new self in place and starts again, so the station
restarts a **second** time, once, right after "is healthy" in `updates.log`
("The boot loader itself was updated"). That's expected. How long after the first
restart depends on how soon a sensor is heard again: under a minute on a radio,
a few minutes on a hub.

Rolling back is just switching the program folder back, because migrations only
**add**, and only in ways the previous version doesn't mind. A migration that
can't be made harmless is marked `NO_ROLLBACK`, and the boot loader won't roll
back past it.

## Loading an earlier version

**Earlier settings and versions** (`/earlier`) asks the boot loader for a version
by writing `load 1.8.38` where Update now writes `all`. The boot loader fetches that
release and switches to it with the same health check; if it isn't healthy, it goes
back. It runs no migration (they only add, and the version it goes back to already
has them) and keeps itself, not the older release's boot loader. Then it **holds**:
`held` in `state.json` names the version, and the weekly check reports "held at …"
and leaves the version alone. Security fixes still apply. **Update now** lets go
and updates to the newest. It refuses:

- a version older than the running one's `updates/settings_since`, the oldest release
  that reads its settings, or any version when the running one has no such file;
- a version missing a migration marked `NO_ROLLBACK` that the running one has;
- a tag that isn't a release, or the version already running.

The boot loader lists what it can do in `state.json`'s `can`; the page offers versions
only when it says `load`.

## Platforms

| Platform | How to install | What runs it | Tested |
|---|---|---|---|
| Raspberry Pi (image) | flash the image | systemd | not yet with 1.2.0 |
| Raspberry Pi / Debian / Ubuntu | `curl … setup/install.sh \| sudo bash` | systemd | not yet with 1.2.0 |
| Docker | `docker compose up -d` in `setup/docker/` | the container | first start, 1.3.20 (Docker Desktop, Windows 11) |
| Windows 10/11 | `irm … setup/install.ps1 \| iex` in PowerShell | a scheduled task at logon | not yet |
| macOS | `curl … setup/install.sh \| bash` (no sudo) | launchd | **no Mac to test on** |

"Not yet with 1.2.0": the station itself has run on a Pi every day since 4 October 2026, and the
boot loader's install, update and rollback have run in a test folder, but the
installers themselves have not yet run end to end on a fresh machine.

Only the Pi and Debian can take the AcuRite hub's cable. For that, the Pi
becomes the hub's network: it runs DHCP and DNS for the hub, and passes the
hub's other traffic out to the internet. Every platform can use the radio
dongle (rtl_433), console uploads (Ambient, Ecowitt and others), and the
internet's weather.

**macOS:** you can't make a signed, notarized `.app` or `.pkg` on Linux. That
needs a Mac, Xcode and a paid Apple developer account. The station doesn't need
one, though, because it is a Python program and a background service. The bash
installer and a launchd entry do the whole job on a Mac, and Docker Desktop
works on Macs too. Both stay marked untested until someone runs them on a Mac.

**Libraries:** the station uses only the Python standard library, so there is
nothing to pin there. The Docker image pins its Python version.

## Internet weather: a station with no station

`[online]` adds readings from the internet, so a spare phone or tablet with no
weather gear at all becomes a weather display:

- in the US: the National Weather Service's nearest observing station
  (api.weather.gov);
- anywhere: Open-Meteo's current conditions for your exact spot (open-meteo.com,
  free, no key). These are a weather model's estimate, not a measurement.

`source = auto` picks the Weather Service when it covers the location, and
Open-Meteo when it doesn't. The forecast works the same way (`[forecast] source`),
so outside the US the hourly and 7-day cards come from Open-Meteo. Open-Meteo has
no alerts, so the alert banner shows only in the US.

## When the radio won't start

If `rtl_433` keeps stopping within two minutes of starting, the station works up a
ladder of fixes, the way you would by hand: it tries again after each stop; on
the 3rd it resets the dongle on its USB port; on the 5th it unplugs the dongle
and plugs it back in, in software (the kernel lets go of it and finds it again;
only its power stays on); on the 7th it ends the whole station so its service
starts it fresh, at most once an hour. Each step goes in the log, and the last
thing `rtl_433` said before it stopped is kept in `rtl_433-last-exit.txt`.

Unplugging takes root. Migration `0009` (Pi and Debian) installs a small root
script, `/usr/local/libexec/cc0ac-weather/replug-radio`, and a sudoers rule,
`/etc/sudoers.d/cc0ac-weather-radio`, that lets the station's user run that one
script, with no arguments, and nothing else. The rule is checked with `visudo`
before it is written. An updated station gets both with its next update; nothing
to do by hand. A station set up without the boot loader skips the step until
they are installed (copy the script from the migration and add the rule with
`sudo visudo -f /etc/sudoers.d/cc0ac-weather-radio`). A real power cut is not
offered: a Pi 4 or 400 switches the power of all its USB ports together, and a Pi
that boots from a USB disk would cut its own disk.

## When a network profile is lost

A power cut at the wrong moment can leave a file empty. On 2026-10-23 two power
drops at the author's Pi left both its network profiles, the Wi-Fi and the hub's
cable, at 0 bytes: no Wi-Fi, the hub cut off, and nothing the station could do
until someone came to the keyboard.

Migration `0010` (Pi and Debian) adds a small root script,
`/usr/local/libexec/cc0ac-weather/keep-network`, run every minute by
`cc0ac-keep-network.timer`. It copies each whole profile (NetworkManager's in
`/etc/NetworkManager/system-connections`, and the netplan files newer Pi OS keeps
them in) to `/var/lib/cc0ac-weather/network-profiles`, readable only by root,
since a Wi-Fi profile holds its password. A profile found empty or cut short is
put back from its copy and NetworkManager reads it again; the log says so
(`journalctl -u cc0ac-keep-network`). A profile that is gone is left gone:
deleting one is something you do on purpose. A copy can only be put back once it
was taken, so a profile lost before the update has no copy (set it up again
once, by hand; from then on it is kept).

## Looking after the computer: disks and a backup

The boot loader also runs `upkeep.py` once a day, half an hour after the update
time, whether or not updates are on:

- **Disks, every day.** `smartctl` (smartmontools) asks each disk about its own
  health. A disk that says it is failing, or has sectors moved to spares,
  waiting to be moved, or unreadable (SMART 5, 197 and 198), or for NVMe a
  critical warning or media errors, is a problem. An SD card has no SMART, so a
  Pi on one reports nothing. Runs as root, because reading a disk's SMART needs
  it; the result is `disks.json` beside the boot loader.
- **Backup, once a week**, on the station's day, if `[backup] path` is set:
  the settings (config.ini, the seven files from wrangler.ini to display.ini, each
  thing's own file and keys made on `/things`, and `secrets.env`), a consistent copy of the readings database taken while the
  station runs, and `history.csv`, in one file named
  `cc0ac-weather-<computer>-<date>.tar.gz`. The newest `keep` (8) of this
  computer's are kept and its older ones deleted; nothing else in the folder is
  touched. The path is a folder, or a Windows share (`\\server\share\folder`):
  on Linux and macOS the share is reached with `smbclient` using `[backup] user`
  and `password`, which go to smbclient in a file only the station can read,
  never on its command line; on Windows the share is used directly. The setup
  page has a **Copy now** button. A backup that fails is tried again each day
  until one works, and its advisory on the dashboard has a **Try now** button,
  for once the thing is fixed (1.8.30).

A problem shows as a line on the dashboard and goes out as one message by the
same alerts as "no readings" ("needs looking after"), and one more when it is
gone ("looked after"). By hand: `bootloader.py disks`, `bootloader.py backup`.
