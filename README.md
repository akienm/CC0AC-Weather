# CC0AC-Weather

*An independent project. Not affiliated with, endorsed by, or supported by
AcuRite, Chaney Instrument Co., or any other company named here. See
[Trademarks, your own risk, and no warranty](#trademarks-your-own-risk-and-no-warranty).*

**On this page:**
[What it's for](#what-its-for) ·
[Pictures](#pictures) ·
[What it does, alpha order](#what-it-does) ·
[Install](#install) ·
[Troubleshooting](#troubleshooting) ·
[Uninstall](#uninstall) ·
[Looked after for you](#looked-after-for-you) ·
[What it runs on](#what-it-runs-on-and-whats-been-tested)

**The guide:**
- [Using it](docs/using-it.md): the dashboard, charts, records, the editor, the
  settings, the status page, reports, units, calibration, earthquakes and weather
  alerts.
- [Setting it up by hand](docs/setting-up.md): pointing a hub by hand, a radio
  dongle, other brands' consoles, wall displays, reaching it from outside, and
  older readings.
- [Connecting it to other things](docs/connecting.md): weather networks, Home
  Assistant, a webhook or InfluxDB, AI assistants, and what leaves your house.
- [How it works](docs/how-it-works.md): for tinkerers and contributors.
- [What's new](features_newest_first.md), in plain words, and the full
  [changelog](CHANGELOG.md).
- [NAMES.md](NAMES.md), the dictionary of every name, and [SPEC.md](SPEC.md), the
  design.

**About it:**
[Credits, the name, and the license](#credits-the-name-and-the-license) ·
[Trademarks, your own risk, and no warranty](#trademarks-your-own-risk-and-no-warranty)

## What it's for

Keep your AcuRite weather station working on your own terms: your own
dashboard, your own data files, Weather Underground uploads unchanged, and no
dependence on AcuRite's cloud. Built by Claude Code ("cc0") with Akien
MacIain; contributions welcome. It's free; if it's earned a coffee, there's a
[tip jar](https://ko-fi.com/akien).

To be clear there are two other excellent choices for this right now. We each do things a little differently:
- https://github.com/acuparse/acuparse
- https://github.com/volneydouglas/zasder-weather-backend

## Pictures

[![CC0AC Weather: the dashboard, charts, phone, setup, status, sun angles and the NOAA summary](reddit_announcement/hero.png)](reddit_announcement/hero.png)

Real readings, with a made-up station name, room names and location, taken
December 29, 2026 on 1.8.2. Each one full size:
[dashboard](reddit_announcement/dashboard.png) ·
[on a phone](reddit_announcement/phone.png) ·
[charts, one week](reddit_announcement/charts.png) ·
[setup](reddit_announcement/setup.png) ·
[status](reddit_announcement/status.png) ·
[NOAA climate summary](reddit_announcement/noaa.png).
Older shots, from 1.5: [the service log](reddit_announcement/log.png) ·
[your own look with one `theme.css`](reddit_announcement/custom-theme.png) ·
[a Kindle as the weather screen](reddit_announcement/kindle.png).

**Which stations and services it can work with:** [SUPPORTED.md](SUPPORTED.md)
lists every station, sensor, console and service it knows how to talk to,
AcuRite and other brands (Ambient Weather, Ecowitt, Fine Offset and its
relabels, Bresser, La Crosse, and more), by console upload or by radio, and
says how sure we are of each. Only AcuRite is tested on real hardware so far.

Not affiliated with or endorsed by AcuRite or Chaney Instrument Co., or by any
other brand named here. AcuRite is their trademark, and every other brand name
belongs to its owner; each is used only to say which hardware or service this
works with. See [Trademarks, your own risk, and no warranty](#trademarks-your-own-risk-and-no-warranty).

## What it does

### UI & Weather Display
- Alerts in the UI
- Alerts: Disk errors (disk health checked daily)
- Alerts: Low Batt & Signal
- Alerts: Weather Alerts (NWS)
- Alerts/Notifications: Email and nfty weather alarts incl frost, heat, falling barometer, etc.
- Data: Barometric forcasting in the output (works even offline)
- Data: Climate summary for month or year
- Data: Earthquakes near you (USGS), a record of what happened, never a warning
- Data: Evapotranspiration
- Data: Maps on the dashboard: radar loop, satellite and NOAA forecast maps (US); your own pictures anywhere
- Data: Today's high and low beside the outdoor temperature (off unless you turn it on)
- Data: Lightning (Still calibrating), with a strikes-by-distance chart and a distance past which strikes are ignored
- Data: Daily, weekly and monthly reports by email, also on a web page
- Pages: Charts
- Pages: Config (only available on your local network)
- Pages: Dashboard (main page)
- Pages: Raw Logs (only available on your local network)
- Pages: Setup Page (only available on your local network)
- Pages: Status page - most recent readings, links to logs, etc. (only available on your local network)
- User: Configurable UI (settings names and icons for sensors, reporting order, etc)
- User: User specificed unit types & time zone
- System: Http/s outout (defaults to port# 12345)
- Web interface designed for phones and desktops

### Hardware: Computers, Radios, and Sensors
- Computers: Linux, MacOs, Raspian, Windows
- Computer: Automatic backups (defaults to weekly)
- Computer: Automatic Updates (optional)
- Docker (Windows and Linux)
- Radios: AcuRite Access, Atlas, and temp/humidity sensors: Fully Supported
- Radios: RTL-SDR V4
- Radios: All other brands of weather stations broadcast on the same band. We built support for them, and tested them in simulation (data is available on the web) but can't run final checks on their hardware ourselves.
- Sensors: Calibration adjustments for sensors that are slightly off
- Sensors: Tested with AcuRite, All other brands of weather stations broadcast on the same band. We built support for them, and tested them in simulation (data is available on the web) but can't run final checks on their hardware ourselves.
- System service support for all the platforms I could test (Linux, Windows, MacOS)

### Services
- Acurite reporting (to their servers) supported (and optional)
- Cumulus support (weather db)
- CWOP support
- Influx DB
- MCP support for agenic inquiries
- MQTT support
- NWS or Open-Meteo Only operation for those with no sensors
- PS Weather support
- Webhook
- WeatherCloud support
- Weahter Underground support
- WeeWX support
- Windy support

### Misc
- Install made easy! https://github.com/akienm/CC0AC-Weather#install
- Home Assistant support (untested)
- Android apps to side-load: CC0AC Weather (dashboard + widget) and CC0AC Kiosk (wall display)
- Diagnostics file to help resolve issues
- Weather Records kept for as long as you want. Including NWS.


## Install

**How it gets its readings.** Your AcuRite Access hub already sends every reading
over your house network to AcuRite's server. The station is a program on a computer
in your house, and setup's **Find my hub** button tells the hub to send to that
computer instead; the station keeps each reading, and if you tick the box for it,
passes it on to AcuRite, so the AcuRite app keeps working. Nothing listens in on your network, and on Windows,
a Mac or Docker no cable goes from the hub to the computer. **The one thing it
needs: the computer is on the same network as the hub,** that is, on the same
router (Wi-Fi or cable, either is fine). A computer on another network, a guest
Wi-Fi or a VPN won't find the hub. (A Raspberry Pi or a spare Debian laptop can
take the hub's cable instead, if you'd rather; that's optional.)

**How to tell it's working.** On the setup page, **1 The hub** says
**"Working: last heard 2 minutes ago"** once readings arrive, and your sensors
appear below it to be named. The dashboard then shows your readings, and the
Status page (the link at the bottom of the dashboard) says when each sensor was
last heard. "Not found yet" means the hub hasn't been found on this computer's
network: check that both are on the same router. To remove it again:
[Uninstall](#uninstall).

**One program it carries (since 1.8).** The station uses
[qjs](https://github.com/quickjs-ng/quickjs) (QuickJS-ng, MIT licence) to build its
pages: the same small JavaScript file your browser runs to draw the dashboard, the
station runs with qjs to fill in the phone widget. It comes with the station
(`vendor/qjs`, 3.9 MB), exactly as QuickJS-ng released it and checked by its SHA-256
before it runs; nothing is downloaded for it. Installing or updating to 1.8 is saying
yes to it. If you'd rather not, stay on 1.7: turn automatic updates off (below,
[Looked after for you](#looked-after-for-you)) before 1.8 arrives, and the station
keeps working as it is. 1.7 gets no further updates.

- **Easiest:** a ready-made Raspberry Pi card, [below](#the-easy-way-a-ready-made-raspberry-pi-card).
- **A Windows computer, step by step:** [Start here on Windows](#start-here-on-windows).
- **Any other computer:** [one command](#other-computers-one-command).
- **By hand,** if you want to know every step: [Setup with an Access hub, by hand](docs/setting-up.md#setup-with-an-access-hub-by-hand).

## Start here on Windows

No typing, and nothing to know about networks.

1. **Download [CC0AC-Weather-Windows.zip](https://github.com/akienm/CC0AC-Weather/releases/latest/download/CC0AC-Weather-Windows.zip),**
   right-click it, choose **Extract All**, then double-click **install.bat** in the
   new folder. (If Windows says "Windows protected your PC": **More info**, then
   **Run anyway**.)
2. A blue window works for a few minutes: it installs Python (the language the
   station is written in) if it's missing, then the station.
3. Windows asks **"Do you want to allow this app to make changes to your device?"**
   Click **Yes**. That lets your hub and your phone reach the station, from your
   own house network only.
4. Your web browser opens the setup page. Under **1 The hub**, click **Find my hub**,
   then **Send its readings here**. The hub restarts, and within a few minutes the
   page says **"Your hub is talking to us"**. Changed your mind? **Undo** sends it
   back to AcuRite.
5. Answer the rest of the page (your sensors' names, your town) and press **Save**.

The computer is the station: leave it on, and it starts by itself when you log
on. To see the weather on your phone, open the address the setup page shows
(something like `http://192.168.1.20:12345`) in the phone's browser while it's
on your home Wi-Fi; on Android, **Add to Home screen** makes it an app
or install the app ([On Android](#on-android-the-weather-app-and-the-kiosk)).

If you want the AcuRite app to keep working, tick the box on the setup page's hub
step: the station then passes each of the hub's posts on to AcuRite, and the
AcuRite app and its Weather Underground upload carry on. Or leave it off and let
the station upload to Weather Underground itself. If the computer gets
a new address from your router, the station tells the hub within the hour.

## Other computers: one command

Every installer below sets up the same program and then hands it to a small
boot loader that starts it and keeps it patched
([UPDATES.md](UPDATES.md)). Each is safe to run again, and running it again
takes the newest version. When it finishes it
prints an address: open it and answer the setup page.

| Computer | Run this | Notes |
|---|---|---|
| **A Pi already running Raspberry Pi OS** | `curl -fsSL https://raw.githubusercontent.com/akienm/CC0AC-Weather/main/setup/install.sh \| sudo bash` | Takes over the Pi's network port for the hub, unless the Pi itself is plugged into your router there (`--no-hub-network` to be sure) |
| **Debian or Ubuntu** (an old laptop works well) | the same line | Lists the wired ports your network isn't on and asks which one the hub's cable goes into; Enter for none. Stops if no other port reaches the internet. Without a terminal to ask: `--hub-network PORT` |
| **Mac** | the same line **without** `sudo` | Needs Python 3 from python.org or Homebrew; runs while you're logged in. Untested: no Mac to test on |
| **Windows 10/11** | download [CC0AC-Weather-Windows.zip](https://github.com/akienm/CC0AC-Weather/releases/latest/download/CC0AC-Weather-Windows.zip), unzip it, double-click `install.bat` ([step by step](#start-here-on-windows)) | Installs Python if it's missing (winget, else python.org's installer), asks once to let the hub and phones through the firewall, starts when you log on, and opens the setup page. Tested on Windows 11 through a hub-style upload |
| **Docker** (anything) | `cd setup/docker && docker compose up -d` in a copy of this project (a git clone or the zip). The station updates its own code; to update the image too, run `docker compose up -d --build` in a newer copy's `setup/docker`, which finds the same volume | Readings and settings in the volume `cc0ac-weather-data`. Tested to the setup page on Docker Desktop, Windows 11, and by a station keeper running it with a hub on Linux, updating itself 1.4.18 → 1.5.2 |

Any of them can hear the hub over your house network: the setup page's
**Find my hub** points it at the computer
([A. Change the hub's server name](docs/setting-up.md#a-change-the-hubs-server-name), done for you).
Only a Pi or a Debian machine with a spare wired port can take the hub's
cable. A laptop usually has one network port, and it's the one it reaches your
network by; a USB network adapter adds a second, for the hub. The adapter's
port has a name like `enx00e04c680001` (`ip -br link` lists them), and the
installer offers it by that name. A laptop's own screen and keyboard then serve
as the station's console, and its battery rides out a power cut. Everything else uses the radio dongle, a console upload from another
brand, or the **internet's weather** (no station at all: `[online]` in the
settings, see [UPDATES.md](UPDATES.md)).

From a copy of the project, add `--source .` (Windows: `-Source .`) to install
that copy instead of downloading the newest release. The old
`setup/install-pi.sh` still works and runs `install.sh`.

## The easy way: a ready-made Raspberry Pi card

No programming and no router settings. You put a ready-made card in a
Raspberry Pi, plug the hub's network cable into the Pi instead of your router,
and answer one page in your web browser. The Pi then sits between the hub and
the internet: it keeps every reading, and if you tick the box for it, passes each
one on to AcuRite, so the AcuRite app and Weather Underground carry on as before.

**You need:**

- A Raspberry Pi with **both** a network port and Wi-Fi: Pi 3 B+, Pi 4, Pi 400
  or Pi 5 (not a Pi Zero, which has no network port). Its power supply.
- A microSD card, 16 GB or more (it gets erased).
- A computer to write the card from, and your Wi-Fi name and password.
- Your AcuRite Access hub and its network cable.

**Steps:**

1. Download `cc0ac-weather-<date>.img.xz` from this project's
   [Releases page](https://github.com/akienm/CC0AC-Weather/releases/latest).
2. Install **Raspberry Pi Imager** from <https://www.raspberrypi.com/software/>
   and open it.
3. *Choose Device*: your Pi. *Choose OS*: scroll to the bottom, **Use custom**,
   and pick the file you downloaded. *Choose Storage*: the microSD card.
4. Press **Next**. When it asks about OS customisation, choose **Edit settings**:
   - Make up a username and password (you'll rarely need them).
   - Tick *Configure wireless LAN*: your Wi-Fi name, password and country.
   - Set your time zone.
   - Leave the hostname as it is (`cc0ac-weather`).

   Save, then **Yes** to write the card. It takes a few minutes.
5. Put the card in the Pi. Unplug the hub's cable from your router and plug it
   into the Pi's network port. Power the Pi on.
6. Wait about five minutes (the first start is the slowest), then on a computer
   or phone on your Wi-Fi open **<http://cc0ac-weather.local/>**. The setup
   page finds the hub and lists your sensors. Name them, paste in your
   location, set up a phone alert if you like, and press **Save**.

That's it: the dashboard is at the same address, and the charts are linked from it.

## On Android: the weather app, and the kiosk

There are two Android apps, both on the [app release](https://github.com/akienm/CC0AC-Weather/releases/tag/android-v3.4)
([android/README.md](android/README.md) has the details):

- **CC0AC Weather** (`cc0ac-weather.apk`), for your own phone. It opens on your
  station's dashboard, and its widget puts the temperature now and how it feels on
  the home screen, and, as you make it bigger, today's high and low, the wind, the
  next few hours and the rest of the week. Open the APK on the phone to install
  it, open the app and give it the station's address. **⋮ > Put a widget on the
  home screen** adds the widget; tapping the widget opens the app. It needs
  Android 8 or newer.
- **CC0AC Kiosk** (`cc0ac-kiosk.apk`), which turns a spare phone into a wall
  display of the weather page. Open it, give it the station's address and tap
  **Start kiosk mode**; Android asks whether to make it the home screen and pin
  it. Back leaves it. For a display nobody can leave, lock it from a computer
  ([more below](docs/setting-up.md#wall-displays-old-android-phones-as-weather-kiosks)): download
  `cc0ac-kiosk.apk` and `setup-phone.sh` into one folder and run

      ./setup-phone.sh --apk cc0ac-kiosk.apk --url http://cc0ac-weather.local/

  The phone has to be freshly reset and plugged in by USB, with USB debugging on,
  because Android only lets an app lock a phone down that way. A locked kiosk
  refuses app installs, so to update it, download the newer APK and run the same
  command again. A kiosk set up with an earlier version takes it as an update
  and stays a kiosk.

**Used the widget from the app before version 3?** That was the kiosk app, which
no longer has the widget. Install CC0AC Weather, put its widget on the home
screen, then uninstall the old one.

**Away from home the app needs a way in.** It reads the station directly, so
on mobile data or someone else's Wi-Fi it works only if you've set up Tailscale
(or similar) or a port forward; see
[Seeing it from outside your house](docs/setting-up.md#seeing-it-from-outside-your-house).

The releases can be watched with [Obtainium](https://obtainium.imranr.dev/): add
`https://github.com/akienm/CC0AC-Weather` and set *Filter release titles by
regular expression* to `Kiosk`, so it skips the card-image releases (the apps'
releases keep "Kiosk" in their titles), and choose which APK to follow. It tells
you when there's a new version. Obtainium runs on an ordinary phone, not on the
kiosk itself.

## On an old Kindle: an e-ink weather screen

A jailbroken e-ink Kindle can sit on a shelf showing the weather now, the
forecast and every room, redrawn every five minutes. The Kindle does all the
drawing itself, so the station does no extra work. Jailbreaking is the hard
part, and others document it; [examples/kindle/README.md](examples/kindle/README.md)
points you there, then shows how to copy our two "books" over and set the
station's address.

## Troubleshooting

**If <http://cc0ac-weather.local/> doesn't open:** some Android phones and
older Windows PCs don't understand `.local` names. Look in your router's list
of connected devices for `cc0ac-weather` and open its address instead (for
example `http://192.168.1.37/`).

**If something goes wrong,** plug the hub's cable back into your router. The
hub works exactly as before; nothing on it was changed.

**Phone alerts.** The setup page can send a message to your phone (through the
free ntfy app) or an email when readings stop, and another when they're back.
To hear about the Pi itself losing power, add a free healthchecks.io check on
the same page.
It can also warn about the weather itself: frost, heat, a falling barometer
and lightning close by, and about the
station: that it started or was stopped, that one sensor has gone quiet, or that
a reading was held back as impossible (see [Weather alerts](docs/using-it.md#weather-alerts)).

## Uninstall

Uninstalling sends your hub back to AcuRite **first**, the same as **Undo** under
**1 The hub** on the setup page, so the AcuRite app and its Weather Underground
upload keep working. Then it stops the station and removes it. Your readings and
settings are kept unless you ask, so installing again carries on from them.

- **Windows:** double-click **uninstall.bat** in the folder you unzipped (or
  download [CC0AC-Weather-Windows.zip](https://github.com/akienm/CC0AC-Weather/releases/latest/download/CC0AC-Weather-Windows.zip)
  again: it's in there beside install.bat). It asks whether to keep your readings, and
  Windows asks once more **"allow changes?"** to remove the firewall rule.
  The readings are kept in `%LOCALAPPDATA%\CC0AC-Weather\station`.
- **Debian, Ubuntu or a Pi installed with the one command:**
  `sudo python3 /opt/cc0ac-weather/bootloader.py uninstall`. It removes the
  service and every file the installer wrote outside its folder (each one still
  marked as the installer's; a file you've changed by hand stays), and undoes the
  hub port's network settings if it had one: plug the hub's cable back into your
  router, and restart the computer to finish. The readings are kept in
  `/var/lib/cc0ac-weather`; add `--everything` to delete them and the
  `cc0ac-weather` user too. Packages it installed (`rtl-433`, `smartmontools`,
  `smbclient`, `dnsmasq`) stay; `sudo apt remove` takes them away.
- **Mac:** `python3 ~/Library/Application\ Support/CC0AC-Weather/bootloader.py uninstall`
  (add `--everything` to delete the readings too). \*
- **Docker:** press **Undo** under **1 The hub** on the setup page, then
  `docker compose down` in `setup/docker`; `docker volume rm cc0ac-weather-data`
  deletes the readings and settings too.
- **The ready-made Pi card:** the card *is* the station. Plug the hub's cable back
  into your router; the hub works exactly as before. Write a new card to use the
  Pi for something else.

If a hub can't be reached to send it back (it's unplugged, say), the uninstall
stops and says so, rather than leave the hub sending to a computer that's gone.
Set its **Server Name** back to `atlasapi.myacurite.com` on its own page
(`http://HUB/`), or add `--leave-hub`.

## Looked after for you

- **Updates.** Setup asks one question: install security fixes and small
  repairs by itself, or leave it alone. Each new version is tried and rolled
  back if it doesn't work. When a new version is out, the setup page says
  🟢 **Update available** with an **Update now** button, so you needn't wait
  for the weekly check. To turn updates off later, open the settings page
  (`/config`) and set `automatic = no` under `[station.updates]` (`[updates]`
  before 1.8), then Save. [UPDATES.md](UPDATES.md) has the details.
- **Disks.** Once a day it asks each disk about its own health (SMART) and
  says so on the dashboard, and by phone alert, when one is failing.
- **Backup.** Once a week, if you name a folder, a Windows share
  (`\\server\share\folder`), an SFTP server (`sftp://me@server/folder`) or an
  FTP server (`ftp://me@server/folder`) in setup, it copies the settings and every reading there and keeps the newest 8.

**Want a helper?** If you use Claude Code or another AI coding assistant on the
Pi, point it at [SETUP-FOR-CLAUDE.md](SETUP-FOR-CLAUDE.md).

To build the card image yourself: `sudo setup/build-image.sh` on a 64-bit Pi.

## What it runs on, and what's been tested

"Tested" here means run, not read: something happened and we watched it.

| | Tested | Written, not yet tested |
|---|---|---|
| **Station** | AcuRite Access hub with an Atlas and indoor towers, in a house every day since 4 October 2026 | smartHUB; the 5-in-1, Iris and other AcuRite sensors |
| **Radio (no hub)** | RTL-SDR Blog V4 dongle hearing AcuRite sensors, live; 13 other models from recorded radio | the rest of [SUPPORTED.md](SUPPORTED.md) |
| **Other brands' consoles** | — | Ambient Weather, Ecowitt and Wunderground-format uploads |
| **No station** | the test suite only | the National Weather Service (US) or Open-Meteo (anywhere) as the only source: `[online]`, see [UPDATES.md](UPDATES.md#internet-weather-a-station-with-no-station) |
| **Computer** | Raspberry Pi 400, Raspberry Pi OS (Debian 13); an Ubuntu laptop | other Pis (3 B+, 4, 5), Mac, Windows, Docker |
| **Installing** | the boot loader's install, update and roll-back, in a test folder; Docker's first start on Windows 11 | the card image and the installers end to end on a fresh machine |
| **Android apps** | the widget (2.x) on a Pixel 8 Pro (Android 17) with a live station; CC0AC Weather 3.0 (dashboard, widget) and CC0AC Kiosk 3.0 (from the phone, and locked, updated from a locked 2.1) on the Android 16 emulator with a live station | CC0AC Weather 3.0 on a real phone; the kiosk on a real phone |
| **Weather networks** | — | Windy, PWSweather, Weathercloud, CWOP with real accounts |
| **MCP** | a test client over the network | Claude Desktop through `mcp-remote` |

[SUPPORTED.md](SUPPORTED.md) has every brand and model, and how sure we are of each.

## Credits, the name, and the license

Designed by Akien MacIain; built by Claude Code, Anthropic's AI coding assistant.
Akien decides what it should be and checks it in his own house; Claude writes the
code, the tests and this README.

**The name.** It began as a fix for one AcuRite station. In Akien's other project,
an attempt to give Claude a memory like a person's, he works with Claude the way
he would with a colleague, and over time that colleague picked up a name of its
own: **cc0**. When the project went public, it was named after its builder rather
than its maker's product: cc0 plus AC for AcuRite, cut down to **CC0AC** so the
brand name isn't spelled out. It has since learned to read nearly every weather
station whose radio is published, so the AC is history now, but by then the name
was out in the world.

MIT license, see `LICENSE`. Free, and it stays free. If it's useful to you and
you'd like to say so, Akien has a tip jar at [ko-fi.com/akien](https://ko-fi.com/akien).

## Trademarks, your own risk, and no warranty

**Trademarks.** AcuRite is a trademark of Chaney Instrument Co. Ambient Weather,
Ecowitt, Fine Offset, Bresser, La Crosse, Oregon Scientific, Weather Underground,
Windy, PWSweather, Weathercloud, CWOP, Home Assistant, Raspberry Pi, Docker,
Windows, macOS, and every other product or company name in this project are
trademarks of their owners. They are named only to say which hardware and
services this works with. No logos are used, and naming a brand does not mean
its owner sponsors, endorses, supports, or is connected to this project in any
way. CC0AC-Weather is an independent, unofficial, free project.

**Your hardware, your choice.** Everything here runs on your own computer, on
your own network, with a station you own. Pointing a hub at this program
changes one hub setting (method A, which can be undone in one command) or only
where your own network sends the hub's traffic (method B, where the hub's
settings never change). Neither changes the hub's firmware. Passing readings
on to AcuRite is optional (`[acurite]`). If you use any manufacturer's or
service's cloud, app, or account, their terms still apply to you, and keeping
to them is up to you.

**It may stop working.** A manufacturer can change its firmware, servers, or
data formats at any time, and this program may then stop working, partly or
completely, until it is updated, if it can be updated at all.

**Support comes from here, not from them.** Please don't ask AcuRite or any
other manufacturer's support for help with this project; they didn't make it
and can't support it. Open an issue on this repository instead.

**Not for safety.** Readings, forecasts, and alerts shown here may be late,
missing, or wrong. Don't rely on them to protect life or property. For warnings,
use official sources such as the National Weather Service.

**No warranty.** As the MIT license in `LICENSE` says, this software is provided
"as is", without warranty of any kind, and its authors are not liable for any
claim, damage, or other liability arising from it or its use. You use it at
your own risk.
