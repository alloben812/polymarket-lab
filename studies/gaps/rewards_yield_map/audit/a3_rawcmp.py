import json, sys, collections
import pyarrow.parquet as pq
A = "/home/user/polymarket-lab/data/rewards_yield_map"
C = sorted(json.load(open(A + "/candidates.json")))
ETN = {0: "price_change", 1: "last_trade_price", 2: "tick_size_change", 3: "best_bid_ask"}
for tg in ("2026-11-28T12", "2026-11-29T03"):
    raw = json.load(open(f"{A}/audit/rawcheck_{tg}.json"))["counts"]
    ext = collections.Counter()
    for j in range(3):
        t = pq.read_table(f"{A}/ext/{tg}.ev.s{j}.parquet", columns=["ci", "et"]).to_pandas()
        for (ci, et), n in t.groupby(["ci", "et"]).size().items():
            ext[f"{C[ci]}|{ETN[et]}"] += int(n)
        b = pq.read_table(f"{A}/ext/{tg}.bk.s{j}.parquet", columns=["ci"]).to_pandas()
        for ci, n in b.groupby("ci").size().items():
            ext[f"{C[ci]}|book"] += int(n)
    keys = sorted(set(raw) | {k for k in ext if k.split("|")[0] in {x.split("|")[0] for x in raw}})
    diff = [(k, raw.get(k, 0), ext.get(k, 0)) for k in keys if raw.get(k, 0) != ext.get(k, 0)]
    print(tg, "keys", len(keys), "raw rows", sum(raw.values()), "ext rows (same markets/types)", sum(ext.get(k, 0) for k in keys), "diffs", diff[:10])
