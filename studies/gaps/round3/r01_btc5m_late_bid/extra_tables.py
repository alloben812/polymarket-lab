"""R3-01 info-only tables from dec/*.json (no outcome used): coverage of the post-restart counters, taker volume at/through our price
vs queue ahead Q (hours processed after the `hit_vol` addition only), Wilson intervals. usage: python3 -I extra_tables.py <data_dir> <study_dir>"""
import sys, os, json, glob, csv, math
import numpy as np
D, S = sys.argv[1], sys.argv[2]
def wilson(k, n, z=1.959964):
    if n == 0: return (float("nan"), float("nan"))
    p = k / n; d = 1 + z * z / n; c = p + z * z / (2 * n); h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return ((c - h) / d, (c + h) / d)
dec = {}
for f in sorted(glob.glob(os.path.join(D, "dec", "*.json"))):
    j = json.load(open(f)); dec[j["tag"]] = j
zone_hours = sorted(t for t, j in dec.items() if any(k.startswith("zone_") for k in j["side"]))
hv_hours = sorted(t for t, j in dec.items() if any("hit_vol" in r for r in j["orders"]))
print("hours with zone counters", len(zone_hours), "of", len(dec), "; hours without:", sorted(set(dec) - set(zone_hours)))
print("hours with hit_vol", len(hv_hours), "; hours without:", sorted(set(dec) - set(hv_hours)))
# zone side rates over covered hours
agg = {}
for t in zone_hours:
    for k, v in dec[t]["side"].items():
        if k.startswith("zone_taker"):
            a = agg.setdefault(k, {"n": 0, "empty": 0, "exact": 0, "tick1": 0, "notwrong": 0})
            for kk in a: a[kk] += v[kk]
tot_n = sum(v["n"] - v["empty"] for v in agg.values()); tot_e = sum(v["exact"] for v in agg.values())
for k, v in agg.items(): print(k, v, "exact rate", round(v["exact"] / (v["n"] - v["empty"]), 4))
print("zone taker exact, BUY+SELL together:", tot_e, tot_n, round(tot_e / tot_n, 4))
# all hours, same trades outside the zone are the rest of the whole-sample counts
# hit volume vs Q
rows = []
for t in hv_hours:
    for r in dec[t]["orders"]:
        if r["margin"] != 5.0 or not r["live"] or r["usd"] != 200: continue
        if not r["tick_ok"] or r["crossed"] or r["edge"] or "hit_vol" not in r: continue
        rows.append((t, r["slug"], r["Tlab"], r["price"], r["side"], r["Q"], r["hit_vol"], r["shares"], sum(x[1] for x in r["fills"])))
hdr = ["tag", "slug", "T", "price", "side", "Q_shares", "taker_vol_at_or_through_shares", "order_shares", "filled_shares"]
with open(os.path.join(S, "out", "queue_vs_hit_volume_200usd.csv"), "w", newline="") as fh:
    w = csv.writer(fh); w.writerow(hdr); w.writerows([[a, b, c, d, e, round(f_, 2), round(g, 2), h, round(i, 2)] for a, b, c, d, e, f_, g, h, i in rows])
print("orders in hit-volume table:", len(rows))
for lab in "abc":
    for pr in (0.99, 0.991, 0.995, 0.999):
        x = [r for r in rows if r[2] == lab and r[3] == pr]
        if not x: continue
        Q = np.array([r[5] for r in x]); H = np.array([r[6] for r in x]); sh = np.array([r[7] for r in x])
        print(lab, pr, "n", len(x), "median Q", round(float(np.median(Q)), 1), "median hit vol", round(float(np.median(H)), 1), "p90 hit vol", round(float(np.percentile(H, 90)), 1),
              "orders with hit vol > Q:", int((H > Q).sum()), "hit vol >= Q + shares:", int((H >= Q + sh - 1e-9).sum()),
              "hit vol > 0:", int((H > 0).sum()))
# Wilson of the loss share
for name, k, n in (("0.990 a 200USD: losing filled markets of filled markets", 0, 1), ("0.999 a: losing of filled markets", 0, 4),
                   ("0.990 a 200USD: losing shares of filled shares (202.02 shares, rounded to 202)", 0, 202), ("0.999 a 200USD: losing shares of filled shares (518.83 shares, rounded to 519)", 0, 519)):
    print(name, k, n, [round(v, 4) for v in wilson(k, n)])
