"""Re-ranks buy-to-live (House A) and buy-to-rent (House B) listings with rush-hour drive times, OSM amenities, build-year looks and the researched weights."""
import csv
import json
import math
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config  # noqa: E402

BASE = config.DATA_DIR
GEO = config.DATA_DIR  # kept as a separate name because add_listing.py uses both
RAW = config.RAW
CACHE = config.DATA_DIR / "routes_cache.json"


def next_tuesday_departures():
    """Return the Tuesday morning and evening rush-hour departure times (UTC, ISO) for the coming Tuesday.

    Env LOCAL_UTC_OFFSET_HOURS (default -6, US Central standard time), AM_HOUR (8) and PM_HOUR (17) set the local times.
    """
    offset = float(os.environ.get("LOCAL_UTC_OFFSET_HOURS", "-6"))
    today = date.today()
    d = today + timedelta(days=(1 - today.weekday()) % 7 or 7)
    out = {}
    for slot, hour in (("am", int(os.environ.get("AM_HOUR", "8"))), ("pm", int(os.environ.get("PM_HOUR", "17")))):
        out[slot] = (datetime(d.year, d.month, d.day, hour) - timedelta(hours=offset)).strftime("%Y-%m-%dT%H:%M:%SZ")
    return out


DEPARTURES = next_tuesday_departures()
# Base weights, points out of 100. House A = buy to live (best deal); House B = buy to rent (location and return).
WEIGHTS = {
    "A": {"money": 30, "highway": 27, "dining": 22, "looks": 21},
    "B": {"money": 40, "highway": 24, "dining": 20, "looks": 16},
}
# Noise penalty weight per house; 1.0 keeps the computed penalty. HOUSE_NOISE_B=0 drops it for the rental.
NOISE_SCALE = {"A": float(os.environ.get("HOUSE_NOISE_A", "1")), "B": float(os.environ.get("HOUSE_NOISE_B", "1"))}
# Per-listing penalty override from an on-site check, "A:<mls>=0.15;B:<mls>=0.1" (blank keeps the computed value).
NOISE_OVERRIDE = {(k.split(":")[0], k.split(":")[1]): float(v) for k, v in
                  (x.split("=") for x in os.environ.get("NOISE_OVERRIDE", "").split(";") if x)}
# Garage points out of 100 (0 = off); the other four weights shrink to make room.
# Score: 0 spaces 0, 1 space 0.5, 2 or more 1.0, attached or detached alike.
GARAGE_W = float(os.environ.get("GARAGE_W", "0"))
# Detached-house-and-yard points out of 100 per house (0 = off). Listings not in house_type.csv are condos or
# townhomes and score 0. Score = 0.6 for detached + 0.4 * min(lot acres, 0.5) / 0.5.
YARD_W = {"A": float(os.environ.get("YARD_W", "0")), "B": float(os.environ.get("YARD_W_B", "0"))}
# ERRANDS=1: the dining factor becomes everyday errands, 0.4 restaurant density + 0.3 grocery closeness
# + 0.3 shopping-center closeness, all by distance from the house; the anchor drive times drop out.
ERRANDS = os.environ.get("ERRANDS", "0") == "1"
NOT_SHOPPING = config.NOT_SHOPPING
# SHOP_BIGBOX=1: big-box stores (config.BIGBOX_NAMES, default Target, Walmart Supercenter, Costco, read from
# raw/groceries.json) count as shopping destinations beside the OSM shopping centers. Reason: a strip center anchored
# by a Target is often mapped only as the store, so a home one traffic light from it scored miles from shopping.
SHOP_BIGBOX = os.environ.get("SHOP_BIGBOX", "0") == "1"
# FLAT_NO_GARAGE=1: a listing typed flat in unit_type.csv scores 0 for garage, whatever GarageSpaces says. Use it
# where the export's garage count for flats means a shared or assigned space you do not want to credit; leave it off
# where the flats have shared parking garages that buyers count as a garage.
FLAT_NO_GARAGE = os.environ.get("FLAT_NO_GARAGE", "0") == "1"
# A_MONEY=tenyr: House A money is 10-year cost per sq ft, lower is better:
# (price + YEARS*12 * (HOA + upkeep)) / sq ft. Upkeep is UPKEEP_DETACHED a month for detached houses only
# (lawn, roof reserve, exterior), because a single-family HOA does not maintain the house and a condo or
# townhome HOA does. Days on market and the price-cut credit drop out; dom stays as a negotiating-room column.
# A_MONEY=deal (the default) uses the baseline deal score from score_listings.py instead.
A_MONEY = os.environ.get("A_MONEY", "deal")
UPKEEP_DETACHED = float(os.environ.get("UPKEEP_DETACHED", "200"))
YEARS = int(os.environ.get("TENYR_YEARS", "10"))
# COMPS=1: money blends in comp_ratio = price / comp_est_value (comp_values.csv from build_comp_values.py,
# 12 months of same-community, same-type sales), lower is better. COMP_BLEND is its share of the money score;
# it applies to both houses (comps are on or off for both, never one house only; COMP_HOUSES is kept only to
# reproduce older runs). Listings without comps keep their money score unchanged.
# Reason: verify the asking price against a year of sold comps.
COMPS = os.environ.get("COMPS", "0") == "1"
COMP_BLEND = float(os.environ.get("COMP_BLEND", "0.5"))
COMP_HOUSES = os.environ.get("COMP_HOUSES", "AB")
# HOA_IN=0: leave monthly carrying costs out of money. House A 10-year cost becomes price / sq ft (HOA and the
# matching detached upkeep both drop, so a house is not charged upkeep that a condo is excused from); House B cap
# rate adds the HOA back to NOI. Default 1 keeps HOA in. Reason: see results with and without HOA.
HOA_IN = os.environ.get("HOA_IN", "1") == "1"
# COND=1: looks = (1 - COND_BLEND) x build-year looks + COND_BLEND x condition score from condition.csv
# (remodeled 1.0, updated 0.7, original 0.4, needs_work 0.1). A build_year there replaces the listing's year for the
# build-year part. Unrated listings keep build-year looks. Reason: a remodeled and an original
# house of the same year should not score the same.
COND_ON = os.environ.get("COND", "0") == "1"
COND_BLEND = float(os.environ.get("COND_BLEND", "0.5"))
COND_SCORE = {"remodeled": 1.0, "updated": 0.7, "original": 0.4, "needs_work": 0.1}
# SCHOOLS=1: school points out of 100 for both houses (SCHOOL_W, default 15), from school_scores.csv
# (fetch_schools.py): the percentile of the mean rating of the zoned elementary, middle and high school. The base four
# shrink to make room, as for garage and yard. A listing with no rated school scores the middle (0.5). Default 0 leaves
# schools out. Reason: some buyers' children will attend the zoned schools and some will not, so run_scenarios.py
# ranks every case both ways.
SCHOOLS = os.environ.get("SCHOOLS", "0") == "1"
SCHOOL_W = float(os.environ.get("SCHOOL_W", "15")) if SCHOOLS else 0.0
# RAMP_DEST=onramp: highway minutes go to the surface-street start of the 4 nearest on-ramps (raw/i65_onramps.json,
# from fetch_onramps.py) instead of the motorway_junction nodes, which sit on the mainline. A router can reach a
# junction node only by driving the highway, so a listing beside an on-ramp could get a loop of several miles.
# Cached under "<mls>|<slot>|onramp"; road miles are stored as "dist:" keys for checking a time by hand (the ranking
# does not read them); anchor times still come from the junction-mode entries. Default "junction" keeps the older times; run_scenarios.py defaults to onramp.
RAMP_DEST = os.environ.get("RAMP_DEST", "junction")
# CONDO_PEN: points taken off the total, both houses, for a listing whose unit_type in unit_type.csv is "flat" (a
# one-level garden or flat condo in a shared building: shared halls, stairs or entries, or a unit above or below). A
# townhouse with its own front door is not penalized even when it is legally a condo regime, and a listing missing
# from unit_type.csv is not penalized. Reason: a flat is harder to resell and lives like an apartment, with shared
# central spaces and less privacy. Default 0 keeps the older ranking; run_scenarios.py uses 10 when the file exists.
CONDO_PEN = float(os.environ.get("CONDO_PEN", "0"))
B_MIN_YEAR = 1980  # old downtown condos dropped from House B (reserved; the filter is not applied in this script)
ANCHOR_QUERIES = config.ANCHORS
MI = 1609.344


def post(url, body, key, mask, timeout=60):
    req = urllib.request.Request(url, data=json.dumps(body).encode(), method="POST", headers={
        "Content-Type": "application/json", "X-Goog-Api-Key": key, "X-Goog-FieldMask": mask})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        msg = e.read().decode(errors="replace")
        msg = msg.replace(key, "<key>")
        sys.exit(f"Google API error {e.code} at {url}: {msg[:600]}")


def hav(a, b):
    la1, lo1, la2, lo2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    d = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 2 * 6371000 * math.asin(math.sqrt(d))


def pts(path):
    out = []
    for el in json.loads(path.read_text(encoding="utf-8")).get("elements", []):
        lat = el.get("lat", el.get("center", {}).get("lat"))
        lon = el.get("lon", el.get("center", {}).get("lon"))
        if lat is not None:
            out.append({"lat": lat, "lon": lon, "tags": el.get("tags", {})})
    return out


def seg_dist(p, a, b):
    # meters, local equirectangular projection
    k = math.cos(math.radians(p[0]))
    ax, ay = (a[1] - p[1]) * 111320 * k, (a[0] - p[0]) * 110540
    bx, by = (b[1] - p[1]) * 111320 * k, (b[0] - p[0]) * 110540
    dx, dy = bx - ax, by - ay
    L = dx * dx + dy * dy
    t = 0 if L == 0 else max(0, min(1, -(ax * dx + ay * dy) / L))
    return math.hypot(ax + t * dx, ay + t * dy)


def i65_geometry():
    """Return (segments, source) for the configured highway line, from OSM geometry, else a ramp-to-ramp line."""
    cache = RAW / "i65_geom.json"
    if not cache.exists():
        RAW.mkdir(parents=True, exist_ok=True)
        q = f'[out:json][timeout:90];way[highway=motorway][ref~"{config.HIGHWAY_REF}"]({config.BBOX});out geom;'
        for ep in ("https://overpass-api.de/api/interpreter", "https://overpass.kumi.systems/api/interpreter"):
            try:
                req = urllib.request.Request(ep, data=("data=" + urllib.parse.quote(q)).encode())
                with urllib.request.urlopen(req, timeout=120) as r:
                    cache.write_bytes(r.read())
                break
            except Exception as e:
                print(f"Highway geometry fetch failed at {ep}: {e}")
    if cache.exists():
        segs = []
        for el in json.loads(cache.read_text(encoding="utf-8")).get("elements", []):
            g = [(n["lat"], n["lon"]) for n in el.get("geometry", [])]
            segs += list(zip(g, g[1:]))
        if segs:
            return segs, "OSM highway geometry"
    ramps = sorted((r["lat"], r["lon"]) for r in pts(RAW / "i65_ramps.json"))
    return list(zip(ramps, ramps[1:])), "ramp-to-ramp approximation"


def pct_rank(vals):
    clean = sorted(v for v in vals if v is not None)
    n = len(clean)

    def f(v):
        if v is None or n < 2:
            return None
        lo = sum(1 for c in clean if c < v)
        eq = sum(1 for c in clean if c == v)
        return (lo + (eq - 1) / 2) / (n - 1)
    return f


def num(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def read_csv(path):
    with open(path, encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


def main():
    key = config.google_key()
    print("Key loaded (not shown).")

    coords = {r["mls"]: r for r in read_csv(GEO / "listing_coords.csv")}
    rows = read_csv(BASE / os.environ.get("SCORED", config.scored_default()))
    for r in rows:
        c = coords.get(r["mls"], {})
        r["lat"], r["lon"] = num(c.get("lat")), num(c.get("lon"))
        r["coord_src"] = "census" if r["lat"] is not None else ""
    # community centroid for unmatched
    by_comm = {}
    for r in rows:
        if r["lat"] is not None:
            by_comm.setdefault(r["community"].split()[0], []).append((r["lat"], r["lon"]))
    for r in rows:
        if r["lat"] is None:
            pool = by_comm.get(r["community"].split()[0])
            if pool:
                r["lat"] = sum(p[0] for p in pool) / len(pool)
                r["lon"] = sum(p[1] for p in pool) / len(pool)
                r["coord_src"] = "community centroid"

    active = [r for r in rows if r["lat"] is not None]
    unplaced = [r["mls"] + " " + r["address"] for r in rows if r["lat"] is None]

    ramps = pts(RAW / "i65_ramps.json")
    onramp_file = RAW / "i65_onramps.json"
    onramps = pts(onramp_file) if RAMP_DEST == "onramp" and onramp_file.exists() else []
    if RAMP_DEST not in ("junction", "onramp"):
        sys.exit(f"STOP: RAMP_DEST={RAMP_DEST!r}; use junction or onramp.")
    if RAMP_DEST == "onramp" and not onramp_file.exists():
        sys.exit(f"STOP: RAMP_DEST=onramp needs {onramp_file}; run fetch_onramps.py first.")
    if RAMP_DEST == "onramp" and not onramps:
        sys.exit(f"STOP: {onramp_file} has no on-ramp starts; read fetch_onramps.py's dropped list "
                 "(BBOX, HIGHWAY_REF, ONRAMP_MAX_EXIT_M).")
    rest = pts(RAW / "restaurants.json")
    groc = pts(RAW / "groceries.json")
    shops = [p for p in pts(RAW / "shopping_centers.json") if p["tags"].get("name") not in NOT_SHOPPING]
    if SHOP_BIGBOX:
        shops += [p for p in groc if p["tags"].get("name", "").startswith(config.BIGBOX_NAMES)]
    segs, seg_src = i65_geometry()
    print(f"Ramps {len(ramps)}, restaurants {len(rest)}, groceries {len(groc)}, highway line from {seg_src}")

    cache = json.loads(CACHE.read_text(encoding="utf-8")) if CACHE.exists() else {}
    if "anchors" not in cache:
        cache["anchors"] = {}
        for name, q in ANCHOR_QUERIES.items():
            res = post("https://places.googleapis.com/v1/places:searchText", {"textQuery": q}, key,
                       "places.displayName,places.location,places.formattedAddress")
            p = res["places"][0]
            cache["anchors"][name] = {"lat": p["location"]["latitude"], "lon": p["location"]["longitude"],
                                      "match": p["displayName"]["text"] + ", " + p.get("formattedAddress", "")}
        CACHE.write_text(json.dumps(cache, indent=1), encoding="utf-8")
    anchors = cache["anchors"]
    for n, a in anchors.items():
        print(f"Anchor {n}: {a['match']}")

    routes = cache.setdefault("routes", {})
    for i, r in enumerate(active):
        o = (r["lat"], r["lon"])
        near = sorted(ramps, key=lambda p: hav(o, (p["lat"], p["lon"])))[:4]
        dests = [(f"ramp:{p['tags'].get('ref', '?')}:{p['lat']:.5f}", p["lat"], p["lon"]) for p in near]
        dests += [(f"anchor:{n}", a["lat"], a["lon"]) for n, a in anchors.items()]
        jobs = [("", dests)]
        if RAMP_DEST == "onramp":
            near_on = sorted(onramps, key=lambda p: hav(o, (p["lat"], p["lon"])))[:4]
            jobs.append(("|onramp", [(f"ramp:{p['tags'].get('ref', '?')}:{p['lat']:.5f},{p['lon']:.5f}",
                                      p["lat"], p["lon"]) for p in near_on]))
        for (sfx, dl), (slot, dep) in ((j, s) for j in jobs for s in DEPARTURES.items()):
            ck = f"{r['mls']}|{slot}{sfx}"
            if ck in routes:
                continue
            body = {
                "origins": [{"waypoint": {"location": {"latLng": {"latitude": o[0], "longitude": o[1]}}}}],
                "destinations": [{"waypoint": {"location": {"latLng": {"latitude": d[1], "longitude": d[2]}}}} for d in dl],
                "travelMode": "DRIVE", "routingPreference": "TRAFFIC_AWARE", "departureTime": dep,
            }
            res = post("https://routes.googleapis.com/distanceMatrix/v2:computeRouteMatrix", body, key,
                       "originIndex,destinationIndex,duration,distanceMeters,condition")
            out = {}
            for el in res:
                if el.get("condition") == "ROUTE_EXISTS" and "duration" in el:
                    out[dl[el["destinationIndex"]][0]] = round(float(el["duration"].rstrip("s")) / 60, 1)
                    if sfx:
                        out["dist:" + dl[el["destinationIndex"]][0]] = round(el.get("distanceMeters", 0) / MI, 2)
            routes[ck] = out
            CACHE.write_text(json.dumps(cache, indent=1), encoding="utf-8")
            time.sleep(0.1)
        if (i + 1) % 10 == 0:
            print(f"Routes done for {i + 1}/{len(active)} listings")

    for r in active:
        o = (r["lat"], r["lon"])
        am, pm = routes.get(f"{r['mls']}|am", {}), routes.get(f"{r['mls']}|pm", {})
        if RAMP_DEST == "onramp":
            ram, rpm = routes.get(f"{r['mls']}|am|onramp", {}), routes.get(f"{r['mls']}|pm|onramp", {})
        else:
            ram, rpm = am, pm
        ramp_am = min((v for k, v in ram.items() if k.startswith("ramp")), default=None)
        ramp_pm = min((v for k, v in rpm.items() if k.startswith("ramp")), default=None)
        r["i65_am_min"], r["i65_pm_min"] = ramp_am, ramp_pm
        r["i65_peak_min"] = None if ramp_am is None or ramp_pm is None else round((ramp_am + ramp_pm) / 2, 1)
        for n in anchors:
            a_vals = [x for x in (am.get(f"anchor:{n}"), pm.get(f"anchor:{n}")) if x is not None]
            r[f"{n}_peak_min"] = round(sum(a_vals) / len(a_vals), 1) if a_vals else None
        r["center_peak_min"] = min((r[f"{n}_peak_min"] for n in anchors if r[f"{n}_peak_min"] is not None), default=None)
        d65 = min(seg_dist(o, a, b) for a, b in segs)
        r["i65_dist_mi"] = round(d65 / MI, 2)
        r["noise_pen"] = 0.5 if d65 <= 0.25 * MI else (0.5 * (0.5 * MI - d65) / (0.25 * MI) if d65 < 0.5 * MI else 0.0)
        dense = 0.0
        n1 = 0
        for p in rest:
            d = hav(o, (p["lat"], p["lon"])) / MI
            if d <= 1:
                n1 += 1
            dense += 1 if d <= 0.5 else (max(0.0, (2 - d) / 1.5) if d < 2 else 0)
        r["restaurants_1mi"] = n1
        r["dining_raw"] = min(dense, 80)
        r["grocery_mi"] = round(min(hav(o, (p["lat"], p["lon"])) for p in groc) / MI, 2)
        r["shopping_mi"] = round(min(hav(o, (p["lat"], p["lon"])) for p in shops) / MI, 2)
        y = num(r["year"]) or 1975
        r["looks"] = max(0.0, min(1.0, (y - 1975) / 50))

    ht_path = GEO / "house_type.csv"
    HOUSE_TYPE = {r["mls"]: r for r in read_csv(ht_path)} if ht_path.exists() else {}
    ut_path = GEO / "unit_type.csv"
    UNIT_TYPE = {r["mls"]: (r.get("unit_type") or "").strip().lower()
                 for r in read_csv(ut_path)} if ut_path.exists() else {}
    if CONDO_PEN and not UNIT_TYPE:
        sys.exit("STOP: CONDO_PEN is set but unit_type.csv is missing or empty in the data folder.")

    for r in active:
        price, sqft, hoa = num(r["price"]), num(r["sqft"]), num(r["hoa"]) or 0.0
        upkeep = UPKEEP_DETACHED if r["mls"] in HOUSE_TYPE else 0.0
        if not HOA_IN:
            hoa = upkeep = 0.0
            noi = num(r.get("noi_annual"))
            if noi is not None and price:
                r["cap_rate_pct"] = round((noi + 12 * (num(r["hoa"]) or 0.0)) / price * 100, 2)
        r["upkeep_mo"] = upkeep
        r["tenyr_cost"] = round(price + YEARS * 12 * (hoa + upkeep)) if price else None
        r["tenyr_ppsf"] = round(r["tenyr_cost"] / sqft, 2) if r["tenyr_cost"] and sqft else None

    COMP = {}
    if COMPS:
        COMP = {r["mls"]: r for r in read_csv(GEO / "comp_values.csv")}
    COND = {}
    if COND_ON and (GEO / "condition.csv").exists():
        COND = {r["mls"]: r for r in read_csv(GEO / "condition.csv")}
    for r in active:
        cv = COMP.get(r["mls"], {})
        est = num(cv.get("comp_est_value"))
        r["comp_n"] = cv.get("comp_n", "")
        r["comp_median"] = cv.get("comp_median", "")
        r["comp_est_value"] = round(est) if est else ""
        r["comp_ratio"] = round(num(r["price"]) / est, 3) if est and num(r["price"]) else None
        cd = COND.get(r["mls"])
        r["condition"] = cd["condition"] if cd else ""
        if cd and cd["condition"] in COND_SCORE:
            y = num(cd.get("build_year")) or num(r["year"]) or 1975
            yl = max(0.0, min(1.0, (y - 1975) / 50))
            r["looks"] = (1 - COND_BLEND) * yl + COND_BLEND * COND_SCORE[cd["condition"]]

    SCH = {}
    if SCHOOLS:
        sp = GEO / "school_scores.csv"
        if not sp.exists():
            sys.exit("STOP: SCHOOLS=1 needs school_scores.csv in the data folder; run src/fetch_schools.py first.")
        SCH = {r["mls"]: r for r in read_csv(sp)}
        if not any(num(r.get("school_score")) is not None for r in SCH.values()):
            sys.exit("STOP: SCHOOLS=1 but school_scores.csv has no ratings; set the ratings source and rerun fetch_schools.py.")
    for r in active:
        s = SCH.get(r["mls"], {})
        r["schools_zoned"] = " / ".join(x for x in (s.get("elementary"), s.get("middle"), s.get("high")) if x)
        r["school_raw"] = num(s.get("school_score"))

    def rank(cands, house, money_field):
        w = WEIGHTS[house]
        f_money = pct_rank([num(c[money_field]) for c in cands])
        f_hwy = pct_rank([c["i65_peak_min"] for c in cands])
        f_dine = pct_rank([c["dining_raw"] for c in cands])
        f_groc = pct_rank([c["grocery_mi"] for c in cands])
        f_ctr = pct_rank([c["center_peak_min"] for c in cands])
        f_shop = pct_rank([c["shopping_mi"] for c in cands])
        f_comp = pct_rank([c.get("comp_ratio") for c in cands])
        f_sch = pct_rank([c.get("school_raw") for c in cands])
        for c in cands:
            sv = f_sch(c.get("school_raw")) if SCHOOLS else None
            c["s_school"] = sv if sv is not None else (0.5 if SCHOOLS else 0.0)
            m = f_money(num(c[money_field]))
            h = f_hwy(c["i65_peak_min"])
            if money_field == "tenyr_ppsf":
                m = (1 - m) if m is not None else None
            c["s_money"] = m if m is not None else 0
            if COMPS and house in COMP_HOUSES and c.get("comp_ratio") is not None:
                c["s_money"] = (1 - COMP_BLEND) * c["s_money"] + COMP_BLEND * (1 - f_comp(c["comp_ratio"]))
            noise = NOISE_OVERRIDE.get((house, c["mls"]), c["noise_pen"]) * NOISE_SCALE[house]
            c["noise_used"] = round(noise, 3)
            c["s_highway"] = max(0.0, (1 - h) - noise) if h is not None else 0
            ctr = f_ctr(c["center_peak_min"])
            if ERRANDS:
                c["s_dining"] = 0.4 * f_dine(c["dining_raw"]) + 0.3 * (1 - f_groc(c["grocery_mi"])) + \
                    0.3 * (1 - f_shop(c["shopping_mi"]))
            else:
                c["s_dining"] = 0.5 * f_dine(c["dining_raw"]) + 0.2 * (1 - f_groc(c["grocery_mi"])) + \
                    0.3 * ((1 - ctr) if ctr is not None else 0)
            c["s_looks"] = c["looks"]
            c["s_garage"] = min(num(c.get("garage")) or 0, 2) / 2
            if FLAT_NO_GARAGE and UNIT_TYPE.get(c["mls"], "") == "flat":
                c["s_garage"] = 0.0
            ht = HOUSE_TYPE.get(c["mls"])
            c["detached"] = 1 if ht else 0
            c["lot_acres"] = float(ht["lot_acres"]) if ht else ""
            c["s_yard"] = (0.6 + 0.4 * min(c["lot_acres"], 0.5) / 0.5) if ht else 0.0
            yw = YARD_W[house]
            k = (100 - GARAGE_W - yw - SCHOOL_W) / 100
            c["total"] = round(k * (w["money"] * c["s_money"] + w["highway"] * c["s_highway"] +
                                    w["dining"] * c["s_dining"] + w["looks"] * c["s_looks"]) +
                               GARAGE_W * c["s_garage"] + yw * c["s_yard"] + SCHOOL_W * c["s_school"], 1)
            c["unit_type"] = UNIT_TYPE.get(c["mls"], "")
            c["condo_pen"] = CONDO_PEN if c["unit_type"] == "flat" else 0.0
            c["total"] = round(c["total"] - c["condo_pen"], 1)
        return sorted(cands, key=lambda c: -c["total"])

    cands_a = [dict(r) for r in active]
    cands_b = [dict(r) for r in active]
    A = rank(cands_a, "A", "tenyr_ppsf" if A_MONEY == "tenyr" else "deal_score")
    B = rank(cands_b, "B", "cap_rate_pct")

    anchor_cols = [f"{n}_peak_min" for n in anchors]
    cols = ["mls", "status", "address", "community", "zip", "price", "hoa", "year", "beds", "sqft", "dom",
            "ppsf_vs_peer_pct", "deal_score", "upkeep_mo", "tenyr_cost", "tenyr_ppsf", "comp_n", "comp_median",
            "comp_est_value", "comp_ratio", "condition", "est_rent", "noi_annual", "cap_rate_pct", "rental_status",
            "i65_am_min", "i65_pm_min", "i65_peak_min", "i65_dist_mi", "noise_pen"] + anchor_cols + [
            "restaurants_1mi", "grocery_mi", "shopping_mi", "noise_used", "s_money", "s_highway", "s_dining",
            "s_looks", "garage", "s_garage", "detached", "lot_acres", "s_yard", "schools_zoned", "school_raw", "s_school", "unit_type",
            "condo_pen", "total",
            "coord_src"]
    for name, data in (("A", A), ("B", B)):
        out = GEO / f"preference_rank_{name}{os.environ.get('RANK_SUFFIX', '')}.csv"
        with open(out, "w", newline="", encoding="utf-8") as fh:
            wr = csv.DictWriter(fh, fieldnames=cols, extrasaction="ignore")
            wr.writeheader()
            for c in data:
                wr.writerow({k: (round(c[k], 3) if isinstance(c.get(k), float) else c.get(k)) for k in cols})
        print(f"\nHouse {name} top 12 ({len(data)} ranked):")
        for i, c in enumerate(data[:12], 1):
            drive = " ".join(f"{n} {c[f'{n}_peak_min']}" for n in anchors)
            print(f"{i:>2} {c['mls']} {c['community'][:22]:<22} ${(num(c['price']) or 0):>9,.0f} {c['year']} {c['status'][:6]} "
                  f"{c['beds']}bd hwy {c['i65_am_min']}/{c['i65_pm_min']}m {c['i65_dist_mi']}mi "
                  f"rest1mi {c['restaurants_1mi']} {drive} "
                  f"money {c['s_money']:.2f} hwy {c['s_highway']:.2f} dine {c['s_dining']:.2f} "
                  f"look {c['s_looks']:.2f} TOTAL {c['total']}")
    print("\nNot placed on the map:", unplaced or "none")
    print("Centroid-placed:", [r["mls"] for r in active if r["coord_src"] == "community centroid"])


if __name__ == "__main__":
    main()
