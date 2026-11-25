"""Fetches 12 months of county sold prices from weekly property-transfer posts (Williamson Source example) into sold_comps_12mo.csv."""
import csv
import datetime as dt
import html
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request
from html.parser import HTMLParser
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config  # noqa: E402

# Source: the williamsonsource.com WordPress REST API (public, no key), set by config.TRANSFER_API. Each weekly post
# is an HTML table of Price, Subdivision, Address, City, Zipcode; there is no square footage, beds or year. Raw post
# HTML is cached in DATA_DIR/raw/ws_transfers/ so a rerun only fetches new weeks. Env MONTHS (default 12) sets the
# look-back. The post slugs, the "property transfers" search term and the table layout are specific to that
# source; another county needs a parser for its own public sales feed that writes the same CSV columns.
#
# Run: python src/fetch_sold_comps.py > comps_fetch.txt 2>&1

CACHE = str(config.RAW / "ws_transfers")
OUT = str(config.DATA_DIR / "sold_comps_12mo.csv")
API = config.TRANSFER_API
UA = {"User-Agent": "house-search-comps/1.0"}
MONTHS = int(os.environ.get("MONTHS", "12"))
PACE = float(os.environ.get("PACE", "15"))  # seconds between requests; the site returns 429 above roughly 1 a second
# Town names that appear in post slugs, used only to label post_area.
AREAS = ("franklin", "brentwood", "spring-hill", "nolensville", "thompsons-station", "fairview")


def get(url, tries=5):
    for i in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60) as r:
                return r.read().decode("utf-8"), dict(r.headers)
        except Exception as e:  # noqa: BLE001 - retry any network error
            if i == tries - 1:
                raise
            wait = 300 if "429" in str(e) else 10 * (i + 1)
            print("retry in", wait, "s", url, e)
            time.sleep(wait)


def week_of(slug):
    """Week-start date from a slug like ...-november-2-2026 or ...-for-october-26-2026."""
    m = re.search(r"-(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*-(\d{1,2})-(\d{4})", slug)
    if not m:
        return None
    return dt.datetime.strptime(f"{m.group(1)} {m.group(2)} {m.group(3)}", "%b %d %Y").date()


def area_of(slug):
    for a in AREAS:
        if f"-in-{a}-" in slug or f"transfers-{a}-" in slug:
            return a
    return "county"


class Rows(HTMLParser):
    def __init__(self):
        super().__init__()
        self.rows, self.row, self.cell, self.in_cell = [], None, [], False

    def handle_starttag(self, tag, attrs):
        if tag == "tr":
            self.row = []
        elif tag in ("td", "th"):
            self.in_cell, self.cell = True, []

    def handle_endtag(self, tag):
        if tag in ("td", "th") and self.row is not None:
            self.row.append(" ".join("".join(self.cell).split()))
            self.in_cell = False
        elif tag == "tr" and self.row is not None:
            if any(self.row):
                self.rows.append(self.row)
            self.row = None

    def handle_data(self, data):
        if self.in_cell:
            self.cell.append(data)


def parse(content):
    p = Rows()
    p.feed(content)
    out = []
    for r in p.rows:
        if not r or not r[0].startswith("$"):
            continue
        price = float(re.sub(r"[^\d.]", "", r[0]) or 0)
        if len(r) >= 5:
            sub, addr, city, zipc = r[1], r[2], r[3], r[4]
        elif len(r) == 4:
            sub, addr, city, zipc = "", r[1], r[2], r[3]
        else:
            continue
        out.append({"price": price, "subdivision": html.unescape(sub), "address": html.unescape(addr),
                    "city": city, "zip": zipc})
    return out


def main():
    os.makedirs(CACHE, exist_ok=True)
    today = dt.date.today()
    cutoff = today - dt.timedelta(days=int(MONTHS * 30.44) + 14)
    posts, page = [], 1
    while True:
        q = urllib.parse.urlencode({"search": "property transfers", "per_page": 25, "page": page,
                                    "_fields": "date,slug,content", "after": cutoff.isoformat() + "T00:00:00"})
        body, hdr = get(f"{API}?{q}")
        batch = json.loads(body)
        posts += batch
        pages = int(hdr.get("X-WP-TotalPages", hdr.get("x-wp-totalpages", "1")))
        for b in batch:
            fp = os.path.join(CACHE, b["slug"] + ".html")
            if "property-transfers" in b["slug"] and not os.path.exists(fp):
                with open(fp, "w", encoding="utf-8") as fh:
                    fh.write(b["content"]["rendered"])
        if page >= pages or not batch:
            break
        page += 1
        time.sleep(PACE)
    posts = [p for p in posts if "property-transfers" in p["slug"]]
    print("transfer posts since", cutoff, len(posts))

    sales, seen, per_post = [], set(), []
    for p in sorted(posts, key=lambda x: x["date"]):
        slug = p["slug"]
        wk = week_of(slug)
        if wk is None or wk < today - dt.timedelta(days=int(MONTHS * 30.44)):
            continue
        fp = os.path.join(CACHE, slug + ".html")
        if os.path.exists(fp):
            with open(fp, encoding="utf-8") as fh:
                content = fh.read()
        else:
            body, _ = get(f"{API}?slug={urllib.parse.quote(slug)}&_fields=content")
            arr = json.loads(body)
            content = arr[0]["content"]["rendered"] if arr else ""
            with open(fp, "w", encoding="utf-8") as fh:
                fh.write(content)
            time.sleep(PACE)
        rows = parse(content)
        new = 0
        for r in rows:
            key = (r["address"].lower(), round(r["price"]))
            if key in seen:
                continue
            seen.add(key)
            r.update({"week_of": wk.isoformat(), "post_area": area_of(slug), "post": slug})
            sales.append(r)
            new += 1
        per_post.append((wk.isoformat(), area_of(slug), len(rows), new))

    cols = ["week_of", "price", "subdivision", "address", "city", "zip", "post_area", "post"]
    with open(OUT, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        w.writerows(sales)
    for row in per_post:
        print("post", *row)
    print("sales", len(sales), "->", OUT)


if __name__ == "__main__":
    main()
