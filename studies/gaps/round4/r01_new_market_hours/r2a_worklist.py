"""R4-01 step B0: young set and the (market, day) replay worklist. usage: python3 -I r2a_worklist.py"""
import json, datetime as dt, numpy as np, pandas as pd
import os as _os
LAB = _os.path.normpath(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "../../../..")); R0 = LAB + "/data/rewards_yield_map"; OUT = LAB + "/data/round4_r01_new_market_hours"
UTC = dt.timezone.utc
M0 = int(dt.datetime(2026, 11, 26, tzinfo=UTC).timestamp()) // 60
facts = json.load(open(OUT + "/facts.json")); params = json.load(open(R0 + "/params.json")); cands = json.load(open(R0 + "/candidates.json"))
CIDS = sorted(cands)
lo = dt.datetime(2026, 11, 26, tzinfo=UTC).timestamp(); hi = dt.datetime(2026, 11, 29, 18, tzinfo=UTC).timestamp()
R = pd.read_parquet(OUT + "/rows_P.parquet", columns=["ci", "minute", "R", "valid_q"])
fv = R[R.valid_q].groupby("ci").agg(first_min=("minute", "min"))
r_first = R.merge(fv.reset_index(), left_on=["ci", "minute"], right_on=["ci", "first_min"]).groupby("ci").R.first()
young = sorted(ci for ci, f in facts.items() if f["created"] and lo <= f["created"] < hi and int(ci) in r_first.index and r_first[int(ci)] >= 50)
young = [int(x) for x in young]
print("young N1", len(young))
days = ["2026-11-26", "2026-11-27", "2026-11-28", "2026-11-29"]


def eff(ci, di):
    p = params[CIDS[ci]]
    if days[di] in p if di < 4 else False:
        return p[days[di]]["msz"], p[days[di]]["v"]
    ks = sorted(p)
    k = min(ks, key=lambda d: abs(days.index(d) - di))
    return p[k]["msz"], p[k]["v"]


work = {}   # (ci, di) -> group
for ci in young:
    cd = int((facts[str(ci)]["created"] // 60 - M0) // 1440)
    for di in range(max(cd, 0), 5):
        work[(ci, di)] = "A"
for n in "PO":
    F = pd.read_parquet(f"{OUT}/fills_{n}.parquet")
    for X in (0, 120, 1440):
        j = F.minute_idx.values + 1 + X
        di = np.minimum(j // 1440, 4)
        for ci, d in set(zip(F.ci.values.tolist(), di.tolist())):
            work.setdefault((ci, d), "B")
            # lookback of 10 minutes may cross midnight backwards
            if X and (j % 1440 < 10).any():
                pass
    # lookback across midnight: add previous day for j with j%1440<10
    for X in (120, 1440):
        j = F.minute_idx.values + 1 + X
        sel = (j % 1440 < 10) & (j // 1440 >= 1) & (j // 1440 <= 4)
        for ci, d in set(zip(F.ci.values[sel].tolist(), (j[sel] // 1440 - 1).tolist())):
            work.setdefault((ci, d), "B")
rows = []
for (ci, di), g in work.items():
    m, v = eff(ci, di)
    rows.append((ci, di, g, m, v, ci % 3))
W = pd.DataFrame(rows, columns=["ci", "di", "grp", "msz", "v", "shard"])
W.to_parquet(OUT + "/worklist.parquet", index=False)
json.dump(young, open(OUT + "/young_ci.json", "w"))
print(W.grp.value_counts().to_dict(), len(W), W.groupby(["di"]).size().to_dict())
