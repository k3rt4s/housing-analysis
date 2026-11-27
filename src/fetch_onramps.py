"""Finds where each on-ramp of the configured highway leaves a surface street, from OSM, into raw/i65_onramps.json for RAMP_DEST=onramp."""
# Why: fetch_pois.py's ramps (raw/i65_ramps.json) are OSM motorway_junction nodes, which sit on the highway mainline
# where an exit splits off. A router can reach such a point only by driving the mainline to it, so a listing next to
# an on-ramp can be sent several miles to the next interchange and back. An on-ramp start is reached on surface
# streets, which is what "minutes to the highway" should mean. rerank_preferences.py routes to these points when
# RAMP_DEST=onramp (the default in run_scenarios.py).
#
# Method: one Overpass query returns the highway's motorway ways in config.BBOX, every motorway_link within 1.5 km
# of them, and every way that shares a node with those links. A link node counts as an on-ramp start when a surface
# road (not motorway, not link, not a path) passes through it and the link network, followed in its travel
# direction (oneway=-1 reversed, oneway=no both ways), reaches a highway node. A start within 40 m of one already
# kept (taken in node-id order) is skipped as the same ramp head. A start outside the box, or more than MAX_EXIT_M from every junction in i65_ramps.json, is dropped and
# listed, because it belongs to an interchange the junction set does not know. Each kept start is labelled with the
# nearest exit's ref. Stdlib only; the raw response is kept as raw/i65_onramps_overpass.json (delete it to refetch).
#
# Run after fetch_pois.py: python src/fetch_onramps.py > onramps.txt 2>&1
import json
import math
import os
import re
import sys
import urllib.parse
import urllib.request
from collections import deque
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config  # noqa: E402

RAW = config.RAW
BBOX = config.BBOX
MAX_EXIT_M = float(os.environ.get("ONRAMP_MAX_EXIT_M", "1200"))
ENDPOINTS = ["https://overpass-api.de/api/interpreter", "https://overpass.private.coffee/api/interpreter",
             "https://overpass.kumi.systems/api/interpreter"]
NOT_SURFACE = {"motorway", "motorway_link", "footway", "path", "cycleway", "steps", "pedestrian", "bridleway",
               "construction", "proposed", "platform", "corridor", "elevator", "track"}
QUERY = f"""[out:json][timeout:150];
way[highway=motorway][ref~"{config.HIGHWAY_REF}"]({BBOX})->.m;
way(around.m:1500)[highway=motorway_link]->.l;
node(w.l)->.ln;
way(bn.ln)[highway]->.t;
(.m; .l; .t;);
out body;
node(w.l);
out skel qt;
"""


def hav(a, b):
    """Return the great-circle distance in meters between two (lat, lon) points."""
    la1, lo1, la2, lo2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    d = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 2 * 6371000 * math.asin(math.sqrt(d))


def fetch():
    """Return the Overpass response, from the raw cache when present, else one try per endpoint."""
    cache = RAW / "i65_onramps_overpass.json"
    if cache.exists():
        return json.loads(cache.read_text(encoding="utf-8"))
    RAW.mkdir(parents=True, exist_ok=True)
    data = urllib.parse.urlencode({"data": QUERY}).encode()
    for ep in ENDPOINTS:
        try:
            req = urllib.request.Request(ep, data=data, headers={"User-Agent": "housing-analysis-onramps/1.0"})
            with urllib.request.urlopen(req, timeout=180) as r:
                raw = r.read()
            doc = json.loads(raw.decode("utf-8"))
            if "elements" in doc:
                cache.write_bytes(raw)
                return doc
        except Exception as e:  # one try per endpoint; the others are the retries
            print(f"Overpass failed at {ep}: {type(e).__name__}: {e}")
    sys.exit("STOP: Overpass failed at every endpoint; rerun later.")


def main():
    junction_file = RAW / "i65_ramps.json"
    if not junction_file.exists():
        sys.exit(f"STOP: {junction_file} not found; run fetch_pois.py first.")
    doc = fetch()
    ways = [e for e in doc["elements"] if e["type"] == "way"]
    coord = {e["id"]: (e["lat"], e["lon"]) for e in doc["elements"] if e["type"] == "node" and "lat" in e}
    hwy, surface, nxt, links = set(), set(), {}, 0
    ref_re = re.compile(config.HIGHWAY_REF)
    for w in ways:
        tags = w.get("tags", {})
        hw, nodes = tags.get("highway", ""), w.get("nodes", [])
        if hw == "motorway" and ref_re.search(tags.get("ref", "")):
            hwy.update(nodes)
        elif hw == "motorway_link":
            links += 1
            ow = tags.get("oneway", "yes")
            seqs = [nodes[::-1]] if ow == "-1" else [nodes]
            if ow == "no":
                seqs.append(nodes[::-1])
            for s in seqs:
                for a, b in zip(s, s[1:]):
                    nxt.setdefault(a, set()).add(b)
        elif hw not in NOT_SURFACE:
            surface.update(nodes)

    def reaches_highway(start):
        """True when the link network, followed in travel direction from start, reaches a highway node."""
        seen, q = {start}, deque([start])
        while q and len(seen) < 2000:
            for m in nxt.get(q.popleft(), ()):
                if m in hwy:
                    return True
                if m not in seen:
                    seen.add(m)
                    q.append(m)
        return False

    starts = [n for n in nxt if n in surface and n not in hwy and n in coord and reaches_highway(n)]
    junctions = [(p["lat"], p["lon"], p.get("tags", {}).get("ref", "?"))
                 for p in json.loads(junction_file.read_text(encoding="utf-8")).get("elements", []) if "lat" in p]
    if not junctions:
        sys.exit(f"STOP: {junction_file} has no junction points; check HIGHWAY_REF and BBOX, then rerun fetch_pois.py.")
    south, west, north, east = map(float, BBOX.split(","))
    kept, dropped = [], []
    for n in sorted(starts):
        c = coord[n]
        if any(hav(c, (m["lat"], m["lon"])) < 40 for m in kept):
            continue
        j = min(junctions, key=lambda j: hav(c, (j[0], j[1])))
        dj = round(hav(c, (j[0], j[1])))
        if not (south <= c[0] <= north and west <= c[1] <= east):
            dropped.append(f"{c[0]:.5f},{c[1]:.5f} (outside BBOX)")
            continue
        if dj > MAX_EXIT_M:
            dropped.append(f"{c[0]:.5f},{c[1]:.5f} ({dj} m from exit {j[2]}, over ONRAMP_MAX_EXIT_M)")
            continue
        kept.append({"type": "node", "id": n, "lat": c[0], "lon": c[1],
                     "tags": {"ref": j[2], "kind": "onramp_start", "exit_dist_m": dj}})
    kept.sort(key=lambda m: m["lat"])
    (RAW / "i65_onramps.json").write_text(json.dumps({"elements": kept}, indent=1), encoding="utf-8")
    print(f"highway nodes {len(hwy)}, links {links}, surface nodes {len(surface)}, starts {len(starts)}, "
          f"kept {len(kept)}, dropped {len(dropped)}: {'; '.join(dropped) or 'none'}")
    by_exit = {}
    for m in kept:
        by_exit.setdefault(m["tags"]["ref"], []).append(m)
    for ref, ms in sorted(by_exit.items(), key=lambda kv: kv[1][0]["lat"]):
        print(f"  exit {ref}: {len(ms)} starts, {min(x['tags']['exit_dist_m'] for x in ms)} to "
              f"{max(x['tags']['exit_dist_m'] for x in ms)} m from the junction")
    print("wrote", RAW / "i65_onramps.json")


if __name__ == "__main__":
    main()
