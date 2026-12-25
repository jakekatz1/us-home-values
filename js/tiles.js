/*
  tiles.js: the area shapes as vector tiles, read from a few bundle files.

  Shapes are cut into map tiles (make_tiles.py) and the tiles packed into bundles (pack_tiles.py): one bundle for
  the whole country when zoomed out, and one per region at each band of closer zooms. The map asks for tiles as
  "vt://<set>/<z>/<x>/<y>"; this fetches the bundle holding that tile (once), and hands back the tile. Only a few
  bundles are kept, so memory stays small however much of the country you visit — the map itself only holds the
  tiles on screen, unlike whole GeoJSON files.

  v/meta.json: { "<set>": { "maxzoom": 11, "levels": [[zmin, zmax, bundleZoom, (other set)], ...],
                            "bundles": ["z_x_y", ...] } }
  Each shape's id is a number (areaNum in data.js), so tiles carry no text.
  Bundle file v/<set>/<z>_<x>_<y>.wasm (not compressed as a whole; each tile inside is gzipped):
    uint32 n, then n × uint32 (z, x, y, offset), then uint32 end offset, then the tile bytes.
*/

let VT_META = null;
const VT_BUNDLES = new Map(); // "set/key" -> Promise of { index: Map("z/x/y" -> [start, end]), bytes }
const VT_KEEP = PHONE ? 4 : 10; // bundles kept in memory

// the bundle holding a tile: [set, key], or null where there are no shapes. A band of zooms can borrow another
// set's bundles (block groups use the tract tiles when zoomed out).
function vtBundleKey(set, z, x, y) {
  const level = VT_META[set].levels.find(([lo, hi]) => z >= lo && z <= hi);
  if (!level) return null;
  const from = level[3] || set,
    d = 2 ** (z - level[2]);
  const key = level[2] + '_' + Math.floor(x / d) + '_' + Math.floor(y / d);
  return VT_META[from].has.has(key) ? [from, key] : null;
}

function vtBundle(set, key) {
  const id = set + '/' + key;
  let p = VT_BUNDLES.get(id);
  if (p) {
    VT_BUNDLES.delete(id); // move to the back: most recently used
    VT_BUNDLES.set(id, p);
    return p;
  }
  p = fetchBytes('v/' + id + '.wasm').then((ab) => {
    const head = new Uint32Array(ab, 0, 1)[0],
      u = new Uint32Array(ab, 4, 4 * head + 1);
    const base = 4 * (4 * head + 2),
      index = new Map();
    for (let i = 0; i < head; i++) {
      const end = i + 1 < head ? u[4 * i + 7] : u[4 * head];
      index.set(u[4 * i] + '/' + u[4 * i + 1] + '/' + u[4 * i + 2], [base + u[4 * i + 3], base + end]);
    }
    return { index, bytes: ab };
  });
  p.catch(() => VT_BUNDLES.delete(id));
  VT_BUNDLES.set(id, p);
  while (VT_BUNDLES.size > VT_KEEP) VT_BUNDLES.delete(VT_BUNDLES.keys().next().value);
  return p;
}

const emptyTile = () => ({ data: new ArrayBuffer(0) }); // a new one each time: the map hands it over to a worker

maplibregl.addProtocol('vt', async (params) => {
  const [set, z, x, y] = params.url.slice(5).split('/');
  const where = vtBundleKey(set, +z, +x, +y);
  if (!where) return emptyTile();
  const b = await vtBundle(...where);
  const r = b.index.get(z + '/' + x + '/' + y);
  if (!r) return emptyTile();
  return { data: await gunzip(new Uint8Array(b.bytes, r[0], r[1] - r[0])).arrayBuffer() };
});

async function loadTileMeta() {
  if (VT_META) return;
  const m = await fetchJSON('v/meta.json');
  for (const s in m) m[s].has = new Set(m[s].bundles);
  VT_META = m;
}
