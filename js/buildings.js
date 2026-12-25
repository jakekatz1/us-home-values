/*
  buildings.js: single buildings, zoomed in. Two kinds share this code (BKINDS below):
    age    the Age view: every building's year built, in the covered metros
    value  Prices > Home value: every home's estimated value, in the nine Bay Area counties and LA County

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
const BLDG_MINZ = 11; // buildings appear from this zoom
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
const bkind = () => (VIEW === "age" ? BKINDS.age : VIEW === "price" && measure === "value" ? BKINDS.value : null);

const BLDGLOAD = new Set(); // tiles loading
let BLDG_ON = false; // buildings are on the map right now
const FP_MINZ = 15; // outlines replace the dots from this zoom, where there are outlines
const fpZoom = (B) => B.dots && map.getZoom() >= FP_MINZ;

// is this view zoomed in enough, in a view with buildings?
const wantBuildings = () => HAS_BUILDINGS && !!bkind() && map.getZoom() >= BLDG_MINZ;

function bldgKeys(B = bkind()) {
  if (!B || !B.meta) return [];
  const n = 2 ** B.meta.z,
    b = map.getBounds(),
    out = [];
  for (let x = tileX(b.getWest(), n); x <= tileX(b.getEast(), n); x++)
    for (let y = tileY(b.getNorth(), n); y <= tileY(b.getSouth(), n); y++)
      if (B.meta.tiles[x + "_" + y]) out.push(x + "_" + y);
  return out;
}

async function loadBldgTile(B, k) {
  const id = B.dir + "/" + k;
  if (B.tiles.has(k) || BLDGLOAD.has(id)) return;
  BLDGLOAD.add(id);
  try {
    const ab = await gunzipAB(B.dir + "/" + B.meta.z + "_" + k + ".wasm");
    const { west, south, east, north, n } = readHeader(ab);
    const qx = new Uint16Array(ab.slice(HEADER, HEADER + 2 * n)),
      qy = new Uint16Array(ab.slice(HEADER + 2 * n, HEADER + 4 * n));
    const val = new Uint16Array(ab.slice(HEADER + 4 * n, HEADER + 6 * n)),
      size = new Uint8Array(ab.slice(HEADER + 6 * n, HEADER + 7 * n));
    const pos = new Float32Array(2 * n),
      radius = new Float32Array(n);
    const dx = (east - west) / 65535,
      dy = (north - south) / 65535;
    for (let i = 0; i < n; i++) {
      pos[2 * i] = west + qx[i] * dx;
      pos[2 * i + 1] = south + qy[i] * dy;
      const r = (size[i] & 127) / 2;
      radius[i] = r > 0 ? Math.min(22, Math.max(3, r)) : 7; // big buildings capped so they don't cover the block; unknown size: a house
    }
    B.tiles.set(k, {
      n,
      pos,
      val,
      radius,
      uncertain: size.map((s) => s >> 7),
      col: new Uint8Array(4 * n),
      colSig: "",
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
  const sig = BR[B.m].join(",") + "|" + ka + "," + kb;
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
    t.col[4 * i + 3] = c[3] === 255 && t.uncertain[i] && B === BKINDS.age ? 200 : c[3];
  }
  t.colSig = sig;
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

function renderBuildings() {
  const was = BLDG_ON,
    B = bkind();
  const all = wantBuildings() ? bldgKeys().filter((k) => B.tiles.has(k)) : [];
  BLDG_ON = all.length > 0;
  // zoomed in close, the outlines stand in for the dots where there are outlines
  const keys = B && fpZoom(B) ? all.filter((k) => !B.dots.has(k)) : all;
  const op = Math.min(1, colorOpacity() + 0.3);
  styleFootprints(BLDG_ON ? B : null, op);
  if (BLDG_ON || was) {
    ensureDeck();
    deckOverlay.setProps({
      layers: keys.map((k) => {
        const t = B.tiles.get(k);
        colorTile(B, t);
        return new deck.ScatterplotLayer({
          id: B.dir + "-" + k,
          data: {
            length: t.n,
            attributes: {
              getPosition: { value: t.pos, size: 2 },
              getFillColor: { value: t.col, size: 4 },
              getRadius: { value: t.radius, size: 1 },
            },
          },
          radiusUnits: "meters",
          radiusMinPixels: 1.4,
          radiusMaxPixels: 80,
          stroked: false,
          opacity: op,
          pickable: true,
          parameters: { depthTest: false },
          updateTriggers: { getFillColor: t.colSig },
        });
      }),
    });
  }
  // switching between buildings and areas changes the color scale, and the areas step back behind buildings
  if (was !== BLDG_ON) {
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
    .map((k) => [k, Math.hypot(+k.split("_")[0] - cx, +k.split("_")[1] - cy)])
    .sort((a, b) => b[1] - a[1]);
  for (const [k] of far.slice(0, BLDG.size - BLDG_KEEP)) BLDG.delete(k);
}

// the map refresh for views with buildings: fetch tiles in view, then draw
async function showBuildings() {
  const B = bkind();
  if (!HAS_BUILDINGS || !B) return;
  for (const o of Object.values(BKINDS)) if (o !== B) o.tiles.clear(); // free the other kind's memory
  if (!B.meta) {
    try {
      B.meta = await fetchJSON(B.dir + "/meta.json");
    } catch (e) {
      return;
    }
    if (B !== bkind()) return; // the view changed meanwhile
    drawHist(); // the legend can now name the covered metros
  }
  addFootprints(B);
  if (wantBuildings()) {
    evictBldgTiles();
    for (const k of bldgKeys()) loadBldgTile(B, k);
  }
  renderBuildings();
}

function hideBuildings() {
  styleFootprints(null);
  if (!BLDG_ON) return;
  BLDG_ON = false;
  if (deckOverlay) deckOverlay.setProps({ layers: [] });
  applyAreaLayerStyle();
}

// the buildings in view, as { yb } or { v } records (for the legend and fitted colors); at most ~150,000 (phones: 30,000), evenly sampled
function bldgInView() {
  const b = map.getBounds(),
    w = b.getWest(),
    e = b.getEast(),
    s = b.getSouth(),
    n = b.getNorth();
  const B = bkind();
  const tiles = bldgKeys()
    .map((k) => B.tiles.get(k))
    .filter(Boolean);
  const total = tiles.reduce((a, t) => a + t.n, 0),
    step = Math.max(1, Math.floor(total / (PHONE ? 30000 : 150000))),
    out = [];
  for (const t of tiles)
    for (let i = 0; i < t.n; i += step) {
      const x = t.pos[2 * i],
        y = t.pos[2 * i + 1];
      if (x >= w && x <= e && y >= s && y <= n) out.push({ [B.prop]: B.read(t.val[i]) });
    }
  return out;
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
  if (!deckOverlay) return null;
  const info = deckOverlay.pickObject({ x: point.x, y: point.y, radius: 4 });
  if (!info || !info.layer || !info.layer.id.startsWith(B.dir + "-")) return null;
  const t = B.tiles.get(info.layer.id.slice(3)),
    i = info.index;
  if (!t) return null;
  return age
    ? buildingTipHtml(t.val[i], !!t.uncertain[i])
    : homeTipHtml({ v: B.read(t.val[i]), rough: !!t.uncertain[i], kind: 0, homes: 1, beds: 0, sqft: 0 });
}

// an outline's id -> the home's record (layout: see BKINDS)
function unpackHome(id) {
  const low = id % 2 ** 23;
  return {
    v: Math.floor(id / 2 ** 23) * 1000,
    rough: !!((low >> 22) & 1),
    kind: (low >> 20) & 3,
    homes: (low >> 13) & 127,
    beds: (low >> 10) & 7,
    sqft: (low & 1023) * 20,
  };
}

function homeTipHtml(h) {
  const many = h.homes > 1,
    count = h.homes >= 127 ? "127 or more" : h.homes;
  const title = many ? `Building with ${count} homes` : h.kind === 2 ? "Two- to four-unit building" : h.kind === 1 ? "Condo or townhouse" : "Home";
  const facts = [
    h.beds && !many ? (h.beds === 7 ? "7+ bedrooms" : h.beds + (h.beds === 1 ? " bedroom" : " bedrooms")) : "",
    h.sqft && !many ? (h.sqft >= 20460 ? "20,460+" : "about " + h.sqft.toLocaleString()) + " sq ft" : "",
  ].filter(Boolean);
  return (
    tipTitle(title) +
    tipRow(many ? "Typical home here" : "Estimated value", "~" + short$(h.v)) +
    (facts.length ? tipNote(facts.join(" · ")) : "") +
    tipNote(
      "This map’s own estimate, not a Zestimate or an appraisal" +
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
