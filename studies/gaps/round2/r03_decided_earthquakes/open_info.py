"""Information only: the November ladders still open on 2026-12-01 (not in D1 or D2). Rule label as of the catalogue pull, gamma prices of the pull moment."""
import csv, json, re
from datetime import datetime, timedelta, timezone
UTC = timezone.utc
D = "../../../../data/r03_decided_earthquakes/"
exec(open("labels.py").read().split("# ---- catalogue ----")[0].split("def et_offset")[0])  # constants and STATE_SET only
CAT = [dict(eid=r["eid"], t=datetime.fromisoformat(r["origin"].replace("Z", "+00:00")), mag=float(r["pref_mag"]), place=r["place"]) for r in csv.DictReader(open(D + "events.csv"))]
def country_of(p):
    if "," not in p: return None
    last = p.rsplit(",", 1)[1].strip()
    return "United States" if last in STATE_SET or last == "United States" else last
w0 = datetime(2026, 11, 1, 5, tzinfo=UTC); w1 = datetime(2026, 12, 1, 5, tzinfo=UTC)
ev = json.load(open(D + "gamma/events_all.json"))
rows = []
for e in ev:
    if e["slug"] in ("how-strong-of-an-earthquake-will-occur-worldwide-by-november-30", "where-will-a-6pt0-magnitude-earthquake-occur-by-end-of-november"):
        for m in e["markets"]:
            q = m["question"]; T = float(re.search(r"([\d.]+)\+", q).group(1))
            c = None
            if "this month" in q: c = re.search(r"in (?:the )?([A-Za-z ]+?) this month", q).group(1).strip()
            inw = [x for x in CAT if w0 <= x["t"] < w1 and (c is None or country_of(x["place"]) == c)]
            yes = [x for x in inw if x["mag"] >= T + 0.2]; band = [x for x in inw if T - 0.2 <= x["mag"] < T + 0.2]
            lab = "Yes" if yes else ("band" if band else "No at window end + 24 h (after the pull)")
            rows.append(dict(market=q, rule_label=lab, first_qualifying=(yes[0]["t"].isoformat() if yes else ""), yes_price=json.loads(m["outcomePrices"])[0], note=m.get("closed")))
with open("out/open_markets_info.csv", "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0].keys())); w.writeheader(); w.writerows(rows)
for r in rows: print(r)
