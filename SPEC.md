# CC0AC Weather: spec

**Version 0.1, December 28, 2026.** The designs we've agreed on but not built yet, in
the order we'll build them. The [README](README.md) says what the station does today;
this file says what it's meant to do next, and why. A part moves out of here and into
the README's changelog once it's built and tested.

## 1. The display map

### 1.1 Why

Everything the station shows is laid out in code. The dashboard has eight panes in a
fixed order; the charts have their lines fixed; the Android widget has one fixed
layout. People keep asking to arrange it their own way:

- **Daniel ([#11](https://github.com/akienm/CC0AC-Weather/issues/11), Dec 28):** his own
  sensors first on the dashboard, above the internet weather; and the Dew point line off
  the Outdoor temperature chart, so the temperature has room to show its changes.
- **Anthony (email, Nov 10):** home-screen widgets he can configure, the way the
  myAcurite app's could be.
- **Akien:** the same display layer for the Travel Kit, a sibling app where the phone
  shows readings from where it is instead of from the station.

Akien's direction (#11, Dec 28): *"we should have all the tiles, their order, and which
sensors they read from in some kind of map... then it's just matching the display
elements with their static source or their data feeds."*

### 1.2 The model

Three kinds of thing:

| Kind | What it is | Examples |
|---|---|---|
| **Feed** | where a value comes from | a sensor by its ID; the station's outdoor reading; NWS forecast; Open-Meteo air; USGS quakes; a fixed value (a name, an emoji, a line of text). On the Travel Kit, the phone's own sensors and location. |
| **Element** | one thing drawn, reading one or more feeds | a dashboard pane, a tile, a chart, a line on a chart, a widget cell |
| **Surface** | a place that draws a list of elements | the dashboard, the charts page, each kiosk, the Kindle, each home-screen widget, the Travel Kit |

**The map** says, for each surface, which elements it shows, in what order, and which
feed each one reads. A surface with no map entry shows what it shows today, so nothing
changes for a station whose owner never touches it.

**What already exists of it:** each sensor's own section in `config.ini` sets its
title, icon, the chart its card opens (`link`), whether it's shown (`disposition`), and
since 1.7.38 whether it hangs outside (`outdoor`). That is the feed half of the map,
for sensors. The map adds the element and surface halves.

### 1.3 Principles

- **The station keeps the map and serves it.** Every surface asks the station for its
  layout, the same way it asks for readings. A widget or kiosk only has to know which
  layout it shows, and changing a layout on the setup page changes it everywhere.
- **Same elements on every surface,** drawn as well as each surface can: a tile on the
  dashboard and a cell on the widget are the same element.
- **Unset means today's layout.** A map entry only ever changes what its owner asked for.
- **A name the map doesn't know is skipped and logged,** never an error page: a layout
  written for a newer station still shows on an older one.

## 2. Step 1: the dashboard's order and the charts' lines (built in 1.7.39)

Daniel's two asks, and the first, simplest form of the map.

**The dashboard's panes:**

```
[layout]
dashboard = rooms, outdoor, hourly, daily, sky, climate, air, quakes
```

- The panes, in the order listed. A pane left out isn't shown.
- Unset, the order is today's: outdoor, hourly, daily, sky, rooms, climate, air, quakes.
- The warnings, advisories and quake line stay at the top, above the panes, whatever the
  order: they're notices, not panes.
- **Setup page:** a list of the panes with up/down arrows and a Show box, like the
  sensor list.

**The charts' lines:**

```
outdoor_chart = temp, low, high, feels_like, sensors
```

- The lines the Outdoor temperature chart draws: `temp`, `low`, `high`, `dew_point`,
  `feels_like`, and `sensors` (the sensors marked outdoor). Unset, all of them.
- Only this chart for now. The others take the same form when someone asks.
- **Setup page:** a box per line.
- **On the charts page itself:** clicking a line's name in the legend hides or shows it
  for now, without saving anything. To keep it hidden, use the setup page.

**Tests:** the order and the left-out panes on the dashboard; unknown names skipped and
logged; the Dew point line gone and the scale following what's left; the setup page
writes and reads both keys; unset is today's layout.

## 3. Step 2: the general map

The same map, for every surface. **Proposal, to settle before building:**

- **Named layouts,** one section each:

  ```
  [layout bedroom]
  surface = kiosk
  elements = clock, outdoor, rooms:bedroom, forecast
  ```

  `[layout]` from step 1 stays as the dashboard's own.
- **An element names its feed after a colon** where it needs one: `rooms:bedroom`
  (one sensor's tile), `tile:00001234` (any sensor by ID), `text:Hello` (a fixed value).
- **The station serves each layout** as `layout.json?name=bedroom`, with the elements
  and their current values filled in. A surface draws what it's given.
- **Each kiosk and widget is set to one layout by name** on its own settings screen.
  Two kiosks can show different things: the bedroom one could leave out the clock.

**Open:**
- the list of element kinds, and which surfaces can draw which;
- where the owner's own details go (in Akien's words: "what's your name, your position,
  what do you monitor, emojicons to use, what children you have"): in a layout, or as
  fixed-value feeds any layout can use;
- the setup page's editor for a named layout.

## 4. Step 3: the widget, built from the map

Anthony's ask, and the Travel Kit's widget, from one piece of code.

- The widget's settings pick a layout by name; the widget fetches it from the station
  and draws its elements as cells.
- **Cells an Android widget can draw:** a tile (icon, label, value, unit), a forecast row,
  a line of text, and a small chart drawn as a picture. Android widgets can only show
  a fixed set of views, so these are the element kinds for widgets.
- The widget's size decides how many cells fit; the rest are left off, in layout order.
- **The Travel Kit's widget is the same widget,** reading its layout and values from the
  phone instead of a station.

**Open:** whether the Play Store copy and the sideloaded one differ here (Anthony can't
sideload, and the Play listing is still waiting on Akien's account).

## 5. Order

Build and test in order: step 1, then step 2 once its open questions are settled, then
step 3. Each step is a release of its own, and each one leaves an unset station looking
exactly as it did.
