"""Runs every house-search scenario (comps on/off crossed with HOA, price and one-at-a-time factor checks) and writes scenario_report.md."""
import csv
import datetime as dt
import os
import statistics
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config  # noqa: E402
import rerank_preferences as rp  # noqa: E402

# Each scenario is one call of add_listing.py with its own env and SUBJECT_SUFFIX "_s_<id>", so every output is kept.
# Comps are on or off for both houses together, never one house only.
#
# Grid: comps {off, on} x HOA {in, out} x price {without extras, as listed} x schools {off, on}. Schools on adds
# SCHOOL_W points (default 15) from school_scores.csv (fetch_schools.py) and runs only when that file has ratings;
# the report says so when it does not. Schools-off ids have no suffix, schools-on ids end in "_sch". SCHOOL_RUNS=0
# skips the schools-on half.
# Checks: from the base (schools off, HOA in, without extras), one factor at a time is switched off, each with comps off and on:
# garage points, yard points, errands (back to dining plus drive times), the on-site noise override (only when the
# subject file has one), and House B highway noise turned back on.
#
# The report puts the price each column is judged against under the comps off/on titles, then the grid, the checks,
# the leaders, the top lists, and at the end the comps and calculations: the subject's comp sales and comp value,
# its score worked factor by factor, and the comp sales and comp value of every top-N listing (comps on, HOA in,
# without extras). Comp sales come from comp_sales.csv (build_comp_values.py).
#
# Subject and prices come from the subject file (SUBJECT_FILE, default subject.json): mls, price (as listed),
# price_no_extras (price without items that convey with the house), optional noise_override. Env overrides:
# SUBJECT_MLS, PRICE_NO_EXTRAS, PRICE_LISTED, TOP (rows in each top list, default 10), SKIP_RUNS=1 to rebuild the
# report from the existing _s_ outputs without re-running the scenarios.
#
# Run: python src/run_scenarios.py > scenarios.txt 2>&1

HERE = Path(__file__).resolve().parent
DATA = config.DATA_DIR
_subject = config.load_subject()
SUBJECT = os.environ.get("SUBJECT_MLS") or _subject["mls"]
P_LISTED = os.environ.get("PRICE_LISTED") or str(_subject["price"])
P_NO = os.environ.get("PRICE_NO_EXTRAS") or str(_subject.get("price_no_extras") or _subject["price"])
NOISE_OV = _subject.get("noise_override")
TOP = int(os.environ.get("TOP", "10"))
BASE_ENV = {"HOUSE_NOISE_B": "0", "GARAGE_W": "8", "YARD_W": "10",
            "YARD_W_B": "10", "ERRANDS": "1", "A_MONEY": "tenyr", "COMP_HOUSES": "AB", "HOA_IN": "1",
            # Highway minutes to on-ramp starts (fetch_onramps.py), not mainline junction nodes; RAMP_DEST=junction
            # reproduces older runs.
            "RAMP_DEST": os.environ.get("RAMP_DEST", "onramp")}
# Flats in unit_type.csv lose 10 points in both houses (rerank_preferences.py, CONDO_PEN); without the file the
# penalty is off, and CONDO_PEN=0 reproduces older runs.
BASE_ENV["CONDO_PEN"] = os.environ.get("CONDO_PEN", "10" if (config.DATA_DIR / "unit_type.csv").exists() else "0")
# Big-box stores count as shopping (SHOP_BIGBOX=0 reproduces older runs). Flats keep the export's garage count unless
# FLAT_NO_GARAGE=1.
BASE_ENV["SHOP_BIGBOX"] = os.environ.get("SHOP_BIGBOX", "1")
BASE_ENV["FLAT_NO_GARAGE"] = os.environ.get("FLAT_NO_GARAGE", "0")
if NOISE_OV not in (None, ""):
    BASE_ENV["NOISE_OVERRIDE"] = f"A:{SUBJECT}={NOISE_OV}"
LOGS = config.data_file("scenario_logs")
WEIGHTS = rp.WEIGHTS
COMP_BLEND = rp.COMP_BLEND
ELASTICITY = float(os.environ.get("SIZE_ELASTICITY", "0.7"))  # same as build_comp_values.py
MIN_PRICE = os.environ.get("MIN_PRICE", "150000")
SCHOOL_W = float(os.environ.get("SCHOOL_W", "15"))  # same default as rerank_preferences.py

CHECKS = [
    ("nogarage", "No garage points", {"GARAGE_W": "0"}),
    ("noyard", "No yard points", {"YARD_W": "0", "YARD_W_B": "0"}),
    ("noerrands", "Dining and drive times instead of errands", {"ERRANDS": "0"}),
    ("bnoise", "House B highway noise on", {"HOUSE_NOISE_B": "1"}),
]
if "NOISE_OVERRIDE" in BASE_ENV:
    CHECKS.insert(3, ("nonoiseov", "Computed highway noise, no on-site override", {"NOISE_OVERRIDE": ""}))


def num(x):
    try:
        return float(str(x).replace(",", "").replace("$", ""))
    except (TypeError, ValueError):
        return None


def money(x):
    v = num(x)
    return f"${v:,.0f}" if v is not None else "-"


def schools_ready():
    """True when school_scores.csv exists and rates at least one listing."""
    p = DATA / "school_scores.csv"
    if not p.is_file():
        return False
    with open(p, encoding="utf-8", newline="") as fh:
        return any(num(r.get("school_score")) is not None for r in csv.DictReader(fh))


def build_scenarios(school_sets):
    """Return (id, group, key, env) for the grid at each (SCHOOLS value, id suffix), then the checks at schools off."""
    out = []
    for sch, sfx in school_sets:
        for comps in ("0", "1"):
            for hoa in ("1", "0"):
                for pid, price in (("no", P_NO), ("listed", P_LISTED)):
                    out.append((f"c{comps}_h{hoa}_{pid}{sfx}", "grid", (comps, hoa, pid, sch),
                                {"COMPS": comps, "HOA_IN": hoa, "SUBJECT_PRICE": price, "SCHOOLS": sch}))
    for comps in ("0", "1"):
        for cid, label, env in CHECKS:
            out.append((f"c{comps}_{cid}", "check", (comps, cid),
                        {"COMPS": comps, "SUBJECT_PRICE": P_NO, "SCHOOLS": "0", **env}))
    return out


def run(sid, env_over):
    env = dict(os.environ)
    env.update(BASE_ENV)
    env.update(env_over)
    env["SUBJECT_SUFFIX"] = f"_s_{sid}"
    LOGS.mkdir(exist_ok=True)
    log = LOGS / f"hs_s_{sid}.txt"
    with open(log, "w", encoding="utf-8") as fh:
        rc = subprocess.run([sys.executable, "-I", "-X", "utf8", str(HERE / "add_listing.py")], env=env,
                            stdout=fh, stderr=subprocess.STDOUT).returncode
    return rc, log


def ranked(house, sid):
    with open(DATA / f"preference_rank_{house}_s_{sid}.csv", encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


def place(rows, mls=SUBJECT):
    for i, r in enumerate(rows, 1):
        if r["mls"] == mls:
            return i, r
    return None, None


def name(r):
    return f"{r['community']} {r['mls']}"


def ordinal(n):
    return f"{n}{'th' if 10 <= n % 100 <= 20 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"


def ratio(r):
    v = num(r.get("comp_ratio"))
    return f"{v:.3f}" if v is not None else "-"


def cell(rows, with_ratio=False):
    i, r = place(rows)
    if i is None:
        return "-"
    s = f"{ordinal(i)} ({r['total']})"
    if with_ratio and r.get("comp_ratio"):
        s += f", {float(r['comp_ratio']):.2f}"
    return s


def main():
    ready = schools_ready() and os.environ.get("SCHOOL_RUNS", "1") == "1"
    school_sets = [("0", "")] + ([("1", "_sch")] if ready else [])
    res = {}
    for sid, group, key, env in build_scenarios(school_sets):
        if os.environ.get("SKIP_RUNS") != "1":
            rc, log = run(sid, env)
            if rc != 0:
                print(f"FAILED {sid} exit {rc}, log {log}")
                sys.exit(1)
        res[sid] = (ranked("A", sid), ranked("B", sid))
        print(f"{sid}: A {cell(res[sid][0])} B {cell(res[sid][1])}")

    comp_vals, comp_sales = {}, {}
    for fname in ("comp_values.csv", "comp_sales.csv"):
        if not (DATA / fname).is_file():
            print(f"note: {fname} not found; the comps section of the report will be empty (run build_comp_values.py)")
    if (DATA / "comp_values.csv").is_file():
        with open(DATA / "comp_values.csv", encoding="utf-8", newline="") as fh:
            comp_vals = {r["mls"]: r for r in csv.DictReader(fh)}
    if (DATA / "comp_sales.csv").is_file():
        with open(DATA / "comp_sales.csv", encoding="utf-8", newline="") as fh:
            for r in csv.DictReader(fh):
                comp_sales.setdefault(r["mls"], []).append(r)
    subj = place(res["c0_h1_no"][0])[1]
    sv = comp_vals.get(SUBJECT, {})
    cv = num(sv.get("comp_est_value"))
    cv_txt = money(cv) if cv else "no comp value"
    price_on = f"asking vs {cv_txt} comp value"

    L = [f"# Scenario report, {dt.date.today().isoformat()}", "",
         f"Subject: {subj['community']} {SUBJECT}, {money(P_NO)} without extras, {money(P_LISTED)} as listed. "
         f"Comp value {cv_txt} ({sv.get('comp_n', 0)} sales, {sv.get('comp_basis', '')} basis). Each cell is the subject's "
         "rank (score out of 100); with comps on it also shows asking price / comp value, under 1.00 means below comps.", "",
         "Comps off: money is judged on the asking price alone (House A 10-year cost per sq ft, House B cap rate). "
         "Comps on: half of each house's money score is the asking price against a year of sold comps. "
         "HOA out: monthly carrying costs leave money (House A drops HOA and the matching detached upkeep, "
         "House B adds HOA back to NOI).", "",
         "## 1. Comps x HOA x price", "",
         "| HOA | Price case | Comps off, A | Comps off, B | Comps on, A | Comps on, B |",
         "| --- | --- | --- | --- | --- | --- |",
         f"| | Price judged against | asking only | asking only | {price_on} | {price_on} |"]
    for sch, sfx in school_sets:
        L.append(f"| **Schools {'on' if sch == '1' else 'off'}** | | | | | |")
        for hoa in ("1", "0"):
            for pid, price, pl in (("no", P_NO, "without extras"), ("listed", P_LISTED, "as listed")):
                off, on = res[f"c0_h{hoa}_{pid}{sfx}"], res[f"c1_h{hoa}_{pid}{sfx}"]
                L.append(f"| {'in' if hoa == '1' else 'out'} | {pl}, {money(price)} | {cell(off[0])} | {cell(off[1])} | "
                         f"{cell(on[0], True)} | {cell(on[1], True)} |")
    if ready:
        L += ["", f"Schools on: {SCHOOL_W:g} of the 100 points rate the zoned elementary, middle and high schools; "
              "the other factors scale down to make room. Use schools off when the buyer's children will not attend "
              "the zoned schools."]
    else:
        L += ["", "Schools on: not run. school_scores.csv has no ratings yet (run fetch_schools.py with the state "
              "school ratings file), so every case is schools off."]
    L += ["", "Leader in each case (or the runner-up when the subject leads):", "",
          "| Case | House A | House B |", "| --- | --- | --- |"]

    def lead(rows):
        r = rows[0] if rows[0]["mls"] != SUBJECT else rows[1]
        tag = "" if rows[0]["mls"] != SUBJECT else "runner-up "
        return f"{tag}{name(r)} {r['total']}"
    for sch, sfx in school_sets:
        for comps in ("0", "1"):
            for hoa in ("1", "0"):
                for pid, pl in (("no", "without extras"), ("listed", "as listed")):
                    a, b = res[f"c{comps}_h{hoa}_{pid}{sfx}"]
                    L.append(f"| schools {'on' if sch == '1' else 'off'}, comps {'on' if comps == '1' else 'off'}, "
                             f"HOA {'in' if hoa == '1' else 'out'}, {pl} | {lead(a)} | {lead(b)} |")

    L += ["", "## 2. One factor at a time (schools off, HOA in, without extras)", "",
          "| Change | Comps off, A | Comps off, B | Comps on, A | Comps on, B |", "| --- | --- | --- | --- | --- |",
          f"| Price judged against | {money(P_NO)} asking | {money(P_NO)} asking | {money(P_NO)} vs {cv_txt} | {money(P_NO)} vs {cv_txt} |",
          f"| None (base) | {cell(res['c0_h1_no'][0])} | {cell(res['c0_h1_no'][1])} | {cell(res['c1_h1_no'][0], True)} | {cell(res['c1_h1_no'][1], True)} |"]
    for cid, label, _ in CHECKS:
        off, on = res[f"c0_{cid}"], res[f"c1_{cid}"]
        L.append(f"| {label} | {cell(off[0])} | {cell(off[1])} | {cell(on[0], True)} | {cell(on[1], True)} |")

    L += ["", f"## 3. Top {TOP} in each grid case", ""]
    for sch, sfx in school_sets:
        for comps in ("0", "1"):
            for hoa in ("1", "0"):
                for pid, pl in (("no", "without extras"), ("listed", "as listed")):
                    a, b = res[f"c{comps}_h{hoa}_{pid}{sfx}"]
                    L += [f"### Schools {'on' if sch == '1' else 'off'}, comps {'on' if comps == '1' else 'off'}, "
                          f"HOA {'in' if hoa == '1' else 'out'}, {pl}", "",
                          "| # | House A | Score | Price | Ratio | House B | Score | Price | Ratio |",
                          "| --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
                    for i in range(min(TOP, len(a), len(b))):
                        ra, rb = a[i], b[i]
                        L.append(f"| {i + 1} | {name(ra)} | {ra['total']} | {money(ra['price'])} | {ratio(ra)} | "
                                 f"{name(rb)} | {rb['total']} | {money(rb['price'])} | {ratio(rb)} |")
                    L.append("")
    if ready:
        a, b = res["c1_h1_no_sch"]
        seen = []
        for r in [place(a)[1]] + a[:TOP] + b[:TOP]:
            if r and r["mls"] not in [x["mls"] for x in seen]:
                seen.append(r)
        L += [f"### Zoned schools: subject and the top {TOP} (schools on, comps on, HOA in, without extras)", "",
              f"School points = {SCHOOL_W:g} x the percentile, among the house's candidate listings, of the mean rating of the zoned "
              "elementary, middle and high school (state ratings file; a whole-district zone uses that district's "
              "schools at the level). A listing with no rated school scores 0.5.", "",
              "| Listing | Zoned schools | Mean rating (0-1) | School score |", "| --- | --- | --- | --- |"]
        for r in seen:
            L.append(f"| {name(r)} | {r.get('schools_zoned', '')} | {r.get('school_raw') or '-'} | {r.get('s_school', '')} |")
        L.append("")

    # 4. Comps and calculations
    L += ["## 4. Comps and calculations", "",
          "### How a comp value is calculated", "",
          f"1. Sold prices: 12 months of sales from the configured sold-price feed, sales of {money(MIN_PRICE)} or more.",
          "2. Same type: detached, townhome or condo (parcel land use by address where the parcel layer covers the area; elsewhere the type is unknown and kept).",
          "3. Price band: only sales from half to double the asking price.",
          "4. Basis, first that has enough sales: same street as the listing's community and type (5 or more), same subdivision (3 or more), same subdivision with condo and townhome as one type (3 or more).",
          f"5. Comp value = median sold price x (listing sq ft / typical active sq ft for that community and type) ^ {ELASTICITY}. Sold sq ft is not public, so the size factor uses the active listings.",
          "6. Ratio = asking price / comp value. Under 1.00 is below comps.",
          f"7. Money score with comps on = {1 - COMP_BLEND:.1f} x the asking-price score + {COMP_BLEND:.1f} x (1 - percentile of the ratio among all listings). "
          "The asking-price score is House A's 10-year cost per sq ft percentile (lower is better) or House B's cap rate percentile.",
          "8. Total = (100 - garage - yard - schools) / 100 x (money, highway, errands and looks points) + garage points + yard points "
          f"+ school points (0 with schools off, {SCHOOL_W:g} x the school score with schools on).", ""]

    def comp_block(mls, title):
        v = comp_vals.get(mls, {})
        sales = sorted(comp_sales.get(mls, []), key=lambda s: s["week_of"])
        out = [f"### {title}", ""]
        if not sales or not v.get("comp_est_value"):
            n = int(num(v.get("comp_n")) or 0)
            return out + [f"No comp value ({n} sale{'' if n == 1 else 's'} matched, 3 needed); money is the asking-price score alone.", ""]
        prices = [num(s["price"]) for s in sales]
        med = statistics.median(prices)
        est = num(v["comp_est_value"])
        typ = num(v.get("typical_sqft"))
        out += ["| Week of | Sold price | Address | Subdivision | Type |", "| --- | --- | --- | --- | --- |"]
        out += [f"| {s['week_of']} | {money(s['price'])} | {s['address']} | {s['subdivision']} | {s['sale_type']} |" for s in sales]
        out += ["", f"- Basis: {v['comp_basis']}, {len(sales)} sales, low {money(min(prices))}, high {money(max(prices))}, median {money(med)}."]
        return out, est, typ, med

    subj_lines = comp_block(SUBJECT, f"Subject comps: {subj['community']} {SUBJECT}")
    if isinstance(subj_lines, tuple):
        lines, est, typ, med = subj_lines
        L += lines
        sq = num(subj["sqft"])
        fac = (sq / typ) ** ELASTICITY if sq and typ else 1.0
        L += [f"- Size: {sq:,.0f} sq ft against a typical {typ:,.0f} sq ft, factor ({sq:,.0f} / {typ:,.0f}) ^ {ELASTICITY} = {fac:.3f}.",
              f"- Comp value: {money(med)} x {fac:.3f} = {money(est)}.",
              f"- Ratio: {money(P_NO)} / {money(est)} = {num(P_NO) / est:.3f} without extras; {money(P_LISTED)} / {money(est)} = {num(P_LISTED) / est:.3f} as listed.", ""]
    else:
        L += subj_lines

    L += ["### Subject score, factor by factor (HOA in, without extras)", ""]
    g, y = float(BASE_ENV["GARAGE_W"]), {"A": float(BASE_ENV["YARD_W"]), "B": float(BASE_ENV["YARD_W_B"])}
    for house, idx in (("A", 0), ("B", 1)):
        off = place(res["c0_h1_no"][idx])[1]
        on = place(res["c1_h1_no"][idx])[1]
        k = (100 - g - y[house]) / 100
        w = WEIGHTS[house]
        m_off, m_on = float(off["s_money"]), float(on["s_money"])
        comp_part = (m_on - (1 - COMP_BLEND) * m_off) / COMP_BLEND
        money_in = f"10-year cost {money(off['tenyr_cost'])}, {money(off['tenyr_ppsf'])} per sq ft" if house == "A" else \
            f"cap rate {off['cap_rate_pct']}%"
        L += [f"House {house} ({money_in}; scale for the four base factors {k:.2f}):", "",
              "| Factor | Weight | Score, comps off | Points | Score, comps on | Points |", "| --- | --- | --- | --- | --- | --- |"]
        tot = {"off": 0.0, "on": 0.0}
        for f, col in (("money", "s_money"), ("highway", "s_highway"), ("dining", "s_dining"), ("looks", "s_looks")):
            a, b = float(off[col]), float(on[col])
            pa, pb = k * w[f] * a, k * w[f] * b
            tot["off"] += pa
            tot["on"] += pb
            label = "errands" if f == "dining" else f
            L.append(f"| {label} | {w[f]} x {k:.2f} | {a:.3f} | {pa:.1f} | {b:.3f} | {pb:.1f} |")
        for f, col, wt in (("garage", "s_garage", g), ("yard", "s_yard", y[house])):
            a, b = float(off[col]), float(on[col])
            tot["off"] += wt * a
            tot["on"] += wt * b
            L.append(f"| {f} | {wt:g} | {a:.3f} | {wt * a:.1f} | {b:.3f} | {wt * b:.1f} |")
        L += [f"| total | | | {tot['off']:.1f} (file {off['total']}) | | {tot['on']:.1f} (file {on['total']}) |", "",
              f"Money with comps on: {1 - COMP_BLEND:.1f} x {m_off:.3f} (asking-price score) + {COMP_BLEND:.1f} x {comp_part:.3f} "
              f"(ratio score, ratio {on.get('comp_ratio')}) = {m_on:.3f}.", ""]

    L += [f"### Comps for the top {TOP} (comps on, HOA in, without extras)", ""]
    a, b = res["c1_h1_no"]
    seen, groups = set(), {}
    for r in a[:TOP] + b[:TOP]:
        if r["mls"] in seen or r["mls"] == SUBJECT:
            continue
        seen.add(r["mls"])
        key = tuple(sorted((s["week_of"], s["price"], s["address"]) for s in comp_sales.get(r["mls"], [])))
        groups.setdefault(key, []).append(r)
    for key, members in groups.items():
        first = members[0]
        blk = comp_block(first["mls"], "Comp set for " + ", ".join(name(m) for m in members))
        if not isinstance(blk, tuple):
            L += blk
            continue
        lines, _, _, med = blk
        L += lines
        L += ["", "| Listing | Asking | Sq ft | Typical sq ft | Size factor | Comp value | Ratio |", "| --- | --- | --- | --- | --- | --- | --- |"]
        for m in members:
            v = comp_vals[m["mls"]]
            sq, typ, est = num(m["sqft"]), num(v.get("typical_sqft")), num(v["comp_est_value"])
            fac = (sq / typ) ** ELASTICITY if sq and typ else 1.0
            L.append(f"| {name(m)} | {money(m['price'])} | {sq:,.0f} | {typ:,.0f} | {fac:.3f} | {money(est)} | {num(m['price']) / est:.3f} |")
        L.append("")
    L += ["### Known limits", "",
          "- Sold homes have no size in the public data, so the size factor leans on active listings; a small house in a big-house neighborhood looks cheap.",
          "- Attached units are compared with nearby condo units when there are too few of one type, and some of those are smaller, so they can look expensive.",
          "- Communities with no matched sales keep the asking-price score alone: "
          + ", ".join(sorted({v["community"] for v in comp_vals.values() if not v.get("comp_est_value")})) + ".",
          "- Whether the weekly transfer lists are complete is unverified.", ""]
    out = DATA / "scenario_report.md"
    out.write_text("\n".join(L), encoding="utf-8")
    print("wrote", out)


if __name__ == "__main__":
    main()
