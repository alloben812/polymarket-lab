"""Auditor: bootstrap with round-1 seed 7 (protocol seed decides), creation-minute cluster events, day shares. usage: python3 -I a4_misc.py"""
import json, numpy as np, pandas as pd
A = "/home/user/polymarket-lab/studies/gaps/round4/r01_new_market_hours/audit"
ev = pd.read_csv(f"{A}/event_net_P.csv", index_col=0).iloc[:, 0]
v = ev.values; rng = np.random.default_rng(7)
b = np.array([v[rng.integers(0, len(v), len(v))].sum() for _ in range(2000)])
yc = pd.read_csv("/home/user/polymarket-lab/studies/gaps/round4/r01_new_market_hours/out/young_markets.csv")
cl = yc[yc.created_utc.isin(["2026-11-26 00:47", "2026-11-26 02:27"])]
cle = set(cl.event.astype(str))
out = dict(seed7_p5=float(np.percentile(b, 5)), seed7_p95=float(np.percentile(b, 95)), cluster_events=sorted(cle),
           cluster_events_net_own=float(ev[ev.index.astype(str).isin(cle)].sum()), total_own=float(v.sum()),
           net_without_cluster_events_own=float(v.sum() - ev[ev.index.astype(str).isin(cle)].sum()),
           events_with_nonzero_net=int((v != 0).sum()))
json.dump(out, open(f"{A}/a4_misc.json", "w"), indent=1); print(out)
