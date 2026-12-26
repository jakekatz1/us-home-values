/*
  detail.js: the "Faster / More detailed" slider in Map settings, remembered in this browser.

  The middle position is what suits most devices. To the left the picture is less sharp, single homes appear at a closer
  zoom, and only some of their dots are drawn until you are close. To the right it is the opposite. The numbers in the menu
  still count every home, whatever the slider says.

    sharp   the most screen pixels drawn per point (phones have 3; drawing them all takes over twice the work of 2)
    later   how many zoom levels later (or earlier) each finer set of dots appears
    every   draw one home in this many while zoomed out further than THIN_UNTIL
*/

const DETAILS = {
  1: { sharp: 1, later: 0.8, every: 3, note: 'Fastest: softer picture, a third of the dots until you zoom in' },
  2: { sharp: 1.5, later: 0.4, every: 2, note: 'Faster: slightly softer picture, half the dots until you zoom in' },
  3: { sharp: PHONE ? 2 : Infinity, later: 0, every: 1, note: 'Balanced' },
  4: { sharp: PHONE ? 2.5 : Infinity, later: -0.4, every: 1, note: 'More detailed: every home appears sooner' },
  5: { sharp: Infinity, later: -0.8, every: 1, note: 'Most detailed: sharpest picture, every home appears soonest. May be slow' },
};
const THIN_UNTIL = 13.5; // from this zoom every home is drawn: the dots no longer overlap

let DETAIL = 3;
try {
  DETAIL = DETAILS[localStorage.getItem('usmap-detail')] ? +localStorage.getItem('usmap-detail') : 3;
} catch (e) {}

// undefined: as sharp as the screen
const sharpness = () => (DETAILS[DETAIL].sharp < devicePixelRatio ? DETAILS[DETAIL].sharp : undefined);
const later = () => DETAILS[DETAIL].later;
const drawEvery = () => (map.getZoom() < THIN_UNTIL ? DETAILS[DETAIL].every : 1);

function syncDetail() {
  document.getElementById('detail').value = DETAIL;
  document.getElementById('detail').setAttribute('aria-valuetext', DETAILS[DETAIL].note);
  document.getElementById('detailNote').textContent = DETAILS[DETAIL].note;
}

function setDetail(level) {
  if (level === DETAIL) return;
  DETAIL = level;
  try {
    localStorage.setItem('usmap-detail', level);
  } catch (e) {}
  syncDetail();
  map.setPixelRatio(sharpness());
  if (!ALL) return; // still opening: the first load picks it up
  showBuildings();
  setHeader();
  applyMeasure();
}
