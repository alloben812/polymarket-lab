"""Auditor: compare own fills/marks (a1) with the executor's young fills and event nets; strict-protocol collateral sensitivity;
bootstrap recomputed with own code on the executor's event nets; liveness sensitivity; protocol-collateral definition.
usage: python3 -I a2_compare.py"""
import json, hashlib
import numpy as np, pandas as pd

LAB = "/home/user/polymarket-lab"; EX = LAB + "/studies/gaps/round4/r01_new_market_hours/out"; A = LAB + "/studies/gaps/round4/r01_new_market_hours/audit"
out = {}
mine = pd.read_csv(f"{A}/fills_P.csv"); my6 = mine[mine.young06].copy()
ex = pd.read_csv(f"{EX}/young_fills_P.csv"); ex6 = ex[(ex.age_min >= 0) & (ex.age_min < 360)].copy()
k = ["ci", "side", "half"]
my6["midx"] = my6.midx.astype(int); ex6["midx"] = ex6.minute_idx.astype(int)
mg = my6.merge(ex6, on=["ci", "midx", "side", "half"], how="outer", indicator=True, suffixes=("_me", "_ex"))
out["young06_fills_me"] = len(my6); out["young06_fills_ex"] = len(ex6); out["merge"] = mg._merge.value_counts().to_dict()
both = mg[mg._merge == "both"]
out["price_equal"] = bool(np.allclose(both.price_me, both.price_ex)); out["size_equal"] = bool(np.allclose(both.size_me, both.size_ex))
d = both.pnl_b - both.pnl_bplain
out["pnl_b_ex_sum"] = float(both.pnl_b.sum()); out["pnl_bplain_me_sum"] = float(both.pnl_bplain.sum())
out["fills_where_adjusted_differs_from_plain_by_gt_0.5usd"] = int((d.abs() > 0.5).sum())
out["largest_abs_diff"] = both.assign(d=d).reindex(d.abs().sort_values(ascending=False).index)[["ci", "midx", "side", "price_me", "size_me", "pnl_b", "pnl_bplain", "pnl_a", "pnl_c"]].head(6).to_dict("records")
out["young06_f_short"] = int(ex6.f_short.sum()); out["young06_f_wide"] = int(ex6.f_wide.sum())
# all young fills (all ages) compare
myy = mine[mine.ci.isin(ex.ci.unique())]
out["young_all_ages_fills_me_vs_ex"] = [len(myy), len(ex)]
# universe fill count vs executor marked fills file
fm = pd.read_csv(LAB + "/data/round4_r01_new_market_hours/fills_marked_P.csv")
out["universe_fills_me_vs_ex"] = [len(mine), len(fm)]
# bootstrap with own code on executor event nets
ev = pd.read_csv(f"{EX}/events_young.csv")
v = ev.net.values; rng = np.random.default_rng(20261201)
b = np.array([v[rng.integers(0, len(v), len(v))].sum() for _ in range(2000)])
out["boot_on_ex_event_nets"] = dict(n=len(v), sum=float(v.sum()), p5=float(np.percentile(b, 5)), p95=float(np.percentile(b, 95)))
out["ex_max_event_share"] = float(v.max() / v[v > 0].sum())
# own event nets: compare to executor's
myev = pd.read_csv(f"{A}/event_net_P.csv", index_col=0).iloc[:, 0]
cmp_ = pd.concat([myev.rename("me"), ev.set_index(ev.event.astype(str)).net.rename("ex")], axis=1)
cmp_.index = cmp_.index.astype(str)
out["event_net_maxabsdiff"] = float((cmp_.me - cmp_.ex).abs().max())
out["event_ids_equal"] = set(myev.index.astype(str)) == set(ev.event.astype(str))
# deciding-number worst case: NET6 with the worst of the three marks and model O
out["NET6_floor_any_mark"] = min(567.1659 - 185.46, 567.1659 - 113.92, 567.1659 - 46.35)
json.dump(out, open(f"{A}/a2_compare.json", "w"), indent=1, default=str)
print(json.dumps(out, indent=1, default=str))
