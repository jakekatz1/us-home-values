/*
  buildings.js: single buildings, zoomed in. Two kinds share this code (BKINDS below):
    age    the Age view: every building's year built, in the covered metros
    value  Prices > Home value: every home's estimated value, in the metros where the estimates passed the test.
           With "Estimate more spots" on, also where they are rougher (see bldgKeys)

  Age: every building (or property) as a dot sized to its
  footprint and colored by the year it was built. Elsewhere, and zoomed out, the Age view shows area medians.
  Zoomed in further on California and Houston, the dots give way to the buildings' real outlines (vector tiles
  "fp", made by bldg/make_footprints.py and read through tiles.js), colored the same way.

  Data: bl/meta.json (which tiles exist, the covered metros) and bl/{z}_{x}_{y}.wasm tiles, made by
  bldg/make_buildings.py. Tile format (gzipped, little-endian): header (west, south, east, north: float64;
  count n: uint32), then x, y (uint16 × n, scaled to the box), year (uint16 × n), size (uint8 × n: footprint
  radius in half-metres, 0 = unknown; top bit set = uncertain or estimated year).
*/

const HAS_BUILDINGS = true; // false in the claude.ai version (too large to include there)
const buildingsFrom = () => 11 + later(); // buildings appear from this zoom (later: the detail slider, detail.js)
const BLDG_KEEP = PHONE ? 3 : 16; // dot tiles kept in memory beyond those in view

/*
  The two kinds. dir: dot tiles and meta.json; set: outline tiles (tiles.js); prop: the measure's field;
  read: the number stored in a dot tile -> its value.
  Home values: dots store round(7000 × ln(value / 10,000)). An outline's id packs, from the top: value in $1,000s
  (bits 23+), rough estimate (22), kind (20-21: 0 house, 1 condo, 2 two to four units), homes in the building
  (13-19), bedrooms (10-12), living area / 20 sq ft (0-9). Made by the estimate model described in "About the data".
*/
const BKINDS = {
  age: { dir: "bl", set: "fp", prop: "yb", m: "built", read: (x) => x },
  value: { dir: "hb", set: "hv", prop: "v", m: "value", read: (x) => 1e4 * Math.exp(x / 7000) },
};
for (const k of Object.values(BKINDS)) Object.assign(k, { meta: null, tiles: new Map(), dots: null, sig: "" });
// the kind the page is on now, or null
const bkind = () => (VIEW === "age" ? BKINDS.age : homesPicked() ? BKINDS.value : null);

const BLDGLOAD = new Set(); // tiles loading
let BLDG_ON = false; // buildings are on the map right now
const FP_MINZ = 15; // outlines replace the dots from this zoom, where there are outlines
const fpZoom = (B) => B.dots && map.getZoom() >= FP_MINZ;

// is this view zoomed in enough, in a view with buildings?
const wantBuildings = () => HAS_BUILDINGS && !!bkind() && map.getZoom() >= buildingsFrom();

function bldgKeys(B = bkind()) {
  if (!B || !B.meta) return [];
  const n = 2 ** B.meta.z,
    b = map.getBounds(),
    out = [];
  for (let x = tileX(b.getWest(), n); x <= tileX(b.getEast(), n); x++)
    for (let y = tileY(b.getNorth(), n); y <= tileY(b.getSouth(), n); y++)
{
      const at = x + "_" + y;
      if (B.meta.tiles[at]) out.push(at); // home values: the Bay Area and LA County
      if (B !== BKINDS.value) continue;
      if (B.meta.r[at]) out.push("r/" + at); // the other metros that passed the test
      if (!MORE_SPOTS) continue;
      if (B.meta.x[at]) out.push("x/" + at); // single-home estimates that didn't: Philadelphia, New York co-ops
      if (B.meta.metro[at]) out.push("m/" + at); // buildings with a value from their neighborhood's mix (homes.js)
    }
  return out;
}

async function loadBldgTile(B, k) {
  const id = B.dir + "/" + k;
  if (B.tiles.has(k) || BLDGLOAD.has(id)) return;
  BLDGLOAD.add(id);
  const folder = k[1] === "/" ? k.slice(0, 2) : "",
    homes = folder === "r/" || folder === "x/",
    packed = homes || B === BKINDS.value && !folder;
  try {
    const ab = await gunzipAB(B.dir + "/" + folder + B.meta.z + "_" + k.slice(folder.length) + ".wasm");
    const { west, south, east, north, n } = readHeader(ab);
    const qx = new Uint16Array(ab.slice(HEADER, HEADER + 2 * n)),
      qy = new Uint16Array(ab.slice(HEADER + 2 * n, HEADER + 4 * n));
    const val = new Uint16Array(ab.slice(HEADER + 4 * n, HEADER + 6 * n)),
      size = new Uint8Array(ab.slice(HEADER + 6 * n, HEADER + 7 * n));
    // these tiles are sorted west to east and store each dot's step from the one before (smaller files), and one more
    // number per dot saying what kind of building it is (see dotRecord)
    const info = packed ? new Uint8Array(ab.slice(HEADER + 7 * n, HEADER + 8 * n)) : null;
    if (packed) for (let i = 1; i < n; i++) qx[i] += qx[i - 1];
    // positions inside a box in map units (0..1 across the world), kept as 16-bit numbers
    const box = [mercX(west), mercY(north), mercX(east), mercY(south)],
      h = box[3] - box[1],
      dy = (north - south) / 65535;
    const xy = new Uint16Array(2 * n),
      radius = new Uint8Array(n); // in quarter-metres
    for (let i = 0; i < n; i++) {
      xy[2 * i] = qx[i];
      xy[2 * i + 1] = ((mercY(south + qy[i] * dy) - box[1]) / h) * 65535;
      const r = (size[i] & 127) / 2;
      // big buildings are capped so they don't cover the block, unless many homes are in them; unknown size: a house
      radius[i] = 4 * (r > 0 ? Math.min(info && info[i] > 3 ? 63 : 22, Math.max(3, r)) : 7);
    }
    const metres = 40075017 * Math.cos((((south + north) / 2) * Math.PI) / 180); // one map unit, on the ground here
    B.tiles.set(k, {
      n,
      box,
      metres,
      xy,
      val,
      radius,
      uncertain: size.map((s) => (homes ? 0 : s >> 7)),
      rental: homes ? size.map((s) => s >> 7) : null, // an apartment building: a typical apartment's value, as a condo
      col: new Uint8Array(4 * n),
      colSig: "",
      buf: null,
      version: 0, // goes up whenever the colors change
      hidden: new Map(), // dots replaced by a building's shape (shapes.js)
      lit(i) {
        return (this.hidden.get(i) ?? this.col[4 * i + 3]) > 22; // inside the highlighted range
      },
      info,
      // for each apartment building, in order: what a landlord would pay per apartment (dotRecord)
      landlord: homes ? new Uint16Array(ab.slice(HEADER + 8 * n)) : null,
      miss: homes ? B.meta.miss[k] : 0, // the typical miss here, in percent
      mix: folder === "m/",
    });
  } catch (e) {
  } finally {
    BLDGLOAD.delete(id);
  }
  if (wantBuildings() && B === bkind()) {
    renderBuildings();
    applyMeasure();
  }
}

// the color ramp as the map draws it (linear between color centers), for a ramp position k
for (const B of Object.values(BKINDS))
  B.rgb = rampFor(B.m).map((c) => [1, 3, 5].map((i) => parseInt(c.slice(i, i + 2), 16)));
function rampColor(B, k) {
  const p = Math.max(0, Math.min(NC - 1, k * NC - 0.5)),
    i = Math.floor(p),
    f = p - i;
  const a = B.rgb[i],
    b = B.rgb[Math.min(NC - 1, i + 1)];
  return [
    a[0] + (b[0] - a[0]) * f,
    a[1] + (b[1] - a[1]) * f,
    a[2] + (b[2] - a[2]) * f,
  ];
}

// (re)color a tile for the current color scale and highlight range
function colorTile(B, t) {
  const [ka, kb] = rngOn() ? rngK() : [-2, 2];
  const sig = BR[B.m].join(",") + "|" + ka + "," + kb + "|" + SHOW_RENTALS;
  if (t.colSig === sig) return;
  const cache = new Map();
  for (let i = 0; i < t.n; i++) {
    const y = t.val[i];
    let c = cache.get(y);
    if (!c) {
      const k = classOf({ [B.prop]: B.read(y) });
      const inside = k >= ka && k <= kb;
      c = [...rampColor(B, k), inside ? 255 : 22];
      cache.set(y, c);
    }
    t.col[4 * i] = c[0];
    t.col[4 * i + 1] = c[1];
    t.col[4 * i + 2] = c[2];
    t.col[4 * i + 3] = isOff(t, i) ? 0 : c[3] === 255 && t.uncertain[i] && B === BKINDS.age ? 200 : c[3];
  }
  t.colSig = sig;
  t.hidden.clear();
  t.version++;
}

// building outlines: one source and layer per kind, added once the tile list is known
function addFootprints(B) {
  if (!VT_META || !VT_META[B.set] || map.getSource(B.set)) return;
  B.dots = new Set(VT_META[B.set].dots);
  map.addSource(B.set, {
    type: "vector",
    tiles: ["vt://" + B.set + "/{z}/{x}/{y}"],
    minzoom: 14,
    maxzoom: 14,
  });
  map.addLayer(
    {
      id: B.set + "-fill",
      source: B.set,
      "source-layer": "a",
      type: "fill",
      minzoom: FP_MINZ,
      layout: { visibility: "none" },
    },
    "states-line",
  );
}

// show the outlines of kind B (null: none), colored exactly as the dots are (colorTile)
function styleFootprints(B, op) {
  for (const o of Object.values(BKINDS))
    if (map.getLayer(o.set + "-fill"))
      map.setLayoutProperty(o.set + "-fill", "visibility", o === B ? "visible" : "none");
  if (!B || !map.getLayer(B.set + "-fill")) return;
  if (B === BKINDS.age) styleAge(op);
  else styleValues(op);
}

// home values: the value is the top of the id, in $1,000s
const HV_VALUE = ["floor", ["/", ["id"], 2 ** 23]];
function styleValues(op) {
  const B = BKINDS.value;
  const sig = [BR.value.join(","), RNG.lo, RNG.hi, rngOn(), op, DARK].join("|");
  if (sig === B.sig) return;
  B.sig = sig;
  const color = ["interpolate", ["linear"], HV_VALUE];
  let last = 0;
  for (let i = 0; i <= 160; i++) {
    const v = Math.round(20 * Math.exp((i / 160) * Math.log(1500))); // $20,000 to $30 million
    if (v <= last) continue;
    last = v;
    color.push(v, `rgb(${rampColor(B, classOf({ v: v * 1000 })).map(Math.round).join(",")})`);
  }
  map.setPaintProperty("hv-fill", "fill-color", color);
  const inside = ["all", [">=", HV_VALUE, (RNG.lo ?? 0) / 1000], ["<=", HV_VALUE, (RNG.hi ?? 1e12) / 1000]];
  map.setPaintProperty("hv-fill", "fill-opacity", rngOn() ? ["case", inside, op, op * 0.09] : op);
  map.setPaintProperty("hv-fill", "fill-outline-color", DARK ? "rgba(0,0,0,0.35)" : "rgba(40,30,30,0.35)");
}

// ages: each feature's id is its year built × 2 (+1 when the year is uncertain), one color per year
function styleAge(op) {
  const B = BKINDS.age;
  const [ka, kb] = rngOn() ? rngK() : [-2, 2];
  const sig = BR.built.join(",") + "|" + ka + "," + kb + "|" + op + "|" + DARK;
  if (sig === B.sig) return;
  B.sig = sig;
  const color = ["match", ["floor", ["/", ["id"], 2]]];
  for (let y = 1700; y <= 2026; y++) {
    const k = classOf({ yb: y });
    const c = rampColor(B, k).map(Math.round);
    color.push(y, `rgba(${c.join(",")},${k >= ka && k <= kb ? 1 : 0.09})`);
  }
  color.push("rgba(0,0,0,0)");
  map.setPaintProperty("fp-fill", "fill-color", color);
  map.setPaintProperty("fp-fill", "fill-opacity", [
    "*",
    op,
    ["case", ["==", ["%", ["id"], 2], 1], 0.78, 1],
  ]);
  map.setPaintProperty(
    "fp-fill",
    "fill-outline-color",
    DARK ? "rgba(0,0,0,0.35)" : "rgba(40,30,30,0.35)",
  );
}

// draw dots under the map's place and street names (the first text layer), so they stay readable
function belowNames() {
  const id = BASEMAP_HAS_LABELS && STREET.find((id) => map.getLayer(id) && map.getLayer(id).type === "symbol");
  return id ? { beforeId: id } : {};
}

// the building dots: a small WebGL layer of the map's own (see homes.js), here with a size and color per dot
let BLDG_DRAW = []; // the tiles being drawn
let SHOW_RENTALS = true; // the "Rental buildings" setting
const isOff = (t, i) => !SHOW_RENTALS && !!t.rental && t.rental[i] === 1; // a rental that isn't shown
let BLDG_RENTALS = false; // the numbers in the menu describe rental buildings
const DOT_MOST = 7; // the largest dot, in pixels from its center, so dots don't pile up into blobs up close
const buildingDotLayer = {
  id: "building-dots",
  type: "custom",
  onAdd(map, gl) {
    this.gl = gl;
    this.program = dotProgram(
      gl,
      `uniform mat4 m; uniform float perMetre, least, most;
      in vec2 xy; in vec4 col; in float radius; out vec4 c; out float size;
      void main() {
        c = col;
        size = 2.0 * clamp(radius * 0.25 * perMetre, least, max(most, most * radius * 0.25 / 22.0)); // towers may grow larger
        gl_Position = m * vec4(xy, 0.0, 1.0);
        gl_PointSize = size + 1.0;
      }`,
      ["xy", "col", "radius"],
    );
    this.u = Object.fromEntries(["m", "perMetre", "least", "most", "opacity"].map((n) => [n, gl.getUniformLocation(this.program, n)]));
  },
  render(gl, matrix) {
    if (!BLDG_DRAW.length) return;
    const px = map.getPixelRatio();
    gl.useProgram(this.program);
    dotBlending(gl);
    gl.uniform1f(this.u.opacity, Math.min(1, colorOpacity() + 0.3));
    gl.uniform1f(this.u.least, 1.4 * px);
    gl.uniform1f(this.u.most, DOT_MOST * px);
    const every = drawEvery(); // 2 or 3 when the slider is on the fast side: skip through the numbers in the buffers
    for (const t of BLDG_DRAW) {
      const first = !t.buf;
      if (first) {
        t.buf = { vao: gl.createVertexArray(), b: [0, 1, 2].map(() => gl.createBuffer()) };
        gl.bindVertexArray(t.buf.vao);
        dotAttribute(gl, 0, t.buf.b[0], t.xy, 2, gl.UNSIGNED_SHORT, true);
        dotAttribute(gl, 1, t.buf.b[1], t.col, 4, gl.UNSIGNED_BYTE, true);
        dotAttribute(gl, 2, t.buf.b[2], t.radius, 1, gl.UNSIGNED_BYTE, false);
      } else {
        gl.bindVertexArray(t.buf.vao);
        if (t.buf.version !== t.version) {
          gl.bindBuffer(gl.ARRAY_BUFFER, t.buf.b[1]);
          gl.bufferSubData(gl.ARRAY_BUFFER, 0, t.col);
        }
      }
      t.buf.version = t.version;
      if ((t.buf.every || 1) !== every) {
        t.buf.every = every;
        const read = (i, size, type, normalized, bytes) => {
          gl.bindBuffer(gl.ARRAY_BUFFER, t.buf.b[i]);
          gl.vertexAttribPointer(i, size, type, normalized, bytes * every, 0);
        };
        read(0, 2, gl.UNSIGNED_SHORT, true, 4);
        read(1, 4, gl.UNSIGNED_BYTE, true, 4);
        read(2, 1, gl.UNSIGNED_BYTE, false, 1);
      }
      gl.uniformMatrix4fv(this.u.m, false, boxMatrix(matrix, t.box));
      gl.uniform1f(this.u.perMetre, ((512 * 2 ** map.getZoom()) / t.metres) * px);
      gl.drawArrays(gl.POINTS, 0, Math.ceil(t.n / every));
    }
    gl.bindVertexArray(null);
  },
};
function dropTile(B, k) {
  const { buf } = B.tiles.get(k),
    gl = buildingDotLayer.gl;
  if (buf) {
    buf.b.forEach((x) => gl.deleteBuffer(x));
    gl.deleteVertexArray(buf.vao);
  }
  B.tiles.delete(k);
}

function renderBuildings() {
  const was = BLDG_ON + "|" + HD.on,
    B = bkind();
  const all = wantBuildings() ? bldgKeys().filter((k) => B.tiles.has(k)) : [];
  BLDG_ON = all.length > 0;
  // zoomed in close, the outlines stand in for the dots where there are outlines
  const keys = B && fpZoom(B) ? all.filter((k) => !B.dots.has(k)) : all;
  const op = Math.min(1, colorOpacity() + 0.3);
  styleFootprints(BLDG_ON ? B : null, op);
  HD.on = drawHomeDots();
  const now = BLDG_ON + "|" + HD.on;
  BLDG_DRAW = keys.map((k) => B.tiles.get(k));
  for (const t of BLDG_DRAW) colorTile(B, t);
  if (keys.length && !map.getLayer("building-dots")) map.addLayer(buildingDotLayer, belowNames().beforeId);
  if (map.getLayer("building-dots")) map.triggerRepaint();
  scheduleShapes();
  // switching between buildings and areas changes the color scale, and the areas step back behind buildings
  if (was !== now) {
    syncNames();
    applyAreaLayerStyle();
    applyMeasure();
  }
}

// keep memory in check: drop the tiles furthest from the view once more than BLDG_KEEP are loaded
function evictBldgTiles() {
  const B = bkind(),
    BLDG = B.tiles;
  if (BLDG.size <= BLDG_KEEP) return;
  const inView = new Set(bldgKeys()),
    c = map.getCenter(),
    n = 2 ** B.meta.z;
  const cx = tileX(c.lng, n),
    cy = tileY(c.lat, n);
  const far = [...BLDG.keys()]
    .filter((k) => !inView.has(k))
    .map((k) => [k, Math.hypot(+k.replace(/^.\//, "").split("_")[0] - cx, +k.split("_")[1] - cy)])
    .sort((a, b) => b[1] - a[1]);
  for (const [k] of far.slice(0, BLDG.size - BLDG_KEEP)) dropTile(B, k);
}

// the map refresh for views with buildings: fetch tiles in view, then draw
async function showBuildings() {
  const B = bkind();
  if (!HAS_BUILDINGS || !B) return;
  for (const o of Object.values(BKINDS)) if (o !== B) for (const k of [...o.tiles.keys()]) dropTile(o, k); // free the other kind's memory
  if (!B.meta) {
    try {
      B.meta = await fetchJSON(B.dir + "/meta.json");
    } catch (e) {
      return;
    }
    if (B !== bkind()) return; // the view changed meanwhile
    setHeader();
    drawHist(); // the text can now count the homes and name the covered metros
  }
  addFootprints(B);
  if (homesPicked()) fetchHomeDots();
  if (wantBuildings()) {
    evictBldgTiles();
    for (const k of bldgKeys()) loadBldgTile(B, k);
  }
  renderBuildings();
}

function hideBuildings() {
  styleFootprints(null);
  if (!BLDG_ON && !HD.on) return;
  BLDG_ON = HD.on = HD.high = false;
  HD.draw = [];
  clearShapes();
  BLDG_DRAW = [];
  syncNames();
  map.triggerRepaint();
  applyAreaLayerStyle();
}

// the buildings in view, as { yb } or { v } records (for the legend and fitted colors); at most ~150,000 (phones: 30,000), evenly sampled
function bldgInView() {
  const b = map.getBounds(),
    w = mercX(b.getWest()),
    e = mercX(b.getEast()),
    n = mercY(b.getNorth()),
    s = mercY(b.getSouth());
  const B = bkind();
  const tiles = bldgKeys()
    .map((k) => B.tiles.get(k))
    .filter(Boolean);
  const total = tiles.reduce((a, t) => a + t.n, 0),
    step = Math.max(1, Math.floor(total / (PHONE ? 30000 : 150000))),
    out = [],
    rentals = [];
  for (const t of tiles) {
    const [X0, Y0, X1, Y1] = inBox(t.box, w, n, e, s);
    for (let i = 0; i < t.n; i += step) {
      const x = t.xy[2 * i],
        y = t.xy[2 * i + 1];
      if (x < X0 || x > X1 || y < Y0 || y > Y1 || isOff(t, i)) continue;
      const p = { [B.prop]: B.read(t.val[i]) },
        k = t.info ? t.info[i] : 0,
        list = t.rental && t.rental[i] ? rentals : out;
      for (let c = k > 3 && k < 255 ? k - 2 : 1; c > 0; c--) list.push(p); // a building counts once per home
    }
  }
  // rentals aren't for sale one by one, so they only count where there is hardly anything else
  BLDG_RENTALS = out.length < 15 && rentals.length > out.length;
  return BLDG_RENTALS ? rentals : out;
}

// the covered metros, for the legend note
const bldgMetroList = () =>
  BKINDS.age.meta
    ? BKINDS.age.meta.metros.map((m) => m[0].replace(/ \(.*\)$/, "")).join(", ")
    : "";

// tooltip for the building under the pointer, or null
function buildingTip(point) {
  const B = bkind();
  if (!BLDG_ON || !B) return null;
  const age = B === BKINDS.age;
  if (fpZoom(B) && map.getLayer(B.set + "-fill")) {
    const f = map.queryRenderedFeatures(point, { layers: [B.set + "-fill"] })[0];
    if (f) return age ? buildingTipHtml(Math.floor(f.id / 2), f.id % 2 === 1) : homeTipHtml(unpackHome(f.id));
  }
  const shape = shapeAt(point);
  if (shape) return dotTip(...shape);
  // the nearest dot under the pointer (or within a few pixels of it)
  const at = map.unproject(point),
    X = mercX(at.lng),
    Y = mercY(at.lat),
    unit = 1 / (512 * 2 ** map.getZoom()); // one screen pixel, in map units
  let t = null,
    i = -1,
    best = Infinity;
  const every = drawEvery(); // only dots that are drawn
  for (const u of BLDG_DRAW) {
    const [x0, y0, x1, y1] = u.box,
      sx = (x1 - x0) / 65535,
      sy = (y1 - y0) / 65535;
    if (X < x0 || X > x1 || Y < y0 || Y > y1) continue;
    for (let j = 0; j < u.n; j += every) {
      if (isOff(u, j)) continue;
      const d = Math.hypot(x0 + u.xy[2 * j] * sx - X, y0 + u.xy[2 * j + 1] * sy - Y);
      if (d < best && d < Math.max(4 * unit, Math.min(DOT_MOST * Math.max(1, u.radius[j] / 88) * unit, (u.radius[j] * 0.25) / u.metres))) [best, t, i] = [d, u, j];
    }
  }
  return t && dotTip(t, i);
}
function dotTip(t, i) {
  if (t.mix) return null; // these show the neighborhood's mix of values: its own box appears instead
  return bkind() === BKINDS.age ? buildingTipHtml(t.val[i], !!t.uncertain[i]) : homeTipHtml(dotRecord(t, i));
}

// a dot's record. info: 0 house, 1 condo or townhouse, 2 two to four units, 4 and up a building with (info - 2) homes,
// 255 a co-op building
function dotRecord(t, i) {
  const k = t.info ? t.info[i] : 0,
    rental = !!(t.rental && t.rental[i]);
  return {
    v: BKINDS.value.read(t.val[i]),
    rough: !!t.uncertain[i],
    kind: k < 3 ? k : 1,
    homes: k > 3 && k < 255 ? k - 2 : 1,
    coop: k === 255,
    rental,
    beds: 0,
    sqft: 0,
    miss: rental ? 0 : t.miss,
    landlord: rental ? BKINDS.value.read(t.landlord[t.rental.subarray(0, i).reduce((a, r) => a + r, 0)]) : 0,
  };
}

// an outline's id -> the home's record (layout: see BKINDS)
function unpackHome(id) {
  const low = id % 2 ** 23;
  return {
    v: Math.floor(id / 2 ** 23) * 1000,
    rough: !!((low >> 22) & 1),
    kind: (low >> 20) & 3,
    homes: (low >> 13) & 127,
    capped: ((low >> 13) & 127) === 127,
    beds: (low >> 10) & 7,
    sqft: (low & 1023) * 20,
  };
}

function homeTipHtml(h) {
  const many = h.homes > 1 || h.coop,
    count = h.homes >= 252 || h.capped ? h.homes + " or more" : h.homes;
  const title = h.rental ? `Rental building with ${count} apartments` : h.coop ? "Co-op building" : many ? `Building with ${count} homes` : h.kind === 2 ? "Two- to four-unit building" : h.kind === 1 ? "Condo or townhouse" : "Home";
  const facts = [
    h.beds && !many ? (h.beds === 7 ? "7+ bedrooms" : h.beds + (h.beds === 1 ? " bedroom" : " bedrooms")) : "",
    h.sqft && !many ? (h.sqft >= 20460 ? "20,460+" : "about " + h.sqft.toLocaleString()) + " sq ft" : "",
  ].filter(Boolean);
  return (
    tipTitle(title) +
    tipRow(h.rental ? "Each, if sold as a condo" : many ? "Typical home here" : "Estimated value", "~" + short$(h.v)) +
    (h.rental ? tipRow("Each, to a landlord", "~" + short$(h.landlord)) : "") +
    (facts.length ? tipNote(facts.join(" · ")) : "") +
    tipNote(
      (h.rental
        ? "This map’s own estimates. The color follows the condo price, learned from condos sold nearby"
        : "This map’s own estimate, not a Zestimate or an appraisal") +
        (h.miss ? `. Typically off by about ${h.miss}% in this area` : "") +
        (h.rough ? ". Rougher here: the county doesn’t publish home sizes or sale-based values" : ""),
    )
  );
}

function buildingTipHtml(year, uncertain) {
  const note = uncertain
    ? "The record is an estimate or couldn’t be confirmed against the building outline."
    : "";
  return (
    tipTitle("Building") +
    tipRow("Year built", String(year)) +
    tipNote(
      `From the county or city property records${note ? ". " + note : ""}`,
    )
  );
}
