"""Recommends a seller's list price per square foot by running the buyer rankings in reverse: where a home would rank at each asking price, what the market asks for its location and features, and what sold comps say."""
import csv
import math
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config  # noqa: E402

# How to run (seller side; the buyer side must have run first):
#   1. Put your home in subject.json (see examples/subject.example.json) and run add_listing.py, so your home is
#      scored and ranked beside the homes for sale. That writes preference_rank_A_subject.csv and _B_subject.csv.
#      For comp-based pricing run fetch_sold_comps.py and build_comp_values.py first and rank with COMPS=1.
#   2. Run this script with the SAME settings the ranking used (A_MONEY=tenyr, GARAGE_W, YARD_W, YARD_W_B,
#      SCHOOLS, SCHOOL_W, COMPS, COMP_BLEND). It re-derives every listing's score at its own price first and stops if
#      that does not reproduce the ranking file, which is how a settings mismatch is caught.
#        A_MONEY=tenyr GARAGE_W=8 YARD_W=10 YARD_W_B=10 python src/price_my_home.py
# Env:
#   SELLER_MLS       the home to price (default: mls in subject.json)
#   RANK_SUFFIX      ranking files to read, preference_rank_{A,B}<suffix>.csv (default _subject)
#   SELLER_TOP       ranks to report the price ceiling for, comma list (default 1,3,5,10)
#   SELLER_SQFT      override the square footage (default: the ranking file's)
# Output: printed summary and data/seller_price_report.md. Nothing is fetched; it reads the ranking files only.
#
# Method (also in METHOD.md, "Seller pricing"):
#   Buyers' score = location and feature points (fixed for a given house) + money points (moves with price).
#   1. Rank sweep: hold every listing's location and feature points, move only this home's price, recompute every
#      listing's money percentile (this home's price moves the others' percentiles slightly too), and re-rank.
#   2. Market ask: least squares across the other active listings, price per sq ft ~ location-and-feature points
#      + ln(sq ft), so a home is priced like homes buyers score the same, with the small-unit premium taken out.
#   3. Sold comps: comp_est_value / sq ft from comp_values.csv, when the ranking file carries it.
#   Recommended list $/sq ft = the mean of 2 and 3 (2 alone when there are no comps), then shown with its buyer rank.

WEIGHTS = {"A": {"money": 30, "highway": 27, "dining": 22, "looks": 21},
           "B": {"money": 40, "highway": 24, "dining": 20, "looks": 16}}
A_MONEY = os.environ.get("A_MONEY", "deal")
GARAGE_W = float(os.environ.get("GARAGE_W", "0"))
YARD_W = {"A": float(os.environ.get("YARD_W", "0")), "B": float(os.environ.get("YARD_W_B", "0"))}
SCHOOL_W = float(os.environ.get("SCHOOL_W", "15")) if os.environ.get("SCHOOLS", "0") == "1" else 0.0
COMPS = os.environ.get("COMPS", "0") == "1"
COMP_BLEND = float(os.environ.get("COMP_BLEND", "0.5"))
SUFFIX = os.environ.get("RANK_SUFFIX", "_subject")
TOPS = [int(x) for x in os.environ.get("SELLER_TOP", "1,3,5,10").split(",") if x.strip()]
TOL = 0.11  # totals in the ranking file are rounded to 0.1


def num(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def read_csv(path):
    if not path.is_file():
        sys.exit(f"STOP: {path} not found. Run add_listing.py (or rerank_preferences.py with RANK_SUFFIX) first.")
    with open(path, encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


def pct_rank(vals):
    """Same percentile as rerank_preferences.pct_rank: share of the others below, ties split, 0 to 1."""
    clean = sorted(v for v in vals if v is not None)
    n = len(clean)

    def f(v):
        if v is None or n < 2:
            return None
        lo = sum(1 for c in clean if c < v)
        eq = sum(1 for c in clean if c == v)
        return (lo + (eq - 1) / 2) / (n - 1)
    return f


class House:
    """One ranking (A or B) with each listing's fixed location-and-feature points and its price-driven money input."""

    def __init__(self, house, rows, mls):
        self.house, self.rows, self.mls = house, rows, mls
        w = WEIGHTS[house]
        self.k = (100 - GARAGE_W - YARD_W[house] - SCHOOL_W) / 100
        self.wm = self.k * w["money"]
        for r in rows:
            r["_fixed"] = (self.k * (w["highway"] * num(r["s_highway"]) + w["dining"] * num(r["s_dining"]) +
                                     w["looks"] * num(r["s_looks"])) + GARAGE_W * num(r["s_garage"]) +
                           YARD_W[house] * num(r["s_yard"]) + SCHOOL_W * (num(r["s_school"]) or 0.0) -
                           (num(r["condo_pen"]) or 0.0))
            price = num(r["price"])
            r["_price"] = price
            r["_comp_est"] = num(r.get("comp_est_value"))
            if house == "A":
                r["_carry"] = (num(r["tenyr_cost"]) - price) if num(r.get("tenyr_cost")) and price else None
                r["_sqft"] = num(r["sqft"])
            else:
                cap = num(r.get("cap_rate_pct"))
                r["_income"] = cap * price / 100 if cap is not None and price else None
        self.me = next((r for r in rows if r["mls"] == mls), None)
        if self.me is None:
            sys.exit(f"STOP: listing {mls} is not in the House {house} ranking file; run add_listing.py first.")

    def money_input(self, r, price):
        """Money input at a price, rounded as rerank_preferences.py rounds it (ties must fall the same way)."""
        if price == r["_price"]:
            return num(r["tenyr_ppsf"] if self.house == "A" else r["cap_rate_pct"])
        if self.house == "A":
            return round(round(price + r["_carry"]) / r["_sqft"], 2) if r["_carry"] is not None and r["_sqft"] else None
        return round(100 * r["_income"] / price, 2) if r["_income"] is not None and price else None

    def score_all(self, my_price):
        """Return {mls: total} with this home at my_price and every other listing at its own price."""
        vals = {r["mls"]: self.money_input(r, my_price if r is self.me else r["_price"]) for r in self.rows}
        f = pct_rank(list(vals.values()))
        ratios = {}
        for r in self.rows:
            p = my_price if r is self.me else r["_price"]
            ratios[r["mls"]] = round(p / r["_comp_est"], 3) if COMPS and r["_comp_est"] and p else None
        fc = pct_rank(list(ratios.values()))
        out = {}
        for r in self.rows:
            m = f(vals[r["mls"]])
            if m is not None and self.house == "A":
                m = 1 - m
            m = m if m is not None else 0.0
            if COMPS and ratios[r["mls"]] is not None:
                m = (1 - COMP_BLEND) * m + COMP_BLEND * (1 - fc(ratios[r["mls"]]))
            out[r["mls"]] = r["_fixed"] + self.wm * m
        return out

    def check(self):
        """Stop unless the scores at every listing's own price reproduce the ranking file's totals."""
        got = self.score_all(self.me["_price"])
        bad = [(r["mls"], num(r["total"]), round(got[r["mls"]], 2)) for r in self.rows
               if abs(got[r["mls"]] - num(r["total"])) > TOL]
        if bad:
            sys.exit(f"STOP: House {self.house} totals do not reproduce the ranking file for {len(bad)} listings "
                     f"(first: {bad[:3]}). Run this with the same A_MONEY, GARAGE_W, YARD_W, YARD_W_B, SCHOOLS, "
                     f"SCHOOL_W, COMPS and COMP_BLEND the ranking used.")

    def rank_at(self, my_price):
        """Return (rank among active listings plus this home, how many that is, this home's total)."""
        t = self.score_all(my_price)
        pool = [r for r in self.rows if r is self.me or r.get("status", "Active") == "Active"]
        mine = t[self.mls]
        return 1 + sum(1 for r in pool if r is not self.me and t[r["mls"]] > mine), len(pool), mine


def ols(xs, ys):
    """Least squares y = b0 + b1 x1 + b2 x2 for two regressors; returns (coefs, residual sd, r squared)."""
    n = len(ys)
    X = [[1.0, a, b] for a, b in xs]
    xtx = [[sum(X[i][p] * X[i][q] for i in range(n)) for q in range(3)] for p in range(3)]
    xty = [sum(X[i][p] * ys[i] for i in range(n)) for p in range(3)]
    m = [row[:] + [v] for row, v in zip(xtx, xty)]
    for c in range(3):
        piv = max(range(c, 3), key=lambda r: abs(m[r][c]))
        m[c], m[piv] = m[piv], m[c]
        if abs(m[c][c]) < 1e-12:
            return None
        for r in range(3):
            if r != c:
                f = m[r][c] / m[c][c]
                m[r] = [a - f * b for a, b in zip(m[r], m[c])]
    beta = [m[i][3] / m[i][i] for i in range(3)]
    fit = [beta[0] + beta[1] * a + beta[2] * b for a, b in xs]
    ss_res = sum((y - f) ** 2 for y, f in zip(ys, fit))
    mean = sum(ys) / n
    ss_tot = sum((y - mean) ** 2 for y in ys) or 1.0
    return beta, math.sqrt(ss_res / max(n - 3, 1)), 1 - ss_res / ss_tot


def main():
    if A_MONEY != "tenyr":
        sys.exit("STOP: seller pricing needs A_MONEY=tenyr (the deal score does not move with price). "
                 "Rank with A_MONEY=tenyr, then run this with it set.")
    mls = os.environ.get("SELLER_MLS") or config.load_subject()["mls"]
    houses = {h: House(h, read_csv(config.DATA_DIR / f"preference_rank_{h}{SUFFIX}.csv"), mls) for h in ("A", "B")}
    for h in houses.values():
        h.check()
    A, B = houses["A"], houses["B"]
    me = A.me
    sqft = num(os.environ.get("SELLER_SQFT")) or A.me["_sqft"]
    if not sqft:
        sys.exit(f"STOP: listing {mls} has no square footage; set SELLER_SQFT.")
    asked = me["_price"]

    # Market ask: price per sq ft against location-and-feature points and size, other active listings only.
    peers = [r for r in A.rows if r is not me and r.get("status", "Active") == "Active" and r["_price"] and r["_sqft"]]
    fit = ols([(r["_fixed"], math.log(r["_sqft"])) for r in peers], [r["_price"] / r["_sqft"] for r in peers])
    market = None
    if fit and len(peers) >= 8:
        beta, sd, r2 = fit
        market = beta[0] + beta[1] * me["_fixed"] + beta[2] * math.log(sqft)
    comp = me["_comp_est"] / sqft if me["_comp_est"] else None
    basis = [v for v in (market, comp) if v]
    if not basis:
        sys.exit("STOP: neither a market fit (needs 8 or more active listings) nor a comp value for this home.")
    rec = round(sum(basis) / len(basis))

    # Rank sweep in $1 per sq ft steps from 60% to 140% of the recommended price per sq ft.
    sweep = []
    for ppsf in range(int(rec * 0.6), int(rec * 1.4) + 1):
        ra, na, ta = A.rank_at(ppsf * sqft)
        rb, nb, tb = B.rank_at(ppsf * sqft)
        sweep.append((ppsf, ra, na, ta, rb, nb, tb))
    ceilings = {}
    for top in TOPS:
        ok = [s[0] for s in sweep if s[1] <= top]
        ceilings[top] = max(ok) if ok else None
    quart = [s[0] for s in sweep if s[1] <= max(1, round(s[2] / 4))]
    ceilings["top quarter"] = max(quart) if quart else None

    def line(price):
        ra, na, ta = A.rank_at(price)
        rb, nb, tb = B.rank_at(price)
        return (f"${price / sqft:,.0f}/sq ft = ${price:,.0f}: live-in buyers rank it {ra} of {na} (score {ta:.1f}), "
                f"investors {rb} of {nb} (score {tb:.1f})")

    out = [f"# Seller price for {me.get('address', mls)} ({mls})", "",
           f"{sqft:,.0f} sq ft, {me.get('community', '')}. Read from preference_rank_A{SUFFIX}.csv and "
           f"preference_rank_B{SUFFIX}.csv; scores reproduce the ranking files at every listing's own price.", "",
           "## Recommendation", "", f"- List at about ${rec:,.0f} per sq ft, ${rec * sqft:,.0f}.",
           f"- {line(rec * sqft)}"]
    if asked:
        out.append(f"- Current or planned price ${asked:,.0f} (${asked / sqft:,.0f}/sq ft): " + line(asked).split(": ", 1)[1])
    out += ["", "## How it was worked out", ""]
    if market:
        out.append(f"- Market ask: ${market:,.0f}/sq ft. Least squares over {len(peers)} other active listings, "
                   f"price per sq ft against location-and-feature points and ln(sq ft): "
                   f"{beta[0]:,.1f} + {beta[1]:,.2f} x points + {beta[2]:,.1f} x ln(sq ft). This home has "
                   f"{me['_fixed']:.1f} location-and-feature points (House A). Fit r squared {r2:.2f}, "
                   f"typical miss ${sd:,.0f}/sq ft.")
    else:
        out.append("- Market ask: not computed, fewer than 8 active listings to fit.")
    if comp:
        out.append(f"- Sold comps: ${comp:,.0f}/sq ft from a comp value of ${me['_comp_est']:,.0f} "
                   f"({me.get('comp_n', '?')} sales in 12 months). Public sales carry no square footage, so this "
                   "is the comp value spread over this home's size.")
    else:
        out.append("- Sold comps: none for this home (run fetch_sold_comps.py and build_comp_values.py, rank with COMPS=1).")
    out.append(f"- Recommended = the mean of {'both' if len(basis) == 2 else 'the one available'}, rounded.")
    out += ["", "## Highest price per sq ft that still ranks", "",
            "Live-in buyers (House A), with every other listing at its current price:", ""]
    for key, val in ceilings.items():
        label = f"top {key}" if isinstance(key, int) else key
        out.append(f"- {label}: " + (f"${val:,.0f}/sq ft, ${val * sqft:,.0f}" if val else
                                     "not reached in the range checked"))
    out += ["", "## Sweep", "", "| $/sq ft | Price | House A rank | A score | House B rank | B score |",
            "| ------- | ----- | ------------ | ------- | ------------ | ------- |"]
    for ppsf, ra, na, ta, rb, nb, tb in sweep[::max(1, len(sweep) // 25)]:
        out.append(f"| {ppsf:,} | {ppsf * sqft:,.0f} | {ra} of {na} | {ta:.1f} | {rb} of {nb} | {tb:.1f} |")
    out += ["", "The rank is a sorting aid, not an appraisal: it says how buyers using these criteria would compare "
            "this home with the ones for sale today, and it moves when listings come and go."]
    report = config.DATA_DIR / "seller_price_report.md"
    report.write_text("\n".join(out) + "\n", encoding="utf-8")
    print("\n".join(out[:out.index("## Sweep")]))
    print(f"\nReport: {report}")


if __name__ == "__main__":
    main()
