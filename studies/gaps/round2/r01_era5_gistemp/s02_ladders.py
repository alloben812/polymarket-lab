"""Step 2: ladder table from the saved gamma search result (no deciding numbers)."""
import sys, json, re, csv, datetime as dt
sys.path.insert(0, "/home/user/polymarket-lab/studies/gaps/round2/r01_era5_gistemp")
import common as C
MON = {m: i + 1 for i, m in enumerate(["january", "february", "march", "april", "may", "june", "july", "august", "september", "october", "november", "december"])}
ev = json.load(open(C.DATA + "/events_search_raw.json"))
rows, excl = [], []
for slug, e in ev.items():
    t = e["title"]
    m1 = re.match(r"^(\w+) (\d{4}) Temperature Increase", t)
    m2 = re.match(r"^(?:(\d{4}) (\w+)|(\w+) (\d{4})) 1st, 2nd,? (?:or |, )?3rd hottest on record", t)
    if m1:
        typ, mon, yr = "temp", m1.group(1).lower(), int(m1.group(2))
    elif m2:
        typ = "rank"
        mon = (m2.group(2) or m2.group(3)).lower(); yr = int(m2.group(1) or m2.group(4))
    else:
        continue
    if mon not in MON:
        continue
    tm = (yr, MON[mon])
    if not ((2024, 9) <= tm <= (2026, 10)):
        continue
    if not e.get("closed"):
        excl.append((slug, "not closed")); continue
    for mk in e["markets"]:
        op = json.loads(mk["outcomePrices"]) if isinstance(mk["outcomePrices"], str) else mk["outcomePrices"]
        toks = json.loads(mk["clobTokenIds"]) if isinstance(mk["clobTokenIds"], str) else mk["clobTokenIds"]
        outs = json.loads(mk["outcomes"]) if isinstance(mk["outcomes"], str) else mk["outcomes"]
        iy = outs.index("Yes")
        fs = mk.get("feeSchedule") or {}
        rows.append(dict(event=slug, title=t, type=typ, year=yr, month=MON[mon], cid=mk["conditionId"], bucket=mk.get("groupItemTitle") or "",
                         question=mk["question"], yes_token=toks[iy], final_yes=op[iy], fee_rate=fs.get("rate", ""), fees_enabled=mk.get("feesEnabled"),
                         volume=mk.get("volumeNum"), closed_time=mk.get("closedTime", ""), end_date=e.get("endDate", ""), uma=mk.get("umaResolutionStatus", "")))
with open(C.DATA + "/ladders.csv", "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0].keys())); w.writeheader(); w.writerows(rows)
evs = sorted({(r["year"], r["month"], r["type"], r["event"]) for r in rows})
print(len(evs), "events", len(rows), "markets", excl)
from collections import Counter
print(Counter(r["type"] for r in rows if True))
for x in evs: print(x)
