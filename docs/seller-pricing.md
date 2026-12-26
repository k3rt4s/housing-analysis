# Seller pricing

How price_my_home.py recommends a list price per square foot by running the ranking in reverse.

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
