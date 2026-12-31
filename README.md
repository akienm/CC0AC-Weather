# CC0AC-Weather

*An independent project. Not affiliated with, endorsed by, or supported by
AcuRite, Chaney Instrument Co., or any other company named here. See
[Trademarks, your own risk, and no warranty](#trademarks-your-own-risk-and-no-warranty).*

**Contents:**
[What it's for](#what-its-for) ·
[Pictures](#pictures) ·
[What it does, alpha order](#what-it-does)

**Using it:**
[Install](#install) ·
[Other computers](#other-computers-one-command) ·
[The ready-made Pi card](#the-easy-way-a-ready-made-raspberry-pi-card) ·
[Looked after for you](#looked-after-for-you) ·
[Setup by hand](#setup-with-an-access-hub-by-hand) ·
[What it runs on](#what-it-runs-on-and-whats-been-tested) ·
[The dashboard](#the-dashboard) ·
[Charts](#charts) ·
[Records and normals](#records-and-normals) ·
[Barometer outlook](#barometer-outlook) ·
[In another page](#putting-the-dashboard-in-another-page) ·
[Publishing](#publishing-to-a-web-server) ·
[Settings in the browser](#settings-in-the-browser) ·
[The status page](#the-status-page) ·
[NOAA summaries](#noaa-climate-summaries) ·
[Reports](#daily-weekly-and-monthly-reports) ·
[Sensors](#sensors-names-icons-and-links) ·
[Making it yours](#making-it-yours) ·
[Units](#units) ·
[Calibration](#calibration) ·
[Readings that can't be right](#readings-that-cant-be-right) ·
[MQTT and Home Assistant](#mqtt-and-home-assistant) ·
[Webhook and InfluxDB](#webhook-and-influxdb) ·
[AI assistants (MCP)](#asking-an-ai-assistant-mcp) ·
[Weather networks](#weather-networks) ·
[Weather alerts](#weather-alerts) ·
[Older readings](#bringing-in-older-readings) ·
[Theory of operation](#theory-of-operation) ·
[Radio capture](#radio-capture-no-hub) ·
[Other brands](#other-brands-consoles-no-radio) ·
[When something reads wrong](#when-something-reads-wrong) ·
[Wall displays](#wall-displays-old-android-phones-as-weather-kiosks) ·
[What leaves your house](#what-leaves-your-house) ·
[Seeing it from outside](#seeing-it-from-outside-your-house)

**Building on it:**
[Contributing and architecture](#contributing-and-architecture) ·
[Files](#files) ·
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
- **By hand,** if you want to know every step: [Setup with an Access hub, by hand](#setup-with-an-access-hub-by-hand).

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

The hub keeps sending to AcuRite too, through the station, so the AcuRite app
keeps working, and so does its Weather Underground upload. If the computer gets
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
([A. Change the hub's server name](#a-change-the-hubs-server-name), done for you).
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
the internet: it keeps every reading and passes each one on, so the AcuRite app
and Weather Underground carry on as before.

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
  ([more below](#wall-displays-old-android-phones-as-weather-kiosks)): download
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
[Seeing it from outside your house](#seeing-it-from-outside-your-house).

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
and lightning close by (see [Weather alerts](#weather-alerts)), and about the
station: that it started or was stopped, that one sensor has gone quiet, or that
a reading was held back as impossible (see [About the station](#about-the-station)).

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

## Setup with an Access hub, by hand

There are two ways to get the hub's readings to this program. Install the
program first; it is the same for both.

| | **A. Change the hub's server name** | **B. Plug the hub into the Pi** |
|---|---|---|
| Hardware | Any Linux box that stays on | A Raspberry Pi (or any Linux box) with a spare Ethernet port, on Wi-Fi |
| Hub settings | Changed to name your box | Left exactly as they came |
| Router | Forward port 443 to your box | Nothing (optionally a port for the dashboard) |
| If your box is down | The hub keeps uploading to Weather Underground; AcuRite's app stops | The hub is offline: no AcuRite, no Weather Underground |
| Setup effort | Five minutes | About half an hour |

**A** is the quick one. **B** is what the author runs: the hub never knows
anything changed, a factory reset of the hub doesn't undo it, and nothing on
the internet can reach the hub.

**More than one hub?** Use **A** for each of them: point every hub's server name
at the same computer and list their IDs in `hub_id`, comma-separated
(`hub_id = 24C86E0B0000, 24C86E0B1111`). Each hub then has its own reception
figure on the cards ("hub 1 100% · hub 2 96%") and its own notice if it goes
quiet. **B** is for one hub: its cable has one port to go into.

### Install the program

You need: Python 3.8+ and openssl (both come with Raspberry Pi OS).

```bash
git clone https://github.com/akienm/CC0AC-Weather ~/dev/src/CC0AC-Weather
mkdir -p ~/.cc0ac-weather
cp ~/dev/src/CC0AC-Weather/config.ini.example ~/.cc0ac-weather/config.ini
```

Edit `~/.cc0ac-weather/config.ini`: `folder` under `[station]`, a section per sensor, named by
its ID, with its `title` (see [Sensors: names, icons and links](#sensors-names-icons-and-links)), `hub_id` under `[hub]` (the hub's MAC, from its local web page),
and `[web] enabled = true`. On its first start the station moves these settings
into files beside it (see [Where your settings live](#where-your-settings-live));
from then on, edit those, or use the settings page. Settings that a later update
brings are added at their defaults (every upload off), so the files always list
every option there is. Then install the service:

```bash
sudo cp ~/dev/src/CC0AC-Weather/cc0ac-weather@.service /etc/systemd/system/
sudo systemctl enable --now cc0ac-weather@$USER
```

Find the hub's address on your router's client list (it shows up as
`W550-…` or similar) and open `http://HUB_IP/` in a browser. That page lists
the hub's ID (its MAC), every sensor ID it hears, and its current settings.

### A. Change the hub's server name

**The setup page does this for you** (1.7.2): under **1 The hub**, **Find my hub**
looks for it on your house network and **Send its readings here** sets its server name
to this computer's address spelled for [sslip.io](https://sslip.io), a free public
name service (`192.168.1.20` becomes `192-168-1-20.sslip.io`), keeping its Weather
Underground settings. No router setup. A router that refuses such names ("DNS
rebinding protection") is named on the page; then use the steps below, or B.

By hand, you also need a router that can forward port 443.

0. **The hub is on by default** (1.4.2 and later, on every platform). If it was
   switched off, open the setup page, tick **"I have an AcuRite Access hub"** and
   save. With no hub, untick it there and save. While it's off the log says "No source switched on" and nothing listens
   on 443.

1. **Give the hub a hostname that reaches this box.** The hub accepts only a
   name, not an IP address. If your router can't serve local names, use your
   public hostname (your ISP's reverse-DNS name, or a free dynamic DNS name)
   and forward **port 443** on the router to this box.
2. **Change the hub's server setting.** Its web form is read-only in a
   browser, but the hub accepts a direct POST. Send *all five* fields, or its
   Weather Underground settings are blanked (read the current values from the
   hub's page first):

   ```bash
   curl -d 'ser=YOUR.HOST.NAME&id=WU_STATION_ID&ps=WU_PASSWORD&dev1=ATLAS_ID&ele=ELEVATION' \
        http://HUB_IP/config.cgi
   ```

   To undo, send the same with `ser=atlasapi.myacurite.com`.
3. Watch `journalctl -u cc0ac-weather@$USER -f`: within 5 minutes a line per
   sensor appears, and every raw request is kept in `~/.cc0ac-weather/hub-raw/`.

   **To test before pointing the hub:** `curl -k -i https://YOUR.HOST.NAME/`
   should answer `404 not found`. That 404 is the station listening (it records
   only the hub's own path). No answer, or a 502 from a proxy, means nothing is
   listening yet.

   **Behind a reverse proxy** (Nginx Proxy Manager, Caddy, Traefik): forward
   to the station's port 443 with scheme **https**, and accept its self-signed
   certificate. The name has to resolve to the proxy for the hub itself, through
   the DNS server the hub gets from your router; a name only your PC resolves
   won't reach it. The hub speaks old TLS (1.0/1.1); if the proxy refuses it,
   forward 443 straight to the station instead.

### B. Plug the hub into the Pi

The hub's Ethernet cable goes into the Pi instead of your router, and the Pi
reaches your network over Wi-Fi. A laptop or PC works the same way with a
second wired port (a USB network adapter): below, read `eth0` as the hub's port
and `wlan0` as the one your network is on, whatever `ip -br link` calls them.
The installer does all of this by itself (`--hub-network PORT`). The Pi then plays router for the hub. It gives
the hub an address, and when the hub asks where `atlasapi.myacurite.com` is,
the Pi answers "here". Every other name the hub looks up gets the real answer,
so its Weather Underground uploads (and its clock) pass straight through the
Pi to the internet. The hub's settings never change.

    sensors ──radio──▶ hub ──cable──▶ Pi eth0 (192.168.77.1)
                                       ├─ "atlasapi.myacurite.com" → this program → AcuRite
                                       └─ everything else (Weather Underground) → Wi-Fi → internet

Commands below are for Raspberry Pi OS (Debian 12/13, NetworkManager). The
example uses a private network, `192.168.77.0/24`, that is unlikely to clash
with yours; any private range works.

1. **Get the Pi on Wi-Fi first** (Raspberry Pi Imager can set it up), and
   install the program as above. Set `hub_id` in `config.ini`.

2. **Give the cable port a fixed address, and keep it from becoming the
   Pi's way to the internet:**

   ```bash
   sudo nmcli con add type ethernet ifname eth0 con-name hub \
        ipv4.method manual ipv4.addresses 192.168.77.1/24 \
        ipv4.never-default yes ipv6.method disabled
   ```

3. **Hand the hub an address, and answer AcuRite's name with the Pi.**
   `sudo apt install dnsmasq`, then `/etc/dnsmasq.d/cc0ac-hub.conf`:

   ```ini
   # DHCP and DNS for the hub, on the cable port only.
   interface=eth0
   except-interface=lo
   # bind-dynamic, not bind-interfaces: at boot dnsmasq can start before the cable
   # port exists, and bind-interfaces then quits for good (the hub goes dark).
   bind-dynamic
   dhcp-range=192.168.77.50,192.168.77.99,12h
   dhcp-option=option:router,192.168.77.1
   dhcp-option=option:dns-server,192.168.77.1
   # The hub's server name answers with this Pi; every other name passes through.
   address=/atlasapi.myacurite.com/192.168.77.1
   ```

   `sudo systemctl restart dnsmasq`. dnsmasq serves the cable port only. The
   Pi itself still asks your router for names, so when this program relays to
   AcuRite it reaches the real server, not itself.

4. **Let the hub out through the Pi.** Turn on forwarding:

   ```bash
   echo net.ipv4.ip_forward=1 | sudo tee /etc/sysctl.d/90-cc0ac-forward.conf
   sudo sysctl --system
   ```

   Then replace `/etc/nftables.conf` with this (it also closes the Pi to
   everything except what's listed), and `sudo systemctl enable --now nftables`:

   ```
   #!/usr/sbin/nft -f
   # wlan0 = your network. eth0 = the hub's cable (192.168.77.0/24).
   flush ruleset

   table inet cc0ac {
       chain input {
           type filter hook input priority filter; policy drop;
           iif lo accept
           ct state established,related accept
           ct state invalid drop
           meta l4proto { icmp, ipv6-icmp } accept
           tcp dport 22 accept comment "ssh"
           udp dport { 68, 546 } accept comment "the Pi's own DHCP replies"
           iifname "wlan0" tcp dport 12345 accept comment "dashboard"
           iifname "wlan0" udp dport 5353 accept comment "mDNS: yourpi.local"
           iifname "eth0" tcp dport 443 accept comment "the hub's uploads"
           iifname "eth0" udp dport { 53, 67 } accept comment "the hub's DNS and DHCP"
           iifname "eth0" tcp dport 53 accept
       }
       chain forward {
           type filter hook forward priority filter; policy drop;
           ct state established,related accept
           iifname "eth0" oifname "wlan0" meta nfproto ipv4 accept comment "the hub out to the internet"
       }
   }

   table ip cc0ac_nat {
       chain prerouting {
           type nat hook prerouting priority dstnat;
           # The hub sometimes ignores the DNS server DHCP gave it and asks 8.8.8.8,
           # then uploads straight to AcuRite. These send its DNS and its uploads
           # to the Pi whatever server or address it picked.
           iifname "eth0" udp dport 53 dnat to 192.168.77.1
           iifname "eth0" tcp dport 53 dnat to 192.168.77.1
           iifname "eth0" tcp dport 443 dnat to 192.168.77.1
       }
       chain postrouting {
           type nat hook postrouting priority srcnat;
           oifname "wlan0" masquerade
       }
   }
   ```

   Keep the `tcp dport 22` line or you lock yourself out of ssh.

5. **Move the cable.** Unplug the hub from your router and plug it into the
   Pi. If you had used method A before, put the hub's server name back to
   `atlasapi.myacurite.com` (all five fields, as in A step 2). Then check:

   ```bash
   journalctl -u dnsmasq -f            # the hub asks for and gets an address
   journalctl -u cc0ac-weather@$USER -f  # a line per sensor within 5 minutes
   ```

   The hub's own page is now at `http://192.168.77.5x/` from the Pi only
   (`curl` it there, or use an ssh tunnel). To undo everything, plug the hub
   back into your router.

To see the dashboard from outside your house, forward one port on your router
(for example 12345) to the Pi's Wi-Fi address, nothing else.

### If Weather Underground stops

The hub doesn't upload to Weather Underground itself: AcuRite does, from what
the hub sends it, if Weather Underground is linked in My AcuRite. Since 1.8.14
the station can do it instead (`[weather_underground]`), with its own checks
first; with both on, the status page asks which of the two should (see
`[acurite]`), so no reading arrives twice. If wunderground.com stops
showing new readings while the dashboard is fine, the usual cause is the
password: it must be the **station key** shown under My Devices on
wunderground.com, not your account password (and not an older key from a
previous signup). A wrong key gets `401 unauthorized` back every few seconds.
Test a key without sending any data:

```bash
curl 'https://rtupdate.wunderground.com/weatherstation/updateweatherstation.php?ID=YOUR_STATION&PASSWORD=YOUR_KEY&dateutc=now&action=updateraw'
```

`success` means the key is right; then set it on the hub (all five fields, as
in A step 2, with `ser=atlasapi.myacurite.com` if you use method B).

### Things learned the hard way

Measured on firmware 051: the hub uses TLS 1.0/1.1 and
doesn't check the certificate (a self-signed one is generated for you); it
sends POST with everything in the query string; AcuRite rejects relayed
readings unless the hub's own `Atlas/<fw>` User-Agent is passed along; and
if the hub gets an error back it resends the same reading forever. AcuRite's
answer is always the time zone or `{}` (70,085 posts in a month), so since
1.8.14 the station answers the hub itself, at once, and passes the post on
to AcuRite afterwards.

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

### The dashboard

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

### How the forecast has done here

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

### Charts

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

### Records and normals

A Records card on the dashboard sets today against normal: the high and low
beside the 1991-2020 normals for the date, and the month's and the year's rain so
far beside the normal month-to-date and year-to-date. A station whose records
begin partway through the year says "since" the day they begin, and its year's
rain is set against the normal for those same days, so a station new in October
isn't shown as dry. Readings brought in with `--import` fill the year out. Below that come the station's records for this month,
this year and all time: hottest, coldest, highest gust, wettest day and the
pressure range, each with its date. Records count from the station's first
reading here, or from older readings brought in with `--import` (see
[Bringing in older readings](#bringing-in-older-readings)), and the card says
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

### Barometer outlook

The outdoor card has an **Outlook** row: a short forecast such as "Fine,
becoming less settled" worked out on the spot, with no internet, from the
barometer, its 3-hour trend, the wind direction and the season. This is the
Zambretti forecaster, a dial for barometers from the 1910s. It is roughly
right three times in four for the next 12 hours, and it is often less right
than a real forecast. It appears once there are 3 hours of pressure readings,
and south of the equator it reverses the wind and the seasons.

### Choosing what the dashboard shows

The setup page's **What the dashboard shows** lists the dashboard's panes:
tick the ones to show and put them in order with the arrows. Your own sensors
can come first, above the forecast. Warnings and advisories always stay at
the top. Below that, tick the lines the **Outdoor temperature** chart draws:
Dew point off, for example, leaves the temperature more room. A line left off
still shows in the chart's legend, struck through; click its name there to
see it until the page reloads. Any line on any chart can be hidden that way.

In display.ini it is the `[display.layout]` section (shown here by its short name):

```ini
[layout]
dashboard = rooms, outdoor, hourly, daily, sky, climate, air, quakes
outdoor_chart = temp, low, high, feels_like, sensors
```

Unset, the dashboard and the chart show everything, in the usual order. This
is the first step of a bigger plan, every surface (kiosk, widget, Kindle)
laid out the same way: [SPEC.md](SPEC.md).

### Putting the dashboard in another page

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

### Publishing to a web server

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

### Settings in the browser

`http://THIS_BOX:12345/config.cgi` shows all the settings in one large pane, with
Save and Revert. Save checks the text still reads as an ini file (a missing
section header, a repeated section or option, a heading that isn't under
`station`, `source`, `process` or `display`, or a broken `%(name)s` is refused
with the line it's on), puts each section back in its file, keeps each old file
as `<name>.previous`, and restarts the service, so a change takes effect at once.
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

### Where your settings live

The settings are files in the station's folder (`~/.cc0ac-weather/`, or wherever
config.ini was), split by what they are about, and each section is headed by its
full name ([NAMES.md](NAMES.md) is the dictionary of every name):

| File | Holds | For example |
|---|---|---|
| `wrangler.ini` | the wrangler (the station) itself | `[wrangler]` (its name, place and `folder`), `[wrangler.units]`, `[wrangler.web]`, `[wrangler.updates]` |
| `database.ini` | its one database | `[database]` `file` (unset: weather.db in the folder) |
| `source_plugin.ini` | the source plugins, which carry readings in | `[source_plugin.acurite_access]` (the hub), `[source_plugin.rtl_433]` (the radio), `[source_plugin.weather_service]`, `[source_plugin.usgs_quakes]` |
| `source.ini` | the sources, what emits | each sensor: `[source.sensor.00001234]`, `[source.sensors]`, your own `[source.river]` fetches |
| `process.ini` | what works things out | `[process.alerts]`, `[process.alert_rules]`, `[process.calibration]`, `[process.climate]`, `[process.publish]`, `[process.backup]` |
| `output_plugin.ini` | the output plugins, which send readings out | `[output_plugin.weather_underground]`, `[output_plugin.windy]`, `[output_plugin.mqtt]` |
| `display.ini` | how they're shown | `[display.layout]`, `[display.outdoor_rows]`, `[display.buttons]` |

Every setting inside means what it did. This README, and older notes, often name a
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

### The status page

`http://THIS_BOX:12345/status` shows how the station itself is doing, and the
dashboard links to it at the bottom (from your own network only). It shows:

- how long the program and the computer have been up, the newest reading, how
  far back the history goes and how big it is, and the last backup;
- anything that needs looking after: a failing disk, a failed backup, a low
  battery in a sensor or the hub;
- each sensor: when it was last heard, its battery, how well each receiver
  hears it, and links to that sensor's own lines in each raw log;
- each receiver (the hub, the radio, a console) and its raw logs by day;
- everything the station sends to other services (weather networks, MQTT, the
  relay to AcuRite, the forecast and alert fetches, your alerts): when it last
  went, whether it worked, what came back, and a log of each try by day.

Anything unheard for 15 minutes shows in red. Every log opens as it is on disk,
in a new window. The send logs (`sent/<service>/<date>.log` beside config.ini)
keep a month; they hold the answer each service gave, never the keys sent.

### NOAA climate summaries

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

### Daily, weekly and monthly reports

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

### Sensors: names, icons and links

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

### Making it yours

**Name.** `[station] name = Hilltop Weather` puts your station's name in the
heading and the browser tab of every page.

**Colors.** All the colors and the font are in `theme.css`: background, cards,
text, the accent color, warnings, and one color per chart line. Make a folder
for your own files, name it in the settings (`pages` under `[station.web]`), copy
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

### Units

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

### Calibration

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

### Readings that can't be right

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
  for the hub and the other way round. When both hear the same broadcast, both
  copies are kept for now.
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

## Bringing in older readings

Readings from before this station can be brought into `weather.db`, so the
charts and records reach back further:

```
python3 acurite-capture.py --import ~/weewx.sdb           # a WeeWX database
python3 acurite-capture.py --import export.csv            # a CSV file
python3 acurite-capture.py --import ~/CumulusMX/data       # Cumulus
python3 acurite-capture.py --import wu --wu-station KXXMYTOWN12 \
        --wu-api-key YOUR_KEY --from 2023-01-01           # Weather Underground
```

- **WeeWX:** its SQLite database, read without changing it, in any of WeeWX's
  unit systems.
- **CSV:** this program's own `history.csv` (each row keeps its sensor), a
  Weather Underground table export, or most station software's exports. Columns
  are recognised by their names (Temperature, Humidity, Wind Speed, Pressure,
  Dewpoint and the like, with units such as "°F" in the cells allowed). Add
  `--metric` when the numbers are °C, km/h, hPa and mm.
- **Cumulus** (MX or the older Cumulus 1): its `data` folder, the Cumulus
  folder above it, or one month's log such as `Oct24log.txt`. The units are
  read from `Cumulus.ini` beside it. Without one, they are taken as Cumulus's
  own defaults (°C, m/s, hPa, mm), or with `--metric` km/h for the wind, as
  Cumulus MX has defaulted to since 3.12; the import says which it used.
  Rain is counted from midnight, as the hub counts it.
- **Weather Underground:** your station's daily summaries, one day per request,
  with the API key from your Weather Underground account (Member Settings → API
  Keys). Give `--from` and optionally `--to` (default yesterday).

Everything but your own `history.csv` goes to one sensor: `--sensor <ID>`, or
else the first outdoor sensor heard here. Only readings from before that sensor's
first reading of its own are taken, so nothing it measured is overwritten, and
running the same import twice adds nothing the second time. Impossible values
(a 150% humidity, a -9999 placeholder) are dropped. The charts show the new
readings at once; the Records card counts them within the hour.

**Status:** each format is checked by the tests on small sample files (the
Cumulus ones written from Cumulus's documentation of its log); not yet measured
on a real WeeWX database, Cumulus install or Weather Underground account.

## Theory of operation

The AcuRite **Access** hub (or smartHUB) uploads each sensor reading over HTTPS
to a server named in its settings. CC0AC-Weather is that server:

    sensors ──radio──▶ Access hub ──HTTPS──▶ this program (port 443)
                                              ├─ current.json / current.js / history.csv / weather.db
                                              ├─ passes the post on to AcuRite (optional; their app keeps working)
                                              ├─ uploads to Weather Underground, Windy, … (optional)
                                              └─ web server ──▶ weather.html dashboard, charts.html charts

- One burst every 5 minutes, one request per sensor (Atlas, 5-in-1, Iris, towers, …).
- `current.js` loads with a plain `<script>` tag, so the dashboard also works
  opened as a file or from any static host — no web server required to view it.
- `weather.db` (SQLite) keeps every reading for good, one row per sensor reading,
  with each value in its own column and the hub's whole request kept beside it,
  so nothing the hub sends is lost. `history.csv` is the same record as plain text.
  Readings from before the database existed load from the raw hub logs:
  `python3 acurite-capture.py --import-raw` (safe to run again).

No hub? The older path still works: an RTL-SDR dongle and rtl_433 receive the
sensors directly (see *Radio capture* below).

## Radio capture (no hub)

With an RTL-SDR USB radio dongle and [rtl_433](https://github.com/merbanan/rtl_433),
the program hears the sensors itself, no hub needed. Most RTL2832U dongles work:
the RTL-SDR Blog V3 and V4, NooElec's, and the generic "TV stick" ones.

**On the card image, or any Pi or Debian install** (1.4.10 on): plug the dongle
in, open the setup page, tick **Listen with the radio** under *A radio*, pick
your sensors' band, and save. The radio software comes installed (an older
install gets it with its next update), the station's user may open the dongle,
and the computer's TV driver is kept off it. The setup page says whether it
sees the dongle; the sensors it hears appear under *Name your sensors* within a
few minutes, the neighbours' too (set those to *Ignore*).

**By hand**, on any other Linux:

```bash
sudo apt install rtl-sdr rtl-433
sudo usermod -aG plugdev $USER          # log out and back in
rtl_test -t                             # the dongle is found and tuned
python3 acurite-capture.py --discover   # lists sensor IDs in range
```

Give the sensors you want a section each (neighbours' are heard too) and
set `[capture] enabled = true`. AcuRite sensors get the same IDs and names the
hub gives them, so a hub and a dongle share the same sections. Dew
point, heat index, wind chill and feels-like are worked out from what the
sensors send, and rain today and in the last hour from the rain gauge's
running total, as the hub does. `[weather_underground] enabled = true` with a
station key uploads readings heard by radio (a hub already uploads its own).

**The RTL-SDR Blog V4 dongle** needs a newer driver than some distributions
ship: if `rtl_test` doesn't find its R828D tuner, install the driver from
[rtl-sdr-blog](https://github.com/rtlsdrblog/rtl-sdr-blog) (see their V4
quick-start guide).

**Status:** running on the air since 2026-10-14 with an RTL-SDR Blog V4 and
AcuRite Atlas and tower sensors (stock rtl_433 25.02 found the V4). Other
brands' sensors work the same way with the right `frequency` and `protocols`;
see [SUPPORTED.md](SUPPORTED.md). Every line the radio hears is kept for 14
days in `~/.cc0ac-weather/radio-raw/`.

**Other brands by radio.** Ambient Weather, Ecowitt and Fine Offset gear sold
in North America transmits on 915 MHz, not AcuRite's 433.92. Set the band and
the decoders in `[capture]`:

```ini
[capture]
enabled = true
frequency = 915M          # 868M in Europe; 433.92M for AcuRite and older sensors
protocols = 78, 113, 213  # or "all", then --discover to see what's near
# frequency = 433.92M, 915M   # two bands on one dongle...
# hop_seconds = 30            # ...switching every 30 s, missing the other meanwhile
```

Sensors that send wind, rain, UV, light or lightning get an outdoor card on
the dashboard; the rest get a room card. One dongle hears one band at a time,
so for AcuRite and Ambient gear together a second dongle beats hopping.

**More than one dongle** (1.7.0 on\*): list them in `device_index` and each runs
its own rtl_433, with its own reception figure ("radio 1", "radio 2") and its
own notice if it goes quiet. As many frequencies as dongles gives each its own
band, in order:

```ini
[capture]
device_index = 0, 1
frequency = 433.92M, 915M   # dongle 0 on AcuRite's band, dongle 1 on Ambient's
```

What we've measured (2026-10-16): 13 real radio recordings from the rtl_433
project went through rtl_433 25.02 and this program on a Pi and decoded right,
among them the Ambient F007TH, WH31E and WH31B, the Ecowitt WH40, the Fine
Offset WH24, WH1050 and WS90, and the Bresser 5-in-1. Recorded rtl_433 output
for 205 weather models goes through our decoder; [SUPPORTED.md](SUPPORTED.md)
lists each with what we read from it. All 34 recorded AcuRite lines decode the
same as before this change.

## Other brands' consoles (no radio)

Ambient Weather, Ecowitt and Fine Offset consoles and gateways can upload to a
"custom server" as well as their own cloud. This program listens along: the
console keeps sending to Ambient's or Ecowitt's cloud exactly as before, and a
copy comes here. No radio and no hub needed.

1. In config.ini:

   ```ini
   [console]
   enabled = true
   port = 12346
   # station = 00:11:22:33:44:55   # optional: only record this console (MAC, passkey or WU ID)
   ```

   then restart the service (`sudo systemctl restart cc0ac-weather@$USER`).
   The ready-made Pi card already opens port 12346 in its firewall; on your own
   machine, open it yourself.

2. Point the console at this machine:

   | Brand | Where | Settings |
   |---|---|---|
   | Ambient Weather (WS-2902, WS-2000, WS-5000, their WiFi hubs) | awnet app → your device → Customized | Server: this machine's IP address. Port: 12346. Protocol: Ambient Weather. Path: `/data/report/?` (it must end in `?`). Interval: 60 |
   | Ecowitt (GW1000, GW1100, GW2000, HP2551, ...) | WS View Plus app, or the gateway's web page → Weather Services → Customized | Protocol: Ecowitt. Server: this machine's IP. Port: 12346. Path: `/data/report/`. Interval: 60 |
   | Fine Offset relabels (Misol, Froggit, Sainlogic, ...) | as Ecowitt | Ecowitt or Wunderground |
   | Anything that uploads in Weather Underground format | its own settings | Wunderground; any station ID and key |

3. Within a minute or two the dashboard shows `console-outdoor`,
   `console-indoor`, and `console-ch1` to `console-ch8` for extra room
   sensors, each given a bare section in config.ini to title like any other.

Every upload is kept in `~/.cc0ac-weather/console-raw/` (a Weather Underground
password shows as ****), and any field the program doesn't read yet is named
once in the service log, so a new console's oddities show up on the first day.

**Status: untested on real hardware.** The field names come from the published
formats and from other open-source receivers, and the tests feed it sample
uploads in all three formats. If you try it, please send a `--diagnostics` file
(below), working or not. The ready-made Pi card's setup page still assumes an
AcuRite hub, so for now a console-only setup is config.ini by hand.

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

## Wall displays: old Android phones as weather kiosks

**Just full screen?** The dashboard's **⛶ Full screen** link, at the bottom, fills the
screen with the weather on any phone, tablet or computer whose browser allows it (all
but the iPhone's); a touch on that link again, or the back button, leaves it. If the
station answers on `https://` with a real certificate (`[web]` in config.ini), the
browser's **Install app** (or *Add to Home screen*) makes an app of the dashboard, with
the phone's own bars so it can be left like any app (its **⛶ Full screen** link still fills
the screen, and keeps it on). Over plain `http://` the same menu makes only a
shortcut to a browser tab. For a phone on the wall that nobody can leave, use the app:

The CC0AC Kiosk app shows only your weather page, full screen. It goes
dark when idle and wakes at a touch, or stays **always on** if you tick that when you start
it (good for a display read from across the room). **Five quick taps in the top-left corner**
open its menu: switch the screen between always on and dark when idle, leave kiosk mode, or
**start over**, which forgets its settings so the phone can be
set up again for something else. Switch it on from the app itself, or, for a
spare phone on the wall that nobody can leave (no lock screen, no way out), lock
it with one command over USB on a freshly reset phone:

    android/setup-phone.sh --url http://my-pi.local:12345/

The app is ready-built on the [app release](https://github.com/akienm/CC0AC-Weather/releases/tag/android-v3.0)
(`--apk cc0ac-kiosk.apk`); the home-screen widget is the other app, CC0AC Weather. See
[android/README.md](android/README.md) for the options and how to build it.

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

## Seeing it from outside your house

At first the dashboard only works at home, on your own Wi-Fi. Two ways to see
it from anywhere:

- **A private network for your own devices** (Tailscale is the best-known; ZeroTier
  and others work the same way). Install it on the station's computer and on your
  phone or laptop, sign both into the same account, and open the station's
  Tailscale name with the web port, e.g. `http://cc0ac-weather:12345/`. Nothing is
  opened to the internet, and only your own devices can reach it. This is the safer choice.
- **Port forwarding**, to share the dashboard with anyone. In your router's
  settings, forward an outside port (80 is the easiest to type) to the station's
  computer, port 12345. Anyone with your home's internet address can then see the
  dashboard and the charts. Your router's "dynamic DNS" setting, or a free
  DuckDNS name (which the station can keep up to date, and which gets you
  `https://`, below), gives that address a name that stays put. Some routers (Xfinity's)
  can only forward a port to the same number: list both in `[web] port = 12345, 80`.

Either way, outside visitors (a Tailscale address counts as outside) get the
dashboard and the charts only. The settings page, `/mcp` and the raw files still
answer only your home network, and there is no password, so that is the line that
keeps your settings safe. Forward only the web port: never 443, which is where the
hub delivers readings, or anyone could send it false ones.

### https and a name of your own

Browsers increasingly expect `https://`: some phones' Chrome refuses a plain
`http://` address from outside, or warns about it. The web server can answer
both on the same port, with a free certificate from Let's Encrypt. The
certificate has to name the address people type, so it needs a name, not a bare
number; a free DuckDNS name does it, and the station keeps the name pointed at
your house. Nothing more is opened on your router: the port you already forward
does both.

1. **A name.** Sign in at [duckdns.org](https://www.duckdns.org), add a domain
   (say `ourweather`, giving `ourweather.duckdns.org`), and copy the token at the
   top of the page. Put both in the settings:

       [duckdns]
       enabled = true
       domain = ourweather
       token = <the token>

   Restart, and the status line in the service log says *DuckDNS: the name
   points here*. Every five minutes it tells DuckDNS your current address, so a
   change by your internet provider follows within minutes.

2. **A certificate.** [acme.sh](https://github.com/acmesh-official/acme.sh) gets
   it and renews it every two months. It proves the name is yours through
   DuckDNS itself, so Let's Encrypt never needs to reach your house. On the
   station's computer, as the user the station runs as:

       git clone --depth 1 https://github.com/acmesh-official/acme.sh.git ~/acme.sh-src
       (cd ~/acme.sh-src && ./acme.sh --install)
       export DuckDNS_Token="<the token>"
       ~/.acme.sh/acme.sh --issue --server letsencrypt --dns dns_duckdns -d ourweather.duckdns.org
       mkdir -p ~/.cc0ac-weather/tls
       ~/.acme.sh/acme.sh --install-cert -d ourweather.duckdns.org \
           --key-file ~/.cc0ac-weather/tls/key.pem --fullchain-file ~/.cc0ac-weather/tls/fullchain.pem

   The installer adds a daily check that renews the certificate when it is due
   and copies it to the same two files.

3. **Tell the station.** In `[web]`:

       certificate = ~/.cc0ac-weather/tls/fullchain.pem
       key = ~/.cc0ac-weather/tls/key.pem

   Restart once. From then on `https://ourweather.duckdns.org:<forwarded port>/`
   works, `http://` still works beside it, and a renewal is picked up by itself
   (the files are read again when they change).

At home keep using the station's own address (`http://10.0.0.x:12345/`): a
certificate can only name a public name, and the settings page answers only that
way anyway.

## Contributing and architecture

Contributions are welcome: open an issue or a pull request on GitHub. The most
useful thing you can send is a report from hardware we haven't seen:
`python3 acurite-capture.py --diagnostics` writes one file to attach, with keys,
addresses, sensor names and location taken out.

The shape: **sources** turn whatever a station sends (the hub's uploads, a radio,
a console) into one kind of *Reading*; the program records each Reading, keeps
`current.json` and the database up to date, and serves the pages; **outputs** send
Readings on (networks, MQTT). Adding a brand is a new file in `cc0ac/source_plugins/`, adding a
destination is a new file in `cc0ac/output_plugins/`; each folder's `__init__.py` says how.
Plain Python 3 standard library, no framework, so it runs on whatever Python the
computer already has.

Run the tests before a pull request: `python3 -m unittest discover -s tests`.
Check the types too: `python3 -m pip install mypy`, then `python3 -m mypy` from the top folder (settings are in `pyproject.toml`; every function is annotated and mypy is clean, so keep it that way).

### Files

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
| `updates/bootloader.py` | The boot loader: installs, starts the station, updates and rolls back ([UPDATES.md](UPDATES.md)) |
| `updates/migrations/` | The install steps, numbered, each for the platforms it names |
| `upkeep.py` | The daily disk check and the weekly backup |
| `setup/build-image.sh` | Builds the ready-made SD card image |
| `SETUP-FOR-CLAUDE.md` | Setup notes for an AI assistant helping someone install it |
| `theme.css` | Colors and font for every page |
| `examples/my-page.html` | A short page of your own to start from |
| `cc0ac-weather@.service` | systemd unit |

## Changelog

Each line says the version (or, before version numbers, the date) that added
it. **\*** marks what is written but not yet tested: run, that is, not just
read. [What it runs on](#what-it-runs-on-and-whats-been-tested) says what each
tested part ran on.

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
  `output_plugin.ini` and `display.ini` ([Where your settings live](#where-your-settings-live)).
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
  reader first, then the station restarts ([how](#weather-networks)).

**1.8.16** · Dec 31, 2026
- **Sensors** ([SPEC 5.2](SPEC.md#5-sensors-transports-and-subscribers)), the fifth step. A
  sensor can have a file of its own, `<name>.sensor.ini`, read over its section of the
  settings ([how](#weather-networks)). `also` names the same sensor under another ID on another
  transport, so one sensor is carried by many transports; `subscribers` chooses which uploads
  get it. The Status page's Sensors card lists the files.

**1.8.15** · Dec 31, 2026
- **Transports** ([SPEC 5.2](SPEC.md#5-sensors-transports-and-subscribers)), the fourth step.
  The pipes readings come out of (hub, radio, console, internet weather) are transport plugins
  in `cc0ac/transports/` (until now `cc0ac/sources/`), loaded by name. Each can have a file of
  its own, `<name>.transport.ini`, with any key in `<name>.transport.creds`
  ([how](#weather-networks)); the Status page has a Transports card.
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
  its password or key in `<name>.subscriber.creds` ([how](#weather-networks)); a file that names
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
  updates off ([Install](#install) says how).
- **Settings in four files:** station.ini, source.ini, process.ini and display.ini,
  each section headed by its full name (`[station.units]`, `[source.sensor.00001234]`).
  A station moves its config.ini across by itself on its first start and keeps it
  beside, no longer read; every setting means what it did. [Where your settings
  live](#where-your-settings-live).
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
  ([Uninstall](#uninstall)). Tested on Ubuntu: install, uninstall, install again over the kept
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
  ([Publishing to a web server](#publishing-to-a-web-server)).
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
  ([Start here on Windows](#start-here-on-windows)). It runs that same line.\*

**1.7.2** · Dec 14, 2026
- **The setup page points the hub at the computer.** **Find my hub** looks for AcuRite Access
  hubs on the house network (a few seconds), and **Send its readings here** sets the hub's
  server name to this computer, keeping its Weather Underground settings, then waits for the
  first reading: "Your hub is talking to us". **Undo** sends it back to AcuRite. The name is the
  computer's address at sslip.io, so no router setup; if the computer's address changes, the
  station re-points the hub within the hour. Tried on the live station's own hub (firmware 051),
  there and back.
- **Windows, grandma-grade.** [Start here on Windows](#start-here-on-windows): one pasted line.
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
  server name at this computer ([A. Change the hub's server name](#a-change-the-hubs-server-name));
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
  [How the forecast has done here](#how-the-forecast-has-done-here).

**1.5.9** · Dec 9, 2026
- **How often the station asks each service on the internet is a setting.**
  `forecast_every`, `observation_every` and `alerts_every` under `[forecast]`,
  `every` under `[online]`, `every` and `pollen_every` under `[air]`; written `6h`,
  `30m` and the like. Each has a floor it won't go below. Nothing changes for a
  station that doesn't set them. The table is under
  [How often it asks](#how-often-it-asks).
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
  [the install section](#on-android-the-weather-app-and-the-kiosk).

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
