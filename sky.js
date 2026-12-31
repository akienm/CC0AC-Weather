// Sun and moon at the station (1.8): one file, run in two places, like render.js. The
// dashboard loads it, and the station's qjs includes it (qjs -I sky.js) so the page it
// builds says the same. Plain arithmetic on the station's latitude and longitude, and
// the station's clock (below) for "today".
(function (root) {
  // ── The station's clock (1.8). Every date and time a page shows is written here: in the
  // station's own time zone, one fixed way, never by the browser's or qjs's locale, so the
  // page reads the same wherever it is built or viewed (Akien 2026-12-28: "send our date
  // and time along and not use the system's"). The station sends its zone as the offsets it
  // keeps (wrangler.zone, names.py); with none, this runtime's own zone stands in.
  let OFFSETS = null;           // [[from ms, minutes east of UTC], ...], oldest first
  function zone(list) { OFFSETS = Array.isArray(list) && list.length ? list : null; }
  // 12- or 24-hour times: [units] clock, sent as wrangler.units.clock.
  let H24 = false;
  function hours24(on) { H24 = !!on; }
  function offset(ms) {
    if (!OFFSETS) return -new Date(ms).getTimezoneOffset();
    let m = OFFSETS[0][1];
    for (const [from, mins] of OFFSETS) { if (ms >= from) m = mins; else break; }
    return m;
  }
  // The station's wall clock at ms: a Date whose UTC fields read the local time.
  const wall = ms => new Date(ms + offset(ms) * 60000);
  // The moment a wall time names (month from 0; days past the month's end roll on).
  function at(y, mo, d, h = 0, mi = 0) {
    const guess = Date.UTC(y, mo, d, h, mi);
    return guess - offset(guess - offset(guess) * 60000) * 60000;
  }
  const DAYS = ['Sunday', 'Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday'];
  const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
  const pad = n => String(n).padStart(2, '0');
  const ms = t => t instanceof Date ? t.getTime() : typeof t === 'number' ? t : new Date(t).getTime();
  // A day written YYYY-MM-DD names itself: noon UTC keeps it whole in every zone.
  const named = d => new Date(d + 'T12:00:00Z');
  const asWall = t => typeof t === 'string' && /^\d{4}-\d\d-\d\d$/.test(t) ? named(t) : wall(ms(t));
  const twelve = h => (h % 12 || 12);
  const half = h => h < 12 ? 'AM' : 'PM';
  const TIME = {
    zone, hours24, offset, at,
    wall: t => wall(ms(t)),
    // 2026-12-28
    day: t => { const w = wall(ms(t)); return w.getUTCFullYear() + '-' + pad(w.getUTCMonth() + 1) + '-' + pad(w.getUTCDate()); },
    // The station's midnight that begins t's day.
    midnight: t => { const w = wall(ms(t)); return at(w.getUTCFullYear(), w.getUTCMonth(), w.getUTCDate()); },
    // Days from a's station date to b's.
    daysBetween: (a, b) => {
      const d = x => { const w = asWall(x); return Date.UTC(w.getUTCFullYear(), w.getUTCMonth(), w.getUTCDate()); };
      return Math.round((d(b) - d(a)) / 86400000);
    },
    year: t => wall(ms(t)).getUTCFullYear(),
    hours: t => wall(ms(t)).getUTCHours(),
    // 8 PM, or 20:00
    hour: t => { const h = wall(ms(t)).getUTCHours(); return H24 ? pad(h) + ':00' : twelve(h) + ' ' + half(h); },
    // 1:07 PM, or 13:07; brief: 1 PM for 1:00 PM (a 24-hour time keeps its :00)
    clock: (t, brief) => {
      const w = wall(ms(t)), h = w.getUTCHours(), m = w.getUTCMinutes();
      if (H24) return pad(h) + ':' + pad(m);
      return twelve(h) + (brief && !m ? '' : ':' + pad(m)) + ' ' + half(h);
    },
    // Mon, or Monday; a YYYY-MM-DD day reads as itself.
    weekday: (t, long) => { const n = DAYS[asWall(t).getUTCDay()]; return long ? n : n.slice(0, 3); },
    // Dec 28, or Dec 28, 2026
    monthDay: (t, year) => { const w = asWall(t); return MONTHS[w.getUTCMonth()] + ' ' + w.getUTCDate() + (year ? ', ' + w.getUTCFullYear() : ''); },
    // 12/1/2026
    date: t => { const w = wall(ms(t)); return (w.getUTCMonth() + 1) + '/' + w.getUTCDate() + '/' + w.getUTCFullYear(); },
    // 12/28/2026, 1:17:38 PM
    full: t => {
      const w = wall(ms(t)), h = w.getUTCHours();
      return (w.getUTCMonth() + 1) + '/' + w.getUTCDate() + '/' + w.getUTCFullYear() + ', ' +
        (H24 ? pad(h) : twelve(h)) + ':' + pad(w.getUTCMinutes()) + ':' + pad(w.getUTCSeconds()) + (H24 ? '' : ' ' + half(h));
    },
    // 11/6/26, 7:45 AM
    short: t => {
      const w = wall(ms(t));
      return (w.getUTCMonth() + 1) + '/' + w.getUTCDate() + '/' + pad(w.getUTCFullYear() % 100) + ', ' + TIME.clock(t);
    },
  };
  root.CC0AC_TIME = TIME;

  // ── Sun and moon, computed from the station's position: no outside service.
  // Sunrise equation (as in NOAA's simplified solar calculator), good to a minute or
  // two; the moon is its mean phase, good to about half a day.
  const RAD = Math.PI / 180;
  const sin = d => Math.sin(d * RAD), cos = d => Math.cos(d * RAD);

  function sunTimes(day, lat, lon) {
    const wd = wall(ms(day)), noon = new Date(at(wd.getUTCFullYear(), wd.getUTCMonth(), wd.getUTCDate(), 12));
    const n = Math.round(noon.getTime() / 86400000 + 2440587.5 - 2451545.0);
    const j = n - lon / 360;
    const m = (357.5291 + 0.98560028 * j) % 360;
    const l = (m + 1.9148 * sin(m) + 0.02 * sin(2 * m) + 0.0003 * sin(3 * m) + 282.9372) % 360;
    const transit = 2451545 + j + 0.0053 * sin(m) - 0.0069 * sin(2 * l);
    const sinDec = sin(l) * sin(23.4397);
    const cosDec = Math.sqrt(1 - sinDec * sinDec);
    // -0.833° is the standard horizon (refraction + the sun's radius), as published
    // tables use. No elevation dip: that correction is for height above the
    // surrounding land, and a town at 6,000 ft sits on land at 6,000 ft.
    const cosW = (sin(-0.833) - sin(lat) * sinDec) / (cos(lat) * cosDec);
    const toDate = jd => new Date((jd - 2440587.5) * 86400000);
    const dec = Math.asin(sinDec) / RAD;
    if (cosW > 1) return { polar: 'night', dec };
    if (cosW < -1) return { polar: 'day', dec };
    const w = Math.acos(cosW) / RAD / 360;
    return { rise: toDate(transit - w), set: toDate(transit + w), dec };
  }

  // Equinoxes and solstices: Meeus, Astronomical Algorithms ch. 27 (years 1000-3000),
  // good to about a minute. Returns March equinox, June solstice, September
  // equinox, December solstice of the year, as Dates.
  const SEASON_TERMS = [[485, 324.96, 1934.136], [203, 337.23, 32964.467], [199, 342.08, 20.186],
    [182, 27.85, 445267.112], [156, 73.14, 45036.886], [136, 171.52, 22518.443], [77, 222.54, 65928.934],
    [74, 296.72, 3034.906], [70, 243.58, 9037.513], [58, 119.81, 33718.147], [52, 297.17, 150.678],
    [50, 21.02, 2281.226], [45, 247.54, 29929.562], [44, 325.15, 31555.956], [29, 60.93, 4443.417],
    [18, 155.12, 67555.328], [17, 288.79, 4562.452], [16, 198.04, 62894.029], [14, 199.76, 31436.921],
    [12, 95.39, 14577.848], [12, 287.11, 31931.756], [12, 320.81, 34777.259], [9, 227.73, 1222.114],
    [8, 15.45, 16859.074]];
  const SEASON_MEAN = [[2451623.80984, 365242.37404, 0.05169, -0.00411, -0.00057],
    [2451716.56767, 365241.62603, 0.00325, 0.00888, -0.00030],
    [2451810.21715, 365242.01767, -0.11575, 0.00337, 0.00078],
    [2451900.05952, 365242.74049, -0.06223, -0.00823, 0.00032]];

  function seasons(year) {
    const y = (year - 2000) / 1000;
    return SEASON_MEAN.map(([a, b, c, d, e]) => {
      const jde0 = a + b * y + c * y * y + d * y ** 3 + e * y ** 4;
      const t = (jde0 - 2451545) / 36525, w = 35999.373 * t - 2.47;
      const dl = 1 + 0.0334 * cos(w) + 0.0007 * cos(2 * w);
      const s = SEASON_TERMS.reduce((sum, [A, B, C]) => sum + A * cos(B + C * t), 0);
      // Dynamical time runs about 69 s ahead of the clock (2020s).
      return new Date((jde0 + 0.00001 * s / dl - 69 / 86400 - 2440587.5) * 86400000);
    });
  }

  function daylightMinutes(day, lat, lon) {
    const s = sunTimes(day, lat, lon);
    return s.polar ? (s.polar === 'day' ? 1440 : 0) : (s.set - s.rise) / 60000;
  }

  // Compass correction: NOAA's World Magnetic Model 2025 (public domain), good for
  // 2025.0-2030.0 to about half a degree. Rows are n, m, g, h, and their yearly change.
  const WMM2025 = [[1,0,-29351.8,0,12,0], [1,1,-1410.8,4545.4,9.7,-21.5], [2,0,-2556.6,0,-11.6,0],
    [2,1,2951.1,-3133.6,-5.2,-27.7], [2,2,1649.3,-815.1,-8,-12.1], [3,0,1361,0,-1.3,0],
    [3,1,-2404.1,-56.6,-4.2,4], [3,2,1243.8,237.5,0.4,-0.3], [3,3,453.6,-549.5,-15.6,-4.1],
    [4,0,895,0,-1.6,0], [4,1,799.5,278.6,-2.4,-1.1], [4,2,55.7,-133.9,-6,4.1], [4,3,-281.1,212,5.6,1.6],
    [4,4,12.1,-375.6,-7,-4.4], [5,0,-233.2,0,0.6,0], [5,1,368.9,45.4,1.4,-0.5], [5,2,187.2,220.2,0,2.2],
    [5,3,-138.7,-122.9,0.6,0.4], [5,4,-142,43,2.2,1.7], [5,5,20.9,106.1,0.9,1.9], [6,0,64.4,0,-0.2,0],
    [6,1,63.8,-18.4,-0.4,0.3], [6,2,76.9,16.8,0.9,-1.6], [6,3,-115.7,48.8,1.2,-0.4],
    [6,4,-40.9,-59.8,-0.9,0.9], [6,5,14.9,10.9,0.3,0.7], [6,6,-60.7,72.7,0.9,0.9], [7,0,79.5,0,-0,0],
    [7,1,-77,-48.9,-0.1,0.6], [7,2,-8.8,-14.4,-0.1,0.5], [7,3,59.3,-1,0.5,-0.8], [7,4,15.8,23.4,-0.1,0],
    [7,5,2.5,-7.4,-0.8,-1], [7,6,-11.1,-25.1,-0.8,0.6], [7,7,14.2,-2.3,0.8,-0.2], [8,0,23.2,0,-0.1,0],
    [8,1,10.8,7.1,0.2,-0.2], [8,2,-17.5,-12.6,0,0.5], [8,3,2,11.4,0.5,-0.4], [8,4,-21.7,-9.7,-0.1,0.4],
    [8,5,16.9,12.7,0.3,-0.5], [8,6,15,0.7,0.2,-0.6], [8,7,-16.8,-5.2,-0,0.3], [8,8,0.9,3.9,0.2,0.2],
    [9,0,4.6,0,-0,0], [9,1,7.8,-24.8,-0.1,-0.3], [9,2,3,12.2,0.1,0.3], [9,3,-0.2,8.3,0.3,-0.3],
    [9,4,-2.5,-3.3,-0.3,0.3], [9,5,-13.1,-5.2,0,0.2], [9,6,2.4,7.2,0.3,-0.1], [9,7,8.6,-0.6,-0.1,-0.2],
    [9,8,-8.7,0.8,0.1,0.4], [9,9,-12.9,10,-0.1,0.1], [10,0,-1.3,0,0.1,0], [10,1,-6.4,3.3,0,0],
    [10,2,0.2,0,0.1,-0], [10,3,2,2.4,0.1,-0.2], [10,4,-1,5.3,-0,0.1], [10,5,-0.6,-9.1,-0.3,-0.1],
    [10,6,-0.9,0.4,0,0.1], [10,7,1.5,-4.2,-0.1,0], [10,8,0.9,-3.8,-0.1,-0.1], [10,9,-2.7,0.9,-0,0.2],
    [10,10,-3.9,-9.1,-0,-0], [11,0,2.9,0,0,0], [11,1,-1.5,0,-0,-0], [11,2,-2.5,2.9,0,0.1],
    [11,3,2.4,-0.6,0,-0], [11,4,-0.6,0.2,0,0.1], [11,5,-0.1,0.5,-0.1,-0], [11,6,-0.6,-0.3,0,-0],
    [11,7,-0.1,-1.2,-0,0.1], [11,8,1.1,-1.7,-0.1,-0], [11,9,-1,-2.9,-0.1,0], [11,10,-0.2,-1.8,-0.1,0],
    [11,11,2.6,-2.3,-0.1,0], [12,0,-2,0,0,0], [12,1,-0.2,-1.3,0,-0], [12,2,0.3,0.7,-0,0],
    [12,3,1.2,1,-0,-0.1], [12,4,-1.3,-1.4,-0,0.1], [12,5,0.6,-0,-0,-0], [12,6,0.6,0.6,0.1,-0],
    [12,7,0.5,-0.1,-0,-0], [12,8,-0.1,0.8,0,0], [12,9,-0.4,0.1,0,-0], [12,10,-0.2,-1,-0.1,-0],
    [12,11,-1.3,0.1,-0,0], [12,12,-0.7,0.2,-0.1,-0.1]];

  // Magnetic declination (degrees, east positive): how far a compass's north is from
  // true north. lat/lon in degrees, km above sea level, year as a decimal. Returns null
  // outside the model's five years: a stale correction is worse than none.
  function declination(lat, lon, km, year) {
    if (!(year >= 2025 && year < 2030)) return null;
    const a = 6378.137, f = 1 / 298.257223563, e2 = f * (2 - f), Re = 6371.2;
    const phi = lat * RAD, lam = lon * RAD;
    const Rc = a / Math.sqrt(1 - e2 * Math.sin(phi) ** 2);
    const p = (Rc + km) * Math.cos(phi), z = (Rc * (1 - e2) + km) * Math.sin(phi);
    const r = Math.hypot(p, z), pc = Math.asin(z / r), x = Math.sin(pc), s = Math.cos(pc);
    // Schmidt semi-normalized Legendre functions of sin(geocentric latitude), and
    // their derivatives by latitude.
    const P = [[1]], dP = [[0]];
    for (let n = 1; n <= 12; n++) {
      P[n] = []; dP[n] = [];
      for (let m = 0; m <= n; m++) {
        P[n][m] = n === m ? (n === 1 ? 1 : Math.sqrt((2 * n - 1) / (2 * n))) * s * P[n - 1][n - 1]
          : ((2 * n - 1) * x * P[n - 1][m] - (n >= 2 && m <= n - 2 ? Math.sqrt((n - 1) ** 2 - m * m) * P[n - 2][m] : 0))
            / Math.sqrt(n * n - m * m);
        dP[n][m] = -(n * x * P[n][m] - (m < n ? Math.sqrt(n * n - m * m) * P[n - 1][m] : 0)) / s;
      }
    }
    const dt = year - 2025;
    let X = 0, Y = 0, Z = 0;
    for (const [n, m, g0, h0, gd, hd] of WMM2025) {
      const g = g0 + dt * gd, h = h0 + dt * hd, k = (Re / r) ** (n + 2);
      const c = Math.cos(m * lam), sn = Math.sin(m * lam);
      X -= k * (g * c + h * sn) * dP[n][m];
      Y += k * m * (g * sn - h * c) * P[n][m] / s;
      Z -= (n + 1) * k * (g * c + h * sn) * P[n][m];
    }
    return Math.atan2(Y, X * Math.cos(pc - phi) - Z * Math.sin(pc - phi)) / RAD;
  }

  const SYNODIC = 29.530588853;
  const MOONS = [['🌑', 'New moon'], ['🌒', 'Waxing crescent'], ['🌓', 'First quarter'],
    ['🌔', 'Waxing gibbous'], ['🌕', 'Full moon'], ['🌖', 'Waning gibbous'],
    ['🌗', 'Last quarter'], ['🌘', 'Waning crescent']];

  function moon(now) {
    const days = now.getTime() / 86400000 - Date.UTC(2000, 0, 6, 18, 14) / 86400000;
    const frac = ((days % SYNODIC) + SYNODIC) % SYNODIC / SYNODIC;
    const [emoji, name] = MOONS[Math.floor(frac * 8 + 0.5) % 8];
    return { emoji, name, lit: (1 - Math.cos(2 * Math.PI * frac)) / 2,
             toFull: ((1.5 - frac) % 1) * SYNODIC, toNew: (1 - frac) * SYNODIC };
  }

  function sky(station) {
    if (!station || station.latitude == null) return null;
    const now = new Date(), sun = sunTimes(now, station.latitude, station.longitude);
    const up = sun.polar ? sun.polar === 'day' : now >= sun.rise && now < sun.set;
    return { sun, up, moon: moon(now) };
  }

// A clock time on the station's clock (weather.html clock).
const clock = d => TIME.clock(d);

// For each solstice and equinox: where the sun rises on a compass, and how high it
// stands at noon (Akien 2026-12-27, from Earthships: "degrees off magnetic north for
// sunrise, and degrees of angle for the deepest angle at noon"). A flat horizon.
function sunAngles(station, events, names, now) {
  const { latitude: lat, longitude: lon } = station;
  const y = TIME.year(now), start = at(y, 0, 1), end = at(y + 1, 0, 1);
  const year = y + (now - start) / (end - start);
  const decl = declination(lat, lon, (Number(station.elevation_ft) || 0) * 0.0003048, year);
  const bearing = b => Math.round(((b - (decl ?? 0)) % 360 + 360) % 360);
  const rows = events.map((d, i) => {
    const sun = sunTimes(d, lat, lon);
    const cosA = (sin(sun.dec) - sin(-0.833) * sin(lat)) / (cos(-0.833) * cos(lat));
    const rise = Math.abs(cosA) > 1 ? '—' : `${bearing(Math.acos(cosA) / RAD)}°`;
    const noon = Math.max(0, 90 - Math.abs(lat - sun.dec));
    const name = names[i][0].toUpperCase() + names[i].slice(1);
    return `<tr><td>${name}</td><td>${rise}</td><td>${Math.round(noon)}°</td></tr>`;
  }).join('');
  const south = lat >= 0;
  const facing = decl == null ? ''
    : `<div class="ts">True ${south ? 'south' : 'north'} on a compass: ${bearing(south ? 180 : 0)}°`
      + ` · compass correction ${Math.abs(decl).toFixed(1)}° ${decl >= 0 ? 'east' : 'west'} (NOAA WMM2025)</div>`;
  return `<table class="angles">
      <tr><th></th><th>${decl == null ? 'Sunrise (true bearing)' : 'Sunrise on a compass'}</th><th>Noon sun height</th></tr>
      ${rows}
    </table>
    ${facing}
    <div class="ts">For a flat horizon: hills to the east bring the sunrise later and a little toward the ${south ? 'south' : 'north'}.</div>`;
}

const hm = mins => `${Math.floor(mins / 60)} h ${Math.round(mins % 60)} min`;

// A year of daylight at the station: a curve from January to December, the
// solstices and equinoxes marked, a dot for today, and what comes next.
function yearOfDaylight(station, now) {
  const { latitude: lat, longitude: lon } = station;
  const year = TIME.year(now);
  const days = Math.round((Date.UTC(year + 1, 0, 1) - Date.UTC(year, 0, 1)) / 86400000);
  const noonOf = i => new Date(at(year, 0, 1 + i, 12));
  const mins = Array.from({ length: days }, (_, i) => daylightMinutes(noonOf(i), lat, lon));
  const lo = Math.min(...mins), hi = Math.max(...mins);
  // Near the equator the year barely changes; keep at least two hours of scale so
  // a flat year looks flat.
  const mid = (lo + hi) / 2, half = Math.max((hi - lo) / 2, 60) * 1.15;
  const X = i => (i + 0.5) / days * 100, Y = m => (mid + half - m) / (2 * half) * 100;
  const dayOf = d => TIME.daysBetween(`${year}-01-01`, d);
  const line = mins.map((m, i) => `${X(i).toFixed(2)},${Y(m).toFixed(2)}`).join(' ');

  // Within 10° of the equator the seasons barely turn: name the month, claim no longest day.
  const tropics = Math.abs(lat) < 10, south = lat < 0;
  const NAMES = tropics ? ['March equinox', 'June solstice', 'September equinox', 'December solstice']
    : south
    ? ['autumn equinox', 'winter solstice', 'spring equinox', 'summer solstice']
    : ['spring equinox', 'summer solstice', 'autumn equinox', 'winter solstice'];
  const SAYS = tropics ? ['', '', '', ''] : south
    ? ['', 'the shortest day', '', 'the longest day']
    : ['', 'the longest day', '', 'the shortest day'];
  const these = seasons(year);
  const short = d => TIME.monthDay(d);
  const ticks = these.map(d => `<line x1="${X(dayOf(d))}" x2="${X(dayOf(d))}" y1="0" y2="100"
      stroke="var(--muted)" stroke-dasharray="3 3" vector-effect="non-scaling-stroke" />`).join('');
  const marks = these.map(d => `<span style="left:${X(dayOf(d))}%">${short(d)}</span>`).join('');

  const today = dayOf(now), todayMins = daylightMinutes(now, lat, lon);
  const yesterday = daylightMinutes(new Date(now.getTime() - 86400000), lat, lon);
  const change = Math.round((todayMins - yesterday) * 60);
  const sameDay = (a, b) => TIME.day(a) === TIME.day(b);
  const events = [...these, ...seasons(year + 1)].map((d, i) => ({ d, i: i % 4 }));
  const next = events.find(e => e.d > now || sameDay(e.d, now));
  const until = TIME.daysBetween(now, next.d);
  const name = NAMES[next.i][0].toUpperCase() + NAMES[next.i].slice(1);
  const when = until === 0 ? `today, at ${clock(next.d)}` : until === 1 ? `tomorrow, ${short(next.d)}`
    : `in ${until} days, ${short(next.d)}`;
  const says = SAYS[next.i] ? `: ${SAYS[next.i]}` : '';
  const abs = Math.abs(change);
  const delta = abs < 60 ? `${abs} s` : `${Math.floor(abs / 60)} min ${abs % 60} s`;
  const trendText = todayMins >= 1440 || todayMins <= 0 ? ''
    : change === 0 ? ' · daylight the same as yesterday'
    : ` · ${delta} ${change > 0 ? 'more' : 'less'} daylight than yesterday`;

  return `<div class="year">
    <div class="name"><span>Daylight through the year</span><span class="ts">${hm(lo)} – ${hm(hi)}</span></div>
    <div class="year-plot" role="img" aria-label="Daylight through ${year}: from ${hm(lo)} to ${hm(hi)}; today ${hm(todayMins)}">
      <svg viewBox="0 0 100 100" preserveAspectRatio="none">
        ${ticks}
        <polygon points="0,100 ${line} 100,100" fill="var(--chart-band-fill)" />
        <polyline points="${line}" fill="none" stroke="var(--accent)" stroke-width="2" vector-effect="non-scaling-stroke" />
      </svg>
      <span class="year-dot" style="left:${X(today)}%; top:${Y(todayMins)}%"></span>
    </div>
    <div class="year-marks">${marks}</div>
    <div class="ts">${name} ${when}${says}${trendText}</div>
    ${sunAngles(station, these, NAMES, now)}
  </div>`;
}

  // The names the renderer reads (sky.*), for the station at `now` (ms).
  function values(station, now) {
    if (!station || typeof station.latitude !== "number" || typeof station.longitude !== "number") return {};
    var when = new Date(now), sun = sunTimes(when, station.latitude, station.longitude);
    var up = sun.polar ? sun.polar === "day" : when >= sun.rise && when < sun.set, mo = moon(when);
    var out = { "sky.sun_up": up, "sky.moon.emoji": mo.emoji, "sky.moon.name": mo.name, "sky.moon.lit": mo.lit,
                "sky.moon.to_full": mo.toFull, "sky.moon.to_new": mo.toNew };
    if (sun.polar) out["sky.sun.polar"] = sun.polar;
    else { out["sky.sun.rise"] = sun.rise.toISOString(); out["sky.sun.set"] = sun.set.toISOString(); }
    return out;
  }

  root.CC0AC_SKY = { sunTimes: sunTimes, seasons: seasons, daylightMinutes: daylightMinutes,
                     declination: declination, moon: moon, yearOfDaylight: yearOfDaylight, sky: sky, values: values, RAD: RAD };
})(typeof globalThis !== "undefined" ? globalThis : this);
