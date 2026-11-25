"""Fetches highway ramps, restaurants, groceries and shopping centers for the search area from Overpass into pois.json and raw responses."""
import json
import sys
import time
import urllib.parse
import urllib.request
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config  # noqa: E402

# Stdlib only. One query at a time with a 5 second pause between queries. Each endpoint gets one try per query;
# the secondary endpoint is the single retry. The raw responses land in DATA_DIR/raw/, where rerank_preferences.py
# reads i65_ramps.json, restaurants.json, groceries.json and shopping_centers.json.
# Region settings (bounding box, highway, shopping-center name) come from config.py; the defaults are the
# Williamson County, TN example.

BBOX = config.BBOX  # south,west,north,east
B = f"({BBOX})"
ENDPOINTS = [
    "https://overpass-api.de/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
]
RAW_DIR = config.RAW
OUT_PATH = config.DATA_DIR / "pois.json"
SLEEP_SECONDS = 5
TIMEOUT_SECONDS = 150
USER_AGENT = "poi-fetch-script/1.0"
TAG_KEYS = [
    "amenity", "shop", "highway", "ref", "brand", "cuisine", "landuse", "operator",
    "addr:housenumber", "addr:street", "addr:city", "addr:postcode", "opening_hours",
]
# Named anchor places looked up by OSM name regex, recorded in pois.json for reference (the ranking itself
# uses the Google Places anchors in config.ANCHORS). Example anchors for the Franklin, TN area.
ANCHOR_SPECS = [
    ("downtown_theatre", "Downtown Franklin: Franklin Theatre", "Franklin Theatre"),
    ("mall", "CoolSprings Galleria", config.SHOPPING_NAME_REGEX),
]

_query_count = 0


def post_once(endpoint, ql):
    """POST one Overpass query to one endpoint; return (raw bytes, parsed doc) or raise."""
    data = urllib.parse.urlencode({"data": ql}).encode("utf-8")
    req = urllib.request.Request(endpoint, data=data, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=TIMEOUT_SECONDS) as resp:
        raw = resp.read()
    doc = json.loads(raw.decode("utf-8"))
    if "elements" not in doc:
        raise RuntimeError(f"response has no elements key; remark={doc.get('remark', '')!r}")
    remark = doc.get("remark", "")
    if "runtime error" in remark.lower():
        raise RuntimeError(f"Overpass remark: {remark}")
    return raw, doc


def run_query(qid, body):
    """Run one query, primary endpoint then one retry on the secondary; save raw response."""
    ql = f"[out:json][timeout:120];\n{body}\n"
    errors = []
    for endpoint in ENDPOINTS:
        try:
            raw, doc = post_once(endpoint, ql)
        except Exception as exc:
            msg = f"{endpoint}: {type(exc).__name__}: {exc}"
            errors.append(msg)
            print(f"[{qid}] FAILED {msg}", flush=True)
            continue
        with open(RAW_DIR / f"{qid}.json", "wb") as fh:
            fh.write(raw)
        print(f"[{qid}] ok via {endpoint}: {len(doc['elements'])} elements", flush=True)
        return doc["elements"], endpoint
    raise RuntimeError(f"query {qid} failed on both endpoints: " + " | ".join(errors))


def query(qid, body):
    """Sleep between queries (not before the first), then run."""
    global _query_count
    if _query_count:
        time.sleep(SLEEP_SECONDS)
    _query_count += 1
    return run_query(qid, body)


def to_record(el):
    """Convert an Overpass element to the {name, lat, lon, osm_type, osm_id, tags_of_interest} shape."""
    if el["type"] == "node":
        lat, lon = el.get("lat"), el.get("lon")
    else:
        center = el.get("center") or {}
        lat, lon = center.get("lat"), center.get("lon")
    if lat is None or lon is None:
        print(f"WARNING: no coordinates for {el['type']} {el['id']}, skipped", flush=True)
        return None
    tags = el.get("tags", {})
    return {
        "name": tags.get("name", ""),
        "lat": lat,
        "lon": lon,
        "osm_type": el["type"],
        "osm_id": el["id"],
        "tags_of_interest": {k: tags[k] for k in TAG_KEYS if k in tags},
    }


def records(elements):
    out = []
    for el in elements:
        rec = to_record(el)
        if rec is not None:
            out.append(rec)
    return out


def ramp_body(route_regex):
    """Ways whose ref matches the route, then only their motorway_junction nodes inside the box."""
    return (
        f'way[highway=motorway][ref~"{route_regex}"]{B}->.w;\n'
        f"node(w.w)[highway=motorway_junction]{B};\n"
        "out center;"
    )


def main():
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    result = {}
    try:
        # Step 1: highway ramps, with a way-level check of the route ref in the box.
        hwy_ways, _ = query("i65_ways_check", f'way[highway=motorway][ref~"{config.HIGHWAY_REF}"]{B};\nout tags;')
        print(f"{config.HIGHWAY_REF} motorway ways in box: {len(hwy_ways)}", flush=True)
        hwy_nodes, _ = query("i65_ramps", ramp_body(config.HIGHWAY_REF))
        result["i65_ramps"] = records(hwy_nodes)

        # Step 2: restaurants.
        rest_el, _ = query(
            "restaurants",
            f'nwr[amenity~"^(restaurant|cafe|bar|pub|fast_food)$"]{B};\nout center;',
        )
        result["restaurants"] = records(rest_el)

        # Step 3: groceries and named big-box stores.
        groc_el, _ = query(
            "groceries",
            "(\n"
            f'  nwr[shop~"^(supermarket|grocery)$"]{B};\n'
            f'  nwr[shop~"^(department_store|wholesale)$"][name~"^(Target|Walmart|Costco)",i]{B};\n'
            f'  nwr[shop~"^(department_store|wholesale)$"][brand~"^(Target|Walmart|Costco)",i]{B};\n'
            ");\nout center;",
        )
        result["groceries"] = records(groc_el)

        # Step 4: shopping centers.
        shop_el, _ = query(
            "shopping_centers",
            "(\n"
            f"  nwr[shop=mall]{B};\n"
            f"  nwr[landuse=retail][name]{B};\n"
            f'  nwr[name~"{config.SHOPPING_NAME_REGEX}",i]{B};\n'
            ");\nout center;",
        )
        result["shopping_centers"] = records(shop_el)

        # Step 5: anchors, one named lookup each, recording the term searched and what matched.
        anchors = []
        for anchor_id, label, regex in ANCHOR_SPECS:
            els, _ = query(anchor_id, f'nwr[name~"{regex}",i]{B};\nout center;')
            recs = records(els)
            anchors.append({
                "anchor": label,
                "searched": f'name matches "{regex}" (case-insensitive)',
                "status": "matched" if recs else "unmatched",
                "match_count": len(recs),
                "matches": recs,
            })
        result["anchors"] = anchors
    except RuntimeError as exc:
        print(f"STOPPED: {exc}", flush=True)
        return 1

    with open(OUT_PATH, "w", encoding="utf-8") as fh:
        json.dump(result, fh, indent=2, ensure_ascii=False)
    print(f"Wrote {OUT_PATH} at {datetime.now().isoformat(timespec='seconds')}", flush=True)
    for key in ["i65_ramps", "restaurants", "groceries", "shopping_centers"]:
        print(f"  {key}: {len(result[key])}", flush=True)
    for a in result["anchors"]:
        print(f"  anchor {a['anchor']}: {a['status']} ({a['match_count']})", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
