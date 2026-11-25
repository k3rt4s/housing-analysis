"""Scores a listings-export CSV for deal quality (buy-to-live) and rental return (buy-to-rent), writing scored_baseline.csv and scored_full.csv."""
import argparse
import csv
import json
import os
import statistics
import sys
from datetime import date, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config  # noqa: E402

# Run: python src/score_listings.py [--phase baseline|full]
# Input (in DATA_DIR):
#   listings.csv (env LISTINGS_FILE)   the listings export; columns are listed in README.md
#   research_inputs.json               phase 2 only; see examples/research_inputs.example.json
#   communities.json                   optional, [["text in Subdivision", "community name"], ...], first match wins
#   price_updates.json                 optional, {"<mls>": new_price}, for price cuts reported after the export
# Output (in DATA_DIR): scored_baseline.csv (phase 1), scored_full.csv (phase 2).
# Phase 1 (baseline) needs no research inputs: days on market, price per sq ft against the median of same-bedroom
# listings in the community, and a deal score (months listed, capped at 12, plus half the percent below that
# median, plus 2 for a known cut). Peers are same-bedroom because larger units carry a lower price per sq ft.
# Phase 2 (full) adds rent, PITI plus HOA, cash flow, cap rate and cash-on-cash under two loans:
# a low-down-payment (FHA-style) owner-occupied loan and a conventional loan.
# Rent is the bedroom-count figure scaled by size: value * (sqft / ref_sqft) ** rent_size_elasticity.
# Phase 2 stops and lists what is missing when any required input has no value, so a blank never
# becomes a silent zero. An input whose status is not "sourced" is used and named in estimate_inputs.

SRC = config.DATA_DIR / config.LISTINGS_FILE
INPUTS = config.DATA_DIR / "research_inputs.json"
COMMUNITIES_FILE = config.DATA_DIR / "communities.json"
PRICE_UPDATES_FILE = config.DATA_DIR / "price_updates.json"
# Days on market is counted to this date (env AS_OF, YYYY-MM-DD; default today).
AS_OF = date.fromisoformat(os.environ["AS_OF"]) if os.environ.get("AS_OF") else date.today()
LIST_DATE_FORMAT = os.environ.get("LIST_DATE_FORMAT", "%m/%d/%Y")
# Text in the RentalPolicies column that marks long-term rental as allowed (MLS wording; change for your MLS).
RENTAL_ALLOWED_TEXT = os.environ.get("RENTAL_ALLOWED_TEXT", "Long-Term Allowed")

# Scalar inputs phase 2 cannot run without. Rent, tax rate and HOA rental status are keyed tables.
REQUIRED = [
    "rate_30yr_fha_pct", "rate_30yr_conventional_pct",
    "fha_down_pct", "fha_upfront_mip_pct", "fha_annual_mip_pct",
    "conventional_down_pct", "closing_cost_pct",
    "assessment_ratio_pct", "appraisal_to_price_ratio",
    "insurance_annual_condo", "insurance_annual_townhome",
    "vacancy_pct", "maintenance_pct_of_rent", "management_pct_of_rent",
    "rent_size_elasticity",
]


def read_json(path, default):
    return json.loads(path.read_text(encoding="utf-8-sig")) if path.is_file() else default


COMMUNITIES = read_json(COMMUNITIES_FILE, [])
PRICE_UPDATES = {str(k): v for k, v in read_json(PRICE_UPDATES_FILE, {}).items()}


def community(subdivision: str) -> str:
    """Map a Subdivision value to a community name through communities.json, else use the subdivision itself."""
    for needle, name in COMMUNITIES:
        if needle.lower() in subdivision.lower():
            return name
    return subdivision.strip() or "Unknown"


def num(value: str):
    value = (value or "").strip().replace(",", "").replace("$", "")
    return float(value) if value else None


def load():
    if not SRC.is_file():
        sys.exit(f"STOP: listings export not found at {SRC}. Put your CSV there (see README.md).")
    rows = []
    with SRC.open(newline="", encoding="utf-8-sig") as handle:
        for raw in csv.DictReader(handle):
            raw = {k.strip(): (v or "").strip() for k, v in raw.items() if k}
            mls = raw["MlsNumber"]
            price = num(raw.get("ListPrice"))
            if mls in PRICE_UPDATES:
                price = float(PRICE_UPDATES[mls])
            sqft = num(raw.get("SqFtTotal"))
            listed = datetime.strptime(raw["ListDate"], LIST_DATE_FORMAT).date()
            sub = raw.get("Subdivision", "")
            comm = community(sub)
            rows.append({
                "mls": mls,
                "status": raw.get("ListingStatus", ""),
                "address": raw.get("Address", ""),
                "city": raw.get("City", ""),
                "zip": raw.get("ZipCode", ""),
                "subdivision": sub,
                "community": comm,
                "price": price,
                "hoa": num(raw.get("AssociationFee")) or 0.0,
                "hoa_stated": bool((raw.get("AssociationFee") or "").strip()),
                "year": int(num(raw.get("YearBuilt")) or 0),
                "beds": int(num(raw.get("TotalBedrooms")) or 0),
                "full_baths": int(num(raw.get("TotalFullBaths")) or 0),
                "half_baths": int(num(raw.get("TotalHalfBaths")) or 0),
                "garage": int(num(raw.get("GarageSpaces")) or 0),
                "list_date": listed,
                "dom": (AS_OF - listed).days,
                "rental_policy": raw.get("RentalPolicies", ""),
                "sqft": sqft,
                "ppsf": round(price / sqft, 2) if price and sqft else None,
            })
    return rows


def add_baseline(rows):
    by_comm = {}
    for row in rows:
        if row["ppsf"]:
            by_comm.setdefault(row["community"], []).append(row["ppsf"])
    for row in rows:
        peers = by_comm.get(row["community"], [])
        row["comm_n"] = len(peers)
        row["comm_median_ppsf"] = round(statistics.median(peers), 2) if peers else None
        if row["ppsf"] and len(peers) >= 2:
            row["ppsf_vs_comm_pct"] = round(100 * (row["ppsf"] / row["comm_median_ppsf"] - 1), 1)
        else:
            row["ppsf_vs_comm_pct"] = None
        same = [r["ppsf"] for r in rows
                if r["community"] == row["community"] and r["beds"] == row["beds"] and r["ppsf"]]
        row["peer_n"] = len(same)
        row["peer_median_ppsf"] = round(statistics.median(same), 2) if same else None
        row["ppsf_vs_peer_pct"] = (round(100 * (row["ppsf"] / row["peer_median_ppsf"] - 1), 1)
                                   if row["ppsf"] and len(same) >= 2 else None)
        row["price_cut_known"] = "yes" if row["mls"] in PRICE_UPDATES else ""
        row["deal_score"] = round(min(row["dom"], 365) / 30
                                  + (-(row["ppsf_vs_peer_pct"] or 0)) / 2
                                  + (2 if row["price_cut_known"] else 0), 1)
    allowed = {r["community"] for r in rows if RENTAL_ALLOWED_TEXT in r["rental_policy"]}
    for row in rows:
        if RENTAL_ALLOWED_TEXT in row["rental_policy"]:
            row["rental_status"] = "allowed per this listing"
        elif row["community"] in allowed:
            row["rental_status"] = "allowed per another listing in the community"
        else:
            row["rental_status"] = "not stated"
    return rows


def load_inputs():
    """Return (scalars, tables, estimates) from research_inputs.json, or stop naming what is missing."""
    if not INPUTS.is_file():
        sys.exit(f"STOP: {INPUTS} not found. Copy examples/research_inputs.example.json there and replace the values.")
    data = json.loads(INPUTS.read_text(encoding="utf-8-sig"))
    scalars, estimates, missing = {}, set(), []
    for key in REQUIRED:
        item = data.get("scalars", {}).get(key) or {}
        if item.get("value") is None:
            missing.append(key)
            continue
        scalars[key] = float(item["value"])
        if item.get("status") != "sourced":
            estimates.add(key)
    tables = {}
    for name in ("rent", "tax_rate_per_100", "hoa_rental"):
        tables[name] = {k: v for k, v in data.get(name, {}).items() if not k.startswith("_")}
        # hoa_rental may be empty: a row then keeps the status its own listing field gives it.
        if not tables[name] and name != "hoa_rental":
            missing.append(name + " (table is empty)")
    if missing:
        sys.exit("STOP: research_inputs.json has no value for: " + ", ".join(missing))
    return scalars, tables, estimates


def monthly_payment(principal, annual_rate_pct, years=30):
    rate = annual_rate_pct / 100 / 12
    months = years * 12
    return principal * rate / (1 - (1 + rate) ** -months)


def add_returns(rows, scalars, tables, estimates):
    """Add rent, carrying cost and return columns to every row that has a price and a rent figure."""
    for row in rows:
        used = set(estimates)
        hoa_rule = tables["hoa_rental"].get(row["community"])
        if hoa_rule:
            row["rental_status"] = hoa_rule.get("value", "not stated")
            if hoa_rule.get("status") != "sourced":
                used.add("hoa_rental")
        row["excluded"] = "leasing forbidden" if row["rental_status"] == "forbidden" else ""

        rent_item = (tables["rent"].get(f"{row['community']}|{row['beds']}")
                     or tables["rent"].get(f"{row['zip']}|{row['beds']}")
                     or tables["rent"].get(f"all|{row['beds']}"))
        tax_item = (tables["tax_rate_per_100"].get(row["community"])
                    or tables["tax_rate_per_100"].get(row["city"]))
        if not row["price"] or not rent_item or not tax_item or rent_item.get("value") is None or tax_item.get("value") is None:
            row["excluded"] = row["excluded"] or "no price, rent or tax rate"
            continue
        if rent_item.get("status") != "sourced":
            used.add("rent")
        if tax_item.get("status") != "sourced":
            used.add("tax_rate")
        if not row["hoa_stated"]:
            used.add("hoa fee blank, taken as 0")

        price, rent = row["price"], float(rent_item["value"])
        if rent_item.get("ref_sqft") and row["sqft"]:
            rent *= (row["sqft"] / float(rent_item["ref_sqft"])) ** scalars["rent_size_elasticity"]
        # A unit with no garage and two bedrooms or fewer is insured as a condo; everything else as a townhome or house.
        is_condo = row["garage"] == 0 and row["beds"] <= 2
        insurance = scalars["insurance_annual_condo" if is_condo else "insurance_annual_townhome"]
        tax = (price * scalars["appraisal_to_price_ratio"] * scalars["assessment_ratio_pct"] / 100
               * float(tax_item["value"]) / 100)
        gross = rent * 12
        operating = (tax + insurance + row["hoa"] * 12
                     + gross * (scalars["maintenance_pct_of_rent"] + scalars["management_pct_of_rent"]) / 100)
        noi = gross * (1 - scalars["vacancy_pct"] / 100) - operating
        closing = price * scalars["closing_cost_pct"] / 100

        fha_base = price * (1 - scalars["fha_down_pct"] / 100)
        fha_debt = (monthly_payment(fha_base * (1 + scalars["fha_upfront_mip_pct"] / 100), scalars["rate_30yr_fha_pct"])
                    + fha_base * scalars["fha_annual_mip_pct"] / 100 / 12)
        conv_base = price * (1 - scalars["conventional_down_pct"] / 100)
        conv_debt = monthly_payment(conv_base, scalars["rate_30yr_conventional_pct"])
        fixed_monthly = tax / 12 + insurance / 12 + row["hoa"]
        keep = 1 - (scalars["vacancy_pct"] + scalars["maintenance_pct_of_rent"]
                    + scalars["management_pct_of_rent"]) / 100

        row.update({
            "est_rent": round(rent),
            "tax_annual": round(tax),
            "noi_annual": round(noi),
            "cap_rate_pct": round(100 * noi / price, 2),
            "fha_piti_hoa": round(fha_debt + fixed_monthly),
            "fha_cash_flow_mo": round(noi / 12 - fha_debt),
            "fha_breakeven_rent": round((fha_debt + fixed_monthly) / keep),
            "fha_cash_in": round(price - fha_base + closing),
            "fha_coc_pct": round(100 * (noi - fha_debt * 12) / (price - fha_base + closing), 2),
            "conv_piti_hoa": round(conv_debt + fixed_monthly),
            "conv_cash_flow_mo": round(noi / 12 - conv_debt),
            "conv_cash_in": round(price - conv_base + closing),
            "conv_coc_pct": round(100 * (noi - conv_debt * 12) / (price - conv_base + closing), 2),
            "estimate_inputs": "; ".join(sorted(used)),
        })
    return rows


def write(rows, name, columns):
    out = config.data_file(name)
    with out.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=columns, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)
    return out


BASE_COLS = ["mls", "status", "address", "zip", "community", "price", "hoa", "year", "beds",
             "full_baths", "half_baths", "garage", "sqft", "ppsf", "comm_median_ppsf", "comm_n",
             "ppsf_vs_comm_pct", "peer_median_ppsf", "peer_n", "ppsf_vs_peer_pct",
             "list_date", "dom", "price_cut_known", "deal_score",
             "rental_policy", "rental_status"]
FULL_COLS = BASE_COLS + ["excluded", "est_rent", "tax_annual", "noi_annual", "cap_rate_pct",
                         "fha_piti_hoa", "fha_cash_flow_mo", "fha_breakeven_rent", "fha_cash_in", "fha_coc_pct",
                         "conv_piti_hoa", "conv_cash_flow_mo", "conv_cash_in", "conv_coc_pct",
                         "estimate_inputs"]


def print_baseline(rows):
    print(f"{'community':22} {'n':>2} {'med $/sf':>8} {'min price':>9} {'max price':>9} {'max dom':>7}")
    seen = {}
    for row in rows:
        seen.setdefault(row["community"], []).append(row)
    for name, group in sorted(seen.items()):
        prices = [r["price"] for r in group if r["price"]]
        med = group[0]["comm_median_ppsf"]
        print(f"{name:22} {len(group):>2} {med if med else 0:>8.0f} {min(prices) if prices else 0:>9.0f} "
              f"{max(prices) if prices else 0:>9.0f} {max(r['dom'] for r in group):>7}")
    print("\nLongest on market (active):")
    active = [r for r in rows if r["status"] == "Active"]
    for row in sorted(active, key=lambda r: -r["dom"])[:15]:
        print(f"  {row['dom']:>4}d  {row['mls']}  {row['address']:26} {row['community']:22} "
              f"${row['price'] or 0:>9,.0f}  {row['ppsf'] or 0:>6.0f}/sf  vs comm {row['ppsf_vs_comm_pct']}%")
    for label, group in (("all", active), ("3 beds or more", [r for r in active if r["beds"] >= 3])):
        print(f"\nTop deal score, active, {label}:")
        for row in sorted([r for r in group if r["price"]], key=lambda r: -r["deal_score"])[:10]:
            print(f"  {row['deal_score']:>5}  {row['mls']}  {row['address']:24} {row['community']:22} {row['beds']}bd "
                  f"${row['price']:>9,.0f}  {row['dom']:>4}d  {row['ppsf'] or 0:>4.0f}/sf vs same-bed peers "
                  f"{row['ppsf_vs_peer_pct']}% (n={row['peer_n']}) built {row['year']} hoa {row['hoa']:.0f}")


def print_full(rows):
    ranked = [r for r in rows if r["status"] == "Active" and not r["excluded"] and "cap_rate_pct" in r]
    print(f"scored={len(ranked)} excluded={sum(1 for r in rows if r['excluded'])}")
    print("\nTop 25 active by cap rate:")
    for row in sorted(ranked, key=lambda r: -r["cap_rate_pct"])[:25]:
        print(f"  {row['mls']}  {row['community']:22} {row['beds']}bd ${row['price']:>9,.0f} hoa {row['hoa']:>4.0f} "
              f"rent {row['est_rent']:>5} cap {row['cap_rate_pct']:>5}%  FHA piti {row['fha_piti_hoa']:>5} "
              f"cf {row['fha_cash_flow_mo']:>6} be {row['fha_breakeven_rent']:>5}  conv cf {row['conv_cash_flow_mo']:>6} "
              f"CoC {row['conv_coc_pct']:>6}%  {row['dom']:>3}d [{row['rental_status']}]")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--phase", default="baseline", choices=["baseline", "full"])
    args = parser.parse_args()
    rows = add_baseline(load())
    ordered = sorted(rows, key=lambda r: (r["community"], r["price"] or 0))
    if args.phase == "baseline":
        out = write(ordered, "scored_baseline.csv", BASE_COLS)
        print(f"rows={len(rows)} -> {out}")
        print_baseline(rows)
        return
    scalars, tables, estimates = load_inputs()
    add_returns(rows, scalars, tables, estimates)
    out = write(ordered, "scored_full.csv", FULL_COLS)
    print(f"rows={len(rows)} -> {out}")
    print_full(rows)


if __name__ == "__main__":
    main()
