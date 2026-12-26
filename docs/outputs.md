# Outputs

The files housing-analysis writes under data/ and which script writes each.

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
