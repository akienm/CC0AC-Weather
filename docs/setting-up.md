# Setting it up by hand

*For when the installer and the setup page aren't enough: pointing a hub by hand, a radio dongle, other brands' consoles, wall displays, reaching it from outside, and older readings. Part of the [CC0AC-Weather](../README.md) guide.*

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
its ID, with its `title` (see [Sensors: names, icons and links](using-it.md#sensors-names-icons-and-links)), `hub_id` under `[hub]` (the hub's MAC, from its local web page),
and `[web] enabled = true`. On its first start the station moves these settings
into files beside it (see [Where your settings live](using-it.md#where-your-settings-live));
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
see [SUPPORTED.md](../SUPPORTED.md). Every line the radio hears is kept for 14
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
for 205 weather models goes through our decoder; [SUPPORTED.md](../SUPPORTED.md)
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
[android/README.md](../android/README.md) for the options and how to build it.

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
