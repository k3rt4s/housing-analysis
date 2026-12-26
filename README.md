# housing-analysis

Ranks home listings from an MLS export two ways, as the best deal to buy and live in and as the best location and return to buy and rent out, and runs the same ranking in reverse to recommend a seller's list price per square foot, using only the Python standard library plus public data and one Google Maps key.

Contents: [plain-English guide](#start-here-a-plain-english-guide), [quick start](#quick-start), [documentation](#documentation), [layout](#layout).

## Start here: a plain-English guide

This part is for anyone, no programming background needed. The step-by-step guide and the technical reference are in [docs/](docs/getting-started.md) for whoever sets it up or changes it.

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

## Quick start

Python 3.9 or newer is the only install; there are no third-party packages. To try the tool on the fictional sample data, copy `examples/listings.example.csv` to `data/listings.csv` and `examples/research_inputs.example.json` to `data/research_inputs.json`, then run from the repo root:

```text
py src/score_listings.py --phase baseline
py src/score_listings.py --phase full
```

You should see the ten sample homes listed by deal score and then by cap rate. The full path with your own list, the Google Maps key for drive times, flats, schools, sold comps and seller pricing is in [the step-by-step guide](docs/getting-started.md).

## Documentation

- [Step-by-step guide](docs/getting-started.md): what you need, the full walk-through and troubleshooting.
- [How it works](docs/how-it-works.md): what the tool does and how a score is built.
- [Inputs, setup and run order](docs/inputs-and-setup.md): the listings columns, data files, setup and the script sequence.
- [Settings and scenario matrix](docs/settings-and-scenarios.md): every switch and the scenario report runs.
- [Outputs](docs/outputs.md), [seller pricing](docs/seller-pricing.md), [schools](docs/schools.md), [known limits](docs/known-limits.md) and [using another area](docs/other-areas.md).
- [METHOD.md](METHOD.md): every factor, formula, weight and reason, and the settings reference.
- [PREFERENCE_RESEARCH.md](PREFERENCE_RESEARCH.md): the public research behind the base weights.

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
