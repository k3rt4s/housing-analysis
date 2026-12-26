# Inputs, setup and run order

The listings columns and data files housing-analysis reads, how to set it up and the order the scripts run.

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
- `unit_type.csv` (optional, for the flat deduction): columns `mls,unit_type,source`, where `unit_type` is `flat`, `townhouse` or `detached`, taken from the MLS property subtype. When it exists, `run_scenarios.py` takes 10 points off each flat (`CONDO_PEN`). Parcel layers cannot tell a flat from a condo-regime townhouse, so do not fill this from them; see METHOD.md.
- `condition.csv` (optional, for `COND=1`): columns `mls,condition,build_year,source,note`, rated from public remarks or listing photos with the rubric in METHOD.md.
- `school_zone_overrides.csv` (optional): zoned schools for listings outside the zone layers; see "Schools" below.
- `raw/school_ratings.xlsx` or `.csv` (optional, for `SCHOOLS=1`): the state's school ratings file, downloaded by you; see "Schools" below.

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
python src/fetch_pois.py                        # OSM ramps, restaurants, groceries and big-box stores, shops -> raw/
python src/fetch_onramps.py                     # OSM on-ramp starts -> raw/i65_onramps.json for RAMP_DEST=onramp
python src/add_listing.py --coords-only         # only with a subject listing: its coordinates and scored row
python src/parcel_lookup.py                     # parcel land use and acreage -> parcel_info.csv, house_type.csv
python src/fetch_sold_comps.py                  # optional, slow (15 s per request): 12 months of sold prices
python src/build_comp_values.py                 # optional: comp_values.csv and comp_sales.csv for COMPS=1
python src/fetch_schools.py                     # optional: zoned schools and ratings -> school_scores.csv for SCHOOLS=1
python src/rerank_preferences.py                # ranks both houses -> preference_rank_A.csv, preference_rank_B.csv
python src/add_listing.py                       # with a subject: re-rank with it included
python src/run_scenarios.py                     # with a subject: the full scenario report
python src/price_my_home.py                     # selling: recommended list price per sq ft -> seller_price_report.md
```

Skip the subject steps and the comps steps if you do not need them; `rerank_preferences.py` runs on `scored_full.csv` alone. Settings are environment variables set per run. To rank once with the same settings the scenario report uses:

```text
A_MONEY=tenyr ERRANDS=1 GARAGE_W=8 YARD_W=10 YARD_W_B=10 HOUSE_NOISE_B=0 HOA_IN=1 \
  RAMP_DEST=onramp SHOP_BIGBOX=1 CONDO_PEN=10 python src/rerank_preferences.py
```

Leave out `CONDO_PEN=10` if you have no `unit_type.csv`; the run stops when it is set and the file is missing or empty. Add `COMPS=1` after `build_comp_values.py` and `SCHOOLS=1` after `fetch_schools.py`. Redirect long output to a file (`> run.txt 2>&1`) and read the file.

`house_type.csv` is written by `parcel_lookup.py` only if absent. It lists the detached houses and lot acres; check it by hand, because a wrong parcel match changes the yard points and the 10-year upkeep.

Drive times are for the coming Tuesday at 8:00 and 17:00 local time (`LOCAL_UTC_OFFSET_HOURS`, `AM_HOUR`, `PM_HOUR`), requested once per listing and cached. Delete `data/routes_cache.json` to refetch. Traffic times depend on the date, so compare runs made close together.
