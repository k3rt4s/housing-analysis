"""Adds one subject listing read from a JSON file to the scored set and re-ranks House A and House B with it included."""
import csv
import os
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config  # noqa: E402
import rerank_preferences as rp  # noqa: E402

# Run: python src/add_listing.py [--coords-only]
# Reads the subject listing from SUBJECT_FILE (default subject.json; see examples/subject.example.json).
# Env: SUBJECT_PRICE (overrides the file's price, used by run_scenarios.py), SUBJECT_SUFFIX (output name suffix,
# default _subject), SCORED (the scored CSV to copy and extend, default scored_full.csv).
# --coords-only stops after step 2 (coordinates and the scored copy), so parcel_lookup.py and build_comp_values.py
# can include the subject before the first ranking.

subject = config.load_subject()
MLS = subject["mls"]
PRICE = float(os.environ.get("SUBJECT_PRICE") or subject["price"])
SUFFIX = os.environ.get("SUBJECT_SUFFIX", "_subject")
SQFT = float(subject["sqft"])
RENT = float(subject["rent"])  # monthly rent estimate for the subject
TAX = float(subject["tax"])  # actual annual property tax
CITY = subject.get("city", "")
LOOKS_YEAR = int(subject.get("looks_year") or subject.get("year") or 0)  # build year used for looks only (e.g. a remodel year)
SCORED_IN = os.environ.get("SCORED", "scored_full.csv")


def inputs_from_research():
    """Return (insurance default, share of rent kept after vacancy, maintenance and management) from research_inputs.json."""
    import json
    path = config.DATA_DIR / "research_inputs.json"
    if not path.is_file():
        return 1500.0, 1 - 0.08 - 0.05 - 0.10
    sc = json.loads(path.read_text(encoding="utf-8-sig")).get("scalars", {})

    def v(name, default):
        item = sc.get(name) or {}
        return float(item["value"]) if item.get("value") is not None else default
    keep = 1 - (v("vacancy_pct", 8) + v("maintenance_pct_of_rent", 5) + v("management_pct_of_rent", 10)) / 100
    return v("insurance_annual_townhome", 1500.0), keep


def main():
    default_ins, keep = inputs_from_research()
    insurance = float(subject.get("insurance") or default_ins)

    # 1. Coordinates from Google Places
    coords_path = rp.GEO / "listing_coords.csv"
    coords = rp.read_csv(coords_path)
    if not any(c["mls"] == MLS for c in coords):
        key = config.google_key()
        query = f"{subject['address']}, {CITY}, {subject.get('state', config.STATE)} {subject['zip']}"
        res = rp.post("https://places.googleapis.com/v1/places:searchText", {"textQuery": query}, key,
                      "places.location,places.formattedAddress")
        p = res["places"][0]
        print("Geocoded:", p["formattedAddress"], p["location"])
        words = subject["address"].split()
        street_word = words[1] if len(words) > 1 else words[0]
        if street_word.lower() not in p["formattedAddress"].lower():
            sys.exit("Geocode did not match the address; stopping.")
        fields = list(coords[0].keys()) if coords else ["mls", "address", "city", "zip", "lat", "lon", "match_type", "matched_address"]
        row = {k: "" for k in fields}
        row.update({"mls": MLS, "address": subject["address"], "city": CITY, "zip": subject["zip"],
                    "lat": p["location"]["latitude"], "lon": p["location"]["longitude"],
                    "match_type": "google places", "matched_address": p["formattedAddress"]})
        with open(coords_path, "a", newline="", encoding="utf-8") as fh:
            csv.DictWriter(fh, fieldnames=fields).writerow(row)
    else:
        print("Coordinates already present.")

    # 2. Scored copy with the new row
    rows = rp.read_csv(rp.BASE / SCORED_IN)
    rows = [r for r in rows if r["mls"] != MLS]
    noi = round(RENT * 12 * keep - TAX - insurance)
    list_date = subject.get("list_date") or date.today().isoformat()
    dom = max(0, (date.today() - date.fromisoformat(list_date)).days)
    baths = float(subject.get("baths") or 0)
    new = {k: "" for k in rows[0].keys()}
    new.update({"mls": MLS, "status": subject.get("status", "Active"), "address": subject["address"], "zip": subject["zip"],
                "community": subject["community"], "price": str(PRICE), "hoa": str(float(subject.get("hoa") or 0)),
                "year": str(LOOKS_YEAR), "beds": str(int(subject.get("beds") or 0)),
                "full_baths": str(int(baths)), "half_baths": "1" if baths % 1 else "0",
                "garage": str(int(subject.get("garage") or 0)), "sqft": str(SQFT),
                "ppsf": str(round(PRICE / SQFT, 2)), "list_date": list_date, "dom": str(dom),
                "deal_score": str(round(min(dom, 365) / 30, 1)),  # no same-bedroom peer comparison for a hand-added row
                "rental_status": "not stated", "est_rent": str(int(RENT)), "tax_annual": str(int(TAX)),
                "noi_annual": str(noi), "cap_rate_pct": str(round(100 * noi / PRICE, 2)),
                "rent_src": "subject file", "rent_comp_n": "",
                "estimate_inputs": "subject row: rent, tax and insurance from the subject file; looks year set for looks only"})
    new = {k: v for k, v in new.items() if k in rows[0]}
    rows.append(new)
    out = rp.BASE / f"scored_full{SUFFIX}.csv"
    with open(out, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    print("NOI", noi, "cap", new["cap_rate_pct"], "->", out)
    if "--coords-only" in sys.argv:
        return

    # 3. Re-rank. Routes for every other listing come from the cache; only this one is fetched.
    os.environ["SCORED"], os.environ["RANK_SUFFIX"] = out.name, SUFFIX
    rp.main()

    for house in ("A", "B"):
        ranked = rp.read_csv(rp.GEO / f"preference_rank_{house}{SUFFIX}.csv")
        for i, c in enumerate(ranked, 1):
            if c["mls"] == MLS:
                print(f"House {house}: rank {i} of {len(ranked)} total {c['total']} money {c['s_money']} "
                      f"hwy {c['s_highway']} dine {c['s_dining']} looks {c['s_looks']} highway {c['i65_am_min']}/"
                      f"{c['i65_pm_min']} min, {c['i65_dist_mi']} mi; grocery {c['grocery_mi']} mi "
                      f"rest1mi {c['restaurants_1mi']}")
        print(f"House {house} top 5:", [(c["mls"], c["community"], c["total"]) for c in ranked[:5]])


if __name__ == "__main__":
    main()
