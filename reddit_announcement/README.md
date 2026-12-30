# Reddit announcement

The post, ready to paste, and the screenshots to attach. The screenshots show
real readings, with a made-up station name, room names and location.
The revised announcement that followed it is in
[revised-announcement.md](revised-announcement.md).

| File | Shows |
|---|---|
| `hero.png` | **Post this first.** All the current shots in one picture, 2400 × 1500 (Dec 29, 1.8.2) |
| `dashboard.png` | The dashboard on a desktop browser (Dec 29, 1.8.2) |
| `phone.png` | The dashboard at phone width (Dec 29, 1.8.2) |
| `charts.png` | The charts page, one week (Dec 29, 1.8.2) |
| `setup.png` | The top of the setup page: hub, radio, naming the sensors (Dec 29, 1.8.2) |
| `status.png` | The status page: batteries, reception, receivers, where it sends (Dec 29, 1.8.2) |
| `noaa.png` | A NOAA-style monthly climate summary (Dec 29, 1.8.2) |
| `log.png` | The service log, opened from the status page (Oct, 1.3) |
| `custom-theme.png` | The dashboard restyled with a single `theme.css` (Oct, 1.3) |
| `kindle.png` | A jailbroken Kindle as the weather screen (`examples/kindle/`) (Nov, 1.5) |
| `revised-announcement.md` | The revised announcement, as posted to r/AcuRite |
| `last-version-announcement.md` | Draft: the 1.3.20 "last version for a while" post, never posted; replaced by the next row |
| `20261120_reddit_announcement.md` | Draft: the 1.5.2 post, written for newcomers, then what's new. Not yet posted |

## Where

In this order, a day or two apart, fixing what each one turns up before the
next. Check each subreddit's rules on self-promotion first.

1. **r/AcuRite**: the owners of the hardware.
2. **r/weatherstations**: hobbyists with every kind of station.
3. **r/selfhosted**: for the "your data stays on your own machine" angle. Its
   rules ask that AI-built projects say so; the post does.
4. **r/raspberry_pi**: lead with the Pi setup; use the project flair.

**How to post the pictures.** Reddit has no clickable image maps, so the hero
can't open the shot you click. Use a gallery post instead: `hero.png` first,
then the six current shots in the order above. Reddit lets each gallery image
carry its own caption and link, so each one is a tap away from the hero.

Post screenshots, not a link to a live dashboard: a live link gives out the
home's IP address, and the dashboard shows the station's location and the room
names.

## The post

**Title:** I wrote a free, open-source local dashboard for the AcuRite Access
hub. Your data stays on your own machine, and the AcuRite app and Weather
Underground keep working.

**Body:**

My AcuRite Atlas and Access hub only show their data through AcuRite's cloud.
I wanted my own copy of every reading, my own dashboard, and no dependence on
their servers, without breaking the AcuRite app or my Weather Underground
uploads. So I built this. It's MIT-licensed, a single Python file with no
packages to install, and it runs on a Raspberry Pi.

**How it works:** the hub sends each reading over HTTPS to a server name it's
configured with. This program sits in that path. It records the reading, then
passes it to AcuRite unchanged, so the app keeps working, and the hub keeps
uploading to Weather Underground itself. There are two ways to set it up:

- **Change the hub's server name** to point at your machine. No extra hardware
  is needed.
- **Plug the hub into a Pi's Ethernet port.** The Pi gives it an address and
  answers AcuRite's server name itself, and the hub's settings stay untouched.

**What you get:**

- **Dashboard:** every sensor, plus feels-like, wind, the 3-hour pressure
  trend, UV and light.
- **Sun and moon:** worked out in the page, with no outside service.
- **US forecast:** the hourly and 7-day forecast and alerts from the National
  Weather Service (free, no key).
- **Charts:** any period from today to all time, or a date range. Rain totals
  for the day, week, month and year.
- **Every reading kept** in a local SQLite database.
- **Easy to customize:** one file for the colors, a folder for your own pages,
  and a documented JSON feed for anything you want to build.
- **Buttons** that open your Weather Underground or AcuRite pages, in a pane
  or in their own tab.
- **Optional radio capture** with an RTL-SDR dongle if you have no hub.

Tested on an Access hub (firmware 051) with an Atlas and six indoor tower
sensors. If you have other AcuRite sensors, I'd like to hear whether they show
up properly.

I built this with Claude Code (AI-assisted). The design, testing and hardware
work were mine.

https://github.com/akienm/CC0AC-Weather

Not affiliated with AcuRite.
