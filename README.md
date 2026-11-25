Ranks home listings from an MLS export two ways, as the best deal to buy and live in and as the best location and return to buy and rent out, using only the Python standard library plus public data and one Google Maps key.

# housing-analysis

## What it does

You point it at your own listings export and it ranks every listing for two different houses you might be buying:

- House A, buy to live: the best deal. Money is the 10-year cost per square foot (price plus ten years of HOA and upkeep), or a days-on-market deal score, optionally blended with a 12-month sold-comp check.
- House B, buy to rent: location and return. Money is the cap rate from estimated rent, tax, insurance, HOA, vacancy, maintenance and management.

Both houses then add rush-hour drive time to the nearest interstate ramp (less a noise penalty near the road), an errands score (restaurants, groceries, shopping centers), and a looks score from build year, with optional garage and detached-house-and-yard points. The weights differ per house. Every factor, formula and the reason for each is in [METHOD.md](METHOD.md).

A scenario runner re-ranks everything with comps on and off, HOA in and out, and one factor switched off at a time, for one subject listing you care about, and writes a report of where that listing lands, with its comps and score worked out.

The region-specific sources (the City of Franklin parcel layer URL, the Williamson Source property-transfer API, the Franklin anchor places, the I-65 highway reference, the Franklin map box and the TN state code) are the Williamson County, TN example. They are module constants and environment variables in `src/config.py` (with the sold-price source also in `src/fetch_sold_comps.py`). To use another area, swap the bounding box (`BBOX`, `SANITY_BOX`), the highway (`HIGHWAY_REF`), the anchor places (`ANCHORS_JSON`), the parcel layer (`PARCEL_URL`, `PARCEL_ZIPS`, `DETACHED_CODES`, `ATTACHED_CODES`, and the field names inside `parcel_lookup.py` and `build_comp_values.py`), and the sold-price feed (`TRANSFER_API` and the parser in `fetch_sold_comps.py`). Output files and columns that say `i65` mean whatever highway `HIGHWAY_REF` names.

## What you supply

A listings export CSV saved as `data/listings.csv` (or another name in `data/`, set with `LISTINGS_FILE`). The columns the code reads, from `score_listings.py` and `geocode_listings.py`:

| Column                             | Needed for                                                                                           |
| ---------------------------------- | ---------------------------------------------------------------------------------------------------- |
| `MlsNumber`                        | required; the listing id everywhere, must be unique                                                  |
| `ListDate`                         | required; days on market. Default format `%m/%d/%Y`, change with `LIST_DATE_FORMAT`                  |
| `Address`, `City`, `ZipCode`       | required by `geocode_listings.py`; zip also keys rent and comps                                      |
| `ListPrice`                        | price; a listing without one is not scored                                                           |
| `SqFtTotal`                        | price per sq ft, rent size adjustment, 10-year cost per sq ft                                        |
| `Subdivision`                      | the community; peers, comps and the rent and tax tables key on it                                    |
| `ListingStatus`                    | `Active` rows appear in the printed top lists                                                        |
| `AssociationFee`                   | monthly HOA; blank is taken as 0 and flagged                                                         |
| `YearBuilt`                        | the looks score                                                                                      |
| `TotalBedrooms`                    | same-bedroom peers, rent lookup                                                                      |
| `TotalFullBaths`, `TotalHalfBaths` | carried through to the output                                                                        |
| `GarageSpaces`                     | garage points and the condo-or-townhome insurance choice                                             |
| `RentalPolicies`                   | rental allowed or not; the text in `RENTAL_ALLOWED_TEXT` (default `Long-Term Allowed`) marks allowed |
| `ListDate`, `ListPrice`            | also drive the deal score                                                                            |

Another MLS names these columns differently; rename the headers in your export, or edit the keys in `score_listings.py` (`load()`) and `geocode_listings.py` (`read_listings()`). `examples/listings.example.csv` is a fictional file with the exact headers.

Plus, in `data/`:

- `research_inputs.json`: loan rates, down payments, tax and insurance assumptions, vacancy, maintenance, management, and the rent and tax-rate tables. Start from `examples/research_inputs.example.json`; every value there is a placeholder. Phase 2 stops and names any missing value.
- `communities.json` (optional): `[["text in Subdivision", "community name"], ...]`, first match wins; use it to merge subdivision phases into one community. See `examples/communities.example.json`.
- `price_updates.json` (optional): `{"<mls>": new_price}` for price cuts after the export; a cut adds 2 to the deal score.
- `subject.json` (optional): the one listing you want to track through the scenarios, see `examples/subject.example.json`. Fields: `mls`, `address`, `city`, `state`, `zip`, `community`, `price` (as listed), `price_no_extras` (price without any furnishings or extras that convey), `hoa`, `year`, `looks_year`, `beds`, `baths`, `garage`, `sqft`, `rent`, `tax`, `insurance`, `list_date`, and optionally `noise_override`. Required: `mls`, `address`, `community`, `zip`, `price`, `sqft`, `rent`, `tax`.
- `condition.csv` (optional, for `COND=1`): columns `mls,condition,build_year,source,note`.

A Google Maps Platform key with the Places API (New) and Routes API enabled, in the environment variable `GOOGLE_MAPS_API_KEY`. Copy `.env.example` to `.env` and fill it in, or export it. The key is read from the environment only and is never written to a file or printed. Drive times are the only paid part: one Routes request per listing per time slot, cached in `data/routes_cache.json`.

## Setup

1. Python 3.9 or newer. There are no third-party packages (`requirements.txt` says so).
2. `cp .env.example .env` and set `GOOGLE_MAPS_API_KEY`.
3. Make `data/` and put the files above in it. `DATA_DIR` changes the folder (default `./data`, git-ignored). Run every command from the repo root.

## Run order

```text
python src/score_listings.py --phase baseline   # deal score; no research inputs needed
python src/score_listings.py --phase full       # rent, NOI, cap rate, PITI; needs research_inputs.json
python src/geocode_listings.py                  # US Census geocoder -> listing_coords.csv
python src/fetch_pois.py                        # OSM ramps, restaurants, groceries, shops -> raw/
python src/add_listing.py --coords-only         # only with a subject listing: its coordinates and scored row
python src/parcel_lookup.py                     # parcel land use and acreage -> parcel_info.csv, house_type.csv
python src/fetch_sold_comps.py                  # optional, slow (15 s per request): 12 months of sold prices
python src/build_comp_values.py                 # optional: comp_values.csv for COMPS=1
python src/rerank_preferences.py                # ranks both houses -> preference_rank_A.csv, preference_rank_B.csv
python src/add_listing.py                       # with a subject: re-rank with it included
python src/run_scenarios.py                     # with a subject: the full scenario report
```

Skip the subject steps and the comps steps if you do not need them; `rerank_preferences.py` runs on `scored_full.csv` alone. Settings are environment variables set per run, for example `A_MONEY=tenyr ERRANDS=1 GARAGE_W=8 YARD_W=10 YARD_W_B=10 HOUSE_NOISE_B=0 COMPS=1 python src/rerank_preferences.py`. Every switch, its default and its meaning is documented in the comments at the top of `src/rerank_preferences.py` and described in METHOD.md. Redirect long output to a file (`> run.txt 2>&1`) and read the file.

`house_type.csv` is written by `parcel_lookup.py` only if absent. It lists the detached houses and lot acres; check it by hand, because a wrong parcel match changes the yard points and the 10-year upkeep.

Drive times are for the coming Tuesday at 8:00 and 17:00 local time (`LOCAL_UTC_OFFSET_HOURS`, `AM_HOUR`, `PM_HOUR`), requested once per listing and cached. Delete `data/routes_cache.json` to refetch.

## Scenario matrix

`run_scenarios.py` calls `add_listing.py` once per scenario and writes `data/scenario_report.md`. It shows the price each column is judged against, the subject's rank and score in each house, the leaders, and at the end a comps and calculations section: the subject's comp sales and comp value, its score worked factor by factor, and the comp sales behind every top-list listing (read from `data/comp_sales.csv`, which `build_comp_values.py` writes). Comps are on or off for both houses together, never one house only. `SKIP_RUNS=1` rebuilds the report from the existing outputs without re-running the scenarios.

- Grid, 8 runs: comps off or on, times HOA in or out, times price without extras or as listed (`price_no_extras` and `price` in the subject file; `PRICE_NO_EXTRAS`, `PRICE_LISTED` and `SUBJECT_MLS` override them).
- One-factor checks, from HOA in and without extras, each with comps off and on: no garage points, no yard points, dining and drive times instead of errands, House B highway noise on, and, when the subject file has `noise_override`, the computed noise instead of the on-site value. 8 or 10 runs.
- Top lists for each grid case, 10 rows each (`TOP`), and the leader in each case.

Each run's ranking CSVs are kept as `preference_rank_{A,B}_s_<id>.csv` and its log in `data/scenario_logs/`.

## Known limits of public sold-comp data

- The public transfer records carry price, subdivision, address, city and zip only. There is no sold square footage, bedroom count or year built, so a comp cannot be matched on size. The size adjustment uses the listing's size against the median size of active listings in the same community and type, which is a proxy, and a small house in a neighborhood of large houses looks cheap.
- Attached units (condos and townhomes) are compared with each other when there are too few of one type, and the comp pool can include smaller units than the listing, which makes it look expensive.
- Property type for a sale comes from a parcel layer by address; outside the layer's area the type is unknown and matches any listing type.
- Completeness of the weekly transfer lists is unverified, and non-arm's-length transfers are only filtered by a minimum price.
- A closed-sales export from an MLS (with size, year, lot and days on market) would replace this and is better wherever you can get one.

The full comps method is in METHOD.md.

## Layout

```text
src/        the scripts and config.py (all settings and region defaults)
examples/   fictional listings, subject, research inputs and communities files
skills/     house-search/SKILL.md, the agent workflow for running and extending the ranking
METHOD.md   every factor, formula, weight and reason
PREFERENCE_RESEARCH.md   the public research behind the base weights
```

## License

MIT, see [LICENSE](LICENSE).
