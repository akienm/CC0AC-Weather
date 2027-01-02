# CC0AC Weather: spec

**Version 0.10, December 31, 2026.** The designs we've agreed on but not built yet, in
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

Step 2 (section 3) settles the shape: a **feed** is a **channel**, an **element** is a
**unit** (a section, plus an optional HTML **filelet** for its look), and a **surface** is
a unit that lists the others.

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

## 3. Step 2 (1.8): units, filelets and the namespace

Agreed with Akien, Dec 28: *"that looks beautiful! perfect! and so completely reusable
for everything we might build."* What's below is the design; the details marked
**open** get settled as it's built.

**This is 1.8.** Every page the station serves is built this way, not just the
dashboard: setup, status and the charts too.

### 3.1 Units

**Everything drawn is a unit, all the way down.** A surface (the dashboard) is a unit
that lists panes; a pane (Atlas) is a unit that lists lines; a line ("💧 Humidity 30%")
is a unit too, just a small one. Each unit is a section saying **what** it is:

```
[outdoortemp]
kind = reading
icon = live:sky
title = Atlas
value = atlas.temperature
format = localtemp
color = by_temp
```

- `value` says where the value comes from: a **name** in the namespace (3.4).
- `format` says how it's written (`localtemp` is the owner's units, one decimal).
- `color` and the like are rules, named and written in code (`by_temp` is today's
  temperature colours), never expressions in the file.
- A unit with subunits lists them in order. **One file per unit.**

### 3.2 Filelets: the look

A unit may have an HTML **filelet** beside it saying **how it looks**. It drops in the
unit's values with `{{...}}` and pulls in subunits with `{{include ...}}`:

```html
<!-- outdoortemp.html -->
<div class="reading">
  {{icon}} <span class="title">{{title}}</span>
  <span class="big" style="color:{{color}}">{{value}}</span>
</div>
```

```html
<!-- atlas.html -->
<section class="pane">
  {{include outdoortemp}}
  {{include feelslike}}
  {{include humidity}}
</section>
```

**A unit with no filelet gets its kind's default look,** so most lines never need one.
HTML is written only where someone wants something different: bold, a colour, a layout.

### 3.3 Kinds

The default looks, and what every surface knows how to draw. Each look on today's
dashboard is one of these:

| Kind | What it is | Today |
|---|---|---|
| group | holds subunits in order | the dashboard; Your sensors |
| reading | title, emoji, then big text, then data lines | Atlas; each room card |
| line | emoji, title, value | each "💧 Humidity 30%" row |
| lines | small text and subtext | Sun & moon |
| strip | scrolls side to side | Hourly |
| list | one row per item, tap for detail | 7 days; Earthquakes |
| openable | a heading that opens to more | Weather advisories; System advisories |
| text | static text | the owner's name, a note |
| graphic | a drawing from data | the year plot; the quake map |
| chart | a chart, its lines and its period | each chart on the Charts page |

**Interactive kinds stay code.** A chart or the hourly strip needs its JavaScript, so
a filelet places one (`{{chart outdoor}}`, `{{strip hourly}}`) but doesn't rewrite it.

### 3.4 The namespace: the names are the channels

**Everything has one dotted name, and the same name is used everywhere:** in the
settings, in the database, by the decoder, and in filelets. Akien, Dec 28: *"the
nomenclature BECOMES the channel(s)."*

```
atlas                          the device
atlas.name                     its name, "atlas": fixed for ever (3.4.1)
atlas.display_name = Atlas     what surfaces show, when it differs from the name
atlas.radio.id = 1234          a setting only the radio decoder reads
atlas.temperature              a channel: changes, has history, in the database
atlas.temperature.unit = F     a setting about the channel
atlas.emojicon = ☀️             display settings, with their own leaves:
atlas.emojicon.size              size, colour, ...
atlas.wind.normal, atlas.wind.gusts
dashboard.atlas.temperature    how the dashboard shows it: size, colour, format
outfit.owner.name              the owner's own details are names too
```

**Two kinds of name:**
- **channels** change and keep history: the database's part;
- **settings** are fixed and live in files.

The addressing is the same for both.

#### 3.4.0 The roots

Every full name starts with a root, which says **which side of a thing** a name is about.
The rest of the name is the same under every root, and that tail is what links them:
`atlas.temperature` is one thing, seen from each side. **The roots, and every name in use,
are listed in NAMES.md** (section 2), the one dictionary; this spec doesn't keep a second
copy. In short: `source` (what emits), `source_plugin` (what carries the sources in),
`database` (the channels as stored), `process` (what works things out), `output_plugin`
(what sends outside), `display` (the surfaces), and `wrangler`, `outfit` and `device` (the
wrangler's own facts, everything one owner has, and one box's settings).

- **A source and a source plugin are not the same** (Akien, Dec 31: *"A transport carries the
  sources into the system."* and *"the code that does a URL lookup is a transport. But the
  data resulting from the URL lookup is a source."* and *"A sensor is a source."*; then
  *"make it sensor plugins or source plugins for input. just 'input' is too vague for my
  taste"*). The Weather Service's fetch is `source_plugin.weather_service`; the forecast it
  brings back is `source.forecast`. The radio is `source_plugin.rtl_433`; atlas, which it
  hears, is `source.atlas`.
- **Under `display`, `source` and `source_plugin`, the next segment is always a declared
  surface, source or source plugin** (`dashboard`, `atlas`, `rtl_433`), so
  `display.dashboard.atlas` can't be misread as a thing called "dashboard".
- **Short names resolve by where they're written.** Inside a dashboard filelet,
  `{{atlas.temperature}}` means `display.dashboard.atlas.temperature` if that's set, and
  otherwise `database.atlas.temperature` (3.4.2, 3.4.5).
- "For now" (Akien, Dec 28): five roots until building shows more are needed. Building
  showed them (Dec 31): the source plugins, the output plugins, and the wrangler, outfit
  and device that replaced `station`. Names written under the old roots (`station.*`,
  `[source.hub]`) still read.

#### 3.4.1 A name is for ever

**Once a thing is named, the name cannot change. Period** (Akien, Dec 28). It is what its
history, its settings and every filelet that mentions it are keyed by.

**With one exception: one round of renames when this piece of work is done** (Akien,
Dec 31: *"We're still in the development phase for this piece of work. When this piece of
work is complete we can do one round of names updates. But those will be the only names
updates ever I think. And their job is to make anything that wound up goofy, to be less
goofy."*). And until then, names change freely as the definitions are refined (Akien,
Dec 31: *"I didn't mean we can only have one round of renaming at the end, in this
development process as we refine these definitions, we can keep updating"*). The round at
the end is the last: it fixes whatever is still goofy (the list in NAMES.md section 12 keeps what
hasn't been fixed yet), and after it the rule above holds with no exception. A thing may also
have a **`display_name`**, which surfaces show in place of the name; that one can
change any time. A thing with no `display_name` shows its name.

- **A new sensor** is named when it's first found (from its kind, e.g. `tower`, `tower2`),
  and the setup page asks for its display name.
- **Today's sensors**, when 1.8 is installed: each gets a name made once from its
  current title (`Living Room` becomes `livingroom`), and its title becomes its
  `display_name`, so nothing on the page changes.

#### 3.4.2 Overrides: the most specific name wins

A filelet in the dashboard that asks for `atlas.temperature.color` gets the first of
`dashboard.atlas.temperature.color`, `atlas.temperature.color`, and the default for
temperatures. Defaults sit high in the tree, and each surface says only how it differs:
a phone's face can set `cc0ac_weather_android.dashboard.atlas.temperature.size` and leave the rest.

#### 3.4.3 What writes the channels

*Section 5 says how this is built: sources, the source plugins that carry them in, and the
subscribers.* Three ways a value comes to be written:

| Type | Runs | Examples |
|---|---|---|
| **fetched** | on a schedule: a URL, how often, a **parser**, the names it writes | USGS quakes (`parser = usgs`), NWS forecast, Open-Meteo air |
| **triggered** | when something arrives | the radio; the hub's posts; a webhook |
| **programmed** | computed from the clock and place, or from other channels | sun and moon, solstices; dew point, feels like, rain today |

A parser is code, chosen by name; everything else about a source plugin is settings. **The
decoder declares what it fills:** rtl_433's `temperature_F` from the sensor whose
`radio.id` is 1234 goes to `atlas.temperature`. The radio's details live under `atlas`
too, and nothing else reads them.

**The payoff:** a phone is just another set of sources, carried in by its own plugins, writing the same kind of names
(its barometer writes `phone.pressure`, its GPS `phone.location`), and the same units
draw it. That is the Travel Kit's display layer, for free.

#### 3.4.4 The database doesn't change on day one

A small mapping layer says `atlas.temperature` is the `temp_f` column of `readings` for
sensor 1234. The summary tables and their speed stay as they are; a different storage
layout can come later if it measures better.

#### 3.4.5 The database is the only door (1.8.5, 1.8.6)

**A display element talks to database elements, and to nothing else** (Akien, Dec 30:
*"those ALWAYS come from the db, they never come directly from a source. because that is
the contract boundary. display elements only ever talk to database elements."* And:
*"encapsulation is what will make this system extensable."*).

```
source.atlas.temperature  →  database.atlas.temperature  →  display.dashboard.atlas.temperature
   (the radio writes it)          (the contract)                (the dashboard reads it)
```

- **Why:** each side changes without the others. A new source (a phone's barometer, a
  different radio) writes the same database names and every surface shows it; a new
  surface (an editor, a kiosk) reads the same names and needs no source code. The editor's
  palette is the database's names, and nothing else can be dragged in.
- **Data is a database element even when it is only an address.** The Maps pane's
  pictures are `database.maps.0.url` and so on, written by the `maps` source from `[maps]`
  and the forecast's radar; the pane draws whatever the database holds, and the browser
  fetches it. An animated map, a webcam, a picture of anything: the same.
- **What a display may be given:** `database.*` (every value the station holds, the
  wrangler's own facts included: `database.wrangler.name`) and `display.*` (how the surface
  shows things, and the page's own state as `display.page.*`: the hours shown, what is
  open). `values.js`, the widget's values and the status page's values are all of this
  shape and no other.
- **Enforced by the renderer, not by care:** render.js takes in only those two roots.
  Anything else it is given is left out and said in its errors, so a display can't read a
  source even by naming one: `{{source.quakes.host}}` reads `database.source.quakes.host`,
  what the database holds about that source, or nothing. Tests: `tests/test_1_8_5.py`
  (the values handed over, the renderer's door, the pages' own reads, the maps).
- **The files people already have keep working:** a name written without a root is the
  database's, so `{{atlas.temperature}}` in an owner's filelet or widget.ini is
  `database.atlas.temperature`, as before. `{{database.atlas.temperature}}` works too.
- **Where a channel's history is kept** is the database's own business:
  `atlas.temperature.stored = readings.temp_f` (3.4.4), beside its `.kind`.

**A display setting is a property of its display element** (1.8.6). How a thing is shown
is never data: which panes the dashboard shows and in what order (`page_dashboard.panes`),
the outdoor chart's lines (`chart_outdoor.lines`), today's high and low beside the outdoor
temperature (`card_outdoor.high_low`), and the order of a card's rows (its `children`).
They are kept on the units, and set in display.ini:

- **`[display.<unit>]`, a property at a time**, over the shipped unit. This is every
  station's own layer, the one the setup page writes and the editor will write;
  `[display.card_outdoor]` `high_low = true` turns on the high and low. A unit's name may
  have dots in it (`[display.widget.days]`), and a dotted section is never read as a sensor.
- **The older forms still count**, under it: `[layout] dashboard / outdoor_chart /
  high_low` and `[outdoor_rows]` / `[sensor_rows]` (`1 = pressure`: listed rows first, the
  rest after in their usual order). The setup page moves what it saves out of `[layout]`.
- **A filelet reads its own unit's property** as `{{@name}}`, and tests one as
  `{{if @high_low}}`: `false`, `no`, `off`, `0` and empty are off.
- The pages read them from `display.js` (`CC0AC_DISPLAY.units`), like everything else
  about how they are drawn. `current.json`, the chart data and `database.*` carry none of
  them. Tests: `tests/test_1_8_6.py`.

#### 3.4.6 The dictionary: NAMES.md

**Every name is decided in [NAMES.md](NAMES.md), and checked there before a new one is made**
(Akien, Dec 31: *"we need a 'names.md' that will become the cannonical dictionary. when
creating a new name, we check there."*). It holds the words we use about the system, the
roots, the files, and every source plugin, sensor, subscriber, channel, document and display
element by name, each with what it means. `tests/test_names.py` holds it to the code both
ways: a name the code uses and NAMES.md doesn't list is a failing test, and so is a name
NAMES.md lists that the code doesn't have. This spec says how things work; it no longer
keeps its own lists of names.

**The list for the last round of renames** (3.4.1) is NAMES.md section 12: what has wound
up goofy and isn't fixed yet, each with what it should say and why.

### 3.5 Rendering

#### 3.5.1 One renderer, in JavaScript, run in both places

- **The renderer is a pure function:** filelets and values in, HTML text out. No page,
  no files, no network. Its language stays deliberately small: `{{name}}` (escaped),
  `{{include unit}}`, and the interactive kinds' placeholders (`{{chart outdoor}}`).
- **The browser runs it** for live previews, and for the editor later.
- **The station runs the same file with [QuickJS-ng](https://github.com/quickjs-ng/quickjs)'s
  `qjs`**, a 1.2–2.8 MB program (builds for Linux x86/ARM/32-bit ARM, Mac, Windows; a
  3.9 MB build that runs on all three from one file). The station runs it the way it
  runs rtl_433: a separate program, so Python gets no new dependency and nothing goes
  through pip. The station is still standard-library Python.
- **Measured Dec 28** with a test renderer (includes, escaping, name tags) on a page of
  8 panes × 12 lines, 96 values, start to finish including starting `qjs`: **2.7 ms**
  median on Akien's laptop, **5.9 ms** on akientiny. Fast enough to render on every
  request, let alone once a minute.
- **The one-file build is what we carry** (`vendor/qjs/qjs.com`, 3.9 MB, pinned by its
  SHA-256). Linux won't start it directly; the station starts it through `sh`, and
  Windows runs it as it is. Its first run unpacks a small loader into the home folder of
  whoever runs it (`~/.ape-1.10`). **Measured Dec 28, started through `sh`:** 6.2 ms a
  page on Akien's laptop, **12.5 ms on akientiny**. The renderer's 21 example cases give
  the same HTML under qjs and in Chrome.
- **Not yet tried:** Windows, Mac, and Raspberry Pi. The one-file build covers 64-bit
  Intel and ARM; **a 32-bit Pi isn't covered** and would need QuickJS-ng's armv7 build
  beside it (open until someone has one).
- **Rejected:** a headless browser (Chrome 100+ MB, Lightpanda 75–96 MB, no Windows);
  a JS engine through pip (QuickJS's Python wheels stop at 3.12; mini-racer is 15–22 MB
  and has no 32-bit Pi); keeping a Python renderer beside a JavaScript one (two that
  must agree for ever). Moving the whole station to JavaScript: not needed.

#### 3.5.2 What the station does with it

- **The station renders each page when it composes it,** which it already does once a
  minute. Visitors are served the finished page, so it stays fast however many look.
- **It gathers first, then fetches:** it follows every include, collects every name the
  page uses, reads them with **one query per table**, and fills them all in.
- **Values are escaped by default.** A sensor named `<b>Porch` shows as typed.
- **An include loop is reported in place, not followed.**

#### 3.5.3 Refresh: tagged values, updated in place

Today the dashboard redraws from current.js without reloading, which is why it doesn't
flicker. 1.8 keeps that:

- **Every value in a rendered page is tagged with its name**:
  `<span data-n="atlas.temperature">50.0°</span>`.
- **Each minute the page fetches a small list of names and their formatted values**, and
  about twenty lines of JavaScript set the tagged spots in place. No flicker; an
  advisory you opened stays open; the hourly strip stays where you scrolled it.
- **The page is rebuilt only when its layout changes,** which the list says with a
  layout version.
- **The widget reads the same list,** so it gets the same formatting (step 3).
- **The Kindle simply reloads the whole page.**
- Rasterizing (the station drawing pictures) is kept as a possible special case for the
  widget or Kindle, not the general answer.

### 3.6 Where the files live

- **Defaults ship with the code.** Your own files live in the station's own folder;
  **a file with your name for it replaces the default.** Updates keep working, and a
  station with no files of its own looks exactly as it does today.
- `[layout]` from step 1 keeps working: it becomes the order the default dashboard unit
  lists its panes in.

### 3.7 The first proof: keep what we have

The first build describes today's dashboard and charts as units and filelets, and
nothing else changes. **It passes when the page matches today's, screenshot for
screenshot.** Only then does anything new get added.

### 3.8 The order inside 1.8

1. **The namespace over today's database,** read-only: names resolve to today's tables.
2. **The renderer** (3.5.1), with a set of example cases (filelet, values, expected HTML)
   that it must pass.
3. **Today's dashboard as units and filelets: the proof** (3.7).
4. **Refresh** (3.5.3), and the kiosk on it.
5. **The setup, status and charts pages** the same way. Setup becomes forms bound to
   names: a field for `atlas.display_name` shows it and writes it back.
6. **Intake as sources writing channels** (3.4.3).
7. **Then step 3,** the widget.

**The editor comes after the structure works** (Akien, Dec 28: *"make the structure work
first. then we can think about nice editors."*). The structure worked by 1.8.6; the editor
is 3.10.

### 3.9 Open

**Settled by Akien, Dec 28:**
- **A name is never used again,** once its sensor is removed: a new thing that would
  get it gets the next number (`livingroom2`).
- **config.ini moves into the namespace** (*"sounds like it would make understanding it
  all simpler"*): its settings become `station.*`, `source.*`, `process.*` and
  `display.*` names, in files by root. **The station moves an existing config.ini
  across by itself on its first start of 1.8**, keeping the old file beside it, and
  nothing the owner set changes meaning. Until then, nothing reads both.
- **`qjs`: one yes, and no other choice.** *"the user can't be given yet another
  decision to make. the most we could do is ask the user: This version requires qjs
  (with link) to render the pages, is that ok?"*
  - **We carry it:** the release brings the `qjs` build for the station's system,
    pinned to one QuickJS-ng release and checked by its hash. (Installing it from them
    was the other way; carrying it means no download that can fail or change under us.)
  - **Asked in the README and in announcements, not in the station** (Akien, Dec 28:
    *"we won't ask on the page, we'll ask in the readme :) and in any new reddit
    announcements."*). The README's install section and the 1.8 changelog say, in that
    sentence's words, that the station uses qjs to build its pages, with the link. The
    installer and the setup page ask nothing; updating is the yes.
  - **A no means no more updates.** Someone who doesn't want qjs turns automatic updates
    off and stays on 1.7, which keeps working. *"each update has been either a bug fix or
    a feature addition. we MIGHT do fixes if somebody reports one and doesn't want to
    update to current, but we'll deal with that when somebody asks."* The README says how
    to turn updates off.

**To settle while building** (each a proposal, measured when built):
- **Lists and repeats:** quakes, the hourly forecast and the 7 days are lists, not single
  values. Proposal: the `strip` and `list` kinds do the repeating, applying one item
  filelet to each item (`quakes.0.magnitude`); the template language gets no loops.
- **Show-if:** the quakes pane shows only after a quake, advisories only when there are
  some. Proposal: a unit's `show_when` names a rule in code, like `color` does.
- **Formats and colour rules** (`localtemp`, `by_temp`) live in the renderer, so the
  browser and the station format alike, using the owner's units from `station.units`.
- **Secrets are never served.** A surface's value list holds only the names its filelets
  use, and names under secrets (tokens, passwords) can't be used by a display at all;
  the station refuses such a filelet.
- **Name spelling:** lower case, letters, digits and underscore per segment; a clash
  when naming today's sensors gets a number (`livingroom2`).

### 3.10 The editor (1.8.7 on)

**Everything shown is editable in one place, and the place speaks only the contract**
(Akien, Dec 30: *"the widget should be in the same form as everything else, and everything
should be editable by an editor"*). The editor is the station's own page, `/editor`, served
only to the station's own network like setup, and never published.

- **Two views, layout first.** Layout places display elements in **slots**: a pane holds
  cards, a card holds rows, in order, and each surface (a desktop, a phone, a Kindle, the
  widget) flows them to fit. Free x/y placement was the other choice; it is right on one
  screen and wrong on the rest. *"Slots are easier. tho slots will be determined in part by
  the neighbors… we just have to be aware about them."* The wiring view (sources →
  database → display, as boxes and arrows) comes after.
- **The palette is the database.** You start from database names and drag them into place
  (*"we start with database names, drag them into place, and then start specifying things
  about them"*). The editor offers nothing else, so the boundary of 3.4.5 holds by
  construction: a display element made in the editor can only read `database.*`.
- **What an element reads is measured, not declared.** The renderer says, for every unit
  it draws, the names that unit read itself (`by_unit`), including what a format reads on
  its own (the map gallery's pictures). The editor's "who shows this" and "what does this
  read" are that measurement over every surface, with the station's live values.
- **Built in steps, each released on its own:**
  1. **Look (1.8.7):** every database name with its value and who shows it; every surface
     as a tree of its elements, each with its properties, what it reads and a live
     preview. Nothing is written. A pick is a link (`/editor#unit=row_wind`,
     `/editor#name=database.atlas.temperature`).
  2. **Properties (1.8.8):** change an element's properties with a live preview; saving
     writes its `[display.<unit>]` section, the station's own layer, as the setup page does
     (`/editor.cgi`, one save for every element changed, then the station restarts).
     - **The preview is the real page.** The pages a pick is shown in (the dashboard pane,
       the status page, the charts) draw inside the editor with the properties as typed:
       the renderer lays the framing editor's properties over the units, and a page framed
       by any other site can't be read across, so it draws as saved. The widget's cells are drawn by the same renderer the station uses.
     - **Back to how it came** is a value, not a mode: a property set back to what the
       element came with (the shipped files and the owner's own) takes the station's
       setting away. A section left empty goes, and so does a setting's older home
       (`[layout] high_low`), or it would come back from there.
     - **Not properties here:** `kind` (what an element is) and `children` (its slots: step 3)
       are shown, not typed.
     - **A template that can't be read says so as it is typed.** The renderer reports an
       `{{if}}` with no `{{end}}` (whichever way it goes), an `{{end}}` or `{{else}}` with
       no `{{if}}`, and a format that doesn't exist; before 1.8.8 it passed over all three.
  3. **Slots (1.8.9):** an element's `children` are its slots, in order. Drag a database
     name into a slot to make an element, drag an element to move it, take one out; or do
     the same from the picked element's slot list (↑ ↓ ×, and a name typed to put in), for
     a hand that can't drag. The preview is the whole pane, so the neighbours show too.
     - **A slot's neighbours shape what goes in it.** A name put in a slot becomes an
       element of the kind most of its neighbours are, written the way they are: a row
       (label, value, format) among rows, a line of text among the widget's lines; and if
       they read their sensor's names (`.humidity`), a sensor's name goes in the same way,
       so it follows the card to whichever sensor it shows. The format is a guess from
       the name's last word, and the label from the name; both are properties to change
       after. An element that already reads the same name the same way is used again.
     - **An element the station makes is its own:** a `[display.<unit>]` section with its
       kind, in display.ini beside the rest. When no slot shows it any more it goes (the
       save takes its section away). A shipped element no slot shows stays as it came, in
       the editor's "Not shown anywhere" list, to be dragged back.
     - **The save holds the shape together** (it refuses, and nothing is saved): a slot
       names an element or filelet that exists after the save; nothing ends up inside
       itself; an element can't go while a slot still shows it; a shipped element's kind
       is what it came as.
     - **The dashboard's slots are its panes (1.8.22):** its `panes` setting, short names
       (`air` for `pane_air`), moved, taken off and put back here like any element's
       slots, and saved into `[display.page_dashboard] panes`, the same setting the setup
       page's list writes. Only panes go there, and a database name never does: it goes in
       a card.
     - **New panes and cards (1.8.22):** picking the dashboard offers *New pane*: a title
       makes `pane_<name>`, a group, put on the dashboard. Picking a pane made here offers
       *New card*: `card_<name>`, a card with that title, put in the pane, then filled by
       dragging database names into it. A group and a card with no filelet of their own
       are drawn by their kind's (`kind.group.html`, its slots; `kind.card.html`, a card
       with its title and its rows); every shipped group and card has its own, so the
       kinds change nothing that came. The dashboard page makes room for a pane it has no
       place for and draws it from its unit; the setup page lists it by its title.
     - **A pane made here is kept when it is taken off the dashboard**, in "Not shown
       anywhere", to be put back. *Delete it* (offered on anything made here that nothing
       shows) takes its section away, and what only it showed goes with it.
     - **The save holds the dashboard too:** it lists only panes that exist after the
       save, and a pane can't go while it still lists it.
  4. **Wiring (1.8.10):** the sources, the database and the displays as boxes and arrows,
     in the editor's Wiring view (`/editor#view=wiring`). The arrows are the station's own
     word on both sides: what each source says it writes (`database.source.<name>.writes.*`,
     where `<sensor>` is every sensor's group), and what the renderer says each display
     read (`by_unit`, the same measure the layout view uses). There are two kinds of arrow
     and only two, a source to a database group and a group to a display, so a display
     never meets a source: SPEC 3.4.5 is the drawing's shape, not a rule checked after
     (`CC0AC.wiring` in render.js, tested through qjs). A chart reads every sensor's
     history. Picking a box follows its arrows: a source downstream, a display upstream, a
     group both ways. A source turned off is dashed; a group no source says it writes is
     said so out loud (`source`, the catalog, is each source describing itself).
     - **Look only, for now.** Which sources are on is the setup page's; a display's
       reads change in the layout view (the wiring's display boxes lead there). Wiring a
       new source into the database is the next thing to design.

### 3.11 What is left for the editors: the plan (Jan 1, 2027)

Akien, Jan 1: *"make a plan that you can look over and make sure it's all harmonious and
coherent. then build in the order your plan suggests… it should make any dependencies more
clear."* Built so far: the page editor (3.10) and `/things` (5.8, one card per source
plugin, upload and sensor). What neither can do yet is **make a new source**, and that is
what makes the system grow without new code. So the plan starts there.

**What is there today.** An owner can already add a fetched source with settings alone
(`[source.river]` with `url`, `every`, `parser = json`; `catalog.own`). But it predates the
model: a thread of its own fetches it and writes `river.json` itself, past the database
subscriber; no saddlebag, no key, and no editor can make one.

**The steps, in dependency order:**

1. **The URL source plugin** (structure, no editor; 1.8.33). `source_plugins/url.py`, the
   first plugin of **many instances**: each `[source.<name>]`, or each
   `<name>.source_plugin.ini` naming `plugin = url`, is one instance carrying one sensor,
   `<name>`. A round emits one document reading of that sensor, its saddlebag the host
   asked, how much came back, and the error if any (never the URL: it may hold a key). The
   database subscriber keeps it as `<name>.json`, served as `database.<name>.*`, exactly as
   today, so nothing an owner built on `river` changes. The key, if the service wants one,
   is `key` in `<name>.source_plugin.creds`, written into the URL where it says `{key}`.
   What triggers it is its clock (`every`, never faster than a minute). The own-source
   thread in catalog.py goes, as the quakes thread did in 1.8.18. **Built 1.8.33.**
   - *Depends on:* the plugin loader taking more than one file for one plugin (today it
     refuses a second: "already uses the plugin"). A plugin says it can have many
     (`MANY = True`); each instance reads its own section, `source.<name>`.
2. **Add and remove a source on `/things`** (1.8.34). **Built 1.8.34.** A *New source* card: a name, the
   address, how often, the key. Saved as `<name>.source_plugin.ini` (and `.creds`) through
   the door `/things` already has: read back through the station's own reader first, a file
   it would leave out refused with its reason, then the restart. Each instance is its own
   card, edited like any plugin's. *Remove* takes its files away, and its name is retired
   (3.9: a name is never used again), so a later source can't inherit its history.
   - *Depends on:* step 1 (a pagelet per instance needs instances).
   - *The name* is checked against every name already taken (sensors' keys, retired ones,
     the roots, the built-in parts): the same rule `[source.<name>]` is held to today.
3. **From a new source to the dashboard** (1.8.35). **Built 1.8.35.** Its values are already in the page
   editor's palette (`database.<name>.*`) and its box on the wiring map (wiring.json); this
   step proves the whole way through on a throwaway station with a real address, and adds
   the missing links: a source's box on the wiring map leads to its `/things` card, and its
   card leads to its names in the editor.
   - *Depends on:* step 2.
4. **One home for each setting** (1.8.36). Each setting gets one page that owns it:
   - **setup**: the first run and the wrangler's own facts (the hub, the radio, the
     sensors' names, the place, alerts, updates, backup, publishing, the buttons). A
     setting shown there for the first run writes the same place its own page does.
   - **`/things`**: each source plugin, upload and sensor, one card each.
   - **`/editor`**: everything a face shows.
   - **config**: every file as text, for the hand that wants it.

   The one setting with two homes today is setup's step 10 (the dashboard's panes, the
   Outdoor chart's lines, high and low), all of them display elements' properties the
   editor already edits. Step 10 becomes a line that leads to the editor.
   **Built 1.8.36.** Building it measured a second one: once `/things` had saved a plugin
   into its own file, the station read that file over the settings, so setup's switch for
   the hub (or an upload) was saved where nothing read it. A setup save now writes a
   changed setting into the plugin's own file when there is one (`things.own_files_take`).
   - *Depends on:* nothing before it; last because it takes something off a page people use.

**Held together by:**
- **One name, one thing:** the instance, its sensor and its database names share `<name>`.
- **The contract boundary:** the plugin only emits; the database subscriber writes what a
  face reads; a face reads `database.<name>` only (3.4.5).
- **Keys stay in `.creds`:** never in a saddlebag, wiring.json, a log, or the page.
- **Old files keep working:** `[source.<name>]` in source.ini or config.ini still reads.

**Room left, not built** (each waits for a need):
- *Triggers* other than the clock (another source changing, a time of day).
- *Parsers* other than JSON (CSV, XML, a picture's address).
- **Maps** as a source: `[maps]` is where the Maps pane's pictures come from, so it
  belongs on `/things`, not setup or display.ini.
- **Faces and device settings** (NAMES.md): when one face first needs to differ.
- **An editable wiring map:** it stays a map; each thing is edited where it lives.

### 3.12 Earlier copies of the settings (1.8.37)

Akien, Jan 1: *"ok, then how about <datetime>.<name....s?>.<extension> then it's easy to
toss versions older than x. or to find the thing i did last week? we tell them by default
we only keep a month's worth, but they can set that in the setup?"* Chosen over a hidden
git, which is one more thing to install on Windows and one more thing that can break where
the owner can't see it.

- Before a save replaces or removes a settings file, its old self is copied into `archive/`
  beside it as `<datetime>.<name>`: `archive/2027-01-01_20-05-14.wrangler.ini`. The files
  one save changes share its time; a file the save leaves as it was is not copied. Every
  writer does it: the setup page, the settings page, `/things` (a thing's own `.ini` and
  `.creds`, and a removed source's files), the editor, and `secrets.env`.
- A copy keeps its file's permissions, so a key stays the owner's alone; the folder is the
  owner's alone.
- `[wrangler.archive] keep_days`, 30 unset, set on the setup page (step 7); 0 keeps none.
  Older copies are removed at each save and each start. A file in `archive/` whose name
  doesn't start with a time is left alone.
- The weekly backup carries `archive/`.
- Going back is copying a file over the one it names, by hand, for now. It replaces the one
  `<name>.previous` each save kept before 1.8.37, which the next save overwrote.
- **Built 1.8.37.** Going back by page, and the software with it (#16): 3.13.

### 3.13 Loading an earlier version: the settings, the software, and the boot loader's way back

Akien, Jan 1: *"Why can't we just have something like a menu option for load older
version?"* and *"I didn't mean settings, but there's no reason you couldn't do the same
thing with settings. So you just have a file that doesn't have a date time prefix and that's
the active one. And then you can also load any prior one and save it as the active one. But
it will overwrite the active one and the old active one will become a new time-stamped one"*,
then *"That also gives the bootloader a way to back up if something goes catastrophically
wrong"*.

One rule runs through all three: **the undated thing is the active one; an earlier one is
loaded by making it active, and what it replaces is kept, with the time.** Nothing is ever
lost by going back, so going back can be undone the same way.

**Measured first** (Jan 1, six older releases run on 1.8.37's settings in a throwaway
folder): every release from 1.8.24 reads them as 1.8.37 does. It started, served the
dashboard, and read the same units, receivers, frequency, uploads and backup settings. A
source added later than the release (the URL source, 1.8.33) is left out with one line in
the log, and the rest runs. 1.8.22 and 1.8.23 read the older `config.ini`, which stopped
being kept up to date at 1.8.24, so they would run on settings months old. **So the
oldest version offered is 1.8.24**, named once in the release (`updates/settings_since`)
and read by the page and by the boot loader alike.

The build order, each a release:

1. **Earlier settings, on a History page (`/earlier`).** Each settings file is listed with
   its copies in `archive/`, newest first. Picking a copy shows what it would change
   (a key's value is never shown, only that it differs). **Make this the active one**
   copies it over the active file, and the active one goes into `archive/` with the time.
   Then the station restarts. A copy that wouldn't read is refused, and nothing is written.
   Your own network only, like the settings page. **Built 1.8.38.**
2. **Earlier software, on the same page.** The releases from `settings_since` on are
   listed, with the one running marked. **Load this version** asks the boot loader, the
   way Update now does. The boot loader fetches that release, switches to it, and gives it
   the same 15-minute health check as an update. If it isn't healthy, the boot loader goes
   back to the version it came from. A loaded version **holds** automatic updates, or the
   next weekly check would undo it. The page and the setup page (where Update now is) say
   "Held at 1.8.30", and **Update now** lets go. Security fixes still come while it's held.
   A version without a migration marked `NO_ROLLBACK` that the running one has isn't
   loaded. The boot loader stays the running one's: an older one couldn't load. **Built 1.8.39.**
3. **The boot loader's way back.** Before any change of version (an update, before its
   migrations; a security fix; or a load by hand), the boot loader copies the settings
   aside, into `archive/.before-update/`. That's beside them and as private, and the station
   never prunes it, so an owner keeping 0 days of copies still has a way back. A new version
   may rewrite the settings as it starts (1.8.24 moved them into new files). If that version
   then fails its health check, the boot loader puts back the software **and** the settings
   from that moment, so the version it returns to finds them as it left them, and removes a
   settings file the failed version added. What the failed version changed is kept in
   `archive/` under one time, as any save's copy is, so it shows on `/earlier`. A healthy
   version, or one past a `NO_ROLLBACK` migration, keeps what it wrote, and the copy aside
   is removed. **Built 1.8.40.**

Not in this: going back past a migration marked `NO_ROLLBACK` is refused, as rollback is
today (none has ever been marked). A version older than `settings_since` isn't offered,
and the page says why.

## 4. Step 3: the widget, built from the map

Anthony's ask, and the Travel Kit's widget, from one piece of code.

- The widget's settings pick a unit by name; the widget fetches it from the station
  and draws its subunits as cells.
- **The widget uses units, not filelets.** An Android home-screen widget isn't a
  browser, so it can't show HTML. It reads the same unit sections (title, icon,
  channel, format, colour) and draws each kind its own way. So the data definitions are
  shared by every surface, and the HTML look by every surface except the widget.
- **Cells an Android widget can draw:** a tile (icon, label, value, unit), a forecast row,
  a line of text, and a small chart drawn as a picture. Android widgets can only show
  a fixed set of views, so these are the element kinds for widgets.
- The widget's size decides how many cells fit; the rest are left off, in layout order.
- **The Travel Kit's widget is the same widget,** reading its layout and values from the
  phone instead of a station.
- **A published copy carries the widget (1.8.4).** A plain web server can't answer
  `widget.json?sensor=`, so publishing writes one `widget-<sensor>.json` per sensor,
  filled in by the station; the app (3.4) asks the station's way first, then for that file,
  then draws from current.js.

**Open:** whether the Play Store copy and the sideloaded one differ here (Anthony can't
sideload, and the Play listing is still waiting on Akien's account).

<a id="5-sensors-transports-and-subscribers"></a>

## 5. Sources, source plugins and subscribers

Agreed with Akien, Dec 30, 2026. Not built yet. It takes over from the source model in
3.4.3 as it is built, piece by piece (5.11).

### 5.1 Why

**Three problems, one model.**
- A radio is not a sensor, but the code treats it as one. The hub and the USB radio are
  "sources", yet what we actually capture is what the sensors measure. The hub and the
  radio are only how those measurements reach us.
- Forwarding is buried in code. The hub's posts reach AcuRite through the hub source,
  which waits for AcuRite's answer, and the Weather Underground upload quietly skips the
  hub's readings because it knows AcuRite uploads them too
  (`outputs/weather_underground.py:44`). Neither fact is a setting, and each piece of
  code knows something about the other.
- The Tricorder will talk to the trailer and the truck. Each of those carries its own
  sensors over its own link, and that has to fit without being a special case.

### 5.2 Three kinds of thing

| Kind | What it is | Examples |
|---|---|---|
| **sensor** | anything whose output we capture | atlas; each indoor sensor; the NWS forecast; air quality; earthquakes; the truck's engine; the trailer's tanks |
| **source plugin** | the pipe a sensor's output comes out of | the AcuRite Access hub; the USB radio (rtl_433); a console's uploads; the Weather Service; Open-Meteo; USGS; the Tricorder's links to the trailer and the truck |
| **subscriber** | anything that takes what a sensor emits | the database; AcuRite; Weather Underground; Windy; PWSweather; CWOP; MQTT; InfluxDB; a webhook |

**Sensors emit; source plugins carry** (Akien, Dec 30: *"the transports functionally carry and
emit, but logically, the sensors emit. so the db subscribes to the sensors. the
transports just get it there."*). Nothing subscribes to a source plugin.

- **Online feeds are sensors too** (Akien, Dec 30: *"even forecasts are sensors in this
  model. they're just sensing the outputs of other models."*). The NWS forecast for this
  spot is a sensor, and the URL source plugin carries it, just as the radio carries atlas.
  Akien, Dec 31: *"The URL lookup code is a transport. But the national weather service
  data that we're looking up is a sensor. So the forecast, the weather right now, the
  earthquake data... Those are all sensors. Sensors that carry saddlebags for their
  transports."* So the forecast, current conditions, earthquakes, air quality and pollen
  are each a sensor; each of their readings carries the saddlebag of the lookup that
  brought it (what was asked, when, and what the service answered).
  *Measured Dec 31:* only current conditions work this way today (the `online` source plugin
  emits readings with saddlebags). The forecast, earthquakes, air quality and pollen are
  still threads of their own that fetch and write a file (`forecast.json`, `quakes.json`,
  …) with no sensor and no saddlebag: step 7 (5.11).
- **A sensor's identity is its name,** fixed for ever (3.4.1). One sensor can be carried by
  more than one source plugin: the hub and the radio both hear atlas, and atlas is still one
  sensor (Akien, Dec 30: *"the same sensors show up in both, and that's ok."*). One
  source plugin going quiet no longer takes the sensor with it.
- **Each reading carries saddlebags** (Akien, Dec 30: *"a package of transport data for
  each transport it came from. sort of like saddlebags."*): one per source plugin that carried
  it, packed by that source plugin. The radio's holds its signal strength and frequency; the
  hub's holds the hub's post as it came. A saddlebag's shape is its source plugin's published
  interface (5.6), so a subscriber may read one without reaching inside the source plugin.
  Reception, which the status page already shows per sensor, is read from the saddlebags.
  Every bag holds `source plugin`, `receiver`, `received_utc` and `sensor_utc`; each source plugin
  module publishes the rest as `SADDLEBAG` (built 1.8.11):

  | Source plugin | Its saddlebag, besides those |
  |---|---|
  | the hub (`acurite-access`) | `method`, `path` (with the query, as sent), `body` (a POST's), `content_type`, `user_agent` |
  | the radio (`rtl_433`) | `model`, `frequency_mhz`, `rssi_db`, `snr_db`, `noise_db`, `line` (rtl_433's message) |
  | a console (`console`) | `method`, `upload` (as the raw log shows it, password masked) |
  | a web service (`online`) | nothing more: the receiver names the service |
- **The hub is a sensor too:** its battery and check-ins are its own readings, carried
  by the hub source plugin.
- **Each service is a source plugin of its own.** The Weather Service, Open-Meteo and USGS
  each use the same URL plugin with their own credentials (5.4) and their own limit on
  how often they ask; there is no one source plugin called "URL".
- **A source plugin knows how to hear, not what things mean.** It turns what it hears into
  readings tagged with the sensor's identity on that source plugin (a radio ID, a hub's
  sensor number, a URL and its parser). Which identity is which sensor is the sensor's
  own setting (5.4), not the source plugin's.

### 5.3 The flow: everything emits to subscribers

```
sensor   (carried by its source plugins) ──push──▶ the database, AcuRite, ...
database ──push──▶ Weather Underground, Windy, ...
database ◀──pull── the displays
```

- **A sensor emits; it doesn't know who listens.** The owner chooses each sensor's
  subscribers from a list (Akien, Dec 30: a list box of the subscribers to send to), so
  the list lives on the sensor.
- **A subscription is push or pull** (Akien, Dec 30). Push: the emitter hands each new
  value to the subscriber, as the database does to an upload, on each reading or every N
  minutes. Pull: the subscriber declares what it reads and asks for it when it wants it.
- **The database is a subscriber like any other,** and also an emitter in its own right.
  What it emits is named, cleaned, converted and worked out (dew point, feels like).
- **Most subscribers want the database, not the sensor.** Weather Underground, Windy
  and the rest upload readings in their own units, worked-out values included, so they
  subscribe to the database. AcuRite subscribes to the sensors and forwards the hub's
  saddlebag, the hub's post in AcuRite's own format. A reading only the radio heard has
  no hub saddlebag, and AcuRite forwards nothing for it.
- **The displays pull from the database, by default and for now** (Akien, Dec 30: *"i
  can imagine wanting updates in the db to be pushed to the display... but i don't want
  to do that at this point because i suspect it would produce a lot of traffic. i wanna
  be a little conservitive until i see how the whole thing behaves."*). The renderer
  already measures what each display reads; the pages ask on their timer and the widget
  when it updates, as today. Push to a display is a later choice, made once the traffic
  is measured. This is SPEC 3.4.5 seen from the other side.
- **Working things out is a subscriber too.** Dew point and feels like subscribe to the
  database and write back into it (the `process` root, 3.4.0). Nothing may end up
  feeding itself.

### 5.4 Each thing is a file

Every sensor, source plugin and subscriber is a file of settings, as the pages are (Akien,
Dec 30: *"sources can just be data. like the pages are."*).

| File | Holds |
|---|---|
| `<name>.source_plugin.ini` | `plugin` (which code hears it); the plugin's settings (a port, a device, a URL); when it runs (every N minutes, or when something arrives) |
| `<name>.source.ini` | the name (fixed) and display name; its kind; which source plugins carry it, with its identity on each; calibration; which subscribers it emits to |
| `<name>.subscriber.ini` | `plugin`; its settings; push or pull; when it is handed values (each reading, or every N minutes) |
| `<name>.<kind>.creds` | that one thing's credentials, beside its `.ini`: `weather_underground.output_plugin.creds`, `weather_service.source_plugin.creds` |
| `<page>.display.ini` | the pages, as now (section 3) |

- **Only `.creds` files hold credentials, and the station never serves one** (Akien, Dec
  30). Each thing that talks to the outside world with a key, whether an upload, a
  service or a hub, has its own. So every `.ini` can be shown, shared or sent to someone
  without giving a key away, and a check can enforce it: no `.ini` holds a secret, and no
  request returns a `.creds` file.
- **Why one per thing, and not one secrets file:** the file is the unit permissions will
  fall on (Akien, Dec 30: *"i can imagine future versions where the rv owner might not
  want to expose those to other people in their party."*). When the station has users
  (around the Tricorder), anyone in a party may change `windy.subscriber.ini`, and only
  the owner `windy.subscriber.creds`. No field inside a file ever needs hiding.
- **Users and logins are not part of this** (Akien, Dec 30: *"we're not doing security
  this month. maybe next month. maybe."*). Only the files are split now, because that is
  the part that is costly to change later.
- **Today's `secrets.env` keeps working.** A thing with no `.creds` file of its own reads
  its key from `secrets.env`, as now, until its pagelet saves one.
- **A station keeps working as it is set up today.** Its config.ini is read as these
  files until the owner saves one, and the built-in sources become built-in source plugins
  and sensors with the same settings.

### 5.5 Plugins: code chosen by name, loaded when named

Some source plugins and subscribers are only settings: the URL source plugin with the `json`
parser, or the webhook subscriber. Others need code of their own: the Access hub has
its own conversation to hold, and the USB radio drives a decoder. That code is a
**plugin**.

- **A file names its plugin, and the plugin is loaded the first time a file names it**
  (Akien, Dec 30: *"imported at runtime as needed based on acurite_access.source.ini? i
  actually kinda like that"*). A station without a radio never loads the radio code.
- **A file can name a plugin, never a path or a module.** The name must match
  `^[a-z][a-z0-9_]*$` and a file in the plugins the station ships (`source_plugins/`,
  `subscribers/`), or in the owner's own plugin folder, which only the owner can write to
  on disk. The editors write these files from a web page, so letting a file name any code
  would let one saved form run anything on the station.
- **A plugin that can't be found or won't load is loud.** It goes on the status page and
  in the log, and that source plugin or subscriber doesn't run. The rest of the station
  carries on.
- **Today's folders are already plugins in all but name.** `sources/` (`run(cfg, emit)`)
  become source plugins, and `outputs/` (`send(cfg, reading)`, each in its own thread)
  become subscribers. What changes is that a file names which ones run and what they
  hear.

### 5.6 Things ask; they never reach inside

**Each sensor, source plugin and subscriber talks to the others only through what it
publishes** (Akien, Dec 30: *"things can ask questions of other things, they just can't
reach inside."*). A plugin publishes:
- what it answers when asked, such as `sending()`: am I on, and sending;
- questions for the owner, which the setup page shows until they are answered.

**The case that brought this up: AcuRite and Weather Underground.** When AcuRite is
chosen as a subscriber, the AcuRite subscriber asks Weather Underground `sending()`. If
the answer is yes, AcuRite asks the owner: *"AcuRite also uploads to Weather Underground,
so every reading would arrive twice. Unlink Weather Underground in My AcuRite, or stop
sending to AcuRite."* Weather Underground never needs to know AcuRite exists, and the
skip at `weather_underground.py:44` goes.

### 5.7 AcuRite

- **We upload to Weather Underground ourselves** instead of leaving it to AcuRite (Akien,
  Dec 30). Our upload already includes the worked-out values and our own checks.
- **Forwarding to AcuRite becomes a subscriber,** chosen like any other, and off unless
  chosen (Akien, Dec 30: *"or we turn off forward to acurite. which i'm fine with."*). It
  matters only to owners who use the My AcuRite app.
- **The station answers the hub itself, and forwards afterwards without waiting.**
  Measured on one station, Nov 30 to Dec 30 2026: AcuRite answered the 70,085 relayed
  posts with `{"timezone":"-07:00"}` 61,168 times and `{}` 8,888 times, and didn't answer
  29 times. That is exactly what the station already answers when the relay is off
  (`acurite_access.py`, the timezone answer). So no message from AcuRite is lost in that
  sample. A rarer message, such as a firmware offer, can't be ruled out from one station
  and one month, so the AcuRite subscriber logs every answer that isn't one of these two.
- **On the day a station updates, nothing doubles.** A station whose relay is on today
  keeps AcuRite chosen, so the My AcuRite app carries on. If Weather Underground is on
  too, the owner gets AcuRite's question (5.6), and until it is answered Weather
  Underground keeps skipping the hub's readings, as it does now. A new station starts
  with AcuRite not chosen.

### 5.8 Editors

**Each kind of thing gets its own editor, and none shares anything with the page
editor** (Akien, Dec 30: *"that would be it's own page, it wouldn't share anything with
the display page editor."*).
- **Each thing's settings are a pagelet** (Akien, Dec 30), the same for uploads,
  services, source plugins and sensors. A plugin publishes its own settings field by field,
  and which of them are credentials. The editor draws the pagelet from that list and
  never knows what fields Weather Underground has (5.6). A credential field can be set
  or replaced, never shown back, as on the setup page today; it saves into the thing's
  `.creds` file.
- **The page editor (3.10) knows only the database.** You drag `database.atlas.temperature`
  onto `display.atlas`, and `display.atlas.temperature` is made. It never sees a sensor,
  a source plugin or a subscriber.
- **The source plugin editor** knows plugins: a URL, how often, which keys, what triggers it.
- **The sensor editor** knows identity and choices: a sensor's name, its display name,
  which source plugins carry it, its calibration, and its list of subscribers.

### 5.9 Open

- ~~**The namespace.**~~ Settled Dec 31: `source` is what emits and `source_plugin` is
  the root for what carries it (3.4.0). The old `source.<plugin>` names moved in 1.8.24–1.8.25
  and still read.
- ~~**The same reading from two pipes.**~~ Settled Dec 31 (Akien): *"one reading heard
  by both is still one reading at one time, it can just have more than one transport
  attaching saddle bags to it."* How it is told, 5.13.
- ~~Credentials for what goes out.~~ Settled Dec 30: each thing has its own `.creds`
  file (5.4), uploads included, so an upload needs no outgoing source plugin.

### 5.10 The wiring map

**Kept, and read-only** (Akien, Dec 30: *"i think a read only wiring map is a good
idea."*). As section 5 is built it is redrawn as sensors → database → displays and
uploads, with each sensor's source plugins drawn as the pipes beneath it, and push and pull
drawn differently.

### 5.11 Order

Each step is a release of its own, and each leaves a station that isn't set up looking
exactly as it did:
1. **Saddlebags.** A reading carries one per source plugin that carried it, and the
   source plugins pack them. Everything after this leans on them. *Built 1.8.11, one carrier
   a reading; 1.8.21 joins one reading heard by two pipes (5.13).*
2. **Subscribers.** First the service piece (5.12), and the uploads onto it, which ends
   Windy's refusals after a restart. Then today's outputs become subscriber plugins with
   `.subscriber.ini` and `.creds` files, push or pull, each with its pagelet. The
   database becomes one of them, and `sending()` and owner questions are published.
3. **AcuRite.** Forwarding becomes a subscriber that reads the hub's saddlebag and doesn't
   wait. The AcuRite and Weather Underground question goes in, and the skip goes.
4. **Source plugins.** Today's sources become source plugins with `.source_plugin.ini` files,
   loaded by name (5.5), with their `.creds` files and pagelets. The download source plugins
   move onto the service piece (5.12), and `pace.py` folds into it.
5. **Sensors.** `.source.ini` files, one sensor carried by many source plugins, and
   subscriber lists per sensor.
6. **Editors.** Source plugins, then sensors (5.8). The page editor carries on alongside.
7. **Online data are sensors.** The forecast, earthquakes, air quality and pollen stop
   being threads of their own: each lookup is a source plugin, and what it brings back is a
   sensor's reading carrying that lookup's saddlebag, handed to its subscribers like any
   other. What the pages read stays where it is.
   *Built 1.8.18, earthquakes* (`cc0ac/source_plugins/usgs_quakes.py`, `cc0ac/documents.py`):
   a Reading may carry a `doc` instead of fields; the database subscriber keeps it for its
   sensor (the quakes table, `quakes.json`), it never enters the readings table, and only a
   subscriber chosen for that sensor is handed it. One reading a round, not one a quake:
   USGS answers in batches, and the page file is rewritten once a round.
   *Built 1.8.19, air quality and pollen* (`cc0ac/source_plugins/open_meteo_air.py`): one
   source plugin carries two sensors, `air` and `pollen`, each on its own clock; which pollen
   service answered is the saddlebag's receiver.
   *Built 1.8.20, the forecast* (`cc0ac/source_plugins/weather_service.py`): three sensors,
   `forecast` (the cards, the grid, the nearest radar; Open-Meteo outside the US),
   `airport` (the nearest airport's observation and METARs) and `weather_alerts`. Each
   part keeps its own clock; a round emits one reading per sensor any of whose parts were
   asked, its saddlebag naming the parts and the error of each that failed. Step 7 is done.
8. **The last round of renames** (3.4.1, 3.4.6): whatever is still goofy when the steps
   above are done. Renames before then go with the step they belong to.

*Built 1.8.13* (step 2, `cc0ac/subscriber.py`): `outputs/` is `subscribers/`, each plugin loaded
by a name that must be a shipped module. Each publishes `SETTINGS` (a secret marked) and may
publish `MODES` (uploads: push only), `sending()` and `questions(cfg, ask)`. `<name>.subscriber.ini`
and `.creds` beside config.ini are read over the settings; a file with a problem is left out
whole and listed with why. The database heads the Status page's Subscribers card. What a .creds
gave is scrubbed from a diagnostics file whatever its key is called. Not yet: the pagelet (5.8),
and a pull subscriber other than the pages. The creds split is optional; secrets.env stays.

*Built 1.8.14* (step 3, `cc0ac/output_plugins/acurite.py`): the hub source plugin answers the hub at
once (`hub_answer()`, the time zone) and keeps nothing of AcuRite. The `acurite` subscriber is
handed hub readings like any other, takes the post from the hub's saddlebag (5.2), held-back
keys removed, and sends it on; an answer other than `{}` or the time zone is logged. It
publishes `also_sends()`: WU asks every other subscriber, through `already_sent_to()`, whether a
reading has already gone its way, and never names AcuRite. With both on and the question
unanswered, `questions()` asks the owner, and WU leaves the hub's readings to AcuRite until
answered. A station that relayed before keeps relaying (the update sets `[acurite] enabled`
from `[hub] relay` and a hub actually heard); a new one starts with it off, chosen on the
setup page. Only readings of sensors sent on (`all`, `hide`) reach it now.

*Built 1.8.15* (step 4, `cc0ac/source_plugin.py`): `sources/` is `source_plugins/`, each loaded by name
through `cc0ac/plugins.py`, which subscribers now share (a name, never a path; one file per
plugin; a file with a problem left out whole, loudly). Each source plugin publishes `SECTION` (the
settings section it reads: `hub`, `capture`, `console`, `online`) and `SETTINGS`, and
`<name>.source_plugin.ini` with its `.creds` is read over that section; what a `.creds` gave is
scrubbed from diagnostics and never served. Every recurring download goes through
`service.fetch()`, whose pace is per host: a 429 or a `Retry-After` holds that host, and only
that host, until the wait it named, and the wait is kept across a restart beside the uploads'
(`pace/host-<host>.json`, written only when a host asks). `pace.py`'s how-often settings are `service.every()`. The pagelets (5.8) are not
built yet, for either kind: each plugin publishes what they will draw.

*Built 1.8.16* (step 5, `cc0ac/sensor.py`): `<name>.source.ini` with `[sensor]` and `id =` is
read over that sensor's section, word for word (sensor settings are read raw). `also =
<source plugin>:<id>, …` names the sensor's IDs on other source plugins; `emit()` gives a reading that
arrives that way the sensor's own ID before anything else sees it, so it is recorded, shown
and sent as one sensor and never added as a sensor of its own. `subscribers = …` names who is
handed its readings (unset: every one sending; the database always, as the disposition says).
Either spelling of a name is taken (`acurite_access` or `acurite-access`). A file naming an
unknown source plugin or subscriber, a settings section, or a sensor another file already set is
left out whole, loudly, and listed on the Status page's Sensors card; two sensors claiming one
`also` get neither. No `.creds`: a sensor holds no keys. One broadcast heard by two
source plugins is one reading with a saddlebag from each (5.13, 1.8.21).

*Built 1.8.17* (step 6, `cc0ac/things.py`, `things.html`): `/things` has one editor per kind
(source plugins, uploads, sensors), sharing nothing with the page editor. A source plugin's or a
subscriber's card is its pagelet, drawn from the plugin's `SETTINGS`; a secret field carries
only whether it is set, and is set or replaced, never read back. `POST /things.cgi` (the setup
page's door: same host, same `X-CC0AC-Config` header) saves one thing: plain settings into its
`.ini` (the existing file for that plugin or sensor, else `<name>.<kind>.ini`), secrets into its
`.creds` (0600, its other lines kept), an owner's comments and other lines left standing. Keys
are whitelisted against what the plugin publishes; a value is one line. Before anything is
written, the files are read back through the station's own overlay in a folder of their own;
a file it would leave out is refused with its reason. Then the station restarts. Users and
logins are not part of this (5.4).

### 5.12 Talking to a service: one piece for both directions

A download source plugin (the Weather Service, Open-Meteo, USGS) and an upload subscriber
(Weather Underground, Windy, PWSweather) do the same thing in opposite directions: talk to
a service on the internet, on a schedule, with a key, and behave when it says to slow
down. So one piece does that talking for both (Akien, Dec 30: *"i suspect that the
downloader and the uploader will have a lot of common in terms of code, so that's the
right place for a limiter"*). It holds:

- **The pace.** How often, with a floor no setting goes under (what `pace.py` does for
  downloads today). It remembers its last call across a restart, and it waits as long as a
  service asks: `Retry-After`, Windy's `retry_after`, or a bare 429.
- **The credentials,** from the thing's `.creds` file (5.4), or `secrets.env` until it has one.
- **The call:** the station's contact header, a timeout, and a log that never shows a key.
- **One report per call** for the status page, which each output now makes its own way.

*Built 1.8.12* (`cc0ac/service.py`): the pace, kept in `~/.cc0ac-weather/pace/<name>.json`,
and the call; Weather Underground, Windy, PWSweather, Weathercloud and CWOP pace through it.
The credentials and the one report come with the subscribers (step 2), and the downloads
move onto it in step 4.

A source plugin or subscriber then says only what is its own: where to call, and how its
fields are read or written.

**Measured, the case that showed it was missing** (Dec 30): over the 7 days to Dec 30,
Windy refused 24 uploads with 429, *"too many, come back at"* a time about 3 minutes off.
23 of the 24 came within about a minute of the station restarting. The upload pace
(every 5 minutes, `outputs/_station.py`, now `subscribers/`) lived only in memory, so a restarted station
uploaded on its first reading, under 5 minutes after the one before. One (Dec 27 03:25)
was not after a restart. Only Weathercloud recognises a 429 at all, and only to word the
error.


### 5.13 One reading, many saddlebags

*"One reading heard by both is still one reading at one time, it can just have more than
one transport attaching saddle bags to it"* (Akien, Dec 31). The hub and the radio both
hear the same sensors; a broadcast both caught is kept once, with each source plugin's bag.

**What was measured** (akientiny, 7 days to Dec 31, 16,027 hub posts): the hub posts each
sensor once every 5 minutes, the radio hears each one every 10–16 seconds. When a hub post
arrived, the radio had heard that sensor within the last 20 seconds for 96% of them, and
the temperatures agreed to 0.1 °F for 98%; where they didn't, by at most 0.3 °F (rounding:
the radio has hundredths of a degree C). So the hub is carrying the broadcast the radio
just kept.

**The rule.** A reading is the one just kept for its sensor when:
- it came by another source plugin, one that hasn't added a bag to that reading yet;
- it reached us at most `[station] same_reading_seconds` after it (default 20); and
- where both have a temperature or a humidity, they agree (within 0.5 °F, 1 %).

Then its saddlebag is added to the kept reading, and so is any field the kept one didn't
have (the hub's pressure, which the radio can't hear). A field both have keeps the first
value: one reading has one value, and which pipe came first decides it. The second
copy's values stay in its saddlebag and its raw post, nothing thrown away. Otherwise it
is a reading of its own, as before. A reading by one source plugin only (a hub with no radio)
is never touched.

**What each part does with it:**
- **The database**: one row per reading. Joining updates the row with the fields it lacked,
  and the added bag goes into `carried` (the row's id, source plugin, receiver, when, and the raw
  post). Reception counts read both, so the hub still counts every post it carried.
- **The page and history.csv** take the added fields.
- **Subscribers** are handed a reading once, when it is kept. When a bag adds fields, it is
  handed again, whole (an upload takes the pressure; it never sees it twice as two
  readings). A subscriber that works from one source plugin's bag (AcuRite, which passes on the
  hub's post) says so (`CARRIED_BY`), and is handed the reading when that bag arrives.

## 6. Order

Build and test in order: step 1 (done, 1.7.39), then step 2 (1.8) in the order of 3.8,
then step 3, then section 5 in the order of 5.11. Each step is a release of its own, and each one leaves an unset station looking
exactly as it did.
