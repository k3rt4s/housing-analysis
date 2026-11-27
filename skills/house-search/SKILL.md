---
name: house-search
description: Runs and extends the housing-analysis ranking on a user's own listings export, from setup through scenario report.
---
# House search workflow

Use this when the user wants listings ranked for buying to live in (House A) or buying to rent (House B), or wants to see how one listing fares under different assumptions. The repo's `README.md` and `METHOD.md` are the reference; this file is the order of work.

## Before starting

1. Confirm the user has a listings export CSV with the columns the README lists, and put it at `data/listings.csv` (or set `DATA_DIR` and `LISTINGS_FILE`). Another MLS's headers are renamed in the export, or the keys in `score_listings.py` and `geocode_listings.py` are edited.
2. Confirm `GOOGLE_MAPS_API_KEY` is set in the environment or `.env`. Never print it, write it to a file, or put it in a commit. Drive times are the only paid part; say so before the first run.
3. Confirm `data/research_inputs.json` exists. Start from `examples/research_inputs.example.json`, whose every value is a placeholder, and ask the user for their own rates, rents, tax and insurance figures. Do not invent values; a missing value stops the run and names it.
4. Check the region defaults in `src/config.py` (bounding box, highway reference, anchor places, parcel layer, sold-price feed). They are a worked example for one county; ask the user which area they are searching and swap them.

## Run order

Follow the README's run order. Redirect long output to a file and read the file. Stop at the first failure and read its message; do not retry blind.

1. `score_listings.py --phase baseline`, then `--phase full`.
2. `geocode_listings.py`, `fetch_pois.py`, `fetch_onramps.py` (on-ramp starts for `RAMP_DEST=onramp`, the `run_scenarios.py` default). Read its dropped-starts line.
3. Optional: `parcel_lookup.py`, `fetch_sold_comps.py` (slow), `build_comp_values.py`.
4. Optional, schools: ask whether children will attend the schools a home is zoned for. Either way, get the state's school ratings file from the user (they download it; it is never shipped) into `data/raw/school_ratings.xlsx` or `.csv`, check the `SCHOOL_*` settings in `src/config.py` for their area, then run `fetch_schools.py`. Read its notes for zones or schools it could not match. For a listing outside the zone layers, put the schools the listing names (or its same-street neighbors' schools, said so in the report) in `data/school_zone_overrides.csv` and rerun.
5. `rerank_preferences.py` with the user's switches (`SCHOOLS=1` counts school points).
6. For one subject listing: `data/subject.json` (from `examples/subject.example.json`), then `add_listing.py`, then `run_scenarios.py`. `SKIP_RUNS=1` rebuilds the report from existing outputs.

## Reading the results

- Show the user the top of each house's ranking and where the subject lands.
- State what drives a result by pointing to its factor: money, highway, errands, looks, garage, yard, schools and comps when on.
- When school ratings are present, the report ranks every case with schools counted and with them left out. Lead with the one that fits the user: schools off if their children will not attend the zoned schools. `scenario_report.md` has the subject's score worked factor by factor.
- Say plainly what is an estimate: rent, upkeep, insurance and tax inputs, and anything marked estimate in `research_inputs.json`.
- Say what public sold-comp data cannot show: there is no sold square footage, so a comp value is a proxy. A closed-sales export would be better.
- Check `house_type.csv` by hand before trusting yard points; a wrong parcel match changes them.
- Condo flats lose `CONDO_PEN` points (10 in the scenarios) only when typed `flat` in `data/unit_type.csv`. Take the type from the MLS property subtype; parcel layers and the comp rules' condo type cannot tell a flat from a condo-regime townhouse, and guessing from bath counts or community names is wrong often enough to skip. Say how many listings are untyped, since an untyped flat escapes the penalty.
- Big-box stores (Target, Walmart Supercenter, Costco, set in `BIGBOX_NAMES`) count as shopping with `SHOP_BIGBOX=1`, on in the scenarios. When a home scores far from shopping and the user knows a store is close, check whether the store is in `raw/groceries.json` before changing anything.
- Garage points use the export's `GarageSpaces` for every listing, flats included, and a shared parking garage counts. Ask the user what the number means for the flats in question; if it is a surface space or a shared lot, rerun with `FLAT_NO_GARAGE=1`.

## Writing to third parties

- Never send an email or message to the user's agent or anyone else without the user's explicit approval of that specific send, given in the current conversation. Draft it, show it, and wait for a yes; an earlier approval does not cover a new message.
- Do not wait on a third party for data. Run with what exists, name what is missing, and say where it could come from.

## Changing the model

- Weights and formulas live in `src/rerank_preferences.py`; the reasons are in `METHOD.md`. A change to either is a decision for the user, so propose it, and update `METHOD.md` in the same change.
- Run `python -I -X utf8 -m py_compile` on every edited script. Scripts run under `-I`, so each inserts its own folder into `sys.path` before `import config`; keep that line.
- Keep all generated data under `DATA_DIR`. Never commit `data/`, `.env`, listing exports, comp sales or scenario reports; they hold real addresses and prices.
- Never put real addresses, listing numbers, prices, names or keys in the repo, the examples, or this skill.
