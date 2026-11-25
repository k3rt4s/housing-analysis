"""Geocodes listing addresses from the listings CSV through the US Census batch geocoder and writes listing_coords.csv."""
import csv
import io
import json
import re
import sys
import urllib.parse
import urllib.request
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config  # noqa: E402

SRC = config.DATA_DIR / config.LISTINGS_FILE
OUT = config.DATA_DIR / "listing_coords.csv"
BATCH_URL = "https://geocoding.geo.census.gov/geocoder/locations/addressbatch"
ONELINE_URL = "https://geocoding.geo.census.gov/geocoder/locations/onelineaddress"
BENCHMARK = "Public_AR_Current"
STATE = config.STATE
TIMEOUT = 180

# Sanity box for the search area (region default: Franklin, Brentwood and Thompson's Station, TN).
LAT_MIN, LAT_MAX, LON_MIN, LON_MAX = config.SANITY_BOX

UNIT_RE = re.compile(r"\s+(#|unit\b|apt\b|apartment\b|ste\b|suite\b|bldg\b|building\b|lot\b).*$", re.IGNORECASE)


def strip_unit(street):
    """Returns the street with any trailing unit designator removed."""
    return UNIT_RE.sub("", street).strip()


def read_listings(path):
    """Returns the listing rows as dicts with cleaned fields, failing on duplicate MLS numbers."""
    if not path.is_file():
        sys.exit(f"STOP: listings export not found at {path}. Put your CSV there (see README.md).")
    rows = []
    seen = set()
    with open(path, newline="", encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            mls = r["MlsNumber"].strip()
            if mls in seen:
                raise SystemExit(f"duplicate MlsNumber: {mls}")
            seen.add(mls)
            rows.append({
                "mls": mls,
                "address": r["Address"].strip(),
                "city": r["City"].strip(),
                "zip": r["ZipCode"].strip(),
            })
    return rows


def post_batch(rows):
    """POSTs the batch as multipart form and returns the response text."""
    lines = io.StringIO()
    w = csv.writer(lines)
    for r in rows:
        w.writerow([r["mls"], r["address"], r["city"], STATE, r["zip"]])
    payload = lines.getvalue().encode("utf-8")

    boundary = uuid.uuid4().hex
    parts = []
    parts.append(f"--{boundary}\r\n".encode())
    parts.append(b'Content-Disposition: form-data; name="addressFile"; filename="addresses.csv"\r\n')
    parts.append(b"Content-Type: text/csv\r\n\r\n")
    parts.append(payload)
    parts.append(b"\r\n")
    parts.append(f"--{boundary}\r\n".encode())
    parts.append(b'Content-Disposition: form-data; name="benchmark"\r\n\r\n')
    parts.append(BENCHMARK.encode())
    parts.append(b"\r\n")
    parts.append(f"--{boundary}--\r\n".encode())
    body = b"".join(parts)

    req = urllib.request.Request(
        BATCH_URL,
        data=body,
        method="POST",
        headers={
            "Content-Type": f"multipart/form-data; boundary={boundary}",
            "User-Agent": "geocode-client/1.0",
        },
    )
    with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
        return resp.read().decode("utf-8-sig")


def parse_batch(text):
    """Returns a dict of mls -> (match_indicator, match_type, matched_address, lon, lat)."""
    out = {}
    for rec in csv.reader(io.StringIO(text)):
        if len(rec) < 6:
            continue
        mls = rec[0].strip()
        indicator = rec[2].strip()
        mtype = rec[3].strip()
        matched = rec[4].strip()
        lon = lat = ""
        if indicator == "Match" and rec[5].strip():
            parts = [p.strip() for p in rec[5].split(",")]
            lon, lat = parts[0], parts[1]
        out[mls] = (indicator, mtype, matched, lon, lat)
    return out


def oneline_lookup(row):
    """Single-address lookup with unit stripped; returns (matched_address, lon, lat) or None."""
    street = strip_unit(row["address"])
    address = f"{street}, {row['city']}, {STATE} {row['zip']}"
    url = ONELINE_URL + "?" + urllib.parse.urlencode({
        "address": address,
        "benchmark": BENCHMARK,
        "format": "json",
    })
    req = urllib.request.Request(url, headers={"User-Agent": "geocode-client/1.0"})
    with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    matches = data.get("result", {}).get("addressMatches", [])
    if not matches:
        return None
    m = matches[0]
    return m["matchedAddress"], str(m["coordinates"]["x"]), str(m["coordinates"]["y"])


def in_box(lat, lon):
    """True when the coordinate falls inside the sanity box."""
    try:
        la, lo = float(lat), float(lon)
    except ValueError:
        return False
    return LAT_MIN <= la <= LAT_MAX and LON_MIN <= lo <= LON_MAX


def main():
    """Runs the batch pass, the single-address retry for unmatched rows, and writes the output CSV."""
    rows = read_listings(SRC)
    print(f"read {len(rows)} listings", file=sys.stderr)

    batch_text = post_batch(rows)
    results = parse_batch(batch_text)
    print(f"batch returned {len(results)} records", file=sys.stderr)

    out_rows = []
    counts = {"Exact": 0, "Non_Exact": 0, "retry": 0, "none": 0}
    for r in rows:
        ind, mtype, matched, lon, lat = results.get(r["mls"], ("No_Match", "", "", "", ""))
        match_type = None
        if ind == "Match" and in_box(lat, lon):
            match_type = mtype if mtype in ("Exact", "Non_Exact") else "Non_Exact"
        elif ind == "Match":
            print(f"out of box (batch) mls={r['mls']} {matched} lat={lat} lon={lon}", file=sys.stderr)

        if match_type is None:
            hit = oneline_lookup(r)
            if hit:
                m2, lon2, lat2 = hit
                if in_box(lat2, lon2):
                    match_type = "retry"
                    matched, lon, lat = m2, lon2, lat2
                else:
                    print(f"out of box (retry) mls={r['mls']} {m2} lat={lat2} lon={lon2}", file=sys.stderr)

        if match_type is None:
            match_type = "none"
            lat = lon = matched = ""
        counts[match_type] += 1
        out_rows.append([r["mls"], r["address"], r["city"], r["zip"], lat, lon, match_type, matched])

    OUT.parent.mkdir(parents=True, exist_ok=True)
    with open(OUT, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["mls", "address", "city", "zip", "lat", "lon", "match_type", "matched_address"])
        w.writerows(out_rows)

    total = len(out_rows)
    matched_total = total - counts["none"]
    print(f"total={total} matched={matched_total} counts={counts}", file=sys.stderr)
    for row in out_rows:
        if row[6] == "none":
            print(f"UNMATCHED {row[0]} | {row[1]} | {row[2]} {row[3]}")
    print(f"OUTPUT {OUT}")


if __name__ == "__main__":
    main()
