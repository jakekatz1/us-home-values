# The home value model

These are the working scripts behind the estimates, as they were run. **Start with
[`example_sale_price.py`](example_sale_price.py)**: it needs no data and shows the main idea in 40 lines.

| Step | Scripts |
|---|---|
| Download public records | `fetch.py`, `get2.py`, `fl2.py`, `fl3.py`, `phl2.py` (owner names and mailing addresses are never requested) |
| One table of homes per county or metro | `prep.py`, `bld.py`, `geo.py` (Bay Area, LA); `prep2.py` (everywhere else) |
| Recover sale prices from assessed values | `sales.py` |
| Train and test: Bay Area and LA | `train.py`, `calib.py`, `cmp.py`, `tune.py`, `final.py` |
| Train and test: other metros | `model2.py`; `STRICT=1 python3 model2.py METRO` runs the test that hides the latest sales |
| Rental buildings: landlord's price, then value as condos | `apt.py`, `aptc.py` |
| New York co-ops | `coop.py` |
| Dots for places without estimates | `natdots.py` |
| Write the map's files | `tile.cpp`, `dots2.py`, `pack.py`, `pack2.py` |

They expect the raw downloads in `raw/` and `raw2/`, Census shapes in `geo/` and Zillow's index files in `zhvi/`, none of
which are included (several gigabytes), so the full run is not one command. The small set of individual Zestimates used as a
check isn't included either. Python 3 with pandas, numpy, scipy, lightgbm, shapely, pyproj and pyshp.
