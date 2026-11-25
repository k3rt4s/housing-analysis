"""Builds comp_values.csv: each listing's 12-month sold-comp value from same-community, same-type sales in sold_comps_12mo.csv."""
import csv
import json
import os
import re
import statistics
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config  # noqa: E402

# Method (no sold square footage exists in the public data):
# 1. Community key: subdivision name lowercased, cut at the first digit, trailing sec/ph/pb words and condo/townhome
#    words dropped ("Example Park Sec 30 Pb 41 Pg 94" -> "example park"). comp_aliases.json (optional, in DATA_DIR,
#    {"listing community key": "sold-record key"}) maps listing communities whose sold records use another name.
# 2. Type: each matched sale in a ZIP the parcel layer covers (config.PARCEL_ZIPS) is looked up on the parcel layer
#    by street address. Detached land-use codes are detached, attached codes attached, no parcel match is a condo
#    (condo buildings sit on one shared parcel). Lookups cache in raw/comp_parcels.json. Owner fields are never
#    requested. Outside the parcel layer, or with PARCEL_URL empty, the type is "unknown" and matches any listing type.
# 3. Listing type: detached if in house_type.csv, attached if its parcel (parcel_info.csv) land use is an attached code,
#    else condo. Comps for a listing (price >= MIN_PRICE, which drops non-arm's-length transfers; sale type equal to the
#    listing's or unknown; sold price within BAND x of the asking price, which keeps a cheap condo from being compared
#    with a much dearer house in the same subdivision):
#    a. street basis: sales in the same zip on a street that holds an active listing of the same community and type
#       (condo and townhome complexes sit on their own streets, so this is the closest product match);
#    b. community basis, used when (a) has fewer than MIN_STREET_N (5): sales in the same community key;
#    c. if (b) has fewer than MIN_N, the same with condo and townhome treated as one type.
# 4. comp_est_value = median sold price x (listing sqft / typical sqft) ^ SIZE_ELASTICITY (0.7), where typical sqft is
#    the median sqft of active listings of the same type under the same community name. With one active listing the
#    size factor is 1. Needs MIN_N comps.
# Every sale used for every listing is also written to comp_sales.csv (mls, basis, week_of, price, address,
# subdivision, city, zip, sale_type) for the scenario report.
# rerank_preferences.py (COMPS=1) turns this into comp_ratio = price / comp_est_value, lower is better.
#
# Env: SCORED (default scored_full_subject.csv if present, else scored_full.csv), MIN_N (3), MIN_PRICE (150000),
# BAND (2.0), MIN_STREET_N (5), SIZE_ELASTICITY (0.7).

DATA = config.DATA_DIR
SOLD = DATA / "sold_comps_12mo.csv"
OUT = DATA / "comp_values.csv"
DETAIL = DATA / "comp_sales.csv"  # every sale used for every listing, for the scenario report
CACHE = config.RAW / "comp_parcels.json"
ALIASES_FILE = DATA / "comp_aliases.json"
PARCEL_URL = config.PARCEL_URL
MIN_N = int(os.environ.get("MIN_N", "3"))
MIN_PRICE = float(os.environ.get("MIN_PRICE", "150000"))
BAND = float(os.environ.get("BAND", "2.0"))
MIN_STREET_N = int(os.environ.get("MIN_STREET_N", "5"))
ELASTICITY = float(os.environ.get("SIZE_ELASTICITY", "0.7"))  # price rises about 0.7 percent per 1 percent more sq ft
PARCEL_ZIPS = config.PARCEL_ZIPS
DROP = {"sec", "section", "ph", "phase", "pb", "pg", "rev", "resub", "lot", "condos", "condo", "condominium",
        "condominiums", "townhomes", "townhome", "homes", "the", "unit", "bldg", "pod", "amended", "amd", "add"}
# Listing community key -> sold-record community key, where the names differ. Add entries as they are found.
ALIASES = json.loads(ALIASES_FILE.read_text(encoding="utf-8-sig")) if ALIASES_FILE.is_file() else {}
SUFFIX = {"drive": "dr", "lane": "ln", "circle": "cir", "court": "ct", "boulevard": "blvd", "avenue": "ave",
          "street": "st", "road": "rd", "place": "pl", "trail": "trl", "way": "way", "pike": "pk", "pkwy": "pkwy"}


def street(addr):
    a = re.sub(r"(\s*#|\s+(?:unit|apt|ste|bldg)\s).*$", "", (addr or "").lower() + " ")
    toks = re.sub(r"[^a-z0-9 ]", " ", a).split()
    if toks and toks[0][0].isdigit():
        toks = toks[1:]
    while toks and toks[-1][0].isdigit():  # trailing unit number, e.g. "example dr 306"
        toks.pop()
    toks = [SUFFIX.get(t, t) for t in toks]
    return " ".join(toks)


def ckey(s):
    s = (s or "").lower().replace("@", " at ").replace("&", " and ")
    s = re.split(r"\d", s)[0]
    s = re.sub(r"[^a-z/ ]", " ", s)
    toks = s.split()
    while toks and toks[-1] in DROP:
        toks.pop()
    toks = [t for t in toks if t not in {"condos", "condo", "condominium", "condominiums", "townhomes"}]
    k = " ".join(toks)
    return ALIASES.get(k, k)


def num(x):
    try:
        return float(str(x).replace(",", "").replace("$", ""))
    except (TypeError, ValueError):
        return None


def parcel_type(addr, cache):
    a = " ".join(addr.upper().split())
    if a in cache:
        return cache[a]
    m = re.match(r"(\d+)\s+(\S+)", a)
    if not m:
        cache[a] = "unknown"
        return "unknown"
    like = f"{m.group(1)} {m.group(2)}".replace("'", "''").replace("%", "").replace("_", "")
    # PROP_STREE is the street-address field of the Franklin layer; change it with PARCEL_URL for another county.
    q = {"where": f"PROP_STREE LIKE '{like}%'", "outFields": "PROP_STREE,LU1", "returnGeometry": "false", "f": "json"}
    try:
        req = urllib.request.Request(PARCEL_URL + "?" + urllib.parse.urlencode(q), headers={"User-Agent": "house-search-geo/1.0"})
        feats = json.loads(urllib.request.urlopen(req, timeout=40).read()).get("features", [])
    except Exception as e:  # noqa: BLE001 - leave unknown, retried next run
        print("parcel error", type(e).__name__)
        return "unknown"
    lus = {(f["attributes"].get("LU1") or "").strip() for f in feats}
    if not feats:
        t = "condo"
    elif lus & config.DETACHED_CODES:
        t = "detached"
    elif lus & config.ATTACHED_CODES:
        t = "attached"
    else:
        t = "condo"
    cache[a] = t
    time.sleep(0.3)
    return t


def read_csv(path):
    with open(path, encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


def main():
    if not SOLD.is_file():
        sys.exit(f"STOP: {SOLD} not found. Run fetch_sold_comps.py first (or supply your own sold-sales CSV with the same columns).")
    listings = read_csv(DATA / os.environ.get("SCORED", config.scored_default()))
    ht = DATA / "house_type.csv"
    house_type = {r["mls"] for r in read_csv(ht)} if ht.exists() else set()
    sold = [r for r in read_csv(SOLD) if (num(r["price"]) or 0) >= MIN_PRICE]
    for r in sold:
        r["key"] = ckey(r["subdivision"])
    config.RAW.mkdir(parents=True, exist_ok=True)
    cache = json.load(open(CACHE, encoding="utf-8")) if CACHE.exists() else {}

    pi = DATA / "parcel_info.csv"
    pinfo = {r["mls"]: r for r in read_csv(pi)} if pi.exists() else {}
    for r in listings:
        r["key"] = ckey(r["community"])
        r["street"] = street(r["address"])
        lu = (pinfo.get(r["mls"], {}).get("lu1") or "").strip()
        r["ltype"] = "detached" if r["mls"] in house_type else ("attached" if lu in config.ATTACHED_CODES else "condo")
    streets = {}
    for r in listings:
        streets.setdefault((r["community"], r["ltype"]), set()).add((r["zip"], r["street"]))
    all_streets = {zs for v in streets.values() for zs in v}

    wanted = {r["key"] for r in listings}
    for s in sold:
        s["street"] = street(s["address"])
        if s["key"] in wanted or (s["zip"], s["street"]) in all_streets:
            use_parcel = PARCEL_URL and s["zip"] in PARCEL_ZIPS
            s["ptype"] = parcel_type(s["address"], cache) if use_parcel else "unknown"
    json.dump(cache, open(CACHE, "w", encoding="utf-8"), indent=0)

    out, detail = [], []
    for r in listings:
        lp = num(r["price"])
        my_streets = streets[(r["community"], r["ltype"])]

        def ok(s, loose=False):
            pt = s.get("ptype", "unknown")
            same = pt in ("unknown", r["ltype"]) or (loose and {pt, r["ltype"]} <= {"condo", "attached"})
            if not same:
                return False
            sp = num(s["price"])
            return not lp or (lp / BAND <= sp <= lp * BAND)
        used = [s for s in sold if (s["zip"], s["street"]) in my_streets and ok(s)]
        basis = "street"
        if len(used) < MIN_STREET_N:
            used = [s for s in sold if s["key"] == r["key"] and ok(s)]
            basis = "community"
        if len(used) < MIN_N:
            used = [s for s in sold if s["key"] == r["key"] and ok(s, loose=True)]
            basis = "community, condo or townhome"
        comps = [num(s["price"]) for s in used]
        for s in used:
            detail.append({"mls": r["mls"], "basis": basis, "week_of": s["week_of"], "price": round(num(s["price"])),
                           "address": s["address"], "subdivision": s["subdivision"], "city": s["city"], "zip": s["zip"],
                           "sale_type": s.get("ptype", "unknown")})
        peers = [num(x["sqft"]) for x in listings if x["community"] == r["community"] and x["ltype"] == r["ltype"] and num(x["sqft"])]
        typical = statistics.median(peers) if peers else None
        row = {"mls": r["mls"], "community": r["community"], "comp_key": r["key"], "comp_type": r["ltype"], "comp_basis": basis,
               "comp_n": len(comps), "comp_median": "", "comp_low": "", "comp_high": "", "typical_sqft": typical or "",
               "comp_est_value": ""}
        if len(comps) >= MIN_N:
            med = statistics.median(comps)
            sq = num(r["sqft"])
            est = med * (sq / typical) ** ELASTICITY if sq and typical else med
            row.update({"comp_median": round(med), "comp_low": round(min(comps)), "comp_high": round(max(comps)),
                        "comp_est_value": round(est)})
        out.append(row)

    with open(OUT, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(out[0].keys()))
        w.writeheader()
        w.writerows(out)
    with open(DETAIL, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=["mls", "basis", "week_of", "price", "address", "subdivision", "city", "zip", "sale_type"])
        w.writeheader()
        w.writerows(detail)
    have = [o for o in out if o["comp_est_value"] != ""]
    print(f"listings {len(out)}, with comps {len(have)}")
    for o in sorted(out, key=lambda o: o["comp_key"]):
        print(o["mls"], o["comp_key"][:24], o["comp_type"], o["comp_basis"], "n", o["comp_n"], "med", o["comp_median"], "est", o["comp_est_value"])
    unmatched = sorted({o["comp_key"] for o in out if o["comp_n"] == 0})
    print("no sales matched:", unmatched)


if __name__ == "__main__":
    main()
