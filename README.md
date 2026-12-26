# housing-analysis

Ranks home listings from an MLS export two ways, as the best deal to buy and live in and as the best location and return to buy and rent out, and runs the same ranking in reverse to recommend a seller's list price per square foot, using only the Python standard library plus public data and one Google Maps key.

Contents: [plain-English guide](#start-here-a-plain-english-guide), [technical reference](#technical-reference) ([setup](#setup), [run order](#run-order), [settings](#settings-at-a-glance), [scenario matrix](#scenario-matrix), [outputs](#outputs), [seller pricing](#seller-pricing), [known limits](#known-limits), [using another area](#using-another-area), [layout](#layout)).

## Start here: a plain-English guide

This part is for anyone, no programming background needed. The technical reference further down is for whoever sets it up or changes it.

### What it is for

You are looking at a list of homes for sale and trying to decide which ones are worth seeing or offering on. This tool takes the full list your agent or the MLS gives you and ranks every home, so you are comparing all of them on the same terms instead of one at a time.

It ranks the list two ways, because the same home can be a good buy for one purpose and a poor one for another:

- House A, a home to live in: which listings are the best deal. It looks at the price, plus ten years of HOA dues and upkeep, per square foot, and, if you want, how the asking price compares with what similar homes in the same neighborhood actually sold for over the last year.
- House B, a home to rent out: which listings have the best location and return. It estimates the rent, takes off tax, insurance, HOA, vacancy, repairs and management, and compares what is left with the price (the cap rate).

Both rankings also score what people pay for in a location:

- how long it takes to reach the interstate at rush hour (8 AM and 5 PM on a weekday), measured to the spot where the on-ramp leaves the street, with a small penalty for homes right next to the highway because of the noise;
- how close everyday errands are: restaurants, a grocery store, and shopping, where a shopping center or a big-box store such as Target, Walmart Supercenter or Costco counts;
- how new the home is (a stand-in for how it looks until you rate condition yourself);
- points for a garage, and for a detached house with a yard;
- a deduction for a one-level flat in a shared building, if you tell it which listings are flats, because a flat resells harder and lives more like an apartment than a townhouse or a house does;
- optional points for the public schools the home is zoned for (elementary, middle and high), rated from the state's school ratings.

Selling instead of buying? The same tool works in reverse. Add your home to the list and it tells you what to ask per square foot: what homes buyers score the same as yours are asking, what nearby homes sold for over the last year, and where buyers using these criteria would rank your home at each price, so you can see the highest price that still puts it at the top of their list.

Schools are scored both ways on purpose. If children will attend the schools the home is zoned for, the school points matter; if they will not (they go to private school, or attend in another district), they should not move the ranking. The scenario report ranks every case with schools counted and with schools left out, so you can read whichever applies to you.

Every score is out of 100. The weights behind them come from published research on what buyers and renters pay for, listed in [PREFERENCE_RESEARCH.md](PREFERENCE_RESEARCH.md), and every formula is spelled out in [METHOD.md](METHOD.md).

### What you get

- A ranked list for House A and one for House B, every listing with its score and the pieces behind it (drive times, restaurants nearby, distance to groceries and shopping, cap rate, 10-year cost).
- If there is one home you care most about, a "scenario report": where that home ranks with sold comps counted and not counted, with HOA dues counted and not, at the listed price and at a price without any furniture or extras that come with it, with the zoned schools counted and not, and with one factor switched off at a time. It lists the top 10 in each case and ends with the sold comps and the math behind the score, so you can check it by hand.

- For a seller, a pricing report: a recommended list price per square foot, the rank your home earns at that price and at your planned price, and the highest price that still ranks it 1st, 3rd, 5th or 10th with buyers.

The scores are a way to sort and compare, not an appraisal. Rent, upkeep, tax and insurance are estimates you supply, and the tool labels which numbers are estimates.

### What you need

1. A computer running Windows, macOS or Linux.
2. Python, a free program that runs the tool. Version 3.9 or newer. Nothing else needs installing.
3. Your list of homes as a spreadsheet saved in CSV format (most MLS systems, including Realtracs, export one). The column names it expects are in "What you supply" below; you can rename columns in Excel to match.
4. A Google Maps Platform key, for the rush-hour drive times. This is a paid Google service: it needs a Google Cloud account with billing turned on, and Google charges per request, so check Google's current pricing before your first run. The drive times are the only paid part of the tool. The tool asks for each drive time once and remembers it, so a list of 100 homes is about 200 requests the first time (Google bills each home-to-destination pair inside a request, about 1,200 for 100 homes) and none after that.
5. Your own numbers for the rental math: loan rate, insurance, expected rent in the neighborhoods you are looking at. The example file has placeholders to replace.
6. Optional: which listings are one-level flats and which are townhouses. Only the MLS listing says this (the property subtype, such as Garden Condo, Flat Condo or Townhouse), so you or your agent note it in a small file.

### Step by step

The commands below are typed into a terminal window, a text window where you type a command and press Enter. On Windows, the command to run Python is `py`; on a Mac it is `python3`. The examples use `py`.

1. Install Python from [python.org/downloads](https://www.python.org/downloads/). On Windows, tick "Add python.exe to PATH" on the first screen of the installer.
2. Download this tool: on this page click the green Code button, then Download ZIP. Unzip it somewhere easy, such as your Documents folder.
3. Open a terminal in that folder. On Windows, open the unzipped `housing-analysis` folder in File Explorer, right-click an empty spot and choose Open in Terminal. On a Mac, right-click the folder in Finder and choose New Terminal at Folder.
4. Try it on the sample data first. Make a folder called `data` inside `housing-analysis`, copy `examples/listings.example.csv` into it and rename the copy `listings.csv`, and copy `examples/research_inputs.example.json` into it and rename that copy `research_inputs.json`. Then run:

   ```text
   py src/score_listings.py --phase baseline
   py src/score_listings.py --phase full
   ```

   You should see the ten fictional sample homes listed by deal score and then by cap rate. If you see that, everything is installed correctly.

5. Swap in your own list. Replace `data/listings.csv` with your own export (same name), and edit `data/research_inputs.json` in Notepad or TextEdit with your own loan rates, insurance quotes and rents. Each value has a note saying what it is.
6. Add your Google Maps key. Make a copy of `.env.example` named `.env` and paste your key after `GOOGLE_MAPS_API_KEY=`. Keep this file private; it is never uploaded or printed.
7. Run the full ranking, one line at a time, waiting for each to finish:

   ```text
   py src/score_listings.py --phase baseline
   py src/score_listings.py --phase full
   py src/geocode_listings.py
   py src/fetch_pois.py
   py src/fetch_onramps.py
   py src/rerank_preferences.py
   ```

   The rankings are written to `data/preference_rank_A.csv` and `data/preference_rank_B.csv`. Open them in Excel; the top row is the best match. Run this way, each setting is at its plain default (no garage, yard or flat points); the scenario report in step 10 uses the full set.

8. Optional, for flats: make a file `data/unit_type.csv` with the header `mls,unit_type,source` and one line per listing you know, for example `1234567,flat,listing says Garden Condo`. The type is `flat`, `townhouse` or `detached`. Any listing you leave out takes no flat deduction, so type every listing near the top of the list.
9. Optional, for schools: download your state's school ratings file (in Tennessee, the Department of Education's school letter grades, the school-level spreadsheet), save it as `data/raw/school_ratings.xlsx` (or `.csv`), then run `py src/fetch_schools.py`. It looks up which elementary, middle and high school each home is zoned for and scores them. Nothing about schools comes with the tool; it is fetched for your area when you run this step and stays in your `data` folder.
10. Optional, for sold comps and one home you care about: follow "Run order" and "Scenario matrix" below. The sold-comps step is slow on purpose (it pauses 15 seconds between requests to be polite to the public records site), so leave it running. The report lands in `data/scenario_report.md`, which any text editor opens. If you ran the schools step, the report shows every case with schools counted and without.
11. Optional, to price a home you are selling: put your home in `data/subject.json` (copy `examples/subject.example.json`), do step 10's subject steps so it is ranked with the others, then run `py src/price_my_home.py` with the same settings (see "Seller pricing" below). The report lands in `data/seller_price_report.md`.

The location sources that come set up (parcel maps, the public property-transfer feed, the school zone maps, the I-65 reference and the downtown Franklin and CoolSprings Galleria landmarks) are for Williamson County, Tennessee. For another area, someone comfortable editing settings changes them in `src/config.py`; "Using another area" below lists each one.

### If you use an AI assistant

If you have an AI coding assistant such as Claude Code, open this folder in it and ask it to follow `skills/house-search/SKILL.md`. That file walks the assistant through the setup, the run order and how to explain the results, tells it to ask you for your own numbers rather than guess them, and tells it never to email your agent or anyone else without your yes on that exact message.

### When something goes wrong

- A message starting with `STOP:` names what is missing, for example the Google key or a value in `research_inputs.json`. Fix that one thing and run the same command again.
- `py` is not recognized: Python was installed without "Add python.exe to PATH". Run the installer again and tick it, or use `python` instead of `py`.
- A column error: your export names a column differently. Rename the column header in Excel to the name in the table under "What you supply".
- Drive times look wrong: delete `data/routes_cache.json` and run `rerank_preferences.py` again to ask for them fresh.
- A home scores far from shopping when you know a store is close: the store may be missing from the free map data. Big-box stores count as shopping in the scenario runs (`SHOP_BIGBOX=1`); for a plain `rerank_preferences.py` run, set that switch yourself.
- A flat scores garage points it should not have: the export's garage count is used as is. If it counts a surface space or a shared lot, set `FLAT_NO_GARAGE=1` (see "Settings at a glance").

## Technical reference

## What it does

You point it at your own listings export and it ranks every listing for two different houses you might be buying:

- House A, buy to live: the best deal. Money is the 10-year cost per square foot (price plus ten years of HOA and upkeep), or a days-on-market deal score, optionally blended with a 12-month sold-comp check.
- House B, buy to rent: location and return. Money is the cap rate from estimated rent, tax, insurance, HOA, vacancy, maintenance and management.

Both houses then add rush-hour drive time to the nearest interstate on-ramp (less a noise penalty near the road), an errands score (restaurants, groceries, shopping centers and big-box stores), and a looks score from build year, with optional garage, detached-house-and-yard and zoned-school points and an optional deduction for condo flats. The weights differ per house. Every factor, formula and the reason for each is in [METHOD.md](METHOD.md).

A scenario runner re-ranks everything with comps on and off, HOA in and out, the subject at two prices, schools in and out (when school ratings are present), and one factor switched off at a time, for one subject listing you care about, and writes a report of where that listing lands, with its comps and score worked out.

A seller pricing step runs the ranking in reverse for one home: it holds the home's location and feature points fixed, moves only its price, and reports where buyers would rank it at each price per square foot, beside what the market asks for homes with the same points and what sold comps say. See "Seller pricing" below.

## How a score is built

Each factor is a percentile rank across all candidate listings, 0 to 1, so a score says how a listing compares with the others in the same export, not how good it is in absolute terms. The four base factors and their points out of 100:

| Factor                                      | House A | House B |
| ------------------------------------------- | ------- | ------- |
| Money (10-year cost per sq ft, or cap rate) | 30      | 40      |
| Highway (rush-hour minutes to an on-ramp)   | 27      | 24      |
| Errands (restaurants, groceries, shopping)  | 22      | 20      |
| Looks (build year, or year plus condition)  | 21      | 16      |

Garage, yard and school points are added on top, and the four base weights shrink to make room: each is multiplied by `k = (100 - garage - yard - schools) / 100`. In the scenario base (garage 8, yard 10) k is 0.82, and 0.67 with schools on. Then a listing typed `flat` loses `CONDO_PEN` points:

```text
total = k x (sum of weight x factor score) + garage points x garage score + yard points x yard score
        + school points x school score - flat deduction
```

The garage score is 0 for no garage, 0.5 for one space, 1.0 for two or more, from the export's `GarageSpaces`. A shared parking garage counts as a garage; `FLAT_NO_GARAGE=1` scores flats at 0 where the export's count for them means something else. The yard score is 0.6 for a detached house plus up to 0.4 for lot size, capped at half an acre. Upkeep, noise, errands and comps are spelled out in METHOD.md.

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

## Settings at a glance

Every switch is an environment variable. The full table is in METHOD.md, "Settings reference", and the comments at the top of `src/rerank_preferences.py` are the authority if the two ever differ.

| Variable                         | Script default | Scenario base | What it does                                                        |
| -------------------------------- | -------------- | ------------- | ------------------------------------------------------------------- |
| `A_MONEY`                        | `deal`         | `tenyr`       | House A money: 10-year cost per sq ft, or the days-on-market score  |
| `HOA_IN`                         | `1`            | both          | `0` takes HOA dues and detached upkeep out of money                 |
| `ERRANDS`                        | off            | `1`           | restaurants, groceries and shopping instead of anchor drive times   |
| `SHOP_BIGBOX`                    | off            | `1`           | Target, Walmart Supercenter and Costco count as shopping            |
| `RAMP_DEST`                      | `junction`     | `onramp`      | drive to where the on-ramp leaves the street, not the mainline node |
| `GARAGE_W`                       | 0              | 8             | garage points                                                       |
| `FLAT_NO_GARAGE`                 | off            | off           | `1` scores listings typed `flat` at 0 for garage                    |
| `YARD_W`, `YARD_W_B`             | 0, 0           | 10, 10        | detached-house-and-yard points, House A and House B                 |
| `CONDO_PEN`                      | 0              | 10            | points off flats in `unit_type.csv` (0 when the file is absent)     |
| `HOUSE_NOISE_A`, `HOUSE_NOISE_B` | 1, 1           | 1, 0          | highway noise penalty scale per house                               |
| `NOISE_OVERRIDE`                 | none           | from subject  | `A:<mls>=0.15` replaces one listing's computed noise penalty        |
| `COMPS`, `COMP_BLEND`            | off, 0.5       | both          | blend a 12-month sold-comp check into money, both houses together   |
| `SCHOOLS`, `SCHOOL_W`            | off, 15        | both, 15      | zoned-school points, when `school_scores.csv` has ratings           |
| `COND`, `COND_BLEND`             | off, 0.5       | off           | blend a condition rating into looks                                 |

"Both" means the scenario runner runs the case each way. Every scenario default can be overridden from the environment, for example `SHOP_BIGBOX=0 python src/run_scenarios.py` reproduces runs made before big-box stores counted, and `RAMP_DEST=junction` runs made before the on-ramp fix.

## Scenario matrix

`run_scenarios.py` calls `add_listing.py` once per scenario and writes `data/scenario_report.md`. It shows the price each column is judged against, the subject's rank and score in each house, the leaders, and at the end a comps and calculations section: the subject's comp sales and comp value, its score worked factor by factor, and the comp sales behind every top-list listing (read from `data/comp_sales.csv`, which `build_comp_values.py` writes). Comps are on or off for both houses together, never one house only. `SKIP_RUNS=1` rebuilds the report from the existing outputs without re-running the scenarios.

- Grid, 8 runs: comps off or on, times HOA in or out, times price without extras or as listed (`price_no_extras` and `price` in the subject file; `PRICE_NO_EXTRAS`, `PRICE_LISTED` and `SUBJECT_MLS` override them).
- Schools, 8 more runs: the same grid with school points on (`SCHOOLS=1`, `SCHOOL_W` points, default 15), run only when `data/school_scores.csv` has ratings; `SCHOOL_RUNS=0` skips them. Their ids end in `_sch`. The report also lists the zoned schools, rating and school score of the subject and the top listings. Without ratings the report says schools were not run.
- One-factor checks, from schools off, HOA in and without extras, each with comps off and on: no garage points, no yard points, dining and drive times instead of errands, House B highway noise on, and, when the subject file has `noise_override`, the computed noise instead of the on-site value. 8 or 10 runs.
- Top lists for each grid case, 10 rows each (`TOP`), and the leader in each case.

Every run starts from the scenario base in "Settings at a glance". Each run's ranking CSVs are kept as `preference_rank_{A,B}_s_<id>.csv` and its log in `data/scenario_logs/`.

## Outputs

All under `data/` (git-ignored):

| File                                     | Written by                          | Holds                                                                           |
| ---------------------------------------- | ----------------------------------- | ------------------------------------------------------------------------------- |
| `scored_baseline.csv`, `scored_full.csv` | `score_listings.py`                 | deal score; rent, NOI, cap rate and the two loan cases                          |
| `listing_coords.csv`                     | `geocode_listings.py`               | coordinates per listing                                                         |
| `pois.json`, `raw/*.json`                | `fetch_pois.py`, `fetch_onramps.py` | ramps, on-ramp starts, restaurants, groceries, big-box stores, shopping centers |
| `parcel_info.csv`, `house_type.csv`      | `parcel_lookup.py`                  | parcel land use; detached houses and lot acres                                  |
| `sold_comps_12mo.csv`                    | `fetch_sold_comps.py`               | 12 months of sold prices                                                        |
| `comp_values.csv`, `comp_sales.csv`      | `build_comp_values.py`              | each listing's comp value, and every sale behind it                             |
| `school_scores.csv`                      | `fetch_schools.py`                  | zoned schools, ratings and the school score                                     |
| `preference_rank_A.csv`, `_B.csv`        | `rerank_preferences.py`             | the two rankings, every factor and its inputs                                   |
| `scored_full_subject.csv`                | `add_listing.py`                    | the scored set with the subject added                                           |
| `scenario_report.md`, `scenario_logs/`   | `run_scenarios.py`                  | the report and each run's log                                                   |
| `routes_cache.json`                      | `rerank_preferences.py`             | cached drive times                                                              |
| `seller_price_report.md`                 | `price_my_home.py`                  | recommended list price per sq ft, the rank sweep and how it was worked out      |

These files hold real addresses and prices. Keep them out of version control and out of anything you publish.

## Seller pricing

`price_my_home.py` prices one home for sale against the homes buyers are comparing it with. It needs the home in the rankings first, the same way the scenario report does: `subject.json`, `add_listing.py --coords-only`, `parcel_lookup.py`, optionally the comps steps, then `add_listing.py` with `A_MONEY=tenyr` (the days-on-market score does not move with price). Run it with the settings that ranking used:

```text
A_MONEY=tenyr ERRANDS=1 GARAGE_W=8 YARD_W=10 YARD_W_B=10 HOA_IN=1 RAMP_DEST=onramp SHOP_BIGBOX=1   python src/add_listing.py
A_MONEY=tenyr GARAGE_W=8 YARD_W=10 YARD_W_B=10 python src/price_my_home.py
```

Add `COMPS=1` (and `SCHOOLS=1`) to both when the ranking used them. It first recomputes every listing's score at its own price and stops if that does not reproduce the ranking file, which is how a settings mismatch is caught. Then it:

- sweeps the home's price in $1 per sq ft steps and ranks it against the active listings at each step, with live-in buyers (House A) and investors (House B);
- fits what the other active listings ask per sq ft against their location-and-feature points and size, and reads off the ask for this home's points;
- takes the sold-comp value per sq ft when comps were built;
- recommends the mean of the market ask and the comp price per sq ft, and reports the highest price per sq ft that still ranks 1st, 3rd, 5th, 10th and in the top quarter.

`SELLER_MLS` prices a listing other than the subject file's, `RANK_SUFFIX` reads other ranking files (for example a scenario run's `_s_c1_h1_listed`), and `SELLER_TOP` changes the ranks reported. The report is `data/seller_price_report.md`; the formulas are in METHOD.md, "Seller pricing". It is a pricing aid from the same estimates as the buyer side, not an appraisal.

## Known limits

- Rankings are relative: a percentile says how a listing compares with the others in the same export. Adding or dropping listings moves every score a little.
- Map data: restaurants, groceries, stores and shopping centers come from OpenStreetMap, which misses some places and maps a strip center as its anchor store as often as the center itself. Counting big-box stores fixes the common case; `NOT_SHOPPING` drops a mapped "center" that is not one.
- Flats and townhouses: only the MLS property subtype tells them apart. A listing missing from `unit_type.csv` takes no flat deduction, so an untyped flat ranks as if it were a townhouse.
- Garage counts come from the export as is. A shared parking garage counts as a garage; check what the field means for flats in your area.
- Estimates: rent, upkeep, insurance and tax inputs are yours, and the 200 a month detached upkeep is a placeholder for a local figure.

### Public sold-comp data

- The public transfer records carry price, subdivision, address, city and zip only. There is no sold square footage, bedroom count or year built, so a comp cannot be matched on size. The size adjustment uses the listing's size against the median size of active listings in the same community and type, which is a proxy, and a small house in a neighborhood of large houses looks cheap.
- Attached units (condos and townhomes) are compared with each other when there are too few of one type, and the comp pool can include smaller units than the listing, which makes it look expensive.
- Property type for a sale comes from a parcel layer by address; outside the layer's area the type is unknown and matches any listing type.
- Completeness of the weekly transfer lists is unverified, and non-arm's-length transfers are only filtered by a minimum price.
- A closed-sales export from an MLS (with size, year, lot and days on market) would replace this and is better wherever you can get one.

The full comps method is in METHOD.md.

## Schools

`fetch_schools.py` scores each listing on the public schools it is zoned for. No school data is shipped with this repo; it is fetched for the configured area when you run the script and written to the git-ignored data folder.

- Zones: each listing's coordinates (from `listing_coords.csv`, never its address) are sent as a point query to the ArcGIS zone layers in `SCHOOL_ZONES`, one per level, and the school name is read from `SCHOOL_ZONE_FIELD`. Answers are cached in `data/raw/school_zones_cache.json`. The Williamson County, TN example uses the City of Franklin planning layers, where the Franklin Special School District appears as one zone per level. For another area, find the district or county GIS service that publishes attendance zones and set the three query URLs.
- Ratings: a state school ratings file at `data/raw/school_ratings.xlsx` or `.csv`, `SCHOOL_RATINGS_FILE`, or downloaded once from `SCHOOL_RATINGS_URL`. Columns are found by header words (school name, district name, letter grade, score), or set with `SCHOOL_COLS`, e.g. `{"school": "School Name", "grade": "Letter Grade"}`. Only rows whose district contains a `SCHOOL_DISTRICTS` entry are used, so a same-named school elsewhere in the state never matches.
- A zone that names a whole district (`SCHOOL_DISTRICT_ZONES`, zone-name text to district-name text) is scored as the mean of that district's rated schools at the level.
- A listing outside the zone layers (another county or city) can take its zoned schools from the listing itself: `data/school_zone_overrides.csv`, columns `mls,district,elementary,middle,high`, with the school names as the ratings file spells them. That listing is rated only against its own district's rows, and, with `SCHOOL_DISTRICTS` set, no other listing sees that district. When the listing gives no schools, use the ones its neighbors on the same street are zoned for and say so in the report.

It writes `data/school_scores.csv`: the zoned school at each level, each one's score from 0 to 1, their mean (`school_score`) and a note on anything missing. Then `SCHOOLS=1` adds school points to the ranking, and `run_scenarios.py` runs the grid with schools both off and on. The formula is in METHOD.md.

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

## Layout

```text
src/        the scripts and config.py (all settings and region defaults)
examples/   fictional listings, subject, research inputs and communities files
skills/     house-search/SKILL.md, the agent workflow for running and extending the ranking
METHOD.md   every factor, formula, weight and reason, and the settings reference
PREFERENCE_RESEARCH.md   the public research behind the base weights
```

## License

MIT, see [LICENSE](LICENSE).
