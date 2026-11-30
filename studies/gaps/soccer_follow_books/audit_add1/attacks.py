import sys, glob, json, numpy as np, pandas as pd
D = sys.argv[1]
R = pd.concat([pd.read_parquet(f) for f in sorted(glob.glob(f"{D}/add1/rows/*.parquet"))], ignore_index=True)
MK = pd.read_parquet(f"{D}/markets.parquet")
R["oos"] = R.m.map(MK.oos.to_dict()); R = R[R.oos & R.placed]
ph = json.load(open(f"{D}/planned_hours.json")); cand = ph["candidates"]
weeks = (pd.Timestamp(cand[-1].replace("T", " ")) - pd.Timestamp(cand[0].replace("T", " "))).total_seconds() / (7 * 86400)
SC = len(cand) / 79 / weeks
out = {"proc_subset_of_cand": all(t in set(cand) for t in ph["order"][:79])}
hs = np.where(R.side > 0, R.hold0, 1 - R.hold0)
R["unabs_val"] = R.unabsorbed * hs
U = {}
for (b, d, s), g in R[R.buyer != "S2"].groupby(["buyer", "delay", "size"]):
    if d in (5, 120):
        U[f"{b} d{d} {s}"] = dict(rows_unabs=int((g.unabsorbed > 1e-6).sum()), unabs_value_week=float(g.unabs_val.sum() * SC),
                                  exit_week=float(g.res_exit.sum() * SC), exit_week_unabs_at_zero=float((g.res_exit - g.unabs_val).sum() * SC))
out["unabsorbed_exit_at_hold"] = U
# precision excluding missing-mid events
P = {}
for d in (5, 120):
    for s in (50, 500, 5000):
        x = R[(R.buyer == "B0") & (R.delay == d) & (R["size"] == s) & (R.shares > 0)]
        for lab, xx in (("all", x), ("mid_known", x[x.mid_src != "none"])):
            r = xx[xx.real_move]; n = xx[~xx.real_move]
            g = r.res_exit.sum() / r.filled.sum(); l = -n.res_exit.sum() / n.filled.sum()
            P[f"d{d} {s} {lab}"] = dict(gain=round(g, 4), loss=round(l, 4), be=round(l / (g + l), 3), n_other=len(n))
out["precision_mid_known"] = P
# events per match close together (correlated markets of one match)
ev = R[(R.buyer == "B0") & (R.delay == 5) & (R["size"] == 50)][["event", "m", "t0_ms"]].sort_values(["event", "t0_ms"])
gap = ev.groupby("event").t0_ms.diff() / 1000
out["same_match_other_market_within_60s"] = int((gap <= 60).sum()); out["events"] = len(ev)
# S1 orders by real move share of mid source
out["mid_src_counts_events"] = R.drop_duplicates(["m", "t0_ms"]).mid_src.value_counts().to_dict()
print(json.dumps(out, indent=1, default=float))
