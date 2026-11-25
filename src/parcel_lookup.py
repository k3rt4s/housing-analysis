"""Looks up each listing's parcel land use and acreage from a public ArcGIS parcel layer by coordinates into parcel_info.csv and house_type.csv."""
import csv
import json
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config  # noqa: E402

# Parcel layer: config.PARCEL_URL (default: City of Franklin, TN, layer 24; fields GLUNEW, LU1, U1, CALC_ACRE).
# Another county needs its own layer URL and the matching field names and land-use codes (config.DETACHED_CODES).
# Owner fields are never requested. The subject listing (SUBJECT_FILE) is included when it has coordinates.
# house_type.csv (mls, lot_acres: the detached houses) is written only when absent so a hand-checked file is
# never overwritten; otherwise the result goes to house_type.auto.csv for comparison.

DATA = config.DATA_DIR
OUT_FIELDS = "GLUNEW,LU1,U1,CALC_ACRE"


def main():
    if not config.PARCEL_URL:
        sys.exit("STOP: PARCEL_URL is empty; no parcel layer configured, so no parcel_info.csv or house_type.csv.")
    coords = {r["mls"]: r for r in csv.DictReader(open(DATA / "listing_coords.csv", encoding="utf-8"))}
    scored = DATA / (config.scored_default())
    listings = list(csv.DictReader(open(scored, encoding="utf-8")))
    if config.subject_path().is_file():
        subject = config.load_subject()
        if not any(r["mls"] == subject["mls"] for r in listings):
            listings.append({"mls": subject["mls"], "community": subject["community"], "hoa": str(subject.get("hoa") or 0)})
    out = []
    for r in listings:
        c = coords.get(r["mls"])
        row = {"mls": r["mls"], "community": r["community"], "hoa": r["hoa"], "land_use": "", "lu1": "", "units": "",
               "parcel_acres": "", "note": ""}
        if not c or not c.get("lat"):
            row["note"] = "no coordinates"
        else:
            q = {"geometry": f"{c['lon']},{c['lat']}", "geometryType": "esriGeometryPoint", "inSR": "4326",
                 "spatialRel": "esriSpatialRelIntersects", "outFields": OUT_FIELDS,
                 "returnGeometry": "false", "f": "json"}
            try:
                req = urllib.request.Request(config.PARCEL_URL + "?" + urllib.parse.urlencode(q),
                                             headers={"User-Agent": "house-search-geo/1.0"})
                d = json.loads(urllib.request.urlopen(req, timeout=40).read())
                feats = d.get("features", [])
                if feats:
                    a = feats[0]["attributes"]
                    row.update({"land_use": (a.get("GLUNEW") or "").strip(), "lu1": (a.get("LU1") or "").strip(),
                                "units": a.get("U1"), "parcel_acres": round(a.get("CALC_ACRE") or 0, 3)})
                    row["note"] = c.get("match_type", "")
                else:
                    row["note"] = "no parcel at point (outside the parcel layer)"
            except Exception as e:
                row["note"] = f"error {type(e).__name__}"
            time.sleep(0.3)
        out.append(row)
    with open(DATA / "parcel_info.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(out[0].keys()))
        w.writeheader()
        w.writerows(out)
    detached = [{"mls": r["mls"], "lot_acres": r["parcel_acres"]} for r in out
                if r["lu1"] in config.DETACHED_CODES and r["parcel_acres"] != ""]
    target = DATA / "house_type.csv"
    if target.exists():
        target = DATA / "house_type.auto.csv"
        print("house_type.csv already exists and was kept; wrote", target.name)
    with open(target, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=["mls", "lot_acres"])
        w.writeheader()
        w.writerows(detached)
    print(f"detached houses found: {len(detached)} -> {target}")
    for row in out:
        print(row["mls"], row["community"][:22], row["hoa"], row["land_use"], row["lu1"], row["units"], row["parcel_acres"], row["note"])


if __name__ == "__main__":
    main()
