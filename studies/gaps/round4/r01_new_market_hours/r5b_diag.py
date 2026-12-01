import glob, json, datetime as dt, numpy as np, pandas as pd, pyarrow.parquet as pq
import os as _os
LAB = _os.path.normpath(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "../../../..")); R0 = LAB + "/data/rewards_yield_map"; BLD = R0 + "/build"; OUT = LAB + "/data/round4_r01_new_market_hours"
M0 = int(dt.datetime(2026, 11, 26, tzinfo=dt.timezone.utc).timestamp()) // 60
rep = pd.concat([pd.read_parquet(f) for f in sorted(glob.glob(OUT + "/replay/*.parquet"))]).drop_duplicates(["ci", "minute_idx"])
parts = []
for d in ["2026-11-26", "2026-11-27", "2026-11-28", "2026-11-29"]:
    for j in range(3):
        parts.append(pq.read_table(f"{BLD}/min_{d}.s{j}.parquet", columns=["ci", "minute", "bb", "ba", "valid_q"]).to_pandas())
T = pd.concat(parts); T["minute_idx"] = (T.minute - M0).astype(np.int32)
m = T.merge(rep, on=["ci", "minute_idx"], suffixes=("_t", "_r"))
m["day"] = m.minute_idx // 1440
bad = m[m.valid_q & ~m.valid]
print(bad.groupby("day").size(), m.groupby("day").size())
g = bad.groupby("ci").size().sort_values(ascending=False)
print(g.head(10), len(g), "markets with mismatch of", m.ci.nunique())
print((bad.minute_idx % 1440).describe())
c = g.index[0]; x = m[m.ci == c].sort_values("minute_idx")
print(x[(x.valid_q != x.valid)].head(10))
print(x[x.day==x[x.valid_q != x.valid].day.iloc[0]].iloc[::120][["minute_idx","bb_t","ba_t","valid_q","bb_r","ba_r","valid"]])
