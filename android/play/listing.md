# Google Play listing — CC0AC Weather

Everything Play Console asks for on the store listing and the app content pages,
ready to paste. Graphics are beside this file.

## Store listing

**App name** (30 max): `CC0AC Weather`

**Short description** (80 max):
`Your own weather station on your phone: the dashboard and a home-screen widget.`

**Full description** (4000 max):

```
CC0AC Weather shows the readings from YOUR weather station: the one in your yard,
read by the free CC0AC Weather station software running on a computer in your house.
No account, no cloud service in between, no ads, nothing collected.

• The dashboard. Open the app and your station's own page is there: the readings
  now, the next hours, the coming days, and the charts.

• A home-screen widget. Small, it shows the temperature and how it feels. Make it
  wider for today's high and low and the wind; taller for the next hours, then the
  coming days. Place as many as you like, each showing its own sensor. Tap it to
  open the dashboard.

WHAT YOU NEED

This app reads a CC0AC Weather station. It does not work on its own. The station
software is free and open source (MIT) and runs on a Raspberry Pi or any Linux,
Mac or Windows computer. It takes your AcuRite Access hub's readings directly, so
they keep coming even without AcuRite's cloud:
https://github.com/akienm/CC0AC-Weather

Away from home, the app can reach your station only if you've given it a way in,
such as Tailscale or a port forward on your router. The station's README says how.

If the station can't be reached, the app says why in plain words: an untrusted
certificate, a certificate for another name, the wrong kind of address, or nothing
answering.

For a wall display there is a separate app, CC0AC Kiosk, set up from a computer;
the station's README says how.
```

**App category:** Weather
**Tags:** Weather, Widgets
**Contact email:** *(Akien's choice; Play shows it publicly)*
**Website:** https://github.com/akienm/CC0AC-Weather
**Privacy policy URL:** https://github.com/akienm/CC0AC-Weather/blob/main/PRIVACY.md

**Graphics**
- App icon, 512×512: `icon-512.png` (master drawing: `icon.svg`)
- Feature graphic, 1024×500: `feature-graphic.png`
- Phone screenshots (Play requires 2–8, at most 2:1): `screenshots/`
  1. the dashboard  2. the widget on the home screen  3. the station address screen
  Taken on the Android 16 emulator against a live station, 2026-12-18.

## App content

**Privacy policy:** the URL above.
**Ads:** No, the app contains no ads.
**App access:** All functionality is available without special access. *(It needs a
station address to show anything; the reviewer note below says so.)*
**Reviewer note:** "The app shows readings from the user's own CC0AC Weather station
(free software, github.com/akienm/CC0AC-Weather). Without one, the station address
screen is all there is to see."
**Content rating questionnaire:** category *Utility, productivity, communication, or
other*; answer No to every question (no violence, sexuality, language, controlled
substances, gambling, user interaction, sharing of location, or purchases).
**Target audience:** 18 and over *(avoids the extra rules for apps aimed at
children; the app is a utility for station owners)*.
**News app:** No.
**Data safety:**
- Does the app collect or share any of the required user data types? **No.**
- Is all data encrypted in transit? Answer only if asked. The station address may be
  plain http on a home network, so the true answer is **No**.
- Account creation: **none**. Data deletion: not applicable (nothing collected).
**Government app:** No. **Financial features:** none. **Health:** none.
