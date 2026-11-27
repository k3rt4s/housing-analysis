"""Looks up each listing's zoned elementary, middle and high school from public ArcGIS zone layers and scores them from a state school-ratings file into school_scores.csv."""
# Every analysis can rank with the school system and with it removed (run_scenarios.py does both): some buyers'
# children will attend the zoned schools and some will not.
#
# Nothing here ships school data. Zones and ratings are fetched on demand for whatever area config.py is set up for,
# and land in the git-ignored data folder.
#
# Zones: config.SCHOOL_ZONES (JSON level -> ArcGIS query URL; the Williamson County, TN example uses the City of
# Franklin planning layers). Each listing's coordinates (listing_coords.csv) are sent as a point query; no address
# leaves the machine. Results cache in raw/school_zones_cache.json keyed by "lat,lon|level". A listing with no
# geocode sits at the centroid of the geocoded listings whose community shares its first word, the same rule
# rerank_preferences.py uses.
#
# Ratings: SCHOOL_RATINGS_FILE, else raw/school_ratings.csv or raw/school_ratings.xlsx in the data folder, else a
# one-time download from config.SCHOOL_RATINGS_URL into raw/. Use the state's school report-card or letter-grade
# file. Columns are found by header words (school name, district name, letter grade, score); SCHOOL_COLS (JSON, e.g.
# {"school": "School Name", "grade": "Letter Grade"}) overrides. Score 0 to 1: a numeric score of 5 or less is read
# on a 1-5 scale, (score - 1) / 4; a larger one as a percentage; without one, the letter A..F becomes 1.0, 0.75, 0.5,
# 0.25, 0. Rows outside config.SCHOOL_DISTRICTS are ignored so a same-named school elsewhere in the state never
# matches. A zone named like a whole district (config.SCHOOL_DISTRICT_ZONES, zone-name text -> district-name text)
# scores the mean of that district's rated schools at that level.
# school_score = mean of the zoned schools that have a rating; school_note says what was missing.
#
# Run: python src/fetch_schools.py > schools.txt 2>&1   (then SCHOOLS=1 in rerank_preferences.py, or run_scenarios.py)
import csv
import json
import os
import re
import statistics
import sys
import time
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config  # noqa: E402

DATA = config.DATA_DIR
RAW = config.RAW
ZONES = config.SCHOOL_ZONES
ZONE_FIELD = config.SCHOOL_ZONE_FIELD
DISTRICTS = [d.strip().lower() for d in config.SCHOOL_DISTRICTS if d.strip()]
DISTRICT_ZONES = config.SCHOOL_DISTRICT_ZONES
LEVEL_WORDS = {"elementary": ("elementary", "primary"), "middle": ("middle", "intermediate"), "high": ("high",)}
LETTER = {"A": 1.0, "B": 0.75, "C": 0.5, "D": 0.25, "F": 0.0}
CACHE = RAW / "school_zones_cache.json"
UA = {"User-Agent": "housing-analysis/1.0"}
# Listings outside the zone layers (another county or city) can take their zoned schools from the listing itself:
# school_zone_overrides.csv in the data folder, columns mls, district, elementary, middle, high, with the ratings
# file's school names. Such a listing is rated only against its own district's rows (district text matched inside
# the ratings file's district name). With SCHOOL_DISTRICTS set, the other listings never see that district; with it
# empty, every listing already matches against the whole state file.
OVERRIDES = DATA / "school_zone_overrides.csv"


def zone_name(url, lat, lon, cache, level):
    """Return the zone name containing (lat, lon) in the layer at url, cached per point and level."""
    key = f"{lat:.6f},{lon:.6f}|{level}"
    if key in cache:
        return cache[key]
    q = {"geometry": f"{lon},{lat}", "geometryType": "esriGeometryPoint", "inSR": "4326",
         "spatialRel": "esriSpatialRelIntersects", "outFields": ZONE_FIELD, "returnGeometry": "false", "f": "json"}
    req = urllib.request.Request(url + "?" + urllib.parse.urlencode(q), headers=UA)
    d = json.loads(urllib.request.urlopen(req, timeout=40).read())
    if "error" in d:
        raise RuntimeError(f"zone layer error at {url}: {d['error']}")
    feats = d.get("features", [])
    name = (feats[0]["attributes"].get(ZONE_FIELD) or "").strip() if feats else ""
    cache[key] = name
    time.sleep(0.2)
    return name


def read_xlsx(path):
    """Return the first worksheet as a list of row lists of strings (stdlib only)."""
    ns = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
    with zipfile.ZipFile(path) as z:
        shared = []
        if "xl/sharedStrings.xml" in z.namelist():
            for si in ET.fromstring(z.read("xl/sharedStrings.xml")).findall("m:si", ns):
                shared.append("".join(t.text or "" for t in si.iter(f"{{{ns['m']}}}t")))
        sheets = [n for n in z.namelist() if re.fullmatch(r"xl/worksheets/sheet\d+\.xml", n)]
        sheet = min(sheets, key=lambda n: int(re.search(r"(\d+)\.xml$", n).group(1)))
        rows = []
        for row in ET.fromstring(z.read(sheet)).iter(f"{{{ns['m']}}}row"):
            cells = {}
            for c in row.findall("m:c", ns):
                col = re.match(r"[A-Z]+", c.get("r")).group()
                idx = 0
                for ch in col:
                    idx = idx * 26 + ord(ch) - 64
                v = c.find("m:v", ns)
                if c.get("t") == "inlineStr":
                    val = "".join(t.text or "" for t in c.iter(f"{{{ns['m']}}}t"))
                elif v is None:
                    val = ""
                elif c.get("t") == "s":
                    val = shared[int(v.text)]
                else:
                    val = v.text or ""
                cells[idx - 1] = val
            rows.append([cells.get(i, "") for i in range(max(cells) + 1)] if cells else [])
        return rows


def ratings_rows():
    """Return (rows, path) of the ratings file, downloading it once from SCHOOL_RATINGS_URL if needed; (None, None) if none."""
    env = os.environ.get("SCHOOL_RATINGS_FILE", "")
    cands = [Path(env)] if env else [RAW / "school_ratings.csv", RAW / "school_ratings.xlsx"]
    path = next((p for p in cands if p.is_file()), None)
    url = config.SCHOOL_RATINGS_URL
    if path is None and url:
        RAW.mkdir(parents=True, exist_ok=True)
        path = RAW / ("school_ratings.xlsx" if url.lower().split("?")[0].endswith(".xlsx") else "school_ratings.csv")
        req = urllib.request.Request(url, headers=UA)
        path.write_bytes(urllib.request.urlopen(req, timeout=120).read())
        print("downloaded ratings to", path)
    if path is None:
        return None, None
    if path.suffix.lower() == ".xlsx":
        return read_xlsx(path), path
    with open(path, encoding="utf-8-sig", newline="") as fh:
        return list(csv.reader(fh)), path


def find_cols(header):
    """Return the column index of school, district, grade and score in the header row (None where absent)."""
    over = json.loads(os.environ.get("SCHOOL_COLS", "") or "{}")
    h = [x.strip().lower() for x in header]

    def pick(key, *tests):
        if key in over:
            want = over[key].strip().lower()
            if want not in h:
                sys.exit(f"STOP: SCHOOL_COLS {key}={over[key]!r} is not a column in the ratings file; header: {header}")
            return h.index(want)
        for test in tests:
            i = next((i for i, x in enumerate(h) if test(x)), None)
            if i is not None:
                return i
        return None
    return {"school": pick("school", lambda x: "school" in x and "name" in x),
            "district": pick("district", lambda x: ("district" in x or "system" in x) and "name" in x,
                             lambda x: ("district" in x or "system" in x)
                             and not re.search(r"\b(number|id|code|no)\b", x.replace("_", " "))),
            # lg_grade and lg_score are the overall letter grade and 1-5 score in Tennessee's A-F file.
            "grade": pick("grade", lambda x: "letter" in x and "grade" in x and "score" not in x,
                          lambda x: x in ("lg_grade", "overall_grade")),
            "score": pick("score", lambda x: "score" in x and ("overall" in x or "grade" in x),
                          lambda x: x in ("lg_score", "overall_score"))}


# Grade-band columns (Y or N per school) name the levels a school serves, e.g. Tennessee's grade_band_3-5. When a
# file has them they decide a school's level; otherwise its name words do (LEVEL_WORDS).
BAND_LEVELS = {"3-5": "elementary", "6-8": "middle", "9-12": "high"}


def band_cols(header):
    """Return {level: column index} of the grade-band columns in the header, or {} when it has none."""
    out = {}
    for i, x in enumerate(x.strip().lower() for x in header):
        if "band" in x:
            for band, level in BAND_LEVELS.items():
                if x.endswith(band):
                    out[level] = i
    return out


def in_level(rating, level):
    """Return True when a rated school serves the level, by its grade bands if known, else by its name."""
    if rating.get("levels") is not None:
        return level in rating["levels"]
    return any(re.search(rf"\b{w}\b", rating["school"].lower()) for w in LEVEL_WORDS.get(level, (level,)))


def norm(name):
    """Return a school name lowercased without zone numbers like "(104)", the word school and punctuation."""
    s = re.sub(r"\(\s*\d+\s*\)", "", name.lower())
    s = re.sub(r"\bschool\b|\bschools\b|[^a-z0-9 ]", " ", s)
    return " ".join(s.split())


def build_ratings(districts=None):
    """Return (list of rated schools in the given districts, default the configured ones, message), or (None, message) with no ratings file."""
    districts = DISTRICTS if districts is None else districts
    rows, path = ratings_rows()
    if rows is None:
        return None, "no ratings file"
    hi = next(i for i, r in enumerate(rows) if sum(1 for x in r if x.strip()) >= 3)
    cols = find_cols(rows[hi])
    bands = band_cols(rows[hi])
    if cols["school"] is None or (cols["grade"] is None and cols["score"] is None):
        sys.exit(f"STOP: could not find school name and grade/score columns in {path}; header: {rows[hi]}. Set SCHOOL_COLS.")
    if districts and cols["district"] is None:
        sys.exit(f"STOP: SCHOOL_DISTRICTS is set but no district column was found in {path}; header: {rows[hi]}. "
                 "Set SCHOOL_COLS district, or SCHOOL_DISTRICTS to empty to use every row.")
    out = []
    for r in rows[hi + 1:]:
        if len(r) <= cols["school"] or not r[cols["school"]].strip():
            continue
        dist = r[cols["district"]].strip() if cols["district"] is not None and len(r) > cols["district"] else ""
        if districts and cols["district"] is not None and not any(d in dist.lower() for d in districts):
            continue
        score = None
        if cols["score"] is not None and len(r) > cols["score"]:
            try:
                v = float(r[cols["score"]])
                score = max(0.0, min(1.0, (v - 1) / 4)) if v <= 5 else max(0.0, min(1.0, v / 100))
            except ValueError:
                pass
        if score is None and cols["grade"] is not None and len(r) > cols["grade"]:
            score = LETTER.get(r[cols["grade"]].strip().upper()[:1])
        levels = {lv for lv, i in bands.items() if len(r) > i and r[i].strip().upper().startswith("Y")} if bands else None
        if score is not None:
            out.append({"school": r[cols["school"]].strip(), "district": dist, "key": norm(r[cols["school"]]),
                        "score": score, "levels": levels})
    return out, f"{len(out)} rated schools from {path.name}"


def score_zone(name, level, ratings):
    """Return (score or None, note) for one zoned school name at one level."""
    if not name:
        return None, f"no {level} zone"
    for zone_sub, district in DISTRICT_ZONES.items():
        if zone_sub.lower() in name.lower():
            pool = [r for r in ratings if district.lower() in r["district"].lower()]
            lvl = [r for r in pool if in_level(r, level)]
            use = lvl
            if not use:
                return None, f"{name}: no rated {level} schools in {district}"
            return statistics.mean(r["score"] for r in use), f"{name}: mean of {len(use)} {district} schools"
    key = norm(name)
    hits = [r for r in ratings if r["key"] == key]
    if not hits:
        # Zone layers often drop a namesake's first names ("Smith High" for "John A Smith High School"), so accept
        # rated schools at this level whose name ends with the zone's, when exactly one does.
        tail = [r for r in ratings if r["key"].endswith(" " + key) and in_level(r, level)]
        hits = tail if len(tail) == 1 else []
    if not hits:
        return None, f"{name}: no rating match"
    return statistics.mean(r["score"] for r in hits), ""


def main():
    if not ZONES:
        sys.exit("STOP: SCHOOL_ZONES is empty; set the zone layer URLs for your area (see .env.example).")
    with open(DATA / "listing_coords.csv", encoding="utf-8", newline="") as fh:
        coords = list(csv.DictReader(fh))
    scored = DATA / os.environ.get("SCORED", config.scored_default())
    comm = {}
    if scored.exists():
        with open(scored, encoding="utf-8", newline="") as fh:
            comm = {r["mls"]: r["community"] for r in csv.DictReader(fh)}
    pool = {}
    for c in coords:
        if c.get("lat") and comm.get(c["mls"]):
            pool.setdefault(comm[c["mls"]].split()[0], []).append((float(c["lat"]), float(c["lon"])))
    RAW.mkdir(parents=True, exist_ok=True)
    cache = json.loads(CACHE.read_text(encoding="utf-8")) if CACHE.exists() else {}
    zones, placed = {}, {}
    over = {}
    if OVERRIDES.exists():
        with open(OVERRIDES, encoding="utf-8-sig", newline="") as fh:
            rd = csv.DictReader(fh)
            if "mls" not in (rd.fieldnames or []):
                sys.exit(f"STOP: {OVERRIDES} needs a header row mls,district,elementary,middle,high; got {rd.fieldnames}.")
            over = {r["mls"].strip(): r for r in rd if (r.get("mls") or "").strip()}
    for c in coords:
        if c["mls"] in over:
            zones[c["mls"]] = {lvl: (over[c["mls"]].get(lvl) or "").strip() for lvl in ZONES}
            placed[c["mls"]] = "zones from listing"
            continue
        try:
            lat, lon = float(c["lat"]), float(c["lon"])
        except (TypeError, ValueError):
            p = pool.get((comm.get(c["mls"]) or "?").split()[0])
            if not p:
                zones[c["mls"]] = {lvl: "" for lvl in ZONES}
                placed[c["mls"]] = "no coordinates"
                continue
            lat, lon = sum(x[0] for x in p) / len(p), sum(x[1] for x in p) / len(p)
            placed[c["mls"]] = "community centroid"
        zones[c["mls"]] = {lvl: zone_name(url, lat, lon, cache, lvl) for lvl, url in ZONES.items()}
    CACHE.write_text(json.dumps(cache, indent=1), encoding="utf-8")
    extra = sorted({o["district"].strip().lower() for o in over.values() if (o.get("district") or "").strip()})
    ratings, rmsg = build_ratings(DISTRICTS + extra if DISTRICTS else [])
    if extra and ratings and not any(r["district"] for r in ratings):
        sys.exit(f"STOP: {OVERRIDES} names districts but the ratings file has no district column to match them in. "
                 "Set SCHOOL_COLS district.")

    def pool_for(mls):
        """Rated schools a listing may match: its override district's rows, else the configured districts' rows."""
        o = over.get(mls)
        ds = [o["district"].strip().lower()] if o and (o.get("district") or "").strip() else DISTRICTS
        return [r for r in ratings if any(d in r["district"].lower() for d in ds)] if ds else ratings

    print("zones looked up for", len(zones), "listings;", rmsg)
    fields = ["mls"] + list(ZONES) + [f"{lvl}_score" for lvl in ZONES] + ["school_score", "school_note"]
    out = config.data_file("school_scores.csv")
    with open(out, "w", newline="", encoding="utf-8") as fh:
        wr = csv.DictWriter(fh, fieldnames=fields)
        wr.writeheader()
        for mls, z in zones.items():
            row = {"mls": mls, **z}
            notes, got = [], []
            for lvl in ZONES:
                if ratings is None:
                    row[f"{lvl}_score"] = ""
                    continue
                s, note = score_zone(z[lvl], lvl, pool_for(mls))
                row[f"{lvl}_score"] = round(s, 3) if s is not None else ""
                if s is not None:
                    got.append(s)
                if note and s is None:
                    notes.append(note)
            row["school_score"] = round(statistics.mean(got), 3) if got else ""
            row["school_note"] = "; ".join(x for x in ([placed.get(mls, "")] + (["no ratings file"] if ratings is None else notes)) if x)
            wr.writerow(row)
    names = sorted({z[lvl] for z in zones.values() for lvl in ZONES if z[lvl]})
    print(len(names), "distinct zoned schools:", "; ".join(names))
    print("listings missing a zone:", [m for m, z in zones.items() if not all(z.values())] or "none")
    if ratings is None:
        print("RATINGS MISSING: save the state school ratings file as raw/school_ratings.xlsx (or .csv) in the data "
              "folder, or set SCHOOL_RATINGS_URL, then rerun. SCHOOLS=1 runs need it.")
    print("wrote", out)


if __name__ == "__main__":
    main()
