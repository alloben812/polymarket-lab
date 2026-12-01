"""Cross-check: trades of the labelled markets in each fetched hour, archive last_trade_price rows vs data API tape rows (counts and shares)."""
import csv, json, pickle, glob, os
import numpy as np
from datetime import datetime, timezone
D = "../../../../data/r03_decided_earthquakes/"
G = list(csv.DictReader(open(D + "markets_extract.csv")))
rows = []
tot_a = tot_t = sh_a = sh_t = 0; both = 0
tcache = {}
for f in sorted(glob.glob(D + "ex/*.pkl")):
    e = pickle.load(open(f, "rb")); tag = e["tag"]
    h0 = int(datetime.strptime(tag, "%Y-%m-%dT%H").replace(tzinfo=timezone.utc).timestamp())
    L = e["ltp"]
    # archive prints by market code, venue time in s
    am = (L[2].astype(np.int64) // 2); at = (L[0] / 1000).astype(np.int64); asz = L[4]
    for m in np.unique(am):
        cid = G[int(m)]["cid"]
        if cid not in tcache:
            fn = D + f"tapes/{cid}.json"
            tcache[cid] = json.load(open(fn))["rows"] if os.path.exists(fn) else None
        if tcache[cid] is None: continue
        ta = [x for x in tcache[cid] if h0 <= x["ts"] < h0 + 3600]
        sa = (am == m) & (at >= h0) & (at < h0 + 3600)
        tot_a += int(sa.sum()); sh_a += float(asz[sa].sum()); tot_t += len(ta); sh_t += sum(x["size"] for x in ta)
        rows.append((tag, cid[:10], int(sa.sum()), len(ta), round(float(asz[sa].sum()), 1), round(sum(x["size"] for x in ta), 1)))
print("markets-hours with archive prints", len(rows), "archive prints", tot_a, "api trades", tot_t, "archive shares", round(sh_a, 1), "api shares", round(sh_t, 1))
with open("./out/crosscheck_tape.csv", "w", newline="") as f:
    w = csv.writer(f); w.writerow(["hour", "cid10", "archive_prints", "api_trades", "archive_shares", "api_shares"]); w.writerows(rows)
