# CC0AC Weather: spec

**Version 0.7, December 28, 2026.** The designs we've agreed on but not built yet, in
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
station.owner.name             the owner's own details are names too
```

**Two kinds of name:**
- **channels** change and keep history: the database's part;
- **settings** are fixed and live in files.

The addressing is the same for both.

#### 3.4.0 Five roots

Every full name starts with one of five roots, which say **which side of a thing** a
name is about. The rest of the name is the same under every root, and that tail is what
links them: `atlas.temperature` is one thing, seen five ways.

| Root | What lives there | Example |
|---|---|---|
| `source` | where values come from: radios, lookups, sensors, and what only they read | `source.radio.atlas.radio_id` |
| `database` | the channels as stored: history, stored units, summaries | `database.atlas.temperature`, `.unit = F` |
| `process` | what works things out: dew point, alerts, summaries, publishing, backups | `process.dewpoint` writes `atlas.dew_point` |
| `display` | the surfaces, and how each one shows things | `display.dashboard.atlas.temperature.color` |
| `station` | facts every root reads: its location, its name, the owner's own details | `station.location`, `station.owner.name` |

- **Under `display` and `source`, the next segment is always a declared surface or
  source** (`dashboard`, `kiosk.bedroom`, `radio`), so `display.dashboard.atlas` can't be
  misread as a thing called "dashboard".
- **Short names resolve by where they're written.** Inside a dashboard filelet,
  `{{atlas.temperature}}` means `display.dashboard.atlas.temperature` if that's set, and
  otherwise `database.atlas.temperature` (3.4.2, 3.4.5).
- "For now" (Akien, Dec 28): five roots until building shows a sixth is needed.

#### 3.4.1 A name is for ever

**Once a thing is named, the name cannot change. Period** (Akien, Dec 28). It is what its
history, its settings and every filelet that mentions it are keyed by. A thing may also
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
the bedroom kiosk can set `kiosk.bedroom.atlas.temperature.size` and leave the rest.

#### 3.4.3 Sources write channels

A source is a type, its settings, and the names it writes. Three types:

| Type | Runs | Examples |
|---|---|---|
| **fetched** | on a schedule: a URL, how often, a **parser**, the names it writes | USGS quakes (`parser = usgs`), NWS forecast, Open-Meteo air |
| **triggered** | when something arrives | the radio; the hub's posts; a webhook |
| **programmed** | computed from the clock and place, or from other channels | sun and moon, solstices; dew point, feels like, rain today |

A parser is code, chosen by name; everything else about a source is settings. **The
decoder declares what it fills:** rtl_433's `temperature_F` from the sensor whose
`radio.id` is 1234 goes to `atlas.temperature`. The radio's details live under `atlas`
too, and nothing else reads them.

**The payoff:** a phone is just another set of sources writing the same kind of names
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
  station's own facts included: `database.station.name`) and `display.*` (how the surface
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
the outdoor chart's lines (`chart.outdoor.lines`), today's high and low beside the outdoor
temperature (`outdoor_card.high_low`), and the order of a card's rows (its `children`).
They are kept on the units, and set in display.ini:

- **`[display.<unit>]`, a property at a time**, over the shipped unit. This is every
  station's own layer, the one the setup page writes and the editor will write;
  `[display.outdoor_card]` `high_low = true` turns on the high and low. A unit's name may
  have dots in it (`[display.chart.outdoor]`), and a dotted section is never read as a sensor.
- **The older forms still count**, under it: `[layout] dashboard / outdoor_chart /
  high_low` and `[outdoor_rows]` / `[sensor_rows]` (`1 = pressure`: listed rows first, the
  rest after in their usual order). The setup page moves what it saves out of `[layout]`.
- **A filelet reads its own unit's property** as `{{@name}}`, and tests one as
  `{{if @high_low}}`: `false`, `no`, `off`, `0` and empty are off.
- The pages read them from `display.js` (`CC0AC_DISPLAY.units`), like everything else
  about how they are drawn. `current.json`, the chart data and `database.*` carry none of
  them. Tests: `tests/test_1_8_6.py`.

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
     preview. Nothing is written. A pick is a link (`/editor#unit=row.wind`,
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
     - **Not yet:** which panes the dashboard shows and in what order is the setup page's
       (`[display.page_dashboard] panes`), not a slot here; a new pane or card is made in
       a file, then filled here.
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

## 5. Order

Build and test in order: step 1 (done, 1.7.39), then step 2 (1.8) in the order of 3.8,
then step 3. Each step is a release of its own, and each one leaves an unset station looking
exactly as it did.
