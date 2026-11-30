import sys, json, numpy as np, pandas as pd
D, CSVP = sys.argv[1:3]
A = pd.read_csv(CSVP); MK = pd.read_parquet(f"{D}/markets.parquet")
ph = json.load(open(f"{D}/planned_hours.json")); cand = ph["candidates"]
SC = len(cand) / 79 / ((pd.Timestamp(cand[-1].replace("T", " ")) - pd.Timestamp(cand[0].replace("T", " "))).total_seconds() / (7 * 86400))
st = MK.drop_duplicates("slug").set_index("slug").start
A["mins"] = (pd.to_datetime(A.t0_utc, utc=True) - pd.to_datetime(A.market.map(st), utc=True)).dt.total_seconds() / 60
O = A[A["sample"] == "out"]; I = A[A["sample"] == "in"]
res = {}
for b, d, col in (("B0", 5, "result_exit"), ("S1", 5, "result_exit"), ("S2", 5, "result_hold"), ("S2", 120, "result_hold"), ("S1", 120, "result_hold")):
    for fam in ("soccer-top-ml", "soccer-other-ml"):
        res[f"{b} d{d} {fam} {col}"] = [round(O[(O.buyer == b) & (O.delay_s == d) & (O.size_usd == s) & (O.family == fam)][col].sum() * SC) for s in (50, 500, 5000)]
x = O[(O.buyer == "B0") & (O.delay_s == 5) & (O.size_usd == 50)]
res["B0 d5 50 exit per USD by phase"] = {lab: round(g.result_exit.sum() / g.dollars_filled.sum(), 4) for lab, g in x.groupby(pd.cut(x.mins, [-1e9, 45, 75, 1e9], right=False))}
x = O[(O.buyer == "S1") & (O.delay_s == 5) & (O.size_usd == 50)]
res["S1 d5 50 exit per USD by phase"] = {lab: round(g.result_exit.sum() / g.dollars_filled.sum(), 4) for lab, g in x.groupby(pd.cut(x.mins, [-1e9, 45, 75, 1e9], right=False))}
res["S1 real share out"] = float(O[(O.buyer == "B0") & (O.delay_s == 5) & (O.size_usd == 50)].real_move.mean())
res["in-sample B0 d5 50 exit"] = float(I[(I.buyer == "B0") & (I.delay_s == 5) & (I.size_usd == 50)].result_exit.sum())
res["in-sample S2 d5 50 hold"] = float(I[(I.buyer == "S2") & (I.delay_s == 5) & (I.size_usd == 50)].result_hold.sum())
res["in-sample S2 d120 500 hold"] = float(I[(I.buyer == "S2") & (I.delay_s == 120) & (I.size_usd == 500)].result_hold.sum())
res["orders"] = len(A)
print(json.dumps({k: str(v) for k, v in res.items()}, indent=1))
