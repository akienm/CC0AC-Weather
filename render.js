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
//   {{@title}}                          the unit's own setting (title, icon, ...)
//   {{@value}}                          the value its `value` names, in its `format`
//   {{@children}}                       the units its `children` lists, in order
//   {{chart outdoor}}                   a place for a piece the page's own code draws
//
// A unit (a section of the map) has a kind; with no filelet of its own it is drawn by
// its kind's filelet, "kind:<kind>". A surface ("dashboard", "kiosk.bedroom") reads
// display.<surface>.<name> before <name>: the most specific name wins (SPEC 3.4.2).
//
// qjs:     qjs --std render.js < {"files", "units", "values", "root", "surface"}  →  {"html", "used", "errors"}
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
  var MISSING = "—";
  var PLACES = { chart: 1, strip: 1, graphic: 1 };
  var SECRET = /(^|\.)(password|passwords|token|tokens|secret|secrets|credential|credentials)(\.|$)/;

  function isNum(v) { return typeof v === "number" && isFinite(v); }

  function esc(s) {
    return String(s).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }

  function converted(kind, v, values, change) {
    var unit = (values && values["station.units." + kind]) || DEFAULT_UNITS[kind];
    var k = KINDS[kind][unit] || KINDS[kind][DEFAULT_UNITS[kind]];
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
    number: function (v, arg, values) {               // number:temperature, the number only
      return measure(arg || "temperature", { bare: true })(v, "", values);
    }
  };

  function format(v, fmt, values) {
    if (v === undefined || v === null || v === "") return MISSING;
    var name = fmt || "text", arg = "";
    var colon = name.indexOf(":");
    if (colon >= 0) { arg = name.slice(colon + 1); name = name.slice(0, colon); }
    var f = FORMATS[name];
    return f ? f(v, arg, values) : String(v);
  }

  function render(input) {
    var files = input.files || {}, units = input.units || {}, values = input.values || {};
    var surface = input.surface ? String(input.surface).split(".") : [];
    var used = {}, errors = [];

    function lookup(name) {
      for (var n = surface.length; n > 0; n--) {
        var here = "display." + surface.slice(0, n).join(".") + "." + name;
        if (Object.prototype.hasOwnProperty.call(values, here)) return values[here];
      }
      return values[name];
    }

    function fail(msg) {
      errors.push(msg);
      return '<span class="render-error">' + esc(msg) + "</span>";
    }

    function tagged(name, fmt) {
      if (SECRET.test(name)) return fail("not shown: " + name + " is a secret");
      used[name] = true;
      var v = lookup(name);
      var shown = format(v, fmt, values);
      return '<span data-n="' + esc(name) + '"' + (fmt ? ' data-f="' + esc(fmt) + '"' : "") +
        (shown === MISSING ? ' class="missing"' : "") + ">" + esc(shown) + "</span>";
    }

    function unitOf(name) { return Object.prototype.hasOwnProperty.call(units, name) ? units[name] : null; }

    function draw(name, ctx) {
      if (ctx.stack.indexOf(name) >= 0) return fail("include loop: " + ctx.stack.concat([name]).join(" → "));
      var unit = unitOf(name);
      var text = Object.prototype.hasOwnProperty.call(files, name) ? files[name] :
        unit && Object.prototype.hasOwnProperty.call(files, "kind:" + unit.kind) ? files["kind:" + unit.kind] : null;
      if (text === null) {
        return fail(unit ? "no filelet for " + name + " or its kind (" + unit.kind + ")" : "no unit or filelet named " + name);
      }
      return fill(text, { stack: ctx.stack.concat([name]), unit: unit || ctx.unit, prefix: ctx.prefix, index: ctx.index });
    }

    function fill(text, ctx) {
      return text.replace(/\{\{\s*([^{}]*?)\s*\}\}/g, function (_, token) {
        var words = token.split(/\s+/);
        var word = words[0];
        if (word === "include" && words.length === 2) return draw(words[1], ctx);
        if (word === "repeat" && words.length === 3) {
          var list = (ctx.prefix && words[1].charAt(0) === "." ? ctx.prefix + words[1] : words[1]);
          var count = lookup(list + ".count");
          used[list + ".count"] = true;
          var out = "";
          for (var i = 0; i < (isNum(count) ? count : 0); i++) {
            out += draw(words[2], { stack: ctx.stack, unit: ctx.unit, prefix: list + "." + i, index: i });
          }
          return out;
        }
        if (PLACES[word] && words.length >= 2) {
          return '<div class="kind-' + word + '" data-kind="' + word + '" data-of="' + esc(words.slice(1).join(" ")) + '"></div>';
        }
        if (word.charAt(0) === "@") return setting(word.slice(1), ctx);
        var bar = token.indexOf("|");
        var name = (bar >= 0 ? token.slice(0, bar) : token).trim();
        var fmt = bar >= 0 ? token.slice(bar + 1).trim() : "";
        if (name === ".#") return String(ctx.index + 1);
        if (name.charAt(0) === ".") {
          if (!ctx.prefix) return fail(name + " is only for inside a repeat");
          name = ctx.prefix + name;
        }
        if (!/^[a-z0-9_]+(\.[a-z0-9_]+)*$/.test(name)) return fail("not a name: " + token);
        return tagged(name, fmt);
      });
    }

    function setting(field, ctx) {
      var unit = ctx.unit;
      if (!unit) return fail("@" + field + " is only for inside a unit");
      if (field === "value") return unit.value ? tagged(unit.value, unit.format || "") : fail("the unit has no value");
      if (field === "children") {
        var out = "";
        String(unit.children || "").split(/[\s,]+/).forEach(function (child) {
          if (child) out += draw(child, ctx);
        });
        return out;
      }
      var v = unit[field];
      return v === undefined || v === null ? "" : esc(v);
    }

    var html = draw(input.root, { stack: [], unit: null, prefix: "", index: 0 });
    return { html: html, used: Object.keys(used).sort(), errors: errors };
  }

  var api = { render: render, format: format, escape: esc, KINDS: KINDS, FORMATS: Object.keys(FORMATS) };
  root.CC0AC = api;

  // Run by qjs on the station: the input on stdin, the result on stdout.
  if (typeof std !== "undefined" && std.in) {
    var out;
    try { out = render(JSON.parse(std.in.readAsString())); }
    catch (e) { out = { html: "", used: [], errors: ["the renderer stopped: " + e] }; }
    std.out.puts(JSON.stringify(out) + "\n");
  }
})(typeof globalThis !== "undefined" ? globalThis : this);
