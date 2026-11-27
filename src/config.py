"""Shared settings for the housing-analysis scripts: data folder, Google key, subject listing and the region defaults (Williamson County, TN example)."""
import json
import os
import sys
from pathlib import Path


def _load_dotenv():
    """Read ./.env (KEY=value lines) into the environment without overriding variables already set."""
    path = Path(".env")
    if not path.is_file():
        return
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


_load_dotenv()

# ---- Data folder: every input, cache and output lives here (git-ignored). ----
DATA_DIR = Path(os.environ.get("DATA_DIR", "./data")).resolve()
RAW = DATA_DIR / "raw"
LISTINGS_FILE = os.environ.get("LISTINGS_FILE", "listings.csv")  # the listings export, inside DATA_DIR


def data_file(name):
    """Return a path inside the data folder, creating the folder on first use."""
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    return DATA_DIR / name


def google_key():
    """Return the Google Maps Platform key from env GOOGLE_MAPS_API_KEY, or stop with instructions."""
    key = os.environ.get("GOOGLE_MAPS_API_KEY", "").strip()
    if not key:
        sys.exit("STOP: set GOOGLE_MAPS_API_KEY (see .env.example). The key is read from the environment only.")
    return key


def subject_path():
    """Return the subject listing file: env SUBJECT_FILE (default subject.json), looked up in the cwd then DATA_DIR."""
    p = Path(os.environ.get("SUBJECT_FILE", "subject.json"))
    if p.is_absolute() or p.exists():
        return p
    return DATA_DIR / p


def load_subject():
    """Return the subject listing dict from the subject file, or stop naming the missing file or fields."""
    p = subject_path()
    if not p.is_file():
        sys.exit(f"STOP: subject file {p} not found. Copy examples/subject.example.json and edit it, or set SUBJECT_FILE.")
    subject = json.loads(p.read_text(encoding="utf-8-sig"))
    need = ["mls", "address", "community", "zip", "price", "sqft", "rent", "tax"]
    missing = [k for k in need if subject.get(k) in (None, "")]
    if missing:
        sys.exit(f"STOP: {p} has no value for: {', '.join(missing)}")
    subject["mls"] = str(subject["mls"])
    return subject


def scored_default():
    """Return the scored CSV name to rank: scored_full_subject.csv when add_listing has built it, else scored_full.csv."""
    return "scored_full_subject.csv" if (DATA_DIR / "scored_full_subject.csv").exists() else "scored_full.csv"


# ---- Region defaults. These are the Williamson County, TN example; swap them for another area. ----
STATE = os.environ.get("STATE", "TN")  # two-letter state used by the geocoders
# Overpass bounding box, south,west,north,east. Covers Franklin and Brentwood, TN.
BBOX = os.environ.get("BBOX", "35.72,-87.00,36.06,-86.70")
# Sanity box for geocoder results (lat_min,lat_max,lon_min,lon_max); a match outside it is rejected.
SANITY_BOX = tuple(float(x) for x in os.environ.get("SANITY_BOX", "35.75,36.05,-86.95,-86.75").split(","))
# The interstate whose ramps and line drive the highway factor (OSM ref text, e.g. "I 65"). Output file and column
# names still say i65 because the Franklin example uses I-65; they mean whatever highway is set here.
HIGHWAY_REF = os.environ.get("HIGHWAY_REF", "I 65")
# Anchor places for drive-time scoring, "key": "text query for Google Places". Keys become <key>_peak_min columns.
ANCHORS = json.loads(os.environ.get("ANCHORS_JSON", "")) if os.environ.get("ANCHORS_JSON") else {
    "mall": "CoolSprings Galleria, Franklin, TN",
    "downtown": "Franklin Theatre, Main Street, Franklin, TN",
}
# Shopping-center names to leave out of the errands factor, semicolon separated (data quirks in the OSM extract).
NOT_SHOPPING = tuple(x for x in os.environ.get("NOT_SHOPPING", "").split(";") if x)
# OSM name regex used to find shopping centers by name, in addition to shop=mall and named retail land use.
SHOPPING_NAME_REGEX = os.environ.get("SHOPPING_NAME_REGEX", "CoolSprings Galleria|Cool Springs Galleria")
# Big-box store name prefixes that count as shopping destinations with SHOP_BIGBOX=1, semicolon separated. They are
# read from raw/groceries.json, which fetch_pois.py fills with Target, Walmart and Costco stores beside the grocers.
BIGBOX_NAMES = tuple(x for x in os.environ.get("BIGBOX_NAMES", "Target;Walmart Supercenter;Costco").split(";") if x)
# City of Franklin, TN public parcel layer (ArcGIS REST query endpoint). Empty string turns parcel lookups off.
PARCEL_URL = os.environ.get(
    "PARCEL_URL", "https://publicmaps.franklintn.gov/arcgis/rest/services/Maps/Planning/MapServer/24/query")
# ZIP codes the parcel layer covers; sold records outside them get type "unknown".
PARCEL_ZIPS = set(os.environ.get("PARCEL_ZIPS", "37064,37067,37069").split(","))
# Parcel land-use codes in that layer: single-family detached, and attached (duplex, townhome).
DETACHED_CODES = set(os.environ.get("DETACHED_CODES", "SF,EST,RT").split(","))
ATTACHED_CODES = set(os.environ.get("ATTACHED_CODES", "DUP,TH").split(","))
# Williamson Source weekly property-transfer posts (WordPress REST API); the sold-price source.
TRANSFER_API = os.environ.get("TRANSFER_API", "https://williamsonsource.com/wp-json/wp/v2/posts")

# ---- Schools (fetch_schools.py). Nothing is shipped: zones and ratings are fetched for the configured area. ----
# School attendance-zone layers, JSON {"elementary": url, "middle": url, "high": url} of ArcGIS REST query endpoints.
# The example is the City of Franklin, TN planning service, which carries the Williamson County Schools zones.
_PLANNING = "https://publicmaps.franklintn.gov/arcgis/rest/services/Maps/Planning/MapServer"
SCHOOL_ZONES = json.loads(os.environ.get("SCHOOL_ZONES", "") or json.dumps(
    {"elementary": f"{_PLANNING}/21/query", "middle": f"{_PLANNING}/23/query", "high": f"{_PLANNING}/22/query"}))
SCHOOL_ZONE_FIELD = os.environ.get("SCHOOL_ZONE_FIELD", "Name")  # the zone layer field holding the school name
# Direct link to the state school ratings file (.xlsx or .csv). Empty: save the file yourself as
# data/raw/school_ratings.xlsx or .csv (or set SCHOOL_RATINGS_FILE). Tennessee publishes school letter grades.
SCHOOL_RATINGS_URL = os.environ.get("SCHOOL_RATINGS_URL", "")
# Districts to keep from a statewide file, semicolon separated text matched inside the district name. Make each one
# specific: "Franklin S" keeps Franklin SSD (Franklin Special School District) and leaves out Franklin County.
SCHOOL_DISTRICTS = os.environ.get("SCHOOL_DISTRICTS", "Williamson County;Franklin S").split(";")
# Zones that name a whole district instead of a school, JSON {"zone-name text": "district-name text"}; such a zone
# scores the mean of that district's schools at the level. Franklin Special School District is one zone per level.
SCHOOL_DISTRICT_ZONES = json.loads(os.environ.get("SCHOOL_DISTRICT_ZONES", "") or json.dumps(
    {"Franklin Special District": "Franklin S"}))
