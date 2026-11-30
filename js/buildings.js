/*
  buildings.js: the Age view, zoomed in on a covered metro: every building (or property) as a dot sized to its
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
let BLDG_META = null;
const BLDG = new Map(),
  BLDGLOAD = new Set(); // tiles loaded / loading
let BLDG_ON = false; // buildings are on the map right now
const FP_MINZ = 15; // outlines replace the dots from this zoom, where there are outlines
let FP_DOTS = null; // the dot tiles (z10) that have outlines
let fpSig = "";
const fpZoom = () => FP_DOTS && map.getZoom() >= FP_MINZ;

// is this view zoomed in enough, in the Age view?
const wantBuildings = () =>
  HAS_BUILDINGS && VIEW === "age" && map.getZoom() >= BLDG_MINZ;

function bldgKeys() {
  if (!BLDG_META) return [];
  const n = 2 ** BLDG_META.z,
    b = map.getBounds(),
    out = [];
  for (let x = tileX(b.getWest(), n); x <= tileX(b.getEast(), n); x++)
    for (let y = tileY(b.getNorth(), n); y <= tileY(b.getSouth(), n); y++)
      if (BLDG_META.tiles[x + "_" + y]) out.push(x + "_" + y);
  return out;
}

async function loadBldgTile(k) {
  if (BLDG.has(k) || BLDGLOAD.has(k)) return;
  BLDGLOAD.add(k);
  try {
    const ab = await gunzipAB("bl/" + BLDG_META.z + "_" + k + ".wasm");
    const { west, south, east, north, n } = readHeader(ab);
    const qx = new Uint16Array(ab.slice(HEADER, HEADER + 2 * n)),
      qy = new Uint16Array(ab.slice(HEADER + 2 * n, HEADER + 4 * n));
    const year = new Uint16Array(ab.slice(HEADER + 4 * n, HEADER + 6 * n)),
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
    BLDG.set(k, {
      n,
      pos,
      year,
      radius,
      uncertain: size.map((s) => s >> 7),
      col: new Uint8Array(4 * n),
      colSig: "",
    });
  } catch (e) {
  } finally {
    BLDGLOAD.delete(k);
  }
  if (wantBuildings()) {
    renderBuildings();
    applyMeasure();
  }
}

// the color ramp as the map draws it (linear between color centers), for a ramp position k
const RAMP_RGB = rampFor("built").map((c) =>
  [1, 3, 5].map((i) => parseInt(c.slice(i, i + 2), 16)),
);
function rampColor(k) {
  const p = Math.max(0, Math.min(NC - 1, k * NC - 0.5)),
    i = Math.floor(p),
    f = p - i;
  const a = RAMP_RGB[i],
    b = RAMP_RGB[Math.min(NC - 1, i + 1)];
  return [
    a[0] + (b[0] - a[0]) * f,
    a[1] + (b[1] - a[1]) * f,
    a[2] + (b[2] - a[2]) * f,
  ];
}

// (re)color a tile for the current color scale and highlight range
function colorTile(t) {
  const [ka, kb] = rngOn() ? rngK() : [-2, 2];
  const sig = BR.built.join(",") + "|" + ka + "," + kb;
  if (t.colSig === sig) return;
  const cache = new Map();
  for (let i = 0; i < t.n; i++) {
    const y = t.year[i];
    let c = cache.get(y);
    if (!c) {
      const k = classOf({ yb: y });
      const inside = k >= ka && k <= kb;
      c = [...rampColor(k), inside ? 255 : 22];
      cache.set(y, c);
    }
    t.col[4 * i] = c[0];
    t.col[4 * i + 1] = c[1];
    t.col[4 * i + 2] = c[2];
    t.col[4 * i + 3] = c[3] === 255 && t.uncertain[i] ? 200 : c[3];
  }
  t.colSig = sig;
}

// building outlines: one source and layer, added once the tile list is known (website, California and Houston)
function addFootprints() {
  if (!VT_META || !VT_META.fp || map.getSource("fp")) return;
  FP_DOTS = new Set(VT_META.fp.dots);
  map.addSource("fp", {
    type: "vector",
    tiles: ["vt://fp/{z}/{x}/{y}"],
    minzoom: 14,
    maxzoom: 14,
  });
  map.addLayer(
    {
      id: "fp-fill",
      source: "fp",
      "source-layer": "a",
      type: "fill",
      minzoom: FP_MINZ,
      layout: { visibility: "none" },
    },
    "states-line",
  );
}

// the outlines' colors: each feature's id is its year built × 2 (+1 when the year is uncertain), colored per year
// exactly as the dots are (colorTile)
function styleFootprints(on, op) {
  if (!map.getLayer("fp-fill")) return;
  map.setLayoutProperty("fp-fill", "visibility", on ? "visible" : "none");
  if (!on) return;
  const [ka, kb] = rngOn() ? rngK() : [-2, 2];
  const sig = BR.built.join(",") + "|" + ka + "," + kb + "|" + op + "|" + DARK;
  if (sig === fpSig) return;
  fpSig = sig;
  const color = ["match", ["floor", ["/", ["id"], 2]]];
  for (let y = 1700; y <= 2026; y++) {
    const k = classOf({ yb: y });
    const c = rampColor(k).map(Math.round);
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
  const was = BLDG_ON;
  const all = wantBuildings() ? bldgKeys().filter((k) => BLDG.has(k)) : [];
  BLDG_ON = all.length > 0;
  // zoomed in close, the outlines stand in for the dots where there are outlines
  const keys = fpZoom() ? all.filter((k) => !FP_DOTS.has(k)) : all;
  const op = Math.min(1, colorOpacity() + 0.3);
  styleFootprints(BLDG_ON, op);
  if (BLDG_ON || was) {
    ensureDeck();
    deckOverlay.setProps({
      layers: keys.map((k) => {
        const t = BLDG.get(k);
        colorTile(t);
        return new deck.ScatterplotLayer({
          id: "bl-" + k,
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
    K.clear();
    applyMeasure();
  }
}

// keep memory in check: drop the tiles furthest from the view once more than 16 are loaded
function evictBldgTiles() {
  if (BLDG.size <= 16) return;
  const inView = new Set(bldgKeys()),
    c = map.getCenter(),
    n = 2 ** BLDG_META.z;
  const cx = tileX(c.lng, n),
    cy = tileY(c.lat, n);
  const far = [...BLDG.keys()]
    .filter((k) => !inView.has(k))
    .map((k) => [k, Math.hypot(+k.split("_")[0] - cx, +k.split("_")[1] - cy)])
    .sort((a, b) => b[1] - a[1]);
  for (const [k] of far.slice(0, BLDG.size - 16)) BLDG.delete(k);
}

// the Age view's map refresh: fetch tiles in view, then draw
async function showBuildings() {
  if (!HAS_BUILDINGS || VIEW !== "age") return;
  if (!BLDG_META) {
    try {
      BLDG_META = await fetchJSON("bl/meta.json");
    } catch (e) {
      return;
    }
    drawHist(); // the legend can now name the covered metros
  }
  addFootprints();
  if (wantBuildings()) {
    evictBldgTiles();
    for (const k of bldgKeys()) loadBldgTile(k);
  }
  renderBuildings();
}

function hideBuildings() {
  styleFootprints(false);
  if (!BLDG_ON) return;
  BLDG_ON = false;
  if (deckOverlay) deckOverlay.setProps({ layers: [] });
  applyAreaLayerStyle();
}

// the buildings in view, as { yb } records (for the legend and fitted colors); at most ~150,000, evenly sampled
function bldgInView() {
  const b = map.getBounds(),
    w = b.getWest(),
    e = b.getEast(),
    s = b.getSouth(),
    n = b.getNorth();
  const tiles = bldgKeys()
    .map((k) => BLDG.get(k))
    .filter(Boolean);
  const total = tiles.reduce((a, t) => a + t.n, 0),
    step = Math.max(1, Math.floor(total / 150000)),
    out = [];
  for (const t of tiles)
    for (let i = 0; i < t.n; i += step) {
      const x = t.pos[2 * i],
        y = t.pos[2 * i + 1];
      if (x >= w && x <= e && y >= s && y <= n) out.push({ yb: t.year[i] });
    }
  return out;
}

// the covered metros, for the legend note
const bldgMetroList = () =>
  BLDG_META
    ? BLDG_META.metros.map((m) => m[0].replace(/ \(.*\)$/, "")).join(", ")
    : "";

// tooltip for the building under the pointer, or null
function buildingTip(point) {
  if (!BLDG_ON) return null;
  if (fpZoom() && map.getLayer("fp-fill")) {
    const f = map.queryRenderedFeatures(point, { layers: ["fp-fill"] })[0];
    if (f) return buildingTipHtml(Math.floor(f.id / 2), f.id % 2 === 1);
  }
  if (!deckOverlay) return null;
  const info = deckOverlay.pickObject({ x: point.x, y: point.y, radius: 4 });
  if (!info || !info.layer || !info.layer.id.startsWith("bl-")) return null;
  const t = BLDG.get(info.layer.id.slice(3)),
    i = info.index;
  if (!t) return null;
  return buildingTipHtml(t.year[i], !!t.uncertain[i]);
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
