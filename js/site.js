/*
  site.js: the map lives on two sites that look and work as one, so each stays under GitHub's 1 GB limit.
    us-home-values     Prices (home values and rent)
    us-neighborhoods   Income, Race, Commute, Crime and Age, plus the area shapes and numbers both sites use

  Both run the same code; this file is the only difference. A tab that belongs to the other site opens it at the same
  spot. Both are on the same web address (jakekatz1.github.io), so they can read each other's data files.
*/

const SITE = {
  views: ['price'], // the tabs shown here
  other: '../us-neighborhoods/',
  // data files kept on the other site, by the start of their path
  elsewhere: /^(v\/(bg|tract|zip|crime|fp)\/|g\/|t\/|c\/|d\/|bl\/|pts\.wasm)/,
};

const dataPath = (url) => (SITE.elsewhere.test(url) ? SITE.other + url : url);

// where the page opens: ?view=race#zoom/latitude/longitude, as the other site's links give it
const START = {
  view: new URLSearchParams(location.search).get('view') || SITE.views[0],
  at: (location.hash.match(/^#([\d.]+)\/(-?[\d.]+)\/(-?[\d.]+)$/) || []).slice(1).map(Number),
};
if (!SITE.views.includes(START.view)) START.view = SITE.views[0];

// open the other site with this tab, at the same spot
function openOtherSite(view) {
  const c = map.getCenter();
  location.href = `${SITE.other}?view=${view}#${map.getZoom().toFixed(2)}/${c.lat.toFixed(5)}/${c.lng.toFixed(5)}`;
}
