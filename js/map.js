/*
  map.js: the map itself and the colored areas on it.

  How areas are drawn: each area set is one vector-tile source (named after the set, e.g. "bg"; tiles from
  tiles.js), with one layer "a" of shapes that carry only their id. Below FINEZ the tiles hold simplified national
  shapes (block groups: tracts), above it the detailed ones. The source has four layers: -fill (the color),
  -hatch (stripes for Census rents), -line (optional borders) and -hover (the outline under the pointer).
  Only the tiles on screen are kept, which keeps phones from running out of memory.

  Colors are not baked into the shapes. Each area gets a "feature state" k (its position on the color ramp,
  0..1, or -1 for no data), and the paint expression below turns k into a color. So a new color scale only
  updates k for the areas whose color changed (colors.js), and no shapes are rebuilt.
*/

const map = new maplibregl.Map({
  container: 'map',
  style: MAP_STYLE,
  attributionControl: false,
  dragRotate: false,
  // phones: draw at 2x at most (3x takes over twice the memory for little to see) and keep few off-screen tiles
  ...(PHONE ? { pixelRatio: Math.min(2, devicePixelRatio), maxTileCacheSize: 6 } : {}),
  pitchWithRotate: false,
  minZoom: 2.5,
  maxZoom: 17,
  // the whole country, unless the link says where (site.js)
  ...(START.at.length
    ? { zoom: START.at[0], center: [START.at[2], START.at[1]] }
    : {
        bounds: [
          [-125, 24.3],
          [-66.5, 49.5],
        ],
      }),
  fitBoundsOptions: {
    padding: {
      left: innerWidth > 720 ? 390 : 20,
      right: 20,
      top: 20,
      bottom: innerWidth > 720 ? 20 : innerHeight * 0.46,
    },
  },
});
map.addControl(new maplibregl.NavigationControl({ showCompass: false }), 'top-right');
map.addControl(
  new maplibregl.AttributionControl({
    compact: true,
    customAttribution:
      'Zillow Research (ZHVI, ZORI) · US Census Bureau (ACS 2020–2024, 2020 Census) · FBI Crime Data Explorer',
  }),
  'bottom-right'
);
// the credits start folded into their "i" button (tap it to read them); the map library would open them
{
  const credits = document.querySelector('.maplibregl-ctrl-attrib');
  const fold = () => {
    credits.classList.remove('maplibregl-compact-show');
    credits.removeAttribute('open');
  };
  // the library opens them once, when it first fills them in: undo that one time
  const watch = new MutationObserver(() => {
    if (!credits.classList.contains('maplibregl-compact-show')) return;
    watch.disconnect();
    fold();
  });
  if (credits.classList.contains('maplibregl-compact-show')) fold();
  else watch.observe(credits, { attributes: true });
}

// the fill color from the feature state k, for the current measure's ramp
// prettier-ignore
const fillColor = () => ['case', ['<', ['coalesce', ['feature-state', 'k'], -1], 0], NO_DATA,
  ['interpolate', ['linear'], ['feature-state', 'k'], ...rampFor(measure).flatMap((c, i) => [(i + 0.5) / NC, c])]];

// rent from the Census (not Zillow) is drawn with stripes; this makes the stripe image
function hatchImage() {
  const s = 8,
    canvas = document.createElement('canvas');
  canvas.width = canvas.height = s;
  const g = canvas.getContext('2d');
  g.strokeStyle = 'rgba(17,21,29,0.75)';
  g.lineWidth = 1.6;
  g.beginPath();
  g.moveTo(-2, s + 2);
  g.lineTo(s + 2, -2);
  g.moveTo(-2, 2);
  g.lineTo(2, -2);
  g.moveTo(s - 2, s + 2);
  g.lineTo(s + 2, s - 2);
  g.stroke();
  return g.getImageData(0, 0, s, s);
}
const hatchOn = () =>
  VIEW === 'price' && DS === 'zip' && measure === 'rent' && document.getElementById('tCensus').checked;
function applyHatch() {
  for (const id of LAYERS)
    map.getLayer(id + '-hatch') && map.setLayoutProperty(id + '-hatch', 'visibility', hatchOn() ? 'visible' : 'none');
}

// Census-rent stripes show only on areas whose feature state c is set (see paintClasses)
const hatchOpacity = () => ['case', ['boolean', ['feature-state', 'c'], false], Math.min(1, colorOpacity() + 0.1), 0];

// the four layers for the current area set
function addAreaLayers() {
  const source = DS,
    id = DS,
    shown = (on) => ({ visibility: on ? 'visible' : 'none' });
  map.addSource(source, {
    type: 'vector',
    tiles: ['vt://' + DS + '/{z}/{x}/{y}'],
    minzoom: 2,
    maxzoom: VT_META[DS].maxzoom,
  });
  const common = { source, 'source-layer': 'a' };
  map.addLayer(
    {
      ...common,
      id: id + '-fill',
      type: 'fill',
      layout: shown(VIEW !== 'race'),
      paint: { 'fill-color': fillColor(), 'fill-opacity': fillOpacity() },
    },
    'base-over'
  );
  map.addLayer(
    {
      ...common,
      id: id + '-hatch',
      type: 'fill',
      layout: shown(hatchOn()),
      paint: { 'fill-pattern': 'hatch', 'fill-opacity': hatchOpacity() },
    },
    'base-over'
  );
  map.addLayer(
    {
      ...common,
      id: id + '-line',
      type: 'line',
      layout: shown(VIEW !== 'race' && bordersOn()),
      paint: {
        'line-color': '#11151d',
        'line-opacity': lineOpacity(),
        'line-width': ['interpolate', ['linear'], ['zoom'], 4, 0.05, 8, 0.4, 12, 0.9],
      },
    },
    'states-line'
  );
  map.addLayer({
    ...common,
    id: id + '-hover',
    type: 'line',
    paint: {
      'line-color': DARK ? '#ffffff' : '#1b1f27',
      'line-width': 2.5,
      'line-opacity': ['case', ['boolean', ['feature-state', 'h'], false], 1, 0],
    },
  });
  LAYERS.push(id);
}

// set a feature state on one area of the current set (id: its number, see areaNum)
const setAreaState = (id, state) => map.setFeatureState({ source: DS, sourceLayer: 'a', id }, state);

/*
  setDataset: switch the map to another set of areas ('bg', 'tract', 'zip' or 'crime').
  Removes the current areas' layers, loads the new set's numbers if needed, and redraws.
  interim = true leaves the area buttons as they are (used when opening on tracts before block groups arrive,
  and when the Crime view swaps in police areas).
*/
async function setDataset(ds, interim) {
  if (ds === DS) return;
  // an area button pressed while the Crime view is up: remember it for when the view changes
  if (ds !== 'crime' && DS === 'crime' && VIEW === 'crime') return;

  if (!interim) {
    AREAS = ds;
    syncAreaButtons();
  }
  const loading = document.getElementById('loading');
  const names = { zip: 'ZIP codes', tract: 'Census tracts', crime: 'police areas', bg: 'block groups' };
  loading.textContent = 'Loading ' + names[ds] + '…';
  loading.hidden = homesPicked(); // home dots don't wait for the areas

  if (!DSDATA[ds]) await loadDataset(ds);

  // take the old areas off the map
  hoverZ = 0;
  for (const id of LAYERS)
    for (const l of ['-fill', '-hatch', '-line', '-hover']) if (map.getLayer(id + l)) map.removeLayer(id + l);
  if (DS && map.getSource(DS)) map.removeSource(DS);
  LAYERS.length = 0;
  K.clear();
  BYZ.clear();

  // put the new ones on
  DS = ds;
  ALL = DSDATA[ds];
  for (const f of ALL.features) BYZ.set((f._n = areaNum(f.properties.z)), f.properties);
  addAreaLayers();
  document.getElementById('censusRow').hidden = ds !== 'zip';
  initPanel();
  applyMeasure();
  map.once('idle', () => (loading.hidden = true));
}

// fetch an area set's numbers and its metadata
async function loadDataset(ds) {
  await loadTileMeta();
  if (ds === 'bg') {
    // block groups are shown as tracts when zoomed out, so they need the tract data too
    if (!DSDATA.tract) await loadDataset('tract');
    const [pts, meta] = await (GPRE || Promise.all([gunzipJSON(DATASETS.bg.pts), fetchJSON(DATASETS.bg.meta)]));
    GPRE = null; // let the raw rows go
    // tract records first (lv 't', drawn when zoomed out), then block groups (lv 'g')
    if (!DSDATA.bg) DSDATA.bg = { features: DSDATA.tract.features.concat(unpackPts('bg', pts, 'g').features) };
    GMETA = meta;
    return;
  }
  const D = DATASETS[ds];
  const [pts, meta] = await Promise.all([DSDATA[ds] ? null : gunzipJSON(D.pts), D.meta ? fetchJSON(D.meta) : null]);
  DSDATA[ds] = DSDATA[ds] || unpackPts(ds, pts);
  if (ds === 'crime') CMETA = meta;
  if (ds === 'tract') TMETA = meta;
}
