"""Auditor's own API-vs-archive match check (no executor functions imported). Reads stage-1 event pickles (data) and data-API tapes on disk."""
import glob, gzip, pickle, json, hashlib, os, sys, collections
import numpy as np, pandas as pd
D = "/home/user/polymarket-lab/data/r02_sports_postgame_bid/"
U = pd.read_parquet(D + "universe_all.parquet", columns=["cid", "tok0"]).set_index("cid")
evs = {}
for f in sorted(glob.glob(D + "ev/*.pkl.gz")):
    d = pickle.load(gzip.open(f, "rb"))
    for e in d["events"]:
        if e["cid"] not in evs or e["q"] < evs[e["cid"]]["q"]:
            evs[e["cid"]] = e
print("events", len(evs), "alive", sum(e["alive"] for e in evs.values()))
cand = [e for e in evs.values() if e["alive"] and e["prints"].shape[1] >= 5]
val = sorted(cand, key=lambda e: hashlib.sha1(e["cid"].encode()).hexdigest())[:20]
def tape(cid):
    for sub in ("tapes", "tapes_info"):
        fn = D + sub + "/" + cid + ".json"
        if os.path.exists(fn): return json.load(open(fn))
res = collections.defaultdict(lambda: [0, 0])
agg = [0, 0]
for e in val:
    t = tape(e["cid"]); pr = e["prints"]; tok0 = U.loc[e["cid"], "tok0"]
    if t is None or t.get("rows") is None: print("no tape", e["cid"]); continue
    api = [x for x in t["rows"] if e["h0"] <= int(x["ts"]) * 1000 <= e["h1"]]
    # archive prints normalised to token-0 price
    ats = pr[1]; art = pr[0]; tok = (pr[3].astype(int) % 2); p0 = np.where(tok == 0, pr[4], 10000 - pr[4]); sz = pr[5]
    used_note = []
    for tol_name, timecol, tol in (("ts2", ats, 2000), ("rt2", art, 2000), ("ts5", ats, 5000), ("ts10", ats, 10000), ("ts30", ats, 30000), ("ts_any", ats, 4e6)):
        k = 0
        for x in api:
            tms = int(x["ts"]) * 1000
            xp = int(round(float(x["price"]) * 10000)); xs = float(x["size"])
            xp0 = xp if x["token"] == tok0 else 10000 - xp
            ok = (np.abs(timecol - tms) <= tol) & (np.abs(sz - xs) <= np.maximum(1e-6, 1e-3 * xs)) & (p0 == xp0)
            k += bool(ok.any())
        res[tol_name][0] += k; res[tol_name][1] += len(api)
    # offset diagnostic: for each api trade, nearest archive print with same price0 and size: signed offset ts - api
    offs = []
    for x in api:
        tms = int(x["ts"]) * 1000; xp = int(round(float(x["price"]) * 10000)); xs = float(x["size"])
        xp0 = xp if x["token"] == tok0 else 10000 - xp
        ok = (np.abs(sz - xs) <= np.maximum(1e-6, 1e-3 * xs)) & (p0 == xp0)
        if ok.any():
            dd = ats[ok] - tms; offs.append(dd[np.argmin(np.abs(dd))])
    print(e["cid"][:12], e["part"], "api", len(api), "arch", pr.shape[1], "price+size anytime", len(offs), "offset ms med", (np.median(offs) if offs else None), "p10/p90", (np.percentile(offs, [10, 90]).tolist() if offs else None))
for k, v in res.items(): print(k, v, round(v[0] / max(1, v[1]), 4))
