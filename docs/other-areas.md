# Using another area

The region-specific settings to swap to run housing-analysis outside Williamson County, Tennessee.

## Using another area

The region-specific sources are the Williamson County, TN example. They are module constants and environment variables in `src/config.py` (with the sold-price parser in `src/fetch_sold_comps.py`). To use another area, swap:

- the map: `BBOX` (the Overpass box) and `SANITY_BOX` (geocoder results outside it are rejected), and `STATE`;
- the highway: `HIGHWAY_REF`, the OSM ref of the interstate. Output files and columns that say `i65` mean whatever highway it names;
- the anchor places for the non-errands mode: `ANCHORS_JSON`;
- shopping: `SHOPPING_NAME_REGEX` for centers mapped only by name, `NOT_SHOPPING` for mapped places that are not shopping, and `BIGBOX_NAMES` for the store name prefixes `SHOP_BIGBOX` counts (default `Target;Walmart Supercenter;Costco`; the store set fetched is in `fetch_pois.py`);
- the parcel layer: `PARCEL_URL`, `PARCEL_ZIPS`, `DETACHED_CODES`, `ATTACHED_CODES`, and the field names inside `parcel_lookup.py` and `build_comp_values.py`;
- the sold-price feed: `TRANSFER_API` and the parser in `fetch_sold_comps.py`;
- the schools: `SCHOOL_ZONES`, `SCHOOL_ZONE_FIELD`, `SCHOOL_RATINGS_URL`, `SCHOOL_DISTRICTS`, `SCHOOL_DISTRICT_ZONES` (see "Schools").

Then run the whole run order again, starting at `fetch_pois.py`, since every cached map file is for the old box.
