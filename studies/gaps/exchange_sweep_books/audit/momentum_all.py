"""Auditor's approximate event-follower over ALL families and all 240 hours, from the author's per-event tables
(columns m0, sgn, dmove, ref only; own computation). No future information in the decision: the move is visible at
detection; entry = mid at detection + 0.01 against us (optimistic: half-spread 0.01, no further drift before the
fill); value = the protocol reference (mid 10 min after t0, or resolution); taker fee by family rate.
usage: python3 -I momentum_all.py <author_hours_dir> <meta_markets_parquet> <out_json>
"""
import sys, glob, json
import numpy as np, pandas as pd

hd, mp, outp = sys.argv[1:4]
M = pd.read_parquet(mp, columns=["cid", "family", "event_key"]).drop_duplicates("cid").set_index("cid")
L = []
for f in sorted(glob.glob(f"{hd}/2026-11-2*.ev.parquet")):
    d = pd.read_parquet(f, columns=["cid", "t0", "m0", "sgn", "dmove", "ref"])
    d["tag"] = f.split("/")[-1][:13]
    L.append(d)
ev = pd.concat(L, ignore_index=True)
ev = ev[ev.ref.notna()].copy()
ev["family"] = ev.cid.map(M["family"]).fillna("unmapped")
ev["ek"] = ev.cid.map(M["event_key"]).fillna(ev.cid)


def rate(f):
    if f in ("crypto_updown_5m_btc", "crypto_updown_15m_btc"):
        return 0.05
    if f.startswith("crypto") or f.startswith("commodity"):
        return 0.01
    if f.startswith(("weather", "economy", "culture", "mentions", "politics")):
        return 0.01
    if f.startswith("geopolitics"):
        return 0.0
    return 0.05


ev["rate"] = ev.family.map(rate)
mid_det = ev.m0 + ev.dmove
up = ev.sgn > 0
cost = np.where(up, mid_det + 0.01, 1 - mid_det + 0.01)
cost = np.clip(cost, 0.01, 0.99)
val = np.where(up, ev.ref, 1 - ev.ref)
ev["pnl50"] = (50 / cost) * (val - cost - ev.rate * cost * (1 - cost))
ev["part"] = np.where(ev.tag < "2026-11-25", "early", "late")
ev["day"] = ev.tag.str[:10]
sc = 604800 / (120 * 2960)  # per part
rng = np.random.default_rng(1)
res = {}
for (fam, part), g in ev.groupby(["family", "part"]):
    cl = g.groupby(["ek", "day"]).pnl50.sum().to_numpy()
    bs = [rng.choice(cl, len(cl)).sum() for _ in range(500)] if len(cl) > 1 else [cl.sum()]
    res.setdefault(fam, {})[part] = {"n": int(len(g)), "clusters": int(len(cl)), "per_week": round(float(g.pnl50.sum() * sc), 1),
                                     "lo": round(float(np.percentile(bs, 2.5) * sc), 1), "hi": round(float(np.percentile(bs, 97.5) * sc), 1)}
tot = {p: round(float(ev[ev.part == p].pnl50.sum() * sc), 1) for p in ("early", "late")}
json.dump({"total_per_week": tot, "families": res}, open(outp, "w"), indent=1)
print("total per week", tot)
pos = [(f, v) for f, v in res.items() if all(v.get(p, {}).get("lo", -1) > 0 for p in ("early", "late"))]
print("families with lower bound > 0 in both parts:", pos)
for f, v in sorted(res.items(), key=lambda x: -sum(y["per_week"] for y in x[1].values()))[:12]:
    print(f, v)
