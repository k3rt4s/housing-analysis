# Settings and scenario matrix

The environment-variable switches housing-analysis reads and the scenario runs it reports.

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
