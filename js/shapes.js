/*
  shapes.js: homes and buildings as real shapes, up close (from zoom 15).

  Where this map has outlines of its own (the Bay Area, Los Angeles), buildings.js draws those. Everywhere else the street
  map underneath already carries building outlines, so each home's dot is matched to the outline it sits in (or to the
  nearest free one within 12 metres) and that outline takes the dot's color. Nothing extra is downloaded or stored.
  A home without an outline keeps its dot, and an outline shared by several homes (a row, a condo complex) shows both.
*/

const SHAPES = { sig: "", timer: 0, on: false, empty: { type: "FeatureCollection", features: [] } };
const NEAR = 12; // metres

const shapesWanted = () => BLDG_ON && BLDG_DRAW.length > 0 && fpZoom(bkind());

// match again a moment after the map settles
function scheduleShapes() {
  clearTimeout(SHAPES.timer);
  SHAPES.timer = setTimeout(drawShapes, 120);
}

function drawShapes() {
  if (!shapesWanted()) return clearShapes();
  const b = map.getBounds(),
    z = map.getZoom();
  const found = map.querySourceFeatures("openmaptiles", { sourceLayer: "building" });
  const sig = [b.toArray().join(), z, found.length, BLDG_DRAW.map((t) => t.n + t.colSig).join()].join("|");
  if (sig === SHAPES.sig) return;

  // the view, plus a margin so small moves don't show bare dots
  const mx = (b.getEast() - b.getWest()) * 0.25,
    my = (b.getNorth() - b.getSouth()) * 0.25;
  const W = b.getWest() - mx,
    E = b.getEast() + mx,
    S = b.getSouth() - my,
    N = b.getNorth() + my;
  const perX = 111320 * Math.cos((map.getCenter().lat * Math.PI) / 180), // metres per degree
    perY = 110540;

  // outlines, each once (neighboring tiles repeat them), filed in a grid of about 45 metres
  const outlines = [],
    seen = new Set(),
    grid = new Map(),
    CELL = 0.0005;
  const cell = (x, y) => Math.floor((x - W) / CELL) * 4096 + Math.floor((y - S) / CELL);
  for (const f of found) {
    const parts = f.geometry.type === "Polygon" ? [f.geometry.coordinates] : f.geometry.coordinates;
    for (const rings of parts) {
      let [x0, y0, x1, y1] = [Infinity, Infinity, -Infinity, -Infinity];
      for (const [x, y] of rings[0]) {
        if (x < x0) x0 = x;
        if (x > x1) x1 = x;
        if (y < y0) y0 = y;
        if (y > y1) y1 = y;
      }
      if (x1 < W || x0 > E || y1 < S || y0 > N) continue;
      const key = Math.round((x0 + x1) * 2e4) + "," + Math.round((y0 + y1) * 2e4) + "," + Math.round((x1 - x0) * 2e4);
      if (seen.has(key)) continue;
      seen.add(key);
      const o = { rings, x0, y0, x1, y1, homes: [] };
      outlines.push(o);
      for (let x = Math.max(x0, W) - CELL / 2; x < Math.min(x1, E) + CELL; x += CELL)
        for (let y = Math.max(y0, S) - CELL / 2; y < Math.min(y1, N) + CELL; y += CELL) {
          const c = cell(x, y);
          if (!grid.has(c)) grid.set(c, new Set());
          grid.get(c).add(o);
        }
    }
  }

  // first the homes inside an outline, then the rest, nearest first
  const near = [];
  for (const t of BLDG_DRAW) {
    revealDots(t);
    const [X0, Y0, X1, Y1] = inBox(t.box, mercX(W), mercY(N), mercX(E), mercY(S));
    const sx = (t.box[2] - t.box[0]) / 65535,
      sy = (t.box[3] - t.box[1]) / 65535;
    for (let i = 0; i < t.n; i++) {
      const qx = t.xy[2 * i],
        qy = t.xy[2 * i + 1];
      if (qx < X0 || qx > X1 || qy < Y0 || qy > Y1 || isOff(t, i)) continue;
      const x = (t.box[0] + qx * sx) * 360 - 180,
        y = (Math.atan(Math.sinh(Math.PI * (1 - 2 * (t.box[1] + qy * sy)))) * 180) / Math.PI;
      let inside = null,
        best = NEAR,
        closest = null;
      for (const o of grid.get(cell(x, y)) || []) {
        if (x < o.x0 - NEAR / perX || x > o.x1 + NEAR / perX || y < o.y0 - NEAR / perY || y > o.y1 + NEAR / perY) continue;
        const d = distanceTo(o.rings[0], x, y, perX, perY);
        if (d === 0) {
          inside = o;
          break;
        }
        if (d < best) [best, closest] = [d, o];
      }
      if (inside) inside.homes.push([t, i]);
      else if (closest) near.push([best, closest, t, i]);
    }
  }
  near.sort((a, b) => a[0] - b[0]);
  for (const [, o, t, i] of near) if (!o.homes.length) o.homes.push([t, i]);

  const features = [];
  SHAPES.homes = [];
  for (const o of outlines) {
    if (!o.homes.length) continue;
    const homes = o.homes.sort((a, b) => a[0].val[a[1]] - b[0].val[b[1]]),
      [t, i] = homes[homes.length >> 1]; // the middle home by value
    if (homes.length === 1) hideDot(t, i);
    const at = 4 * i;
    features.push({
      type: "Feature",
      properties: {
        c: `rgb(${t.col[at]},${t.col[at + 1]},${t.col[at + 2]})`,
        o: t.lit(i) ? 1 : 0.09,
        i: homes.length === 1 ? SHAPES.homes.push([t, i]) - 1 : -1,
      },
      geometry: { type: "Polygon", coordinates: o.rings },
    });
  }

  if (!map.getSource("shapes")) {
    map.addSource("shapes", { type: "geojson", data: SHAPES.empty, tolerance: 0, buffer: 32 });
    map.addLayer(
      {
        id: "shapes-fill",
        source: "shapes",
        type: "fill",
        paint: { "fill-color": ["get", "c"], "fill-outline-color": "rgba(40,30,30,0.35)" },
      },
      map.getLayer("building-dots") ? "building-dots" : "states-line",
    );
  }
  map.setPaintProperty("shapes-fill", "fill-opacity", ["*", Math.min(1, colorOpacity() + 0.3), ["get", "o"]]);
  map.getSource("shapes").setData({ type: "FeatureCollection", features });
  SHAPES.on = true;
  SHAPES.sig = sig;
  map.triggerRepaint();
}

function clearShapes() {
  if (!SHAPES.on) return;
  SHAPES.on = false;
  SHAPES.sig = "";
  SHAPES.homes = [];
  for (const t of BLDG_DRAW) revealDots(t);
  if (map.getSource("shapes")) map.getSource("shapes").setData(SHAPES.empty);
  map.triggerRepaint();
}

// a hidden dot is see-through; what it was is kept so it can come back
function hideDot(t, i) {
  t.hidden.set(i, t.col[4 * i + 3]);
  t.col[4 * i + 3] = 0;
  t.version++;
}
function revealDots(t) {
  if (!t.hidden.size) return;
  for (const [i, alpha] of t.hidden) t.col[4 * i + 3] = alpha;
  t.hidden.clear();
  t.version++;
}

// metres from a point to a ring; 0 inside it
function distanceTo(ring, x, y, perX, perY) {
  let inside = false,
    best = Infinity;
  for (let j = 0, k = ring.length - 1; j < ring.length; k = j++) {
    const [x1, y1] = ring[j],
      [x2, y2] = ring[k];
    if (y1 > y !== y2 > y && x < ((x2 - x1) * (y - y1)) / (y2 - y1) + x1) inside = !inside;
    const ux = (x2 - x1) * perX,
      uy = (y2 - y1) * perY,
      px = (x - x1) * perX,
      py = (y - y1) * perY,
      L = ux * ux + uy * uy,
      s = L ? Math.max(0, Math.min(1, (px * ux + py * uy) / L)) : 0;
    best = Math.min(best, Math.hypot(px - s * ux, py - s * uy));
  }
  return inside ? 0 : best;
}

// the home whose shape is under the pointer: [tile, number], or null
function shapeAt(point) {
  if (!SHAPES.on || !map.getLayer("shapes-fill")) return null;
  const f = map.queryRenderedFeatures(point, { layers: ["shapes-fill"] })[0];
  return f && f.properties.i >= 0 ? SHAPES.homes[f.properties.i] : null;
}

map.on("idle", scheduleShapes); // the street map's tiles may arrive after the homes
