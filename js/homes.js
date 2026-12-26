/*
  homes.js: Prices > Home value > Homes, zoomed out: a sample of the country's homes as dots.

  Each dot stands for 250, 50 or 10 homes, depending on the zoom. There are two families of files:
    s  real homes with this map's own estimates, in the metros where those passed the accuracy test. Always shown.
    e  everywhere else, only with "Estimate more spots" on: stand-ins placed at random in a Census block, with a value
       drawn from the block group's own spread of home values, moved to today's prices with Zillow's ZIP figures.
  From zoom 11, buildings.js draws every home (or building) where there are records; the "e" dots carry on
  elsewhere until zoom 13, and then the areas take over.

  Files (made by a separate script): hb/s0.wasm, hb/s1/x_y.wasm (zoom-4 tiles), hb/s2/x_y.wasm (zoom-7 tiles), and the
  same for e; gzipped:
  header (race.js), then x, y (uint16 × n, scaled to the box), then value (uint8 × n: 255 × ln(v / 10,000) / ln(2,000)).
*/

let SHOW_HOMES = true; // the "Homes" button; off: the areas alone
let MORE_SPOTS = false; // the "Estimate more spots" setting
const homesPicked = () => HAS_BUILDINGS && SHOW_HOMES && VIEW === 'price' && measure === 'value';

const HD = {
  on: false, // sample dots are on the map
  high: false, // the price scale for expensive areas is in use (see pickScale)
  files: new Map(), // key -> { n, outside, box, xy, code, buf }: see loadHomeDots
  draw: [], // the files being drawn
  palette: null, // 256 colors, one per value code
  sig: '',
  loading: new Set(),
};
// longitude and latitude -> map units, 0..1 across the world
const mercX = (lon) => (lon + 180) / 360;
const mercY = (lat) => (1 - Math.asinh(Math.tan((lat * Math.PI) / 180)) / Math.PI) / 2;
const homeValue = (code) => 1e4 * Math.exp((code / 255) * Math.log(2000));

// which sample this zoom uses: 0, 1 or 2, or null when there is none
function hdLevel() {
  if (!homesPicked()) return null;
  const z = map.getZoom();
  return z < 5.5 + later() ? 0 : z < 8 + later() ? 1 : z < 13 ? 2 : null;
}
const homesPerDot = () => [250, 50, 10][hdLevel()];

// the files for the view
function hdKeys() {
  const L = hdLevel(),
    S = BKINDS.value.meta && BKINDS.value.meta.sample;
  if (L === null || !S) return [];
  const families = MORE_SPOTS ? ['s', 'e'] : ['s'];
  if (L === 0) return families.map((f) => f + '0');
  const n = L === 1 ? 16 : 128,
    b = map.getBounds(),
    out = [];
  for (let x = tileX(b.getWest(), n); x <= tileX(b.getEast(), n); x++)
    for (let y = tileY(b.getNorth(), n); y <= tileY(b.getSouth(), n); y++)
      for (const f of families) if (S[f + L][x + '_' + y]) out.push(f + L + '/' + x + '_' + y);
  return out;
}

async function loadHomeDots(key) {
  if (HD.files.has(key) || HD.loading.has(key)) return;
  HD.loading.add(key);
  try {
    const ab = await gunzipAB('hb/' + key + '.wasm');
    const { west, south, east, north, n: all } = readHeader(ab);
    const qx = new Uint16Array(ab.slice(HEADER, HEADER + 2 * all)),
      qy = new Uint16Array(ab.slice(HEADER + 2 * all, HEADER + 4 * all)),
      q = new Uint8Array(ab, HEADER + 4 * all, all);
    const step = PHONE && key.startsWith('e1') ? 2 : 1, // phones: every other dot, to stay smooth
      n = Math.floor(all / step);
    // positions inside a box in map units (0..1 across the world), kept as 16-bit numbers
    const box = [mercX(west), mercY(north), mercX(east), mercY(south)],
      h = box[3] - box[1];
    const xy = new Uint16Array(2 * n),
      code = new Uint8Array(n),
      dy = (north - south) / 65535;
    // the 10-home dots come in two groups: first those outside the tiles whose homes or buildings are drawn one by one
    // from zoom 11 (all that is drawn from then on), then the rest
    const M = BKINDS.value.meta,
      split = key[1] === '2',
      single = key[0] === 's' ? [M.tiles, M.r] : [M.metro, M.x];
    let a = 0,
      z = n;
    for (let i = 0; i < n; i++) {
      const y = mercY(south + qy[i * step] * dy);
      const tile =
        split && Math.floor((box[0] + (qx[i * step] / 65535) * (box[2] - box[0])) * 1024) + '_' + Math.floor(y * 1024);
      const j = split && single.some((t) => t[tile]) ? --z : a++;
      xy[2 * j] = qx[i * step];
      xy[2 * j + 1] = ((y - box[1]) / h) * 65535;
      code[j] = q[i * step];
    }
    HD.files.set(key, { n, outside: a, box, xy, code, buf: null });
  } catch (e) {
  } finally {
    HD.loading.delete(key);
  }
  if (hdKeys().includes(key)) {
    renderBuildings();
    applyMeasure();
  }
}

/*
  The dots are drawn by small WebGL layers of the map's own (one point per dot), far lighter than deck.gl's circles: there
  can be a million on screen. They sit right under the map's first text layer. Shared pieces first (buildings.js uses
  them too), then the layer for the sample dots, colored from a 256-color palette.
*/

// a program that draws round, soft-edged dots; the vertex shader sets c (color) and size (width in screen pixels)
function dotProgram(gl, vertex, attributes) {
  const shader = (type, src) => {
    const sh = gl.createShader(type);
    gl.shaderSource(sh, '#version 300 es\nprecision highp float;\n' + src);
    gl.compileShader(sh);
    return sh;
  };
  const p = gl.createProgram();
  gl.attachShader(p, shader(gl.VERTEX_SHADER, vertex));
  gl.attachShader(
    p,
    shader(
      gl.FRAGMENT_SHADER,
      `uniform float opacity; in vec4 c; in float size; out vec4 o;
      void main() {
        float r = length(gl_PointCoord - 0.5) * (size + 1.0); // from the center, in screen pixels
        float a = clamp((size + 1.0) / 2.0 - r, 0.0, 1.0) * c.a * opacity; // a soft one-pixel edge
        o = vec4(c.rgb * a, a);
      }`
    )
  );
  attributes.forEach((name, i) => gl.bindAttribLocation(p, i, name));
  gl.linkProgram(p);
  return p;
}

function dotAttribute(gl, i, buffer, data, size, type, normalized) {
  gl.bindBuffer(gl.ARRAY_BUFFER, buffer);
  gl.bufferData(gl.ARRAY_BUFFER, data, gl.STATIC_DRAW);
  gl.enableVertexAttribArray(i);
  gl.vertexAttribPointer(i, size, type, normalized, 0, 0);
}

function dotBlending(gl) {
  gl.enable(gl.BLEND);
  gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_ALPHA);
  gl.disable(gl.DEPTH_TEST);
  gl.disable(gl.STENCIL_TEST);
}

// the map's matrix, moved and scaled to a file's box (worked out in double precision, so dots don't jitter)
function boxMatrix(matrix, [x0, y0, x1, y1]) {
  const m = Array.from(matrix);
  for (let r = 0; r < 4; r++) {
    m[12 + r] += matrix[r] * x0 + matrix[4 + r] * y0;
    m[r] *= x1 - x0;
    m[4 + r] *= y1 - y0;
  }
  return new Float32Array(m);
}

// a view (west, north, east, south in map units) in a box's own 0..65535 numbers
const inBox = ([x0, y0, x1, y1], w, n, e, s) => {
  const kx = 65535 / (x1 - x0),
    ky = 65535 / (y1 - y0);
  return [(w - x0) * kx, (n - y0) * ky, (e - x0) * kx, (s - y0) * ky];
};

const homeDotLayer = {
  id: 'home-dots',
  type: 'custom',
  onAdd(map, gl) {
    const p = (this.program = dotProgram(
      gl,
      `uniform mat4 m; uniform float width; uniform sampler2D palette;
      in vec2 xy; in float code; out vec4 c; out float size;
      void main() {
        c = texelFetch(palette, ivec2(int(code), 0), 0);
        size = width;
        gl_Position = m * vec4(xy, 0.0, 1.0);
        gl_PointSize = size + 1.0;
      }`,
      ['xy', 'code']
    ));
    this.u = Object.fromEntries(['m', 'width', 'opacity', 'palette'].map((n) => [n, gl.getUniformLocation(p, n)]));
    this.texture = gl.createTexture();
    this.gl = gl;
  },
  render(gl, matrix) {
    if (!HD.draw.length || !HD.palette) return;
    const z = map.getZoom();
    gl.useProgram(this.program);
    gl.activeTexture(gl.TEXTURE0);
    gl.bindTexture(gl.TEXTURE_2D, this.texture);
    if (this.sig !== HD.sig) {
      this.sig = HD.sig;
      gl.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL, false);
      gl.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL, false);
      gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA8, 256, 1, 0, gl.RGBA, gl.UNSIGNED_BYTE, HD.palette);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.NEAREST);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.NEAREST);
    }
    gl.uniform1i(this.u.palette, 0);
    gl.uniform1f(this.u.opacity, Math.min(1, colorOpacity() + 0.35));
    dotBlending(gl);
    for (const f of HD.draw) {
      if (!f.buf) {
        f.buf = { vao: gl.createVertexArray(), xy: gl.createBuffer(), code: gl.createBuffer() };
        gl.bindVertexArray(f.buf.vao);
        dotAttribute(gl, 0, f.buf.xy, f.xy, 2, gl.UNSIGNED_SHORT, true);
        dotAttribute(gl, 1, f.buf.code, f.code, 1, gl.UNSIGNED_BYTE, false);
      }
      gl.bindVertexArray(f.buf.vao);
      gl.uniformMatrix4fv(this.u.m, false, boxMatrix(matrix, f.box));
      gl.uniform1f(this.u.width, homeDotSize(f.level, z) * map.getPixelRatio());
      gl.drawArrays(gl.POINTS, 0, z >= buildingsFrom() ? f.outside : f.n);
    }
    gl.bindVertexArray(null);
  },
};

// a dot's width on screen, in pixels
const homeDotSize = (level, z) =>
  level === 0 ? (MORE_SPOTS ? 1.5 : 2.2) + 0.35 * Math.max(0, z - 3.5) : level === 1 ? 1.5 + 0.45 * (z - 5.5) : 1.8 + 0.85 * Math.max(0, z - 8);

// the coarsest files, which stand in while others load
const zoomedOutFiles = () => (MORE_SPOTS ? ['s0', 'e0'] : ['s0']).filter((k) => HD.files.has(k));

// choose the files to draw for the view and color them for the current scale and highlight range; true if any
function drawHomeDots() {
  const L = hdLevel();
  let keys = L === null ? [] : hdKeys().filter((k) => HD.files.has(k));
  if (!keys.length && L > 0 && map.getZoom() < buildingsFrom() && hdKeys().length) keys = zoomedOutFiles(); // while files load
  HD.draw = keys.map((k) => Object.assign(HD.files.get(k), { level: +k[1] }));
  if (!keys.length) {
    if (map.getLayer('home-dots')) map.triggerRepaint();
    return false;
  }
  const [ka, kb] = rngOn() ? rngK() : [-2, 2];
  const sig = BR.value.join(',') + '|' + ka + ',' + kb;
  if (HD.sig !== sig) {
    HD.sig = sig;
    HD.palette = new Uint8Array(1024);
    for (let c = 0; c < 256; c++) {
      const k = classOf({ v: homeValue(c) });
      HD.palette.set([...rampColor(BKINDS.value, k).map(Math.round), k >= ka && k <= kb ? 255 : 22], 4 * c);
    }
  }
  if (!map.getLayer('home-dots')) map.addLayer(homeDotLayer, belowNames().beforeId);
  map.triggerRepaint();
  return true;
}

// fetch what the view needs, and let go of files far from it
function fetchHomeDots() {
  const want = hdKeys();
  if (hdLevel() !== null) {
    loadHomeDots('s0'); // small; also stand in while others load
    if (MORE_SPOTS) loadHomeDots('e0');
  }
  for (const k of want) loadHomeDots(k);
  const keep = PHONE ? 4 : 16;
  for (const k of [...HD.files.keys()]) {
    if (HD.files.size <= keep) break;
    if (k[1] === '0' || want.includes(k)) continue;
    const { buf } = HD.files.get(k),
      gl = homeDotLayer.gl;
    if (buf) (gl.deleteBuffer(buf.xy), gl.deleteBuffer(buf.code), gl.deleteVertexArray(buf.vao));
    HD.files.delete(k);
  }
}

// the sampled homes in view, as { v } records (for the legend and fitted colors); at most ~40,000
function homeDotsInView() {
  const b = map.getBounds(),
    w = mercX(b.getWest()),
    e = mercX(b.getEast()),
    n = mercY(b.getNorth()),
    s = mercY(b.getSouth()),
    outside = map.getZoom() >= buildingsFrom();
  let files = hdKeys()
    .map((k) => HD.files.get(k))
    .filter(Boolean);
  if (!files.length) files = zoomedOutFiles().map((k) => HD.files.get(k));
  const size = (f) => (outside ? f.outside : f.n);
  const step = Math.max(1, Math.floor(files.reduce((a, f) => a + size(f), 0) / 40000)),
    out = [];
  for (const f of files) {
    const [X0, Y0, X1, Y1] = inBox(f.box, w, n, e, s);
    for (let i = 0; i < size(f); i += step) {
      const x = f.xy[2 * i],
        y = f.xy[2 * i + 1];
      if (x >= X0 && x <= X1 && y >= Y0 && y <= Y1) out.push({ v: homeValue(f.code[i]) });
    }
  }
  return out;
}

/*
  Home prices need two scales: on the national one, Los Angeles or San Francisco would be a single color. From zoom 7,
  places where the typical home in view tops $600,000 get the scale for expensive areas (with some slack either way, so
  it doesn't flicker while panning).
*/
function pickScale() {
  const showing = homesPicked() && (HD.on || BLDG_ON);
  if (!showing || map.getZoom() < 7) return (HD.high = false);
  const v = inView().map((p) => p.v);
  if (v.length > 30) HD.high = median(v) > (HD.high ? 550e3 : 650e3);
  return HD.high;
}
