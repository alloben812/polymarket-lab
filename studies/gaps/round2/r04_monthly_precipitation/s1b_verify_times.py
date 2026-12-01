"""Check the parsed archive timestamps of every product that fixes a decision time against the IEM listing (`entered`)."""
import sys, json, csv; sys.path.insert(0, "/home/user/polymarket-lab/studies/gaps/round2/r04_monthly_precipitation")
import net
D = "/home/user/polymarket-lab/data/r04_monthly_precipitation/"
O = "/home/user/polymarket-lab/studies/gaps/round2/r04_monthly_precipitation/out/"
L = json.load(open(D + "labels.json"))
need = {}
for key, ev in L.items():
    city = key.split("-")[0]
    if ev["info"]["clm_first_t"]: need[("CLM", city, ev["info"]["clm_first_t"])] = 1
    for l in ev["legs"]:
        if l["dead_t"]: need[("CLI", city, l["dead_t"])] = 1
rows = []; cache = {}
for (kind, city, t) in sorted(need):
    pil = f"{kind}{city}"
    day = t[:10]
    if (pil, day) not in cache:
        b = net.get(f"https://mesonet.agron.iastate.edu/api/1/nws/afos/list.json?pil={pil}&date={day}")
        cache[(pil, day)] = [x["entered"] for x in json.loads(b)["data"]] if b else None
    ent = cache[(pil, day)]
    want = t[:16].replace("T", "T") 
    hit = [e for e in (ent or []) if e[:16] == t[:16]]
    rows.append(dict(kind=kind, city=city, parsed_utc=t[:16] + "Z", listing_entered=",".join(hit) if hit else ("NOT FOUND among " + ",".join(e[11:16] for e in (ent or []))), ok=bool(hit)))
with open(O + "timestamp_check.csv", "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=rows[0].keys()); w.writeheader(); w.writerows(rows)
print(sum(r["ok"] for r in rows), "of", len(rows), "match")
for r in rows:
    if not r["ok"]: print(r)
