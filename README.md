# US home values, down to the building

**[Open the live map](https://jakekatz1.github.io/us-home-values/)** (works on phones)

An interactive map of what homes are worth across the United States: about 96 million homes as dots when zoomed out, and
an estimate for each of 3.6 million homes in the Bay Area and Los Angeles County up close. It also maps rent, income, race,
commuting, crime and building age.

![Home values around Los Angeles, from violet (lower) to crimson (higher)](docs/los-angeles.jpg)

## How good are the estimates?

Zillow doesn't release individual home estimates in bulk, so this map makes its own from public records.

| Check, on homes the model hadn't seen | Typical miss |
|---|---|
| Actual sales, LA County houses | 8% |
| Actual sales, LA County condos | 6% |
| Actual sales, Bay Area counties with sale records | 7–12% |
| 159 individual Zestimates | 10% (78% were within 20%) |

**The idea that made it work:** California resets a home's assessed value to its price when it sells, then caps increases at
2% a year. Undoing those increases on public assessor rolls recovers the sale price, usually to a round number. That gave
about 330,000 real sales to train on.

**Where it's weak:** remodels and views aren't in the records. Santa Clara, San Mateo and Marin counties publish no assessed
values, and Alameda no home sizes, so estimates there are rougher. In parts of San Francisco with large Victorians, single
homes can be far off: on 9 test homes around Alamo Square the typical miss was 46%.

**Outside those counties** dots are not estimates of particular homes. Each one is drawn from its neighborhood's own mix of
home values (Census), adjusted to Zillow's current figures for the ZIP code.

## How it works

1. **Collect:** assessor records from 10 California counties, building outlines, Census survey tables and Zillow's indexes.
2. **Estimate:** gradient-boosted trees (LightGBM) on size, age, lot, bedrooms and location, then each ZIP code is matched to
   Zillow's published low, middle and high values.
3. **Tile:** shapes and dots are packed into small binary files, so a browser downloads only what's on screen.
4. **Draw:** MapLibre GL, plus small custom WebGL layers that handle around a million dots at once.

It's a static site: plain JavaScript, no framework, no server and no build step.

## Who did what

I chose the questions, directed the design and checked the results, including collecting Zestimates to test the model against.
The code was written with Claude, an AI assistant.

## Run it

```
git clone https://github.com/jakekatz1/us-home-values
cd us-home-values && python3 -m http.server
```

Then open http://localhost:8000. The download is large (about 1 GB of map data).

<details>
<summary>Finding your way around the code</summary>

| File | What it does |
|---|---|
| `js/main.js` | **Start here.** Connects buttons and map events to everything else |
| `js/homes.js` | Home dots, zoomed out: sampling, price scales and the WebGL dot layer |
| `js/buildings.js` | Single buildings, zoomed in: estimated value and year built |
| `js/tiles.js` | Reads map tiles out of bundled files |
| `js/map.js`, `js/colors.js`, `js/range.js` | The colored areas, the color scales and the highlight slider |
| `js/panel.js`, `js/tooltip.js`, `js/search.js` | The menu, the box on hover or tap, and search |
| `js/race.js` | The race dot map, one dot per person up close |
| `js/basemap-street.js`, `js/display.js`, `js/labels.js` | The street map, place names and display settings |
| `js/config.js`, `js/state.js`, `js/data.js` | Settings, what's showing now, and loading data |
| `v/`, `hb/`, `bl/`, `d/`, `g/`, `t/`, `c/`, `b/` | Map data. The `.wasm` files are gzipped data, not WebAssembly |

The Python scripts that collect the data and train the model are not in this repository yet.

</details>

## Sources

Zillow Research (ZHVI, ZORI) · US Census Bureau (American Community Survey 2020–2024, 2020 Census) · FBI Crime Data Explorer
(2025) · county assessors in California and Texas · New York City, Chicago, Philadelphia, Washington DC, Maricopa County,
Miami-Dade County and TxGIO building or property records · USA Structures (FEMA, Oak Ridge National Laboratory) · OpenFreeMap
and OpenMapTiles, data © OpenStreetMap contributors. Details are under "About the data" on the map.

Not affiliated with Zillow. Estimates are not appraisals.
