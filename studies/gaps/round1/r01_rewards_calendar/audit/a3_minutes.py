# Auditor's own code: upper bounds of quotable minutes of the account's held markets (valid_q minutes in the minute tables),
# and the auditor's own gas windows (10:00 ET = 15:00 UTC in November, window [-5 min, +10 min)).
import pyarrow.parquet as pq, numpy as np, pandas as pd, datetime as dt
B = "/home/user/polymarket-lab/data/rewards_yield_map/build/"
print(pq.read_schema(B + "min_2026-11-28.s0.parquet").names)
WANT = {133, 803, 144, 1346, 781, 167, 1375, 1204, 405, 1340}
rows = []
for d in ("2026-11-28", "2026-11-29"):
    for j in range(3):
        t = pq.read_table(B + f"min_{d}.s{j}.parquet", columns=["ci", "minute", "valid_q"]).to_pandas()
        rows.append(t[t.ci.isin(WANT)].assign(date=d))
T = pd.concat(rows)
T["utc"] = pd.to_datetime(T.minute * 60, unit="s")
print(T.groupby(["ci", "date"]).valid_q.agg(["sum", "count"]))
hk = T[T.ci.isin([133, 803])]
print("HK valid_q minutes 28-29 (all days, upper bound on quoted):", int(hk.valid_q.sum()))
def gas_gated(m):  # minute m covers [60m, 60m+60); event 15:00 UTC each day
    s = (m * 60) % 86400; ev = 15 * 3600
    return (s < ev + 600) & (s + 60 > ev - 300)
for ci in (144, 1346):
    g = T[(T.ci == ci) & T.valid_q.astype(bool)]
    gg = g[gas_gated(g.minute.values)]
    print(ci, "valid_q minutes in my gas windows:", gg.groupby("date").size().to_dict(), gg.utc.min(), gg.utc.max())
