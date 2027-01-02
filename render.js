// The CC0AC renderer (SPEC.md 3.5, 1.8). One file, run in two places: the browser
// loads it for live updates (and the editor, later), and the station runs it with qjs
// to build its pages. Filelets and values in, HTML text out; nothing else.
//
// In a filelet:
//   {{atlas.temperature}}               a value, escaped, tagged with its name
//   {{atlas.temperature|temperature}}   ... shown by a format (FORMATS below)
//   {{include outdoor}}                 another unit or filelet, rendered here
//   {{repeat quakes.felt quake_row}}    quake_row once per item; inside it, {{.mag}} is
//                                       quakes.felt.N.mag and {{.#}} the item's number
//   {{repeat sensors.indoor card}}      a list of names: inside it, {{.temperature}} is
//                                       living_room.temperature and {{.}} is living_room
//   {{=atlas.temperature|temp_color}}   a value for inside an attribute: escaped, untagged
//   {{if .humidity}} … {{else}} … {{end}}
//                                       shown only when it has a value; also `not`, `and`,
//                                       `or`, and `= != > <` against a word or number
//   {{@title}}                          the unit's own setting (title, icon, ...)
//   {{@value}}                          the value its `value` names, in its `format`
//   {{@children}}                       the units its `children` lists, in order
//   {{if @value}}                       a unit's own value: shown only when it has one
//   {{if @high_low}}                    a unit's own setting: on unless missing, blank,
//                                       false, no, off or 0 (a display property, SPEC 3.4.5)
//   {{chart outdoor}}                   a place for a piece the page's own code draws
//
// A unit (a section of the map) has a kind; with no filelet of its own it is drawn by
// its kind's filelet, "kind:<kind>". A surface ("dashboard", "status") reads
// display.<surface>.<name> before <name>: the most specific name wins (SPEC 3.4.2).
//
// The database is the only door (SPEC 3.4.5): the values given are database.* names (the
// readings, the forecast, the station's own facts) and display.* names (how a surface
// shows them, and the page's own state, display.page.*). A name a filelet writes without
// a root is the database's: {{atlas.temperature}} is database.atlas.temperature. Anything
// else given is left out, and said once in the errors: a display can't reach a source.
//
// qjs:     qjs --std render.js < {"files", "units", "values", "root", "surface", "now"}  →  {"html", "used", "errors"}
//          and "status": /status.json, read as database.status.* names, for the status page
//          by_unit: {unit: the names it read itself}, for the editor's "who reads what"
//          now: the time to show ages against, in ms; the station's clock, the browser's
// browser: CC0AC.render({...}) the same; CC0AC.format(value, format, values) for one value.

(function (root) {
  "use strict";

  // The stored units (°F, mph, inHg, in, mi) to the owner's: factor, offset, label, decimals.
  // The same table as units.py KINDS; a test keeps the two the same.
  var KINDS = {
    temperature: { f: [1, 0, "°F", 1], c: [5 / 9, -32 * 5 / 9, "°C", 1] },
    wind: { mph: [1, 0, " mph", 0], kmh: [1.609344, 0, " km/h", 0], ms: [0.44704, 0, " m/s", 1],
            knots: [0.868976, 0, " kn", 0] },
    pressure: { inhg: [1, 0, " inHg", 2], hpa: [33.8639, 0, " hPa", 1], mmhg: [25.4, 0, " mmHg", 1] },
    rain: { "in": [1, 0, " in", 2], mm: [25.4, 0, " mm", 1] },
    distance: { mi: [1, 0, " mi", 0], km: [1.609344, 0, " km", 0] }
  };
  var DEFAULT_UNITS = { temperature: "f", wind: "mph", pressure: "inhg", rain: "in", distance: "mi" };
  // Kinds with no choice of their own (units.js): heights follow the distance, feet with
  // miles and metres with kilometres; snow and hail follow the rain, inches or centimetres.
  var FOLLOWS = {
    height: ["distance", { mi: [1, 0, " ft", 0], km: [0.3048, 0, " m", 0] }],
    snow: ["rain", { "in": [1, 0, " in", 2], mm: [2.54, 0, " cm", 1] }]
  };
  // Dates and times: the station's clock (sky.js), never this runtime's locale.
  function T() { return root.CC0AC_TIME; }
  // 6024 → "6,024", the same everywhere.
  function grouped(n) { return String(n).replace(/^(-?\d+)/, function (w) { return w.replace(/\B(?=(\d{3})+$)/g, ","); }); }
  var MISSING = "—";
  var PLACES = { chart: 1, strip: 1, graphic: 1 };
  var NAME = /^[a-z0-9_]+(\.[a-z0-9_]+)*$/;
  var SECRET = /(^|\.)(password|passwords|token|tokens|secret|secrets|credential|credentials)(\.|$)/;

  function isNum(v) { return typeof v === "number" && isFinite(v); }
  function has(v) { return !(v === undefined || v === null || v === ""); }

  function esc(s) {
    return String(s).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }

  function converted(kind, v, values, change) {
    var table = FOLLOWS[kind] ? FOLLOWS[kind][1] : KINDS[kind], chosen = FOLLOWS[kind] ? FOLLOWS[kind][0] : kind;
    var unit = (values && values["wrangler.units." + chosen]) || DEFAULT_UNITS[chosen];
    var k = table[unit] || table[DEFAULT_UNITS[chosen]];
    return { n: v * k[0] + (change ? 0 : k[1]), label: k[2], places: k[3] };
  }

  function measure(kind, opts) {
    return function (v, arg, values) {
      if (!isNum(v)) return String(v);
      var c = converted(kind, v, values, opts.change);
      var places = arg === "" || arg === undefined ? c.places : Number(arg);
      var s = c.n.toFixed(places);
      if (opts.change && c.n > 0) s = "+" + s;
      return s + (opts.bare ? "" : opts.degree ? "°" : c.label);
    };
  }

  var FORMATS = {
    text: function (v) { return String(v); },
    int: function (v) { return isNum(v) ? String(Math.round(v)) : String(v); },
    fixed: function (v, arg) { return isNum(v) ? v.toFixed(arg === "" ? 1 : Number(arg)) : String(v); },
    pct: function (v) { return isNum(v) ? Math.round(v) + "%" : String(v); },
    temperature: measure("temperature", {}),          // 49.9°F
    degrees: measure("temperature", { degree: true }), // 49.9°
    temperature_change: measure("temperature", { change: true }),
    wind: measure("wind", {}),
    pressure: measure("pressure", {}),
    pressure_change: measure("pressure", { change: true }),
    rain: measure("rain", {}),
    distance: measure("distance", {}),
    // A value and its unit in one piece of text, so a refresh rewrites both, and the
    // browser lays the line out the same as a page that wrote it whole.
    rain_rate: function (v, arg, values) { return isNum(v) ? measure("rain", {})(v, "", values) + "/h" : String(v); },
    lux: function (v) { return isNum(v) ? v.toFixed(0) + " lux" : String(v); },
    height: measure("height", {}),
    snow: measure("snow", {}),
    // "1.25 in", "0.9 in", "3 cm": no trailing zeros, for amounts a person measured (short:snow).
    "short": function (v, arg, values) {
      if (!isNum(v)) return String(v);
      var c = converted(arg || "rain", v, values);
      return String(Number(c.n.toFixed(c.places))) + c.label;
    },
    number: function (v, arg, values) {               // number:temperature, the number only;
      var a = String(arg || "temperature").split(":");  // number:temperature:0, to the degree
      return measure(a[0], { bare: true })(v, a.length > 1 ? a[1] : "", values);
    }
  };

  // Formats that write their own markup (escaping what they put in it), for the rules too
  // big for a filelet: the "… ago" label the page keeps ticking, a sensor card's foot.
  // Each is (value, arg, values, name, now) → HTML, and is given missing values too.
  var HTML_FORMATS = {};

  // ── The dashboard's rules (SPEC 3.1: rules are named and written in code) ──────────

  // "… ago", as the page's ticker keeps it (weather.html tickAges); red past `stale` minutes.
  function ago(mins) {
    return mins < 1 ? "just now" : mins < 60 ? Math.round(mins) + " min ago"
      : mins < 1440 ? Math.round(mins / 60) + " h ago" : Math.round(mins / 1440) + " d ago";
  }
  // ── The forecast (forecast.json, from the National Weather Service) ──
  // The short forecast → one emoji; the first matching rule wins, "X then Y" read by its
  // first half. {{=.sky|sky_emoji}}: day or night from the item's own .day.
  function skyEmoji(text, day, moonEmoji) {
    var t = String(text || "").split(" then ")[0].toLowerCase();
    if (/thunder/.test(t)) return "⛈️";
    if (/snow|flurr|blizzard|sleet|freezing|ice/.test(t)) return "🌨️";
    if (/rain|shower|drizzle/.test(t)) return /chance/.test(t) && day ? "🌦️" : "🌧️";
    if (/fog|haze|smoke|dust/.test(t)) return "🌫️";
    if (/overcast|^cloudy|mostly cloudy/.test(t)) return day && /mostly/.test(t) ? "🌥️" : "☁️";
    if (/partly/.test(t)) return day ? "⛅" : "☁️";
    if (/mostly (sunny|clear)/.test(t)) return day ? "🌤️" : (moonEmoji || "🌙");
    if (/sunny|clear|fair/.test(t)) return day ? "☀️" : (moonEmoji || "🌙");
    if (/wind|breezy|blustery/.test(t)) return "💨";
    return day ? "🌤️" : "☁️";
  }
  var CARDINALS = ["N", "NNE", "NE", "ENE", "E", "ESE", "SE", "SSE", "S", "SSW", "SW", "WSW", "W", "WNW", "NW", "NNW"];
  FORMATS.sky_emoji = function (text, arg, values, name) {
    return skyEmoji(text, name ? values[name.replace(/sky$/, "day")] : false, values["sky.moon.emoji"]);
  };
  // "8 PM" on the station's clock.
  FORMATS.hour = function (iso) { return T().hour(iso); };
  // An hour's label in a strip: midnight is the new day's name.
  HTML_FORMATS.hour_label = function (iso) {
    if (!has(iso)) return "";
    return T().hours(iso) === 0 ? '<span class="day">' + esc(T().weekday(iso)) + "</span>"
      : esc(FORMATS.hour(iso));
  };
  // A wind's direction ("SE") as an arrow pointing the way it blows.
  HTML_FORMATS.arrow_from = function (from) {
    return has(from) ? '<span class="arrow" style="transform: rotate(' + CARDINALS.indexOf(String(from)) * 22.5 + 'deg)">↓</span>' : "";
  };
  // "issued 2 h ago", and "· last fetch failed" when the last fetch of that part failed.
  // {{=forecast.hourly.updated|issued:forecast}}; a part written with dots names its error in full.
  HTML_FORMATS.issued = function (iso, part, values, name, now) {
    var err = values[part.indexOf(".") >= 0 ? part : "forecast.errors." + part];
    if (!has(iso) && !has(err)) return "";
    var issued = has(iso) ? '<span class="' + (has(err) && (now - new Date(iso).getTime()) / 60000 > 0 ? "stale" : "ts") +
      '" data-age="' + esc(iso) + '" data-prefix="issued "\n    data-stale="' + (has(err) ? 0 : "Infinity") + '">issued ' +
      ago((now - new Date(iso).getTime()) / 60000) + "</span>" : "";
    return has(err) ? '<span class="stale" title="' + esc(err) + '">' + issued + " · last fetch failed</span>" : issued;
  };
  // A chance of rain worth showing: 10% and up.
  HTML_FORMATS.pop = function (p) {
    return isNum(p) && p >= 10 ? '<span class="pop">💧' + p + "%</span>" : "";
  };
  // A forecast day's temperatures, "52° / 30°", corrected for how the forecast has done here,
  // with the forecast's own in brackets when the correction changes what is shown.
  // {{=.high_f|day_temps}}: the low and the corrections are the day's own .low_f, .high_add, .low_add.
  function sibling(name, field, values) { return values[name.replace(/[a-z_]+$/, field)]; }
  HTML_FORMATS.day_temps = function (high, arg, values, name) {
    var low = sibling(name, "low_f", values), hiAdd = sibling(name, "high_add", values) || 0,
        loAdd = sibling(name, "low_add", values) || 0;
    function t(f, add) { return FORMATS.number(f + add, "temperature:0", values) + "°"; }
    var hi = isNum(high) ? t(high, hiAdd) : "", lo = isNum(low) ? t(low, loAdd) : "";
    var plainHi = isNum(high) ? t(high, 0) : "", plainLo = isNum(low) ? t(low, 0) : "";
    var nws = hi !== plainHi || lo !== plainLo
      ? ' <span class="ts">(NWS ' + [plainHi, plainLo].filter(Boolean).join("/") + ")</span>" : "";
    return hi + (hi && lo ? " / " : "") + '<span class="ts">' + lo + "</span>" + nws;
  };
  // The NWS's wind text, "5 to 10 mph", with its direction, in the station's wind unit:
  // "NE winds 3 mph". {{=.wind|nws_wind}}: the direction is the half's own .wind_from.
  FORMATS.nws_wind = function (text, arg, values, name) {
    if (text === undefined || text === null || text === "") return "";
    var from = sibling(name, "wind_from", values);
    var speed = String(text).replace(/\s*mph\s*$/i, "").replace(/\d+(\.\d+)?/g, function (n) {
      var c = converted("wind", Number(n), values); return String(Number(c.n.toFixed(c.places)));
    }) + converted("wind", 0, values).label;
    return (from ? from + " winds " : "Winds ") + speed;
  };
  // Why the temperatures were corrected, when they were: {{=.high_f|why_here}}.
  HTML_FORMATS.why_here = function (high, arg, values, name) {
    var low = sibling(name, "low_f", values), hiAdd = sibling(name, "high_add", values) || 0,
        loAdd = sibling(name, "low_add", values) || 0;
    function t(f, add) { return FORMATS.number(f + add, "temperature:0", values); }
    if (!(isNum(high) && t(high, hiAdd) !== t(high, 0)) && !(isNum(low) && t(low, loAdd) !== t(low, 0))) return "";
    function signed(f) { var n = converted("temperature", f, values, true).n; return (n >= 0 ? "+" : "") + n.toFixed(1) + "°"; }
    return "<p><b>Here:</b> adjusted for how the forecast has done at " + esc(values["forecast.local.sensor_name"]) +
      ":\n      the high " + signed(hiAdd) + ", the low " + signed(loAdd) + ".</p>";
  };
  // Today against yesterday: "3° warmer than yesterday"; vs_yesterday:short, "3° warmer".
  var ABOUT_THE_SAME_F = 2;
  FORMATS.vs_yesterday = function (d, arg, values) {
    if (!isNum(d)) return "";
    var short = arg === "short";
    if (Math.abs(d) <= ABOUT_THE_SAME_F) return short ? "as yesterday" : "about the same as yesterday";
    var n = Math.round(Math.abs(converted("temperature", d, values, true).n));
    return n + "° " + (d > 0 ? "warmer" : "cooler") + (short ? "" : " than yesterday");
  };
  // How often it rained here when the forecast gave about this chance: {{=.pop|rain_here}}.
  HTML_FORMATS.rain_here = function (pop, arg, values) {
    if (!isNum(values["forecast.local.rain.count"])) return "";
    for (var i = 0; i < values["forecast.local.rain.count"]; i++) {
      var b = function (f) { return values["forecast.local.rain." + i + "." + f]; };
      if (pop >= b("from") && (pop < b("to") || b("to") === 100)) {
        return b("days") >= 5 ? "<p><b>Here:</b> of the " + b("days") + " days the forecast gave a " + b("from") + "–" + b("to") +
          "% chance of rain, it rained on " + (b("rained") ? b("rained") : "none") + ".</p>" : "";
      }
    }
    return "";
  };

  // ── Records and normals (climate.json) ──
  // A temperature is followed by ° alone; anything else by its unit.
  function after(kind, values) { return kind === "temperature" ? "°" : " " + converted(kind, 0, values).label.trim(); }
  function shortDay(d, year) { return T().monthDay(String(d), year); }
  FORMATS.short_day = function (d) { return shortDay(d, true); };
  // "Mon", from a day (2026-12-28) or a time, on the station's calendar.
  FORMATS.weekday = function (d) { return T().weekday(String(d)); };
  // A gust worth naming beside the wind: " (21)" when it is 5 mph or more over the wind
  // beside it (.wind), nothing otherwise. {{=.gust|gust_over}}
  FORMATS.gust_over = function (g, arg, values, name) {
    var w = name ? values[name.replace(/[a-z_]+$/, "wind")] : null;
    return isNum(g) && isNum(w) && g >= w + 5 ? " (" + FORMATS.number(g, "wind:0", values) + ")" : "";
  };
  FORMATS.month_day = function (d) { return shortDay(d, false); };
  // Degree days: a difference, whole degrees; none yet reads 0.
  FORMATS.degree_days = function (v, arg, values) {
    return converted("temperature", isNum(v) ? v : 0, values, true).n.toFixed(0);
  };
  // "50° · normal 54° (−3)": {{=.high|vs_normal:temperature:climate.normal.high:0}}. A normal
  // written ".x" is the value's neighbour. Its unit is shown when there is no normal to carry it.
  HTML_FORMATS.vs_normal = function (v, arg, values, name) {
    var a = String(arg).split(":"), kind = a[0], nname = a[1] || "";
    if (nname.charAt(0) === ".") nname = name.slice(0, name.lastIndexOf(".")) + nname;
    var normal = values[nname];
    var shown = isNum(v) ? converted(kind, v, values).n.toFixed(converted(kind, v, values).places) : MISSING;
    var out = esc(shown) + (kind === "temperature" || !isNum(normal) ? esc(after(kind, values)) : "");
    if (!isNum(normal)) return out;
    var x = converted(kind, isNum(v) ? v : 0, values), n = converted(kind, normal, values);
    var places = a.length > 2 && a[2] !== "" ? Number(a[2]) : x.places, d = x.n - n.n;
    var cls = Math.abs(d) < 0.5 * Math.pow(10, -places) ? "" : d > 0 ? "above" : "below";
    return out + " · normal " + n.n.toFixed(places) + esc(after(kind, values)) + ' <span class="' + cls + '">(' +
      (d >= 0 ? "+" : "") + d.toFixed(places) + ")</span>";
  };
  // A record: "105.0° Jun 8, 2022". {{=.records.all.hottest|record:temperature:1}}
  function recordText(prefix, kind, places, values) {
    var v = values[prefix + ".value"];
    if (!isNum(v)) return MISSING;
    var c = converted(kind, v, values);
    return esc(c.n.toFixed(places === undefined ? c.places : places) + after(kind, values)) +
      ' <span class="ts">' + esc(shortDay(values[prefix + ".day"], true)) + "</span>";
  }
  HTML_FORMATS.record = function (v, arg, values, name) {
    var a = String(arg).split(":");
    return recordText(name, a[0], a.length > 1 ? Number(a[1]) : undefined, values);
  };
  // Hottest and coldest this month, this year and ever; a longer period's record that is the
  // same day as a shorter one's is left out (a young station has one). {{=.records|extremes}}
  HTML_FORMATS.extremes = function (v, arg, values, name) {
    var out = "";
    [["hottest", "🔥", "Hottest"], ["coldest", "🧊", "Coldest"]].forEach(function (k) {
      var shown = null;
      [["month", "this month"], ["year", "this year"], ["all", "ever"]].forEach(function (p) {
        var at = name + "." + p[0] + "." + k[0];
        if (!has(values[at + ".day"]) && !has(values[at + ".value"])) return;
        if (shown && values[at + ".day"] === values[shown + ".day"] && values[at + ".value"] === values[shown + ".value"]) return;
        var text = recordText(at, "temperature", 1, values);
        if (text.indexOf(MISSING) < 0)
          out += '<div class="row"><span>' + k[1] + " " + k[2] + " " + p[1] + "</span><span>" + text + "</span></div>";
        shown = at;
      });
    });
    return out;
  };

  // ── Air quality (air.json, from Open-Meteo; pollen from Google or pollen.com) ──
  // The EPA band's colour as a dot, the band's name beside the number: {{=air.aqi|aqi}} reads
  // the value's neighbour .band.
  HTML_FORMATS.aqi = function (v, arg, values, name) {
    if (!isNum(v)) return MISSING;
    var band = name.slice(0, name.lastIndexOf(".") + 1) + "band";
    return '<span style="color:' + esc(values[band + ".colour"] || "inherit") + '">●</span> ' + Math.round(v) +
      (has(values[band + ".name"]) ? ' <span class="ts">' + esc(values[band + ".name"]) + "</span>" : "");
  };
  FORMATS.ug = function (v) { return isNum(v) ? Math.round(v * 10) / 10 + " µg/m³" : String(v); };
  FORMATS.tenths = function (v) { return isNum(v) ? String(Math.round(v * 10) / 10) : String(v); };
  FORMATS.whole = function (v) { return isNum(v) ? String(Math.round(v)) : String(v); };
  // The first day of a list is "today"; the rest by name. {{=.day|today_or_weekday:air.days.0.day}}
  FORMATS.today_or_weekday = function (d, arg, values) {
    return d === values[arg] ? "today" : T().weekday(String(d), true);
  };
  // The pollen forecast: a row a day with its index and level, then the plants behind it (once,
  // when the days agree). {{=air.pollen_forecast|pollen_rows}}
  HTML_FORMATS.pollen_rows = function (v, arg, values, name, now) {
    var f = function (k) { return values[name + "." + k]; };
    if (!isNum(f("days.count"))) return "";
    var local = function (n) { return T().day(now + n * 86400000); };
    var when = function (d) {
      return d === local(0) ? "today" : d === local(1) ? "tomorrow"
        : T().weekday(String(d), true);
    };
    var failed = has(values["air.errors.pollen"]) ? HTML_FORMATS.issued(f("updated"), "air.errors.pollen", values, name, now) : "";
    var days = [];
    for (var i = 0; i < f("days.count"); i++) if (f("days." + i + ".day") >= local(0)) days.push("days." + i);
    var plants = function (d) {
      var out = [];
      for (var j = 0; j < (f(d + ".types.count") || 0); j++) {
        var lv = f(d + ".types." + j + ".level.name");
        out.push(esc(f(d + ".types." + j + ".name")) + (has(lv) && f("scale") === 5 ? " " + esc(String(lv).toLowerCase()) : ""));
      }
      return out.join(", ");
    };
    var level = function (d) {
      if (!isNum(f(d + ".index"))) return MISSING;
      var lv = f(d + ".level.name");
      return '<span style="color:' + esc(f(d + ".level.colour") || "inherit") + '">●</span> ' +
        Math.round(f(d + ".index") * 10) / 10 + " of " + f("scale") + (has(lv) ? ' <span class="ts">' + esc(lv) + "</span>" : "");
    };
    var row = function (label, value) {
      return value.indexOf(MISSING) >= 0 ? "" : '<div class="row"><span>' + label + "</span><span>" + value + "</span></div>";
    };
    var same = days.every(function (d) { return plants(d) === plants(days[0]); }), out = "";
    days.forEach(function (d, i) { out += row("🌼 Pollen " + when(f(d + ".day")), level(d) + (i === 0 ? failed : "")); });
    days.forEach(function (d, i) {
      if (!plants(d) || (i !== 0 && same)) return;
      var w = when(f(d + ".day"));
      out += row(same ? "🌿 Pollen from" : "🌿 " + w.charAt(0).toUpperCase() + w.slice(1) + " from", plants(d));
    });
    return out;
  };

  // ── Earthquakes (quakes.json, from USGS): a record of what happened, never a warning ──
  FORMATS.quake_mag = function (m) { return isNum(m) ? "M" + (Math.round(m * 10) / 10).toFixed(1) : String(m); };
  FORMATS.quake_depth = function (km, arg, values) { return isNum(km) ? measure("distance", {})(km / 1.609344, "", values) + " deep" : String(km); };
  FORMATS.quake_when = function (t) {
    return T().weekday(t * 1000) + " " + T().clock(t * 1000);
  };
  // Shallow quakes bright, deep ones darker: depth is most of why one is felt or not.
  function quakeColour(km) { return km < 5 ? "#ffd27a" : km < 10 ? "#ff9f43" : km < 20 ? "#e0603a" : "#a83a3a"; }
  // ✋ beside a quake likely felt here: {{=.mmi|felt_here}}, against quakes.felt_mmi.
  HTML_FORMATS.felt_here = function (mmi, arg, values) {
    return isNum(mmi) && mmi >= values["quakes.felt_mmi"] ? ' · <span title="Likely felt here">✋</span>' : "";
  };
  // When USGS was last asked; red with the reason if the last ask failed. {{=quakes.updated|quake_checked}}
  HTML_FORMATS.quake_checked = function (iso, arg, values, name, now) {
    var err = values["quakes.errors.quakes"];
    if (has(err)) return '<span class="stale" title="' + esc(err) + '">last check failed</span>';
    if (!has(iso)) return "";
    return '<span class="ts" data-age="' + esc(iso) + '" data-prefix="checked "\n    data-stale="Infinity">checked ' +
      ago((now - new Date(iso).getTime()) / 60000) + "</span>";
  };
  // " (the newest 12 of 30)" when the list is cut. {{=quakes.week.count|newest_of:12}}
  FORMATS.newest_of = function (n, arg) { return isNum(n) && n > Number(arg) ? " (the newest " + arg + " of " + n + ")" : ""; };
  // The week's quakes around the station: rings at a tenth, half and all of the radius,
  // a dot each (size by magnitude, colour by depth), the newest drawn last. {{=quakes.miles|quake_map}}
  HTML_FORMATS.quake_map = function (miles, arg, values) {
    var R = 100, size = 2 * R + 24, c = size / 2, far = miles || 100, dist = measure("distance", {});
    var rings = [far / 10, far / 2, far].map(function (mi) {
      return '<circle cx="' + c + '" cy="' + c + '" r="' + R * mi / far + '" fill="none"\n      stroke="var(--border)"/><text x="' +
        (c + 3) + '" y="' + (c - R * mi / far + 11) + '" font-size="10" fill="var(--muted)">' + esc(dist(mi, "", values)) + "</text>";
    }).join("");
    var dots = "";
    for (var i = (values["quakes.week.count"] || 0) - 1; i >= 0; i--) {
      var e = function (k) { return values["quakes.week." + i + "." + k]; };
      var d = R * Math.min(e("mi"), far) / far, a = e("bearing") * Math.PI / 180;
      dots += '<circle cx="' + (c + d * Math.sin(a)).toFixed(1) + '" cy="' + (c - d * Math.cos(a)).toFixed(1) + '"\n      r="' +
        Math.max(2, 2 + (e("mag") - 1.5) * 2.2).toFixed(1) + '" fill="' + quakeColour(e("depth_km")) +
        '" fill-opacity="0.8"\n      stroke="#000" stroke-width="0.5"><title>' +
        esc(FORMATS.quake_mag(e("mag")) + " · " + e("place") + " · " + FORMATS.quake_when(e("t"))) + "</title></circle>";
    }
    return '<svg width="' + size + '" height="' + size + '" viewBox="0 0 ' + size + " " + size +
      '" role="img" aria-label="Earthquakes around the station">\n    ' + rings +
      '<text x="' + c + '" y="10" font-size="10" fill="var(--muted)" text-anchor="middle">N</text>\n    ' + dots +
      '<circle cx="' + c + '" cy="' + c + '" r="3" fill="var(--accent)"><title>The station</title></circle></svg>';
  };
  // ── Maps (issue #14): pictures other services draw, fetched by the browser from them ──
  // The whole card, one picture at a time and a tab for each, or nothing when none can show:
  // {radar} needs the station's radar ([maps] radar, else the forecast's nearest), {lat} and
  // {lon} its place, and a "us" one (the shipped ones) the Weather Service forecasting here.
  // Each picture's address carries the ten minutes it was drawn in, so the page fetches it
  // again as the service redraws it. {{=maps.count|map_gallery}}
  HTML_FORMATS.map_gallery = function (count, arg, values, name, now) {
    var radar = values["maps.radar"] || values["forecast.radar"], lat = values["wrangler.latitude"],
      lon = values["wrangler.longitude"], nws = !!values["forecast.radar"], shown = [];
    function fill(url) {
      if (!url) return url;
      if (/\{radar\}/.test(url) && !radar) return null;
      if (/\{(lat|lon)\}/.test(url) && !(isNum(lat) && isNum(lon))) return null;
      return url.replace(/\{radar\}/g, radar || "").replace(/\{lat\}/g, isNum(lat) ? lat.toFixed(4) : "")
        .replace(/\{lon\}/g, isNum(lon) ? lon.toFixed(4) : "");
    }
    for (var i = 0; i < (count || 0); i++) {
      var m = function (k) { return values["maps." + i + "." + k]; };
      if (m("us") && !nws) continue;
      var url = fill(m("url")), link = m("link") ? fill(m("link")) : url;
      if (url && m("label")) shown.push({ label: m("label"), url: url, link: link || url });
    }
    if (!shown.length) return "";
    var bucket = Math.floor((now || Date.now()) / 600000);
    var tabs = shown.map(function (m, i) {
      return '<button type="button" data-map="' + i + '"' + (i ? "" : ' class="on"') + ">" + esc(m.label) + "</button>";
    }).join("");
    var pictures = shown.map(function (m, i) {
      var host = (/^https?:\/\/([^\/:?#]+)/.exec(m.url) || [])[1] || "";
      return '<figure data-map="' + i + '"' + (i ? " hidden" : "") + '><a href="' + esc(m.link) +
        '" target="_blank" rel="noopener"><img loading="lazy" src="' + esc(m.url + (m.url.indexOf("?") < 0 ? "?" : "&") + "t=" + bucket) +
        '" alt="' + esc(m.label) + '"></a><figcaption class="ts">' + esc(m.label) + (host ? " · " + esc(host) : "") +
        " · tap to open it there</figcaption></figure>";
    }).join("");
    return '<div class="card outdoor maps">\n    <div class="name"><span>🗺️ Maps</span></div>\n    <div class="map-tabs">' + tabs +
      "</div>\n    " + pictures + "\n  </div>";
  };
  // The line at the top: the quake today most likely felt here, and how many more. {{=quakes.felt|quake_line}}
  HTML_FORMATS.quake_line = function (v, arg, values, name, now) {
    var n = values["quakes.felt.count"] || 0, top = -1;
    var f = function (i, k) { return values["quakes.felt." + i + "." + k]; };
    for (var i = 0; i < n; i++) if (top < 0 || f(i, "mmi") > f(top, "mmi")) top = i;
    if (top < 0) return "";
    var m = Math.max(0, Math.round((now / 1000 - f(top, "t")) / 60));
    var ago = m < 60 ? m + " min ago" : m < 1440 ? Math.round(m / 60) + " h ago" : Math.round(m / 1440) + " days ago";
    var more = n > 1 ? ' <span class="ts">· and ' + (n - 1) + " more likely felt today</span>" : "";
    return '<a href="' + esc(f(top, "url")) + '" target="_blank" rel="noopener">🫨 Earthquake ' + FORMATS.quake_mag(f(top, "mag")) +
      " · " + measure("distance", {})(f(top, "mi"), "", values) + " " + esc(f(top, "dir")) + " · " +
      FORMATS.quake_depth(f(top, "depth_km"), "", values) + " · " + ago + more +
      '<div class="ts">' + esc(f(top, "place")) + " · likely felt here · from USGS</div></a>";
  };

  // ── The top of the dashboard: advisories, the station's alerts, when it last heard ──
  // When something began or ends, short: "3:42 PM" today, "Tue 3:42 PM" another day, with the
  // date too past a week. A station time (seconds) or an NWS one (ISO text).
  function when(t, sameDayAs, now) {
    if (t === null || t === undefined || t === "") return "";
    var d = new Date(typeof t === "number" ? t * 1000 : t);
    if (isNaN(d)) return "";
    var clock = T().clock(d, true);
    var ref = sameDayAs ? new Date(typeof sameDayAs === "number" ? sameDayAs * 1000 : sameDayAs) : new Date(now);
    if (T().day(d) === T().day(ref)) return clock;
    if (Math.abs(d - now) > 6 * 86400000) return T().monthDay(d) + " " + clock;
    return T().weekday(d) + " " + clock;
  }
  // "Wed 12 AM – 8 AM": an NWS alert's span; the end leaves out its day when it is the start's.
  function span(onset, ends, now) {
    if (!ends) return onset ? "from " + when(onset, null, now) : "";
    if (!onset || new Date(onset) <= new Date(now)) return "until " + when(ends, null, now);
    return when(onset, null, now) + " – " + when(ends, onset, now);
  }
  function list(values, prefix, fields) {
    var out = [];
    for (var i = 0; i < (values[prefix + ".count"] || 0); i++) {
      var o = {};
      fields.forEach(function (f) { var v = values[prefix + "." + i + "." + f]; if (has(v)) o[f] = v; });
      out.push(o);
    }
    return out;
  }
  // What needs looking after (upkeep.py), folded into one line that opens to each with what to
  // do. (A station old enough to send only warnings sends no values, and its page draws them.)
  // Open stays open: page.open.
  HTML_FORMATS.system_advisories = function (v, arg, values, name, now) {
    var items = list(values, "advisories", ["what", "short", "fix", "since", "retry"]);
    if (!items.length) return "";
    var title = items.length === 1 ? "System advisory: " + esc(items[0].short)
      : "System advisories (" + items.map(function (a) { return esc(a.short); }).join(", ") + ")";
    return '<details class="warning"' + (values["display.page.open"] ? " open" : "") + "><summary>🛠️ " + title + "</summary>" +
      items.map(function (a) {
        return '<div class="item">' + esc(a.what) + (a.since ? ' <span class="when">since ' + esc(when(a.since, null, now)) + "</span>" : "") +
          (a.fix ? '<div class="fix">👉 ' + esc(a.fix) + "</div>" : "") +
          (a.retry ? '<button class="retry" data-retry="' + esc(a.retry) + '">Try now</button>' : "") + "</div>";
      }).join("") + "</details>";
  };
  // The National Weather Service's alerts here: one opens to its text; two or more fold into one
  // line naming them, "⚠️ Weather advisories (Wind, Cold Weather ×2)". The worst come first.
  HTML_FORMATS.weather_alerts = function (v, arg, values, name, now) {
    var severe = function (a) { return a.severity === "Extreme" || a.severity === "Severe"; };
    var items = list(values, "forecast.alerts", ["event", "severity", "onset", "ends", "headline", "description", "instruction"]);
    items = items.map(function (a, i) { return [a, i]; })
      .sort(function (x, y) { return (severe(y[0]) - severe(x[0])) || (x[1] - y[1]); }).map(function (x) { return x[0]; });
    var one = function (a) {
      var s = span(a.onset, a.ends, now);
      return '<details class="alert' + (severe(a) ? " severe" : "") + '"><summary>⚠️ ' + esc(a.event) + (s ? " · " + esc(s) : "") +
        '</summary>\n      <div class="text">' + esc([a.headline, a.description, a.instruction].filter(Boolean).join("\n\n")) + "</div></details>";
    };
    if (items.length < 2) return items.map(one).join("");
    var last = function (e) { return (e || "").split(" ").pop(); };
    var same = items.every(function (a) { return last(a.event) === last(items[0].event); }) ? last(items[0].event) : "";
    var names = [];
    items.forEach(function (a) {
      var nm = same ? a.event.slice(0, -same.length).trim() || a.event : a.event;
      var seen = names.filter(function (n) { return n.name === nm; })[0];
      if (seen) seen.n++; else names.push({ name: nm, n: 1 });
    });
    var plural = { advisory: "advisories", warning: "warnings", watch: "watches", statement: "statements" }[same.toLowerCase()];
    var kind = plural ? "Weather " + plural : "Weather alerts";
    var ms = function (x) { return x ? new Date(x).getTime() : NaN; };
    var starts = items.map(function (a) { return ms(a.onset); }).filter(function (x) { return !isNaN(x); });
    var ends = items.map(function (a) { return ms(a.ends); }).filter(function (x) { return !isNaN(x); });
    var whole = span(starts.length ? new Date(Math.min.apply(null, starts)).toISOString() : null,
                     ends.length === items.length ? new Date(Math.max.apply(null, ends)).toISOString() : null, now);
    return '<details class="alert group' + (items.some(severe) ? " severe" : "") + '"' + (values["display.page.open"] ? " open" : "") + ">" +
      "<summary>⚠️ " + kind + " (" + names.map(function (x) { return esc(x.name) + (x.n > 1 ? " ×" + x.n : ""); }).join(", ") + ")" +
      (whole ? " · " + esc(whole) : "") + "</summary>" + items.map(one).join("") + "</details>";
  };
  // The station's own alerts aimed at the dashboard (alerts.json), less those this browser
  // cancelled (page.cancelled, a list of ids).
  HTML_FORMATS.station_alerts = function (v, arg, values, name, now) {
    var gone = values["display.page.cancelled"] || [];
    return list(values, "alerts.alerts", ["id", "kind", "since", "title", "message"]).filter(function (a) {
      return gone.indexOf(a.id) < 0;
    }).map(function (a) {
      return '<div class="alert' + (a.kind === "lightning" || a.kind === "nws" ? " severe" : "") + '">' +
        (a.id ? '<button class="cancel" title="Cancel this alert" aria-label="Cancel this alert" data-id="' + esc(a.id) + '">✕</button>' : "") +
        (a.since ? '<span class="when" title="' + esc(T().full(a.since * 1000)) + '">' + esc(when(a.since, null, now)) + "</span>" : "") +
        "<b>🔔 " + esc(a.title.charAt(0).toUpperCase() + a.title.slice(1)) + "</b>" +
        '<div class="text">' + esc(a.message) + "</div></div>";
    }).join("");
  };
  // "updated 2 min ago · 12/28/2026, 1:17:38 PM" {{=wrangler.written|updated_line}}
  HTML_FORMATS.updated_line = function (iso, arg, values, name, now) {
    return HTML_FORMATS.age(iso, "updated ", values, name, now) + " · " + T().full(iso);
  };

  // The hourly strip's button, for the page's own showHours. It says what a tap does:
  // a bare "48 h" read as what was showing (issue #11).
  HTML_FORMATS.hours_toggle = function (hours) {
    return '<button class="more" onclick="showHours = showHours === 24 ? 48 : 24; drawForecast()">' +
      (hours === 48 ? "show 24 h" : "show 48 h") + "</button>";
  };

  HTML_FORMATS.age = function (iso, prefix, values, name, now) {
    if (!has(iso)) return "";
    var stale = isNum(values["display.page.stale_minutes"]) ? values["display.page.stale_minutes"] : 10;
    var mins = (now - new Date(iso).getTime()) / 60000;
    return '<span class="' + (mins > stale ? "stale" : "ts") + '" data-age="' + esc(iso) + '" data-prefix="' +
      esc(prefix || "") + '"\n    data-stale="' + stale + '">' + esc(prefix || "") + ago(mins) + "</span>";
  };

  // The National Weather Service's temperature map scale (weather.html TEMP_COLORS), blended.
  var TEMP_COLORS = [
    [-30, "#ffe6ff"], [-25, "#ffc9ff"], [-20, "#ff94ff"], [-15, "#ff5cff"], [-10, "#ff00ff"],
    [-5, "#cc00ff"], [0, "#9900ff"], [5, "#5e00ff"], [10, "#0808ff"], [15, "#304fff"],
    [20, "#3b86ff"], [25, "#33c2ff"], [30, "#08fffb"], [35, "#2bffc3"], [40, "#30ff87"],
    [45, "#26ff4e"], [50, "#1aff00"], [55, "#6aff00"], [60, "#a1ff00"], [65, "#d4ff00"],
    [70, "#fffb00"], [75, "#ffd900"], [80, "#ffbb00"], [85, "#ff9900"], [90, "#fa7d00"],
    [95, "#d95e00"], [100, "#b84000"], [105, "#992400"], [140, "#800000"]
  ];
  FORMATS.temp_color = function (t) {
    if (!isNum(t)) return "";
    var rgb = function (h) { return [1, 3, 5].map(function (i) { return parseInt(h.slice(i, i + 2), 16); }); };
    var first = TEMP_COLORS[0], last = TEMP_COLORS[TEMP_COLORS.length - 1];
    if (t <= first[0]) return first[1];
    if (t >= last[0]) return last[1];
    var i = 0;
    while (TEMP_COLORS[i][0] < t) i++;
    var a = rgb(TEMP_COLORS[i - 1][1]), b = rgb(TEMP_COLORS[i][1]), k = (t - TEMP_COLORS[i - 1][0]) / (TEMP_COLORS[i][0] - TEMP_COLORS[i - 1][0]);
    return "rgb(" + a.map(function (x, j) { return Math.round(x + (b[j] - x) * k); }).join(",") + ")";
  };
  // The temperature's letter, "F" or "C", for beside a big number.
  FORMATS.temp_letter = function (v, arg, values) { return converted("temperature", 0, values).label.slice(1); };

  // A sensor's name, as the link to its chart: {{.|card_name:indoor}} on the sensor itself.
  HTML_FORMATS.card_name = function (v, chart, values, key) {
    var link = values[key + ".link"] || chart || "indoor", id = values[key + ".sensor_id"];
    var name = esc(has(values[key + ".display_name"]) ? values[key + ".display_name"] : key);
    if (link === "none" || !has(id)) return "<span>" + name + "</span>";
    return '<a class="to-chart" href="charts.html?chart=' + esc(link) + "&amp;sensor=" + esc(encodeURIComponent(id)) +
      '" title="Chart">' + name + "</a>";
  };

  // The line under a sensor's card (weather.html sensorFoot): what was held back, its
  // channel, its battery, and how each receiver heard it this past hour.
  var HELD = { temperature: "temperature", humidity: "humidity", pressure: "pressure", wind: "wind",
    wind_average: "average wind", gust: "gust", wind_direction: "wind direction", gust_direction: "gust direction",
    rain_hour: "rain this hour", rain_today: "rain today", uv: "UV", light: "light",
    last_strike_distance: "strike distance" };
  var RECEIVER_ORDER = ["radio", "hub", "console"];
  HTML_FORMATS.foot = function (v, arg, values, key) {
    var out = "", parts = [];
    Object.keys(HELD).forEach(function (ch) {
      var why = values[key + ".held." + ch + ".why"];
      if (!has(why)) return;
      out += '<div class="foot low" title="held back since ' + esc(T().full(values[key + ".held." + ch + ".since"])) +
        '">⚠ ' + HELD[ch] + " not believed: " + esc(why) + "</div>";
    });
    if (has(values[key + ".channel"])) parts.push("ch " + esc(values[key + ".channel"]));
    var battery = values[key + ".battery"];
    if (has(battery)) {
      parts.push(String(battery).toLowerCase() !== "normal" ? '<span class="low">🪫 battery ' + battery + "</span>" : "🔋 ok");
    }
    var kind = function (who) { return who.split(" ")[0]; }, rx = [];
    for (var i = 0; i < (values[key + ".receivers.count"] || 0); i++) {
      var r = {}, pre = key + ".receivers." + i + ".";
      ["who", "heard", "expected", "percent", "snr_db", "window_s", "every_s"].forEach(function (f) { r[f] = values[pre + f]; });
      if (RECEIVER_ORDER.indexOf(kind(r.who)) >= 0) rx.push(r);
    }
    rx.sort(function (a, b) {
      return RECEIVER_ORDER.indexOf(kind(a.who)) - RECEIVER_ORDER.indexOf(kind(b.who)) || a.who.localeCompare(b.who);
    });
    var barsShown = false, signal = values[key + ".signal"];
    rx.forEach(function (r) {
      var text = has(r.percent) ? r.who + " " + r.percent + "%" : r.who + " " + r.heard;
      if (kind(r.who) === "radio" && has(r.snr_db)) text += " · " + Number(r.snr_db).toFixed(0) + " dB";
      if (kind(r.who) === "hub" && has(signal) && !barsShown) { text += " · " + signal + "/4"; barsShown = true; }
      var span = !r.window_s || r.window_s === 3600 ? "hour"
        : r.window_s % 3600 === 0 ? r.window_s / 3600 + " hours" : Math.round(r.window_s / 60) + " minutes";
      var title = !has(r.expected) ? r.heard + " readings in the last " + span
        : r.heard + " of " + r.expected + " readings in the last " + span + " (one every " + r.every_s + " s)";
      var weak = has(r.percent) && r.percent < 90;
      parts.push('<span title="' + title + '"' + (weak ? ' class="low"' : "") + ">📡 " + esc(text) + "</span>");
    });
    return out + (parts.length ? '<div class="foot">' + parts.join(" · ") + "</div>" : "");
  };

  // ── The outdoor card's rules ─────────────────────────────────────────────────────

  var CARDINALS = ["N", "NNE", "NE", "ENE", "E", "ESE", "SE", "SSE", "S", "SSW", "SW", "WSW", "W", "WNW", "NW", "NNW"];
  FORMATS.compass = function (d) { return isNum(d) ? CARDINALS[Math.round(d / 22.5) % 16] : String(d); };

  // A card's icon: an emoji, or one that changes by itself (sensor_config.py LIVE_ICONS):
  // "sky" is the sun while it's up and the moon after, "moon" the moon in its phase.
  // {{.icon|card_icon:sky}}: the argument is the icon when the sensor has none.
  // {{.icon|card_icon:span}}: in a <span class="icon">, or nothing when there's no icon to show.
  HTML_FORMATS.card_icon = function (icon, arg, values) {
    icon = has(icon) ? icon : arg === "span" ? "" : arg || "";
    var moon = values["sky.moon.emoji"], shown;
    if (icon === "sky") shown = has(moon) ? (values["sky.sun_up"] ? "☀️" : esc(moon)) : "";
    else if (icon === "moon") shown = has(moon) ? esc(moon) : "";
    else shown = esc(icon);
    return arg === "span" ? (shown ? '<span class="icon">' + shown + "</span>" : "") : shown;
  };

  // "11 mph from SSW ↓", the arrow pointing the way the wind blows; the average if there is one.
  HTML_FORMATS.wind_from = function (v, arg, values, key) {
    if (!isNum(values[key + ".wind"])) return MISSING;
    var speed = isNum(values[key + ".wind_average"]) ? values[key + ".wind_average"] : values[key + ".wind"];
    var text = esc(measure("wind", {})(speed, "1", values)), deg = values[key + ".wind_direction"];
    if (!isNum(deg)) return text;
    return text + " from " + CARDINALS[Math.round(deg / 22.5) % 16] +
      ' <span class="arrow" style="transform: rotate(' + deg + 'deg)">↓</span>';
  };

  // The barometer's 3-hour change: forecasters call one under 0.02 inHg steady.
  FORMATS.trend = function (c, arg, values) {
    if (!isNum(c)) return "";
    var shown = measure("pressure", { change: true, bare: true })(c, "", values).replace(/^\+/, "");
    return Math.abs(c) < 0.02 ? " → steady" : c > 0 ? " ↗ +" + shown : " ↘ " + shown;
  };

  FORMATS.uv_level = function (v) {
    if (!has(v)) return MISSING;
    var n = Number(v);
    return n.toFixed(0) + " " + (n < 3 ? "low" : n < 6 ? "moderate" : n < 8 ? "high" : n < 11 ? "very high" : "extreme");
  };
  FORMATS.strikes = function (n) { return isNum(n) ? n + " strike" + (n == 1 ? "" : "s") + " today" : String(n); };

  // When the sensor heard its last strike, short, before the distance: "11/6/26 7:45 AM · ".
  // The AcuRite hub writes it in UTC with no zone; an Ecowitt-style console sends epoch seconds.
  function strikeTime(ts) {
    if (!has(ts)) return "";
    var s = String(ts);
    var d = /^\d+(\.\d+)?$/.test(s) ? new Date(Number(s) * 1000) : new Date(/(Z|[+-]\d\d:?\d\d)$/i.test(s) ? s : s + "Z");
    if (isNaN(d) || d.getFullYear() < 2000) return "";
    return T().short(d).replace(",", "") + " · ";
  }
  // {{.last_strike_distance|last_strike}}: "11/6/26 7:45 AM · 19 mi", the time read beside it.
  FORMATS.last_strike = function (mi, arg, values, name) {
    if (!isNum(mi)) return String(mi);
    var at = name ? values[name.replace(/distance$/, "time")] : null;
    return strikeTime(at) + measure("distance", {})(mi, "", values);
  };

  function dayOf(ms) { return T().day(ms); }
  function clock(d) { return T().clock(d); }
  // ── Sun and moon (sky.js works out sky.*; the station's place is wrangler.*) ──
  // A time of day from a stored time: {{sky.sun.rise|clock}}.
  FORMATS.clock = function (iso) { var d = new Date(iso); return isNaN(d) ? String(iso) : clock(d); };
  // Sunrise to sunset: {{sky.sun.rise|day_length}} reads sky.sun.set beside it.
  FORMATS.day_length = function (rise, arg, values) {
    var set = values["sky.sun.set"], mins = Math.round((new Date(set) - new Date(rise)) / 60000);
    return isNaN(mins) ? String(rise) : Math.floor(mins / 60) + " h " + (mins % 60) + " min";
  };
  FORMATS.moon_days = function (d) { return !isNum(d) ? String(d) : d < 1.5 ? "about a day" : "about " + Math.round(d) + " days"; };
  // Each moon line is one piece of text (a split line sits a pixel off): {{sky.moon.name|moon_phase}}
  // reads sky.moon.lit; {{sky.moon.to_full|moon_coming}} reads sky.moon.to_new.
  FORMATS.moon_phase = function (name, arg, values) {
    var lit = values["sky.moon.lit"];
    return String(name) + (isNum(lit) ? " · " + Math.round(lit * 100) + "% lit" : "");
  };
  FORMATS.moon_coming = function (full, arg, values) {
    return "full moon in " + FORMATS.moon_days(full) + " · new moon in " + FORMATS.moon_days(values["sky.moon.to_new"]);
  };
  // {{wrangler.latitude|degrees_of:NS}}: "32.789° N".
  FORMATS.degrees_of = function (v, arg) {
    return isNum(v) ? Math.abs(v).toFixed(3) + "° " + (v >= 0 ? arg.charAt(0) : arg.charAt(1)) : String(v);
  };
  // A height in feet, rounded to `arg` (1 by default), with the thousands marked: "6,024 ft".
  FORMATS.elevation = function (ft, arg, values) {
    if (!isNum(ft)) return String(ft);
    var c = converted("height", ft, values), step = Number(arg) || 1;
    return grouped(Math.round(c.n / step) * step) + c.label;
  };
  // Visibility: a tenth of a mile under 3, whole miles above.
  FORMATS.visibility = function (mi, arg, values) {
    return isNum(mi) ? measure("distance", {})(mi, mi < 3 ? 1 : 0, values) : String(mi);
  };
  // The airport's cloud layers: {{=forecast.observation.clouds.count|clouds}}.
  var CLOUD_WORDS = { FEW: "few clouds", SCT: "scattered clouds", BKN: "broken clouds",
                      OVC: "overcast", VV: "sky obscured", CLR: "clear", SKC: "clear" };
  FORMATS.clouds = function (n, arg, values) {
    var out = [];
    for (var i = 0; i < (isNum(n) ? n : 0); i++) {
      var amount = values["forecast.observation.clouds." + i + ".amount"], base = values["forecast.observation.clouds." + i + ".base_ft"];
      out.push((CLOUD_WORDS[amount] || amount) + (isNum(base) ? " at " + FORMATS.elevation(base, 100, values) : ""));
    }
    return out.join(", ");
  };
  // An age that never turns red: when the airport looked.
  HTML_FORMATS.age_plain = function (iso, prefix, values, name, now) {
    if (!has(iso)) return "";
    return '<span class="ts" data-age="' + esc(iso) + '" data-prefix="' + esc(prefix || "") + '"\n    data-stale="Infinity">' +
      esc(prefix || "") + ago((now - new Date(iso).getTime()) / 60000) + "</span>";
  };
  // The year of daylight and the sun's angles (sky.js), from the station's place:
  // {{=wrangler.latitude|daylight_year}}.
  HTML_FORMATS.daylight_year = function (lat, arg, values, name, now) {
    var sky = root.CC0AC_SKY;
    if (!sky || !isNum(lat) || !isNum(values["wrangler.longitude"])) return "";
    return sky.yearOfDaylight({ latitude: lat, longitude: values["wrangler.longitude"],
                                elevation_ft: values["wrangler.elevation_ft"] }, new Date(now));
  };

  function guessRow(label, value) {
    return '<div class="row guess"><span>' + label + "</span><span>" + value + "</span></div>";
  }

  // Snow fools an unheated gauge, so on a snowy day two outside guesses sit under the rain
  // (snow.py), only when there's snow to guess at: the grid gives some today, or the airport
  // saw it. {{forecast.snow|snow_guess:forecast}}, {{forecast.snow|snow_guess:airport}}
  HTML_FORMATS.snow_guess = function (v, which, values, name, now) {
    var today = dayOf(now);
    var fc = values["forecast.snow.forecast.day"] === today ? values["forecast.snow.forecast.snow_in"] : null;
    var air = values["forecast.snow.airport.day"] === today;
    if (!(fc > 0) && !(air && values["forecast.snow.airport.snowed"])) return "";
    if (which === "forecast") return has(fc) ? guessRow("❄️ Snow today, NWS", "about " + FORMATS["short"](fc, "snow", values)) : "";
    if (which === "airport" && air) {
      return guessRow("🛬 Water at " + esc(values["forecast.snow.airport.station"]),
        FORMATS["short"](values["forecast.snow.airport.water_in"], "rain", values) + " · measured");
    }
    return "";
  };

  // What you measured by hand today, marked as yours (measured.py), on the first outdoor card,
  // and the way to add one. {{.|measured_rows}}
  var MEASURED_KIND = { snowfall: ["📏 New snow", "snow"], snow_depth: ["📏 Snow on the ground", "snow"],
    rain: ["📏 Rain, your gauge", "rain"], hail: ["📏 Hail, largest", "snow"] };
  HTML_FORMATS.measured_rows = function (v, arg, values, key, now) {
    if (key !== values["sensors.outdoor.0"]) return "";
    var today = dayOf(now), out = "";
    for (var i = 0; i < (values["measured.entries.count"] || 0); i++) {
      var pre = "measured.entries." + i + ".", time = values[pre + "time"] * 1000;
      if (dayOf(time) !== today) continue;
      var kind = values[pre + "kind"], m = MEASURED_KIND[kind] || ["📏 " + esc(kind), "rain"];
      out += '<div class="row by-hand" title="' + esc(values[pre + "note"] || "measured by hand") + '"><span>' + m[0] + "</span>" +
        "<span>" + FORMATS["short"](values[pre + "value_in"], m[1], values) + " · " + clock(new Date(time)) + "</span></div>";
    }
    return out + '<div class="row add local-only"><span>📏 Measured something?</span>' +
      '<span><a href="#" onclick="openMeasure(); return false;">Add it</a></span></div>';
  };

  function split(fmt) {
    var name = fmt || "text", arg = "";
    var colon = name.indexOf(":");
    if (colon >= 0) { arg = name.slice(colon + 1); name = name.slice(0, colon); }
    return { name: name, arg: arg };
  }

  // name: the value's own name, for a format that reads its neighbours (last_strike).
  function format(v, fmt, values, name) {
    if (v === undefined || v === null || v === "") return MISSING;
    var f = split(fmt), fn = FORMATS[f.name];
    return fn ? fn(v, f.arg, values, name) : String(v);
  }

  // A filelet written in a setting, on one line: \n is a new line, \t a new column.
  function setting_text(s) { return String(s).replace(/\\n/g, "\n").replace(/\\t/g, "\t"); }
  // HTML to the text it shows, for a surface that isn't a page.
  function plain(html) {
    return String(html).replace(/<[^>]*>/g, "").replace(/&nbsp;/g, " ").replace(/&lt;/g, "<").replace(/&gt;/g, ">")
      .replace(/&quot;/g, '"').replace(/&#39;/g, "'").replace(/&amp;/g, "&").replace(/[ ]+\n/g, "\n").replace(/^[ \n]+|[ \n]+$/g, "");
  }

  // Inside the editor (SPEC 3.10), a page it frames draws with the properties as typed:
  // the editor's window.CC0AC_PREVIEW lays over the units. A page framed by anyone else
  // can't be read across (the catch), and draws as saved.
  function previewed(units) {
    try {
      var p = typeof window !== "undefined" && window.parent !== window && window.parent.CC0AC_PREVIEW;
      if (!p) return units;
      var out = {};
      for (var u in units) out[u] = units[u];
      for (var v in p) out[v] = p[v];
      return out;
    } catch (e) { return units; }
  }

  // Old name prefix → today's (1.8.25, NAMES.md section 12): the wrangler's facts were
  // station.*, and 1.8.0-1.8.24's catalog put every part under source.<old name>.
  var RENAMED = [["station.", "wrangler."], ["display.station.", "display.page."],
    ["source.hub.", "source_plugin.acurite_access."], ["source.radio.", "source_plugin.rtl_433."],
    ["source.console.", "source_plugin.console."], ["source.online.", "source_plugin.online."],
    ["source.forecast.", "source_plugin.weather_service."], ["source.air.", "source_plugin.open_meteo_air."],
    ["source.quakes.", "source_plugin.usgs_quakes."], ["source.climate.", "process.climate."],
    ["source.derived.", "process.derived."], ["source.sky.", "process.sky."],
    ["source.station.", "process.wrangler."], ["source.status.", "process.status."],
    ["source.maps.", "process.maps."]];

  function render(input) {
    var files = input.files || {}, units = previewed(input.units || {}), values = {}, given = input.values || {}, outside = [];
    // Inside, a database name is kept by its tail (database.atlas.temperature as
    // atlas.temperature) and a display name whole; nothing else comes in at all.
    Object.keys(given).forEach(function (k) {
      if (k.indexOf("database.") === 0 && k.indexOf("database.display.") !== 0) values[k.slice(9)] = given[k];
      else if (k.indexOf("display.") === 0) values[k] = given[k];
      else outside.push(k);
    });
    // The last round's renames (NAMES.md): an owner's filelet written with an old name reads
    // the value under its new one, and old values given (an older station) read under the new.
    Object.keys(values).forEach(function (k) {
      RENAMED.forEach(function (pair) {
        [[pair[0], pair[1]], [pair[1], pair[0]]].forEach(function (to) {
          if (k.indexOf(to[0]) === 0 && !Object.prototype.hasOwnProperty.call(values, to[1] + k.slice(to[0].length)))
            values[to[1] + k.slice(to[0].length)] = values[k];
        });
      });
    });
    var surface = input.surface ? String(input.surface).split(".") : [];
    var now = isNum(input.now) ? input.now : Date.now();
    // used: every name read; by_unit: unit → the names it read itself (not its children's),
    // what the editor shows as "who reads what" (SPEC 3.10).
    var used = {}, byUnit = {}, drawing = [], errors = [];
    function use(name) {
      used[name] = true;
      var u = drawing.length ? drawing[drawing.length - 1] : "";
      (byUnit[u] = byUnit[u] || {})[name] = true;
    }
    if (outside.length) errors.push("not from the database, so not shown: " + outside.slice(0, 5).join(", ") +
                                    (outside.length > 5 ? " and " + (outside.length - 5) + " more" : ""));
    // The station's time zone, as the offsets it keeps (names.py): wrangler.zone.N.from/.offset.
    var offsets = [];
    for (var z = 0; z < (values["wrangler.zone.count"] || 0); z++)
      offsets.push([values["wrangler.zone." + z + ".from"], values["wrangler.zone." + z + ".offset"]]);
    if (T()) { T().zone(offsets); T().hours24(values["wrangler.units.clock"] === "24"); }
    // The sun and the moon at the station, worked out here (sky.js) unless the values carry them.
    if (root.CC0AC_SKY && !has(values["sky.sun_up"]) && isNum(values["wrangler.latitude"]) && isNum(values["wrangler.longitude"]))
      values = Object.assign({}, root.CC0AC_SKY.values({ latitude: values["wrangler.latitude"],
                                                          longitude: values["wrangler.longitude"] }, now), values);

    // Records & normals: the station's own sensor, internet weather only when there is none.
    if (isNum(values["climate.sensors.count"]) && !has(values["climate.picked.count"])) {
      var pick = null;
      for (var c = 0; c < values["climate.sensors.count"] && pick === null; c++)
        if (!/^(open[-_]meteo|nws[-_])/.test(String(values["climate.sensors." + c + ".id"]))) pick = c;
      if (pick === null && values["climate.sensors.count"] > 0) pick = 0;
      if (pick !== null) values = Object.assign({}, values, { "climate.picked.count": 1, "climate.picked.0": "climate.sensors." + pick });
    }

    // What a format reads for itself (the map gallery's pictures, the owner's units) is read
    // too: formats are handed the values through this, which says each name they touch.
    var watched = typeof Proxy === "undefined" ? values : new Proxy(values, {
      get: function (t, k) {
        if (typeof k === "string" && Object.prototype.hasOwnProperty.call(t, k)) use(k);
        return t[k];
      }
    });

    function lookup(name) {
      if (name.indexOf("database.") === 0) return values[name.slice(9)];
      for (var n = surface.length; n >= 0; n--) {
        var here = "display." + (n ? surface.slice(0, n).join(".") + "." : "") + name;
        if (Object.prototype.hasOwnProperty.call(values, here)) return values[here];
      }
      return values[name];
    }

    function byUnitSorted() {
      var out = {};
      // Spelled as the contract spells them (SPEC 3.4.5): a database name with its root.
      function canonical(n) { return /^(database|display)\./.test(n) ? n : "database." + n; }
      Object.keys(byUnit).sort().forEach(function (u) { out[u] = Object.keys(byUnit[u]).map(canonical).sort(); });
      return out;
    }

    function fail(msg) {
      errors.push(msg);
      return '<span class="render-error">' + esc(msg) + "</span>";
    }

    function tagged(name, fmt) {
      if (SECRET.test(name)) return fail("not shown: " + name + " is a secret");
      use(name);
      var v = lookup(name), f = split(fmt);
      if (HTML_FORMATS[f.name]) return HTML_FORMATS[f.name](v, f.arg, watched, name, now);
      var shown = format(v, fmt, watched, name);
      return '<span data-n="' + esc(name) + '"' + (fmt ? ' data-f="' + esc(fmt) + '"' : "") +
        (shown === MISSING ? ' class="missing"' : "") + ">" + esc(shown) + "</span>";
    }

    function unitOf(name) { return Object.prototype.hasOwnProperty.call(units, name) ? units[name] : null; }

    function draw(name, ctx) {
      drawing.push(name);
      try { return drawUnit(name, ctx); } finally { drawing.pop(); }
    }

    function drawUnit(name, ctx) {
      if (ctx.stack.indexOf(name) >= 0) return fail("include loop: " + ctx.stack.concat([name]).join(" → "));
      var unit = unitOf(name);
      // A unit small enough to carry its filelet in a setting (text = ...) needs no file.
      var text = Object.prototype.hasOwnProperty.call(files, name) ? files[name] :
        unit && Object.prototype.hasOwnProperty.call(files, "kind:" + unit.kind) ? files["kind:" + unit.kind] :
        unit && has(unit.text) ? setting_text(unit.text) : null;
      if (text === null) {
        return fail(unit ? "no filelet for " + name + " or its kind (" + unit.kind + ")" : "no unit or filelet named " + name);
      }
      return fill(text, { stack: ctx.stack.concat([name]), unit: unit || ctx.unit, prefix: ctx.prefix, index: ctx.index });
    }

    // A filelet as a tree: text, {{tags}}, and {{if}} … {{else}} … {{end}} blocks.
    function parse(text) {
      var top = [], stack = [{ body: top }], re = /\{\{\s*([^{}]*?)\s*\}\}/g, m, last = 0;
      function here() { return stack[stack.length - 1].body; }
      while ((m = re.exec(text))) {
        if (m.index > last) here().push(text.slice(last, m.index));
        last = re.lastIndex;
        var tag = m[1];
        if (/^if\s/.test(tag)) {
          var node = { cond: tag.slice(3).trim(), then: [], other: [] };
          here().push(node);
          stack.push({ node: node, body: node.then });
        } else if (tag === "else" && stack.length > 1 && stack[stack.length - 1].body === stack[stack.length - 1].node.then) {
          stack[stack.length - 1].body = stack[stack.length - 1].node.other;
        } else if (tag === "end" && stack.length > 1) {
          stack.pop();
        } else if (tag === "end" || tag === "else") {
          here().push({ error: "an {{" + tag + "}} with no {{if}} before it" });
        } else {
          here().push({ tag: tag });
        }
      }
      if (last < text.length) here().push(text.slice(last));
      // Said at the top, where it is always drawn, not inside the branch it left open.
      if (stack.length > 1) top.push({ error: "an {{if " + stack[stack.length - 1].node.cond + "}} has no {{end}}" });
      return top;
    }

    // A name as written in a filelet, to the full name: ".x" inside a repeat is the item's.
    function full(name, ctx) {
      if (name === ".") return ctx.prefix || null;
      if (name.charAt(0) === ".") return ctx.prefix ? ctx.prefix + name : null;
      return name;
    }

    // {{if}}'s test: terms joined by and/or, read left to right.
    function test(cond, ctx) {
      var words = cond.split(/\s+/), result = null, join = null, i = 0;
      while (i < words.length) {
        var negate = false;
        if (words[i] === "not") { negate = true; i++; }
        var word = words[i++] || "";
        // @value: the name the unit's `value` setting gives, read the same way as any other.
        if (word === "@value") word = ctx.unit && ctx.unit.value ? ctx.unit.value : "";
        // @name: the unit's own setting, a display property: no name to look up.
        var own = word.charAt(0) === "@";
        var name = word && word !== ".#" && !own ? full(word, ctx) : null, v = name === null ? undefined : lookup(name), ok;
        if (own) v = ctx.unit ? switched(ctx.unit[word.slice(1)]) : undefined;
        if (word === ".#") v = ctx.index === undefined ? undefined : ctx.index + 1;
        if (name !== null) use(name);
        if (/^(=|!=|>|<)$/.test(words[i] || "")) {
          var op = words[i++], want = words[i++] || "";
          var a = Number(v), b = Number(want), numeric = has(v) && want !== "" && isFinite(a) && isFinite(b);
          if (op === ">") ok = numeric && a > b;
          else if (op === "<") ok = numeric && a < b;
          else {
            var same = numeric ? a === b : has(v) && String(v).toLowerCase() === want.toLowerCase();
            ok = op === "=" ? same : !same;
          }
        } else {
          ok = has(v) && v !== false;
        }
        if (negate) ok = !ok;
        result = join === null ? ok : join === "and" ? result && ok : result || ok;
        join = words[i] === "and" || words[i] === "or" ? words[i++] : null;
        if (join === null && i < words.length) return fail("can't read {{if " + cond + "}}") && false;
      }
      return !!result;
    }

    // A setting written in an .ini file is text: "false", "no", "off" and "0" are off.
    function switched(v) {
      if (!has(v)) return undefined;
      return /^(false|no|off|0|)$/i.test(String(v).trim()) ? false : v;
    }

    function fill(text, ctx) { return walk(parse(text), ctx); }

    function walk(nodes, ctx) {
      var out = "";
      for (var i = 0; i < nodes.length; i++) {
        var n = nodes[i];
        if (typeof n === "string") out += n;
        else if (n.error) out += fail(n.error);
        else if (n.cond !== undefined) out += walk(test(n.cond, ctx) ? n.then : n.other, ctx);
        else out += tag(n.tag, ctx);
      }
      return out;
    }

    function tag(token, ctx) {
        var words = token.split(/\s+/);
        var word = words[0];
        if (word === "include" && words.length === 2) return draw(words[1], ctx);
        if (word === "repeat" && words.length >= 3) {
          var list = full(words[1], ctx);
          if (list === null) return fail(words[1] + " is only for inside a repeat");
          var count = lookup(list + ".count");
          use(list + ".count");
          // upcoming=start+3600: leave out the items whose start is more than 3600 s past.
          // limit=page.hours (a name) or limit=24: at most that many.
          var upcoming = null, limit = Infinity;
          for (var w = 3; w < words.length; w++) {
            var m = /^upcoming=([a-z0-9_]+)\+(\d+)$/.exec(words[w]), l = /^limit=(\S+)$/.exec(words[w]);
            if (m) upcoming = { field: m[1], ms: Number(m[2]) * 1000 };
            else if (l) {
              limit = /^\d+$/.test(l[1]) ? Number(l[1]) : lookup(l[1]);
              if (!/^\d+$/.test(l[1])) use(l[1]);
              if (!isNum(limit)) limit = Infinity;
            } else return fail("can't read {{" + token + "}}");
          }
          var out = "", shown = 0;
          for (var i = 0; i < (isNum(count) ? count : 0) && shown < limit; i++) {
            // An item that is itself a name (sensors.indoor.0 = "living_room") stands for that thing.
            var item = lookup(list + "." + i);
            var prefix = typeof item === "string" && NAME.test(item) ? item : list + "." + i;
            if (upcoming) {
              use(prefix + "." + upcoming.field);
              if (new Date(lookup(prefix + "." + upcoming.field)).getTime() + upcoming.ms <= now) continue;
            }
            // {{.#}} counts the items shown: the first one shown is 1.
            out += draw(words[2], { stack: ctx.stack, unit: ctx.unit, prefix: prefix, index: shown++ });
          }
          return out;
        }
        if (PLACES[word] && words.length >= 2) {
          return '<div class="kind-' + word + '" data-kind="' + word + '" data-of="' + esc(words.slice(1).join(" ")) + '"></div>';
        }
        if (word.charAt(0) === "@") return setting(word.slice(1), ctx);
        var raw = token.charAt(0) === "=";
        if (raw) token = token.slice(1);
        var bar = token.indexOf("|");
        var written = (bar >= 0 ? token.slice(0, bar) : token).trim();
        var fmt = bar >= 0 ? token.slice(bar + 1).trim() : "";
        if (written === ".#") return String(ctx.index + 1);
        var named = split(fmt).name;
        if (fmt && !FORMATS[named] && !HTML_FORMATS[named]) return fail("no format named " + named);
        var name = full(written, ctx);
        if (name === null) return fail(written + " is only for inside a repeat");
        if (!NAME.test(name)) return fail("not a name: " + token);
        if (raw) {
          if (SECRET.test(name)) return fail("not shown: " + name + " is a secret");
          use(name);
          var v = lookup(name), f = split(fmt);
          if (HTML_FORMATS[f.name]) return HTML_FORMATS[f.name](v, f.arg, watched, name, now);
          var shown = format(v, fmt, watched, name);
          return shown === MISSING ? "" : esc(shown);
        }
        return tagged(name, fmt);
    }

    function setting(field, ctx) {
      var unit = ctx.unit;
      if (!unit) return fail("@" + field + " is only for inside a unit");
      if (field === "value") {
        if (!unit.value) return fail("the unit has no value");
        var vname = full(unit.value, ctx);
        if (vname === null) return fail(unit.value + " is only for inside a repeat");
        return tagged(vname, unit.format || "");
      }
      if (field === "children") {
        var out = "";
        String(unit.children || "").split(/[\s,]+/).filter(Boolean).forEach(function (child) {
          out += draw(child, ctx);
        });
        return out;
      }
      var v = unit[field];
      return v === undefined || v === null ? "" : esc(v);
    }

    // The widget (SPEC.md 4): the root unit's children as cells of plain text, in layout
    // order, for a surface that is not a page. A tile or a line is its text; a list (hours,
    // days) is one text per item of its `of`, each item's columns split by tabs and its
    // lines by newlines. input.prefix is the thing the widget shows (a sensor's name), what
    // ".temperature" means. The phone decides how many fit (min_width, min_height, in dp).
    if (input.cells) {
      var top = unitOf(input.root), cells = [], base = { stack: [input.root], unit: null, prefix: input.prefix || "", index: 0 };
      if (!top) return { cells: [], used: [], errors: ["no unit named " + input.root] };
      String(top.children || "").split(/[\s,]+/).filter(Boolean).forEach(function (child) {
        var u = unitOf(child);
        if (!u) { errors.push("no unit named " + child); return; }
        drawing = [child];
        var cell = { name: child, kind: u.kind || "line" };
        ["size", "min_width", "min_height"].forEach(function (k) { if (has(u[k])) cell[k] = isFinite(Number(u[k])) ? Number(u[k]) : u[k]; });
        var ctx = { stack: base.stack.concat([child]), unit: u, prefix: base.prefix, index: 0 };
        if (has(u.of)) {
          var list = full(u.of, ctx), items = [];
          var count = list === null ? 0 : lookup(list + ".count");
          if (list !== null) use(list + ".count");
          var m = /^([a-z0-9_]+)\+(\d+)$/.exec(u.upcoming || "");
          var most = has(u.limit) && isFinite(Number(u.limit)) ? Number(u.limit) : Infinity;
          for (var i = 0; i < (isNum(count) ? count : 0) && items.length < most; i++) {
            var prefix = list + "." + i;
            if (m && new Date(lookup(prefix + "." + m[1])).getTime() + Number(m[2]) * 1000 <= now) continue;
            items.push(plain(fill(setting_text(u.item || ""), { stack: ctx.stack, unit: u, prefix: prefix, index: items.length })));
          }
          cell.items = items;
        } else {
          cell.text = plain(fill(setting_text(u.text || ""), ctx));
        }
        cells.push(cell);
      });
      return { cells: cells, used: Object.keys(used).sort(), by_unit: byUnitSorted(), errors: errors };
    }

    var html = draw(input.root, { stack: [], unit: null, prefix: "", index: 0 });
    return { html: html, used: Object.keys(used).sort(), by_unit: byUnitSorted(), errors: errors };
  }

  // ── The status page (status.html): the station's own state, from /status.json.
  // A stretch of seconds, as status.html has always written it: 45 s, 12 min, 5 h, 3 days.
  function stretch(s) {
    if (!isNum(s)) return MISSING;
    s = Math.max(0, Math.round(s));
    if (s < 90) return s + " s";
    if (s < 5400) return Math.round(s / 60) + " min";
    if (s < 172800) return Math.round(s / 3600) + " h";
    return Math.round(s / 86400) + " days";
  }
  FORMATS.span = stretch;
  FORMATS.bytes = function (n) {
    if (!isNum(n)) return MISSING;
    return n > 1e9 ? (n / 1e9).toFixed(1) + " GB" : n > 1e6 ? (n / 1e6).toFixed(1) + " MB" : Math.round(n / 1e3) + " kB";
  };
  FORMATS.secs = function (s) { return isNum(s) ? s.toFixed(s < 10 ? 2 : 1) + " s" : MISSING; };
  FORMATS.grouped = function (n) { return isNum(n) ? grouped(n) : String(n); };
  FORMATS.date = function (t) { return T() ? T().date(t) : new Date(t).toLocaleDateString(); };
  FORMATS.full_time = function (t) { return T() ? T().full(t) : new Date(t).toLocaleString(); };
  // hub-raw/2026-12-28.log → 2026-12-28
  FORMATS.log_day = function (f) { return String(f).split("/").pop().replace(".log", ""); };
  // How long ago, red past a quiet spell: {{=.updated|ago:900}}; never heard, "never".
  HTML_FORMATS.ago = function (iso, quiet, values, name, now) {
    if (!has(iso)) return '<span class="muted">never</span>';
    var s = (now - new Date(iso).getTime()) / 1000;
    return '<span class="' + (quiet && s > Number(quiet) ? "bad" : "") + '" title="' + esc(FORMATS.full_time(iso)) + '">' +
      stretch(s) + " ago</span>";
  };
  // A log on disk, opened in a new window: {{=.f|log_link}} (labelled by its day) or
  // {{=.f|log_link:who}} (by the item's `who` and day); .find, beside it, jumps to a line.
  HTML_FORMATS.log_link = function (f, label, values, name) {
    if (!has(f)) return "";
    var item = name.replace(/\.[^.]*$/, ""), find = values[item + ".find"];
    // Form-encoded, as the browser's URLSearchParams writes it (a space is +).
    var enc = function (s) {
      return encodeURIComponent(String(s)).replace(/[!'()~]/g, function (c) { return "%" + c.charCodeAt(0).toString(16).toUpperCase(); }).replace(/%20/g, "+");
    };
    var q = "f=" + enc(f) + (has(find) ? "&find=" + enc(find) : "");
    var text = (label ? values[item + "." + label] + " " : "") + FORMATS.log_day(f);
    return '<a href="/log?' + esc(q) + '" target="_blank" rel="noopener">' + esc(text) + "</a>";
  };

  // A document's values under dotted names, as the station's names.py does: a list's items by
  // number, and its count. For a page that reads a station document of its own (status.json).
  function flatten(prefix, value, out) {
    out = out || {};
    if (Array.isArray(value)) {
      out[prefix + ".count"] = value.length;
      value.forEach(function (v, i) { flatten(prefix + "." + i, v, out); });
    } else if (value && typeof value === "object") {
      Object.keys(value).forEach(function (k) { flatten(prefix + "." + k, value[k], out); });
    } else out[prefix] = value;
    return out;
  }

  // /status.json as the status page's names (status.*): its named groups (a sensor's
  // receivers and logs, the chart periods) become lists, in the order they came, each item
  // carrying its own name, so a filelet repeats over them like any other list.
  function statusValues(d) {
    d = d || {};
    var listOf = function (obj, key) {
      return Object.keys(obj || {}).map(function (k) {
        var item = {}; item[key] = k;
        var v = obj[k];
        if (v && typeof v === "object") Object.keys(v).forEach(function (f) { item[f] = v[f]; });
        return item;
      });
    };
    var doc = {};
    Object.keys(d).forEach(function (k) { doc[k] = d[k]; });
    doc.history = d.history || {};
    if (!isNum(doc.history.readings) && !doc.history.error) doc.history.readings = 0;
    doc.backup_made = !!d.backup;
    // Items that are plain words could read as names of things (a repeat's {{.}}): wrap them.
    doc.warnings = (d.warnings || []).map(function (w) { return { text: w }; });
    doc.sources = (d.sources || []).map(function (s) {
      var o = {}; Object.keys(s).forEach(function (k) { o[k] = s[k]; });
      o.logs = (s.logs || []).map(function (f) { return { f: f }; });
      return o;
    });
    doc.sends = (d.sends || []).map(function (s) {
      var o = {}; Object.keys(s).forEach(function (k) { o[k] = s[k]; });
      o.last = s.last || {};
      o.logs = (s.logs || []).map(function (f) { return { f: f }; });
      return o;
    });
    doc.sensors = (d.sensors || []).map(function (s) {
      var o = {};
      Object.keys(s).forEach(function (k) { o[k] = s[k]; });
      o.label = s.name || s.id;
      o.low = !!(s.battery && s.battery !== "normal");
      o.reception = listOf(s.reception, "who");
      o.logs = listOf(s.logs, "who");
      // A held-back reading the station since worked out is no longer a worry.
      o.suspect = listOf(s.suspect, "field").filter(function (h) { return String(h.why || "").indexOf("worked out") !== 0; });
      return o;
    });
    var c = d.charts || {};
    doc.periods = Object.keys(c).filter(function (p) { return p !== "since"; }).map(function (p) {
      var s = c[p] || {}, o = { period: p };
      Object.keys(s).forEach(function (k) { o[k] = s[k]; });
      o.avg_s = s.made ? s.made_s / s.made : null;
      return o;
    });
    return flatten("database.status", doc);
  }
  HTML_FORMATS.span_since = function (iso, arg, values, name, now) {
    return has(iso) ? esc(stretch((now - new Date(iso).getTime()) / 1000)) : MISSING;
  };


  // ── The wiring (SPEC 3.10, editor step 4): sources → database → displays, and no other way.
  // Each part says what it writes (database.<root>.<name>.writes.*, the root source_plugin,
  // source or process: "air.*", "<sensor>.*",
  // "<sensor>.dew_point"); a display reads what the renderer said it read (by_unit). So the
  // arrows are the station's own word on both sides, and there are two kinds and only two:
  // a source to a database group, and a database group to a display. A display never meets a
  // source (SPEC 3.4.5); that is the shape of this, not a rule checked after.
  //   input:  { values: {database names}, displays: [{surface, name, root, label, reads: [names],
  //             history: bool}] }   (history: drawn from the readings' history, every sensor's)
  //   output: { sources: [...], groups: [...], displays: [...], edges: [{from, to, ...}] }
  function wiring(input) {
    var values = input.values || {};
    var groupSet = {}, counts = {};
    Object.keys(values).forEach(function (k) {
      var m = /^database\.([^.]+)\./.exec(k);
      if (m) { groupSet[m[1]] = true; counts[m[1]] = (counts[m[1]] || 0) + 1; }
    });
    var sensors = [];
    for (var i = 0; i < (Number(values["database.sensors.all.count"]) || 0); i++) {
      var sn = values["database.sensors.all." + i];
      if (sn !== undefined && sn !== null) sensors.push(String(sn));
    }
    // The parts that write (catalog.py, wiring.json): each source plugin, source and process
    // describes itself under its own root (source_plugin.usgs_quakes.writes.0 = quakes.*).
    var partIds = {};
    Object.keys(values).forEach(function (k) {
      var m = /^database\.(source_plugin|source|process)\.([^.]+)\.writes\.count$/.exec(k);
      if (m) partIds[m[1] + "." + m[2]] = true;
    });
    var edges = [], writers = {}, readers = {};
    var sources = Object.keys(partIds).sort().map(function (id) {
      var n = id.slice(id.indexOf(".") + 1);
      var g = function (f) { return values["database." + id + "." + f]; };
      var writes = [];
      for (var w = 0; w < (Number(g("writes.count")) || 0); w++) if (g("writes." + w) !== undefined) writes.push(String(g("writes." + w)));
      var on = !(g("enabled") === false || g("enabled") === "false");
      writes.forEach(function (pattern) {
        var dot = pattern.indexOf("."), head = dot < 0 ? pattern : pattern.slice(0, dot), what = dot < 0 ? "*" : pattern.slice(dot + 1);
        (head === "<sensor>" ? sensors : [head]).forEach(function (grp) {
          if (!groupSet[grp]) return;   // nothing there yet: no arrow to a box that isn't
          edges.push({ from: id, to: "database." + grp, what: what, on: on });
          (writers[grp] = writers[grp] || []).push(n);
        });
      });
      var root = id.slice(0, id.indexOf(".")), own = g("own") === true || g("own") === "true";
      // Where it's changed: a source plugin's card, or your own source's (an instance of url).
      var card = root === "source_plugin" || own ? "/things#source_plugin=" + n : "";
      return { id: id, root: root, name: n, about: g("about") || "", type: g("type") || "",
               host: g("host") || "", on: on, writes: writes, own: own, card: card };
    });
    var displays = (input.displays || []).map(function (d) {
      var id = "display." + d.surface + "." + d.root, by = {};
      (d.reads || []).forEach(function (name) {
        var m = /^database\.([^.]+)\./.exec(name);
        if (m && groupSet[m[1]]) (by[m[1]] = by[m[1]] || []).push(name);
      });
      if (d.history) sensors.forEach(function (grp) { if (groupSet[grp] && !by[grp]) by[grp] = []; });
      Object.keys(by).sort().forEach(function (grp) {
        edges.push({ from: "database." + grp, to: id, names: by[grp].sort(), history: !!d.history && !by[grp].length });
        (readers[grp] = readers[grp] || []).push(id);
      });
      return { id: id, surface: d.surface, name: d.name || d.surface, root: d.root, label: d.label || "", history: !!d.history };
    });
    var groups = Object.keys(groupSet).sort().map(function (grp) {
      return { id: "database." + grp, name: grp, count: counts[grp], sensor: sensors.indexOf(grp) >= 0,
               writers: writers[grp] || [], readers: readers[grp] || [],
               // The wiring: each part writes its own description under its root, so no one writer.
               itself: grp === "source" || grp === "source_plugin" || grp === "process" };
    });
    return { sources: sources, groups: groups, displays: displays, edges: edges };
  }

  var api = { render: render, wiring: wiring, format: format, escape: esc, flatten: flatten, statusValues: statusValues, KINDS: KINDS, FORMATS: FORMATS, HTML_FORMATS: HTML_FORMATS };
  root.CC0AC = api;

  // Run by qjs on the station: the input on stdin, the result on stdout.
  if (typeof std !== "undefined" && std.in) {
    var out;
    try {
      var job = JSON.parse(std.in.readAsString());
      // A status page: /status.json as it is, under status.* names (statusValues).
      if (job.status) job.values = Object.assign({}, job.values || {}, statusValues(job.status));
      out = job.wiring ? wiring(job.wiring) : render(job);
    }
    catch (e) { out = { html: "", used: [], errors: ["the renderer stopped: " + e] }; }
    std.out.puts(JSON.stringify(out) + "\n");
  }
})(typeof globalThis !== "undefined" ? globalThis : this);
