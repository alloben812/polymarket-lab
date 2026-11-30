import json, glob, collections, datetime as dt
import pyarrow.parquet as pq, numpy as np
A = "/home/user/polymarket-lab/data/rewards_yield_map"
C = sorted(json.load(open(A + "/candidates.json"))); cands = json.load(open(A + "/candidates.json"))
CIS = [167, 144, 405, 1204, 781, 1346, 803, 1340, 1375, 133]
T0 = int(dt.datetime(2026, 11, 28, tzinfo=dt.timezone.utc).timestamp()); T1 = T0 + 2 * 86400
res = []; tot_api = tot_arc = tot_match = 0; hours_gap = 0
for ci in CIS:
    api = []
    complete = False
    for f in sorted(glob.glob(f"{A}/audit/tape/{ci}/p*.json")):
        x = json.load(open(f)); rows = x.get("data") or []
        api += rows
        if not (x.get("pagination") or {}).get("next_cursor") or (rows and min(r["timestamp"] for r in rows) < T0):
            complete = True
    yes_tok = cands[C[ci]]["tokens"][0]
    A_ = [(int(r["timestamp"]), (float(r["price"]) if str(r.get("token_id") or r.get("asset")) == yes_tok else 1 - float(r["price"])), float(r["size"]))
          for r in api if T0 <= int(r["timestamp"]) < T1]
    arc = []
    for d in ("2026-11-28", "2026-11-29"):
        for h in range(24):
            t = pq.read_table(f"{A}/ext/{d}T{h:02d}.ev.s{ci % 3}.parquet", filters=[("ci", "=", ci), ("et", "=", 1)]).to_pandas()
            for r in t.itertuples(index=False):
                arc.append((r.ts / 1000.0, (1 - r.price) if r.isno else r.price, float(r.size)))
    arc.sort()
    at = np.array([a[0] for a in arc]) if arc else np.zeros(0)
    used = set(); m = 0
    for t, p, s in A_:
        lo = np.searchsorted(at, t - 60); hi = np.searchsorted(at, t + 5, side="right")
        for j in range(lo, hi):
            if j not in used and abs(arc[j][2] - s) < 1e-6 and abs(arc[j][1] - p) <= 0.0105:
                used.add(j); m += 1; break
    ha = collections.Counter(int(t // 3600) for t, _, _ in A_); hr = collections.Counter(int(t // 3600) for t, _, _ in arc)
    gaps = [h for h in ha if hr.get(h, 0) == 0]
    hours_gap += len(gaps)
    res.append(dict(ci=ci, q=cands[C[ci]]["question"][:50], api_complete=complete, api=len(A_), archive=len(arc), matched=m, hours_api_no_archive=len(gaps)))
    tot_api += len(A_); tot_arc += len(arc); tot_match += m
out = dict(markets=res, api=tot_api, archive=tot_arc, matched=tot_match, hours_api_no_archive=hours_gap, log=json.load(open(A + "/audit/tape/log.json")))
json.dump(out, open("/home/user/polymarket-lab/studies/gaps/rewards_yield_map/audit/tapecmp.json", "w"), indent=1)
print(json.dumps(out, indent=1))
