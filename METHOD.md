# Method

Every factor, its formula, its weight and the reason for it. All switches are environment variables read by `src/rerank_preferences.py`; the scenario runner sets its own base (money `tenyr`, errands on with big-box stores counted as shopping, highway times to the on-ramp start, garage 8, yard 10, House B noise off, and 10 points off typed flats when `unit_type.csv` exists), shown where each factor is described.

## Ranking in general

Each factor is a percentile rank across all candidate listings, 0 to 1: `pct_rank(v) = (count below v + (count equal to v - 1) / 2) / (n - 1)`. Ties share the average rank. A factor where lower is better (cost, drive minutes, comp ratio) is scored `1 - percentile`.

Two ranked lists come out, one per house:

- House A: buy to live in. The best deal.
- House B: buy to rent out. Location and return.

## Weights

Base weights, points out of 100:

| Factor                                  | House A | House B |
| --------------------------------------- | ------- | ------- |
| Money                                   | 30      | 40      |
| Highway (rush-hour minutes, less noise) | 27      | 24      |
| Errands (dining factor)                 | 22      | 20      |
| Looks                                   | 21      | 16      |

Garage points (`GARAGE_W`, 0 by default, 8 in the scenarios) and house-and-yard points (`YARD_W` for House A, `YARD_W_B` for House B, 0 by default, 10 in the scenarios) and school points (`SCHOOL_W`, 15, counted only with `SCHOOLS=1`) are added on top. The four base weights shrink to the remainder: each is multiplied by `k = (100 - garage - yard - schools) / 100`. With the defaults k is 1.0; with the scenario settings (garage 8, yard 10) it is 0.82, and 0.67 with schools on. A listing's total is `k x (sum of weight x factor score) + garage points x garage score + yard points x yard score + school points x school score`.

Why these weights: money counts most for a rental because the return is the point of buying it; for a house to live in, the commute, errands and looks carry more of the day-to-day value. The highway weight was set highest of the non-money factors because drive time to an interstate exit has the largest measured effect on price in the research read (see [PREFERENCE_RESEARCH.md](PREFERENCE_RESEARCH.md)); looks was held down because published design premiums are confounded with build year and quality. These are judgment anchored to that research, not fitted values. Change them in `WEIGHTS` in `rerank_preferences.py`.

## Money

### House A: 10-year cost per square foot (`A_MONEY=tenyr`, the scenario base)

`(price + 120 x (HOA + upkeep)) / sqft`, lower is better. 120 is 10 years of months (`TENYR_YEARS`). Upkeep is `UPKEEP_DETACHED`, 200 a month, charged to detached houses only. Reason: a single-family HOA does not maintain the house, while a condo or townhome HOA does, so a detached house with a small HOA would otherwise look cheaper than it is. The 200 is an estimate (lawn, roof reserve, exterior); replace it with a local number.

### House A: deal score (`A_MONEY=deal`, the script default)

`min(days on market, 365) / 30 + (-price per sq ft versus peers, in percent) / 2 + 2 if a price cut is known`. Peers are the same-bedroom listings in the same community (at least 2 of them). Days on market is not scored in the `tenyr` mode because a house priced to sell fast can be a good deal on day 3, and an overpriced house that gets reduced only comes back to fair, so time on market does not measure value. It stays as a column showing negotiating room.

### House B: cap rate

`NOI = gross rent x (1 - vacancy) - (tax + insurance + 12 x HOA + gross rent x (maintenance % + management %))`, and cap rate is `NOI / price`. Higher is better.

- Rent: the table value for the community, zip or bedroom count (tried in that order) scaled by size, `rent = table value x (sqft / ref_sqft) ^ rent_size_elasticity`.
- Tax: `price x appraisal-to-price ratio x assessment ratio x tax rate per 100 / 100`.
- Insurance: the condo figure for a unit with no garage and two bedrooms or fewer, the townhome-or-house figure otherwise.
- Vacancy, maintenance and management are percentages in `research_inputs.json`.
- A community whose HOA forbids long-term leasing is excluded from the rental score (`hoa_rental` table).

`score_listings.py --phase full` also computes two loans over 30 years: an FHA-style loan (down payment percent, upfront MIP financed into the loan, annual MIP on the base amount) and a conventional loan. For each: the monthly payment with tax, insurance and HOA, monthly cash flow, cash in (down payment plus closing costs), cash-on-cash return, and the FHA break-even rent. These columns are informational; the ranking uses the cap rate.

## Highway

Drive time is to the nearest highway on-ramp, the average of the AM and PM minutes for the next Tuesday at 8:00 and 17:00 local, from the Google Routes API with traffic. Score `= max(0, (1 - percentile of average minutes) - noise x scale)`.

Where the ramp is (`RAMP_DEST`): with `onramp` (the `run_scenarios.py` default) the destination is the point where an on-ramp leaves a surface street, from `fetch_onramps.py`, and the fastest of the 4 nearest is kept. With `junction` (the `rerank_preferences.py` default, kept so older runs reproduce) it is the OSM `motorway_junction` node (`HIGHWAY_REF`). Reason: a junction node sits on the highway mainline where an exit splits off, so a router reaches it only by driving the highway, and a home next to an on-ramp could be sent miles to the next interchange and back. The on-ramp start is what "minutes to the highway" means to a driver. `fetch_onramps.py` drops any start more than `ONRAMP_MAX_EXIT_M` (default 1200 m) from every junction and lists it, since it belongs to an interchange the junction set does not know. Traffic times depend on the departure date, so compare runs made with the same `RAMP_DEST` close together in time.

Noise penalty: 0.5 within 0.25 miles of the highway line, tapering linearly to 0 at 0.5 miles. Reason: noise and air quality hurt value close to the road even when the access is excellent.

- House A keeps the noise penalty. House B can have it turned off (`HOUSE_NOISE_B=0`, the scenario default) when you do not want to discount a rental for road noise.
- `NOISE_OVERRIDE` takes `"A:<mls>=0.15"` (semicolon separated for several) to replace the computed penalty for one listing with an on-site judgment.

## Errands (the dining factor)

With `ERRANDS=1` (scenario base): `0.4 x restaurant density + 0.3 x grocery closeness + 0.3 x shopping-center closeness`. Without it: `0.5 x dining + 0.2 x grocery + 0.3 x nearest-anchor drive time`.

- Restaurant density: counts OSM restaurants around the listing, each weighted 1 within 0.5 mi, tapering `(2 - d) / 1.5` out to 2 miles, with the count capped at 80, then percentile-ranked.
- Grocery and shopping-center closeness: distance to the nearest one, `1 - percentile`. Shopping centers are OSM shops filtered by `NOT_SHOPPING` and `SHOPPING_NAME_REGEX` in `config.py`. With `SHOP_BIGBOX=1` (on in the scenarios) the big-box stores named in `BIGBOX_NAMES` (default Target, Walmart Supercenter, Costco), which `fetch_pois.py` saves with the groceries, count as shopping destinations too. Reason: a strip center anchored by a big-box store is often mapped only as the store, and without it a home one traffic light from a Target can score two miles from shopping.
- Anchor drive time: minutes to the configured anchor places (`ANCHORS_JSON`), `1 - percentile`.

Reason: errands matter in general, close to groceries, shopping and dining, not to one named district.

## Looks

`(build year - 1975) / 50`, clipped to 0 to 1. Reason: build year is the one appearance proxy every listing has. A different year can be given in the subject file (`looks_year`) for a remodel.

With `COND=1`, looks is half the build-year score and half a condition score (`COND_BLEND`, default 0.5) from `condition.csv`:

| Condition  | Score | Meaning                                                 |
| ---------- | ----- | ------------------------------------------------------- |
| remodeled  | 1.0   | kitchen and baths redone in the last 10 years           |
| updated    | 0.7   | some of floors, counters, paint, fixtures or appliances |
| original   | 0.4   | maintained but dated                                    |
| needs_work | 0.1   | visible repairs                                         |

Rate from public remarks or listing photos only. A `build_year` in that file replaces the listing's year. Keep `COND` off until every listing near the top is rated, because rating only some of them skews the ranking.

Data-entry conventions for listing details:

- Only a full remodel (kitchen and baths redone) changes the year used for looks (`build_year` or `looks_year`). Partial upgrades change the condition rating, never the year.
- Garage spaces count only an actual garage. Assigned or open parking spaces count as 0.
- A pet policy is not scored. A renovation still in progress, or its finish date, costs no points; rate the finished condition the listing describes.

## Garage and yard points

- Garage score: 0 spaces 0, 1 space 0.5, 2 or more 1.0. Matters where most listings have no garage or one.
- A flat's garage count comes from the export like any other listing's, and a shared parking garage counts as a garage. Check what the export's number means for flats in your area: where it is an assigned surface space or a shared lot, `FLAT_NO_GARAGE=1` scores every listing typed `flat` in `unit_type.csv` at 0 for garage. It is off by default and in the scenarios.
- Yard score: `0.6` for a detached house plus `0.4 x min(lot acres, 0.5) / 0.5`; condos and townhomes 0. Applies to both houses. Detached status and acres come from `house_type.csv`.

## Condo flats (`CONDO_PEN`)

A listing whose `unit_type` in `unit_type.csv` is `flat` loses `CONDO_PEN` points from its total in both houses (10 in the scenarios, 0 by default). A flat is a one-level garden or flat condo in a shared building: shared halls, stairs or entries, or a unit above or below. A townhouse with its own front door is not a flat, even when it is legally a condo regime.

Reason: a flat is harder to resell than a house or a townhouse, and it lives like an apartment, with shared central spaces and less privacy.

Where the type comes from: the MLS property subtype (for example Garden Condo or Flat Condo against Townhouse). Parcel layers record the legal form, so a condo-regime townhouse and a flat both read as a residential condo there, and the comp rules' condo type is not a substitute. A listing missing from `unit_type.csv` is not penalized, so type every listing you can before reading the ranks; the run stops if `CONDO_PEN` is set and the file is missing or empty.

## Schools (`SCHOOLS=1`)

School score: the percentile, among the house's candidate listings, of the mean rating of the zoned elementary, middle and high school, from `school_scores.csv` (`fetch_schools.py`). Higher is better. It is worth `SCHOOL_W` points (default 15) in both houses, and the four base weights shrink to make room. A listing with no rated school scores 0.5, the middle, so a missing rating neither helps nor hurts it.

Each school's rating is 0 to 1: a numeric score on the 1 to 5 letter-grade scale becomes `(score - 1) / 4`, a larger number is read as a percentage, and a letter alone maps A 1.0, B 0.75, C 0.5, D 0.25, F 0. A zone that covers a whole district scores the mean of that district's rated schools at that level.

Reason: whether schools should count depends on the buyer. A household whose children will attend the zoned schools pays for them; one whose children will not should not have them move the ranking. So the scenario runner ranks every grid case both ways, and the one-factor checks stay at schools off.

Limits: a school letter grade is one year's state measure, and a zone line can move between years. Check the zone with the district before relying on it.

## HOA switch (`HOA_IN`)

`HOA_IN=0` removes monthly carrying costs from money so you can see the ranking with and without them. House A: the 10-year cost becomes price per sq ft (HOA and the matching detached upkeep both drop, so a house is not charged upkeep that a condo is excused from). House B: the HOA is added back to NOI.

## Sold comps (`COMPS=1`)

Check each asking price against a year of sold prices. `comp_ratio = price / comp_est_value`, lower is better. Money becomes `(1 - COMP_BLEND) x money score + COMP_BLEND x (1 - percentile of the ratio)`, with `COMP_BLEND` 0.5. A listing without a comp value keeps its money score alone. Comps are on or off for both houses together.

How `build_comp_values.py` builds a comp value, since public data has no sold square footage:

1. Community key: the subdivision name lowercased, cut at the first digit, with trailing section, phase and condo or townhome words dropped. An optional `comp_aliases.json` maps listing communities whose sold records use another name.
2. Type: a sale in a zip the parcel layer covers is looked up by street address. Detached land-use codes are detached, attached codes attached, no parcel match a condo (condo buildings share a parcel). Outside the layer, or with the parcel URL empty, the type is unknown and matches any listing type.
3. Price filter: only sales of `MIN_PRICE` (150,000) or more, which drops most non-arm's-length transfers, and only sales from half to double the asking price (`BAND` 2.0), so a cheap condo is not compared with a much dearer house in the same subdivision.
4. Basis, first one with enough sales: same street as an active listing of the same community and type (5 or more, `MIN_STREET_N`); same community (3 or more, `MIN_N`); same community with condo and townhome treated as one type.
5. `comp_est_value = median sold price x (listing sqft / typical active sqft) ^ 0.7`. The typical size is the median sqft of active listings of the same type under the same community name. With one active listing the size factor is 1. 0.7 is the assumed price elasticity to size (`SIZE_ELASTICITY`).

Every sale used is written to `comp_sales.csv` and shown in the scenario report, so each comp value can be checked by hand.

Limits:

- Sold homes have no size, bedroom count or year in the public data, so a small house in a neighborhood of large houses looks cheap, and the typical-size proxy is only as good as the active listings.
- Attached units are mixed when there are too few of one type, and the pool can hold smaller units than the listing, which makes it look expensive.
- Property type depends on the parcel layer's land-use codes and covers only its own area.
- Completeness of the sold-price feed is unverified, and non-arm's-length sales are only filtered by minimum price.
- A closed-sales export from an MLS, with size, year and lot, would replace this and is better wherever it can be had.

## Seller pricing (`price_my_home.py`)

The buyer ranking run in reverse: what to list a home at, per square foot, given the same criteria buyers are scored on. It reads the two ranking files that include the home (`preference_rank_A_subject.csv` and `_B_subject.csv` from `add_listing.py`) and fetches nothing.

- Split each listing's total into a fixed part and a money part. The fixed part is the location and feature points (highway, errands, looks, garage, yard, schools, less the flat deduction) and does not change with price. The money part is House A's 10-year cost per square foot (so `A_MONEY=tenyr` is required) or House B's cap rate, blended with the comp ratio when `COMPS=1`.
- Check: with every listing at its own price, the recomputed totals must match the ranking file within 0.11 points, or the script stops and names the settings to match. The money inputs are rounded as the ranking rounds them (cost per square foot to cents, cap rate to 0.01, comp ratio to 0.001) so ties fall the same way.
- Rank sweep: move only this home's price, in $1 per square foot steps from 60% to 140% of the recommendation, recompute every listing's money percentile (this home's price shifts the others slightly), and rank it among the active listings. The report gives the highest price per square foot that still ranks 1st, 3rd, 5th, 10th and in the top quarter with live-in buyers.
- Market ask: least squares over the other active listings, price per square foot = b0 + b1 x fixed points + b2 x ln(square feet). The size term takes out the premium small units carry per square foot. The fit's r squared and typical miss are printed; with a weak fit, lean on the comps.
- Sold comps: the home's `comp_est_value` divided by its square footage. Public sales carry no square footage, so this is the comp value spread over this home's size, with the limits in "Sold comps" above.
- Recommendation: the mean of the market ask and the comp price per square foot, or the market ask alone without comps, shown with the rank it earns in both houses.

Checked 2026-11-30 on a real 90-listing set: the sweep's predicted rank and score at a second price matched a full `add_listing.py` rerun at that price in all four cases (comps off and on, House A and House B).

## Settings reference

All are environment variables, set per run.

| Variable                             | Default      | Meaning                                                    |
| ------------------------------------ | ------------ | ---------------------------------------------------------- |
| `A_MONEY`                            | `deal`       | House A money: `tenyr` or `deal`                           |
| `HOA_IN`                             | `1`          | `0` removes HOA and detached upkeep from money             |
| `UPKEEP_DETACHED`, `TENYR_YEARS`     | 200, 10      | monthly upkeep for detached houses; years in the cost      |
| `ERRANDS`                            | off          | `1` uses restaurants, groceries and shopping centers       |
| `GARAGE_W`, `YARD_W`, `YARD_W_B`     | 0, 0, 0      | extra points for garage and yard                           |
| `HOUSE_NOISE_A`, `HOUSE_NOISE_B`     | 1, 1         | noise scale per house; `0` turns it off                    |
| `NOISE_OVERRIDE`                     | none         | `A:<mls>=0.15` replaces the computed penalty for a listing |
| `COMPS`, `COMP_BLEND`, `COMP_HOUSES` | off, 0.5, AB | comps blend and which houses it applies to                 |
| `COND`, `COND_BLEND`                 | off, 0.5     | condition blend into looks                                 |
| `SCHOOLS`, `SCHOOL_W`                | off, 15      | zoned-school points from `school_scores.csv`               |
| `RAMP_DEST`                          | `junction`   | `onramp` (set by `run_scenarios.py`) uses on-ramp starts   |
| `CONDO_PEN`                          | 0            | points off flats in `unit_type.csv` (10 in the scenarios)  |
| `SHOP_BIGBOX`                        | 0            | big-box stores count as shopping (1 in the scenarios)      |
| `FLAT_NO_GARAGE`                     | 0            | flats in `unit_type.csv` score 0 for garage                |
| `SCORED`, `RANK_SUFFIX`              | scored file  | input file and output suffix                               |
| `SELLER_MLS`, `SELLER_TOP`           | subject file | seller pricing: the home to price; ranks (1,3,5,10)        |

The comments at the top of `src/rerank_preferences.py` are the authority if this table and the code ever differ.
