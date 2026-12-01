"""Sports class, reported apart: births = candidates with a new_market row in the sports files (hour of the row), prints and notional of the
sports markets in the clock hours h0..h0+5 from the derived market-hour tables (`*.mk.parquet` of the exchange sweep: trade count and notional
of ALL prints of the market-hour, no side, no marks). Not read from the archive. Window as in step A."""
import glob, json, os
import pandas as pd, pyarrow.parquet as pq, datetime as dt
D = "/home/user/polymarket-lab/data/round4_r04_first_takers"
HH = "/home/user/polymarket-lab/data/exchange_sweep_books/hours"
OUT = "/home/user/polymarket-lab/studies/gaps/round4/r04_first_takers/out"
A = json.load(open(f"{D}/stepA.json"))
H = 3600000
def hts(tag): return int(dt.datetime.strptime(tag, "%Y-%m-%dT%H").replace(tzinfo=dt.timezone.utc).timestamp()) * 1000
C = pq.read_table(f"{D}/cands.parquet", columns=["cid", "nm_hour", "klass", "cat"]).to_pandas()
C = C[C.klass == "sports"]
C["t"] = C["nm_hour"].map(hts)
C = C[(C.t >= A["H0"]) & (C.t < A["WEND"])]
byhour = {}
rows = []
hours = sorted(set(C.nm_hour))
import numpy as np
# gather mk rows of sports files for every hour (all hours in 20-29 Nov; mk tables exist for all)
mk = {}
for f in glob.glob(f"{HH}/*.sports*.mk.parquet"):
    h = os.path.basename(f)[:13]
    t = pq.read_table(f, columns=["cid", "ntr", "usd"]).to_pandas()
    mk[h] = t if h not in mk else pd.concat([mk[h], t])
first = C.groupby("cid")["nm_hour"].first()
res = {"births": int(len(first))}
tot_n = tot_u = 0.0; traded = 0
nm_by_hour = first.groupby(first).apply(lambda s: set(s.index))
cnt_n = {}; cnt_u = {}
for h0, cids in nm_by_hour.items():
    t0 = hts(h0)
    for k in range(6):
        hk = dt.datetime.fromtimestamp((t0 + k * H) / 1000, dt.timezone.utc).strftime("%Y-%m-%dT%H")
        if hk not in mk: continue
        d = mk[hk]; d = d[d.cid.isin(cids)]
        for c, n, u in zip(d.cid, d.ntr, d.usd):
            cnt_n[c] = cnt_n.get(c, 0) + n; cnt_u[c] = cnt_u.get(c, 0.0) + u
res["births_with_a_print_in_h0_to_h0+5"] = int(sum(1 for v in cnt_n.values() if v > 0))
res["prints_h0_to_h0+5"] = float(sum(cnt_n.values())); res["notional_usd_h0_to_h0+5_all_sides"] = float(sum(cnt_u.values()))
res["window_days"] = (A["WEND"] - A["H0"]) / (24 * H)
res["notional_usd_per_day"] = res["notional_usd_h0_to_h0+5_all_sides"] / res["window_days"]
json.dump(res, open(f"{OUT}/sports_apart.json", "w"), indent=1)
print(res)
