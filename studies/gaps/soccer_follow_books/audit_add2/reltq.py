"""Audit: E0 prize measured against the market's own first reaction tq instead of the first print. usage: python3 -I reltq.py"""
import numpy as np, pandas as pd, json, glob, os
S = "/home/user/polymarket-lab/studies/gaps/soccer_follow_books"
O = pd.read_csv(f"{S}/out/addendum2_orders.csv"); SC = 1218 / 79 / 13.506
o = O[(O["sample"] == "out")].copy()
o["ahead_of_tq"] = o.lead_s - o.t0_minus_tq_s  # >0: order matched before the quotes' first move
out = {}
print("E0 exit cap .02: per USD by seconds ahead of tq (all leads pooled)")
bins = [(-1e9, -0.0005), (-0.0005, 1), (1, 3), (3, 10), (10, 30), (30, 1e9)]
for B in (50, 500, 5000):
    x = o[(o.buyer == "E0") & (o.cap_over_best_ask == 0.02) & (o.size_usd == B)]
    s = []
    for lo, hi in bins:
        y = x[(x.ahead_of_tq > lo) & (x.ahead_of_tq <= hi)]
        s.append(f"({lo:g},{hi:g}] n={len(y)} {100*y.result_exit.sum()/max(y.dollars_filled.sum(),1e-9):+.1f}c fill{100*y.dollars_filled.sum()/max(y.dollars_sent.sum(),1):.0f}%")
    print(B, " | ".join(s))
print("Source Y s ahead of tq: each event uses the largest grid lead X with X <= (t0-tq)+Y (order at or after tq - Y), E0 exit cap .02, per week k USD")
for B in (50, 500, 5000):
    x = o[(o.buyer == "E0") & (o.cap_over_best_ask == 0.02) & (o.size_usd == B)]
    row = []
    for Y in (0, 1, 3, 10, 30):
        y = x[x.lead_s <= x.t0_minus_tq_s + Y + 1e-9]
        pick = y.sort_values("lead_s").groupby(["match", "market", "t0_utc"]).tail(1)
        row.append(f"Y={Y}s: {pick.result_exit.sum()*SC/1e3:+.1f}k ({100*pick.result_exit.sum()/pick.dollars_filled.sum():+.1f}c, lead med {pick.lead_s.median():g}s, n={len(pick)})")
        out[f"{B}|{Y}"] = pick.result_exit.sum() * SC / 1e3
    print(B, " ; ".join(row))
# E0 orders placed after the quotes moved (ahead_of_tq < 0) at leads 120..1
for L in (10, 3, 1):
    x = o[(o.buyer == "E0") & (o.cap_over_best_ask == 0.02) & (o.size_usd == 50) & np.isclose(o.lead_s, L)]
    a = x[x.ahead_of_tq > 0]; b = x[x.ahead_of_tq <= 0]
    print(f"lead {L}s 50USD: before tq n={len(a)} {100*a.result_exit.sum()/a.dollars_filled.sum():+.1f}c {a.result_exit.sum()*SC/1e3:+.1f}k ; after tq n={len(b)} {100*b.result_exit.sum()/b.dollars_filled.sum():+.1f}c {b.result_exit.sum()*SC/1e3:+.1f}k")
json.dump(out, open(f"{S}/audit_add2/reltq_out.json", "w"))
tags = sorted({os.path.basename(p).split('.')[0] for p in glob.glob('/home/user/polymarket-lab/data/soccer_follow_books/add2/rows/*.events.parquet')})
print("processed hours with events: first", tags[0], "last", tags[-1], "by month", pd.Series([t[:7] for t in tags]).value_counts().sort_index().to_dict())
