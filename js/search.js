/*
  search.js: "Go to an address, city or ZIP code".
    a 5-digit ZIP     zooms to its area
    a listed city     from the list the page carries
    anything else     an address or a place name, looked up only when Go is pressed: first with Photon (OpenStreetMap's
                      addresses, preferring matches near the map's center), then with the Census Bureau's geocoder, which
                      knows every street range but places a house by its number along the street, so roughly
*/

let searchPin = null; // the marker on the last address found
let searchTurn = 0; // goes up with every search, so a slow answer to an old one is dropped

const searchSay = (text) => (document.getElementById('msg').textContent = text);

async function onSearch(ev) {
  ev.preventDefault();
  const input = document.getElementById('q'),
    q = input.value.trim();
  searchSay('');
  if (!q || !ZIPALL) return;
  const turn = ++searchTurn;
  dropSearchPin();

  const wide = innerWidth > 720; // on phones the panel is at the bottom, so leave room there instead
  const duration = matchMedia('(prefers-reduced-motion: reduce)').matches ? 0 : 1200;
  const padding = { left: wide ? 400 : 40, right: 40, top: 40, bottom: wide ? 40 : innerHeight * 0.48 };

  if (/^\d{5}$/.test(q)) {
    const f = ZIPALL.features.find((f) => f.properties.z === q);
    if (!f) searchSay(`No ZIP code area ${q} (PO-box-only ZIPs have none).`);
    else
      map.fitBounds(
        [
          [f._bb[0], f._bb[1]],
          [f._bb[2], f._bb[3]],
        ],
        { padding, maxZoom: 12, duration }
      );
    return;
  }

  // "Denver, CO" or just "Denver"; each city: [name, lon, lat, size rank, state]
  const lc = q.toLowerCase();
  const c =
    META.cities.find((c) => (c[0] + ', ' + c[4]).toLowerCase() === lc) ||
    (!lc.includes(',') && META.cities.find((c) => c[0].toLowerCase() === lc));
  if (c) {
    map.flyTo({ center: [c[1], c[2]], zoom: c[3] < 50 ? 9.5 : 10.5, duration });
    return;
  }

  input.blur(); // puts a phone's keyboard away
  searchSay('Searching…');
  const number = (q.match(/^\d+[a-z]?(?=\s)/i) || [''])[0]; // a street address starts with a house number
  const hit = (await askPhoton(q, number)) || (number && (await askCensus(q))) || null;
  if (turn !== searchTurn) return;
  if (!hit) {
    searchSay(number ? 'Address not found. Try adding the city and state.' : 'Not found. Try adding the city and state.');
    return;
  }
  searchSay(hit.label + (hit.rough ? ' (approximate: tap the homes nearby)' : ''));

  // center it in the part of the map the menu doesn't cover
  const menu = document.querySelector('.panel').getBoundingClientRect(),
    covered = menu.height && menu.top < innerHeight;
  const offset = !covered ? [0, 0] : wide ? [menu.right / 2, 0] : [0, -(innerHeight - menu.top) / 2];
  map.flyTo({ center: hit.at, zoom: hit.address ? 16.5 : 14, offset, duration });
  if (!hit.address) return;

  searchPin = new maplibregl.Marker({ color: '#d9622b', scale: 0.8 }).setLngLat(hit.at).addTo(map);
  searchPin.getElement().addEventListener('click', dropSearchPin); // tap the pin to remove it
  if (hit.rough) return; // it could be the building next door
  // once the homes there are drawn, show what is known about this one
  map.once('moveend', () => {
    let tries = 0;
    const show = () => {
      if (turn !== searchTurn || !searchPin || map.isMoving() || map.getZoom() < 15) return;
      const at = map.project(hit.at),
        html = buildingTip(at);
      if (html) showTip(html, at);
      else if (++tries < 12) setTimeout(show, 500);
    };
    setTimeout(show, 600);
  });
}

function dropSearchPin() {
  if (searchPin) searchPin.remove();
  searchPin = null;
  tip.style.display = 'none';
}

// { at: [lon, lat], label, address } or null
async function askPhoton(q, number) {
  const c = map.getCenter(),
    near = map.getZoom() > 6 ? { lat: c.lat.toFixed(2), lon: c.lng.toFixed(2) } : {}; // prefer places near the view
  try {
    const r = await fetchWithin(
      'https://photon.komoot.io/api/?' + new URLSearchParams({ q, limit: 8, lang: 'en', bbox: '-179,17,-65,72', ...near }),
      6000
    );
    const found = (await r.json()).features.filter((f) => f.properties.countrycode === 'US');
    const f = number
      ? found.find((f) => (f.properties.housenumber || '').toLowerCase() === number.toLowerCase())
      : found[0];
    if (!f) return null;
    const p = f.properties,
      street = p.street ? (p.housenumber ? p.housenumber + ' ' : '') + p.street : '';
    const label = [...new Set([street || p.name, p.city || p.county, p.state])].filter(Boolean).join(', ');
    return { at: f.geometry.coordinates, label, address: !!p.housenumber };
  } catch (e) {
    return null;
  }
}

function fetchWithin(url, ms) {
  const stop = new AbortController();
  setTimeout(() => stop.abort(), ms);
  return fetch(url, { signal: stop.signal });
}

// the Census Bureau's service doesn't answer fetch() from other sites, only this older script-tag way
function askCensus(q) {
  return new Promise((done) => {
    const name = 'censusAnswer' + searchTurn,
      script = document.createElement('script');
    const finish = (hit) => {
      clearTimeout(timer);
      script.remove();
      window[name] = () => {}; // a late answer goes nowhere
      done(hit);
    };
    const timer = setTimeout(() => finish(null), 9000);
    window[name] = (r) => {
      const m = r && r.result && r.result.addressMatches && r.result.addressMatches[0];
      finish(
        m
          ? {
              at: [m.coordinates.x, m.coordinates.y],
              label: m.matchedAddress.toLowerCase().replace(/\b[a-z]/g, (l) => l.toUpperCase()).replace(/, ([A-Z][a-z]), /, (s) => s.toUpperCase()),
              address: true,
              rough: true,
            }
          : null
      );
    };
    script.onerror = () => finish(null);
    script.src =
      'https://geocoding.geo.census.gov/geocoder/locations/onelineaddress?' +
      new URLSearchParams({ address: q, benchmark: 'Public_AR_Current', format: 'jsonp', callback: name });
    document.head.append(script);
  });
}
