# US home values, down to the building

**[Open the live map](https://jakekatz1.github.io/us-home-values/)** (works on phones)

An interactive map of what homes are worth across the United States, with a separate estimate for each of 21 million homes
in and around 17 cities, plus 1.7 million rental apartments in California and Boston. It also maps rent; income, race, commuting, crime and
building age are on its sister site, [us-neighborhoods](https://github.com/jakekatz1/us-neighborhoods).

![Home values around Los Angeles, from violet (lower) to crimson (higher)](docs/los-angeles.jpg)

## How good are the estimates?

Zillow doesn't release individual home estimates in bulk, so this map makes its own from public records. By default it shows
only places where the estimates passed a test on real sales.

| Tested on hidden sales | Typical miss |
|---|---|
| Los Angeles County: houses, condos | 8%, 6% |
| Bay Area counties with sale records | 7–12% |
| Fairfax County | 5% |
| Orlando | 7% |
| Maryland (Baltimore and the Washington suburbs) | 7% |
| San Diego | 8% |
| Orange County | 8% |
| Minneapolis–St. Paul | 8% |
| Seattle (King County) | 8% |
| Phoenix | 8% |
| Boston | 8% |
| Washington | 8% |
| Portland | 9% |
| Miami | 9% |
| Denver | 9% |
| Tampa | 9% |
| Northern and central New Jersey | 10% |
| Jacksonville | 10% |
| New York City | 10% |
| Chicago (Cook County) | 11% |
| Rental apartments as condos, tested on condos in unseen buildings: Los Angeles, San Diego, San Francisco, Boston | 8%, 8%, 10%, 11% |
| Rental buildings, landlord's price per apartment: the same four | 13%, 14%, 16%, 18% |

"Typical miss" means half the estimates were closer than this. Philadelphia missed by 16%, so it is off by default. A setting,
"Estimate more spots, less accurately", adds it and fills in the rest of the country with dots that show each neighborhood's
mix of values, not single homes.

**Keeping the test honest.** Some counties change a home's official value to match its price once it sells. Testing on those
sales would make the model look better than it is (in Maryland, official values were about 3% from sale prices before the
valuation date and 7–9% after). So only sales made after the valuation date count, and the most recent quarter of them was
hidden completely. Los Angeles and the Bay Area used randomly hidden sales, an easier test by about one point.

**A trick for California** ([40-line example](model/example_sale_price.py))**.** The state resets a home's assessed value to its price when it sells, then caps increases at 2% a
year. Undoing those increases recovers the sale price, usually to a round number.

**Where it's weak:** remodels and views often aren't in the records. Santa Clara, San Mateo and Marin counties publish no
assessed values, and Alameda no home sizes. Orange County's and New Jersey's home sizes are missing too; building outlines
stand in for Orange County's houses. Around San Francisco's Alamo Square, 9 test homes had a typical miss of 46%. Texas
doesn't make sale prices public, so homes there can't be tested this way.

## How it works

1. **Collect:** property and sale records from about 75 counties, building outlines, Census tables and Zillow's indexes.
2. **Estimate:** gradient-boosted trees (LightGBM) on size, age, lot and location, then a second step that adds nearby sales,
   the county's valuation and the home's earlier sale.
3. **Tile:** shapes and dots are packed into small binary files, so a browser downloads only what's on screen.
4. **Draw:** MapLibre GL, plus small custom WebGL layers that handle around a million dots at once.

It's a static site: plain JavaScript, no framework, no server and no build step.

## Who did what

I chose the questions, directed the design and checked the results, including collecting Zestimates to test the model against.
The code was written with Claude, an AI assistant.

## Run it

```
git clone https://github.com/jakekatz1/us-home-values
git clone https://github.com/jakekatz1/us-neighborhoods
python3 -m http.server
```

Then open http://localhost:8000/us-home-values/. The two sites share data files, so keep the folders side by side.

<details>
<summary>Finding your way around the code</summary>

| File | What it does |
|---|---|
| `js/main.js` | **Start here.** Connects buttons and map events to everything else |
| `js/site.js` | Which tabs and data live on this site, and links to the other one |
| `js/homes.js` | Home dots, zoomed out: samples, the “more spots” setting, price scales and the WebGL dot layer |
| `js/buildings.js` | Single buildings, zoomed in: estimated value and year built |
| `js/shapes.js` | Up close, matches each home to its building's outline on the street map |
| `js/tiles.js` | Reads map tiles out of bundled files |
| `js/map.js`, `js/colors.js`, `js/range.js` | The colored areas, the color scales and the highlight slider |
| `js/panel.js`, `js/tooltip.js`, `js/search.js` | The menu, the box on hover or tap, and search |
| `js/race.js` | The race dot map, one dot per person up close |
| `js/basemap-street.js`, `js/display.js`, `js/labels.js` | The street map, place names and display settings |
| `js/config.js`, `js/state.js`, `js/data.js` | Settings, what's showing now, and loading data |
| `v/`, `hb/`, `b/` | Map data. The `.wasm` files are gzipped data, not WebAssembly |

The Python scripts that collect the data and train the model are in [`model/`](model).

</details>

## Sources

Zillow Research (ZHVI, ZORI) · US Census Bureau (American Community Survey 2020–2024, 2020 Census) · FBI Crime Data Explorer
(2025) · property records from counties, cities and state agencies in Arizona, California, Colorado, Florida, Illinois,
Maryland, Massachusetts, Minnesota, New Jersey, New York, Oregon, Pennsylvania, Texas, Virginia, Washington and Washington DC ·
USA Structures (FEMA, Oak Ridge National Laboratory) · OpenFreeMap
and OpenMapTiles, data © OpenStreetMap contributors. Details are under "About the data" on the map.

Not affiliated with Zillow. Estimates are not appraisals.
