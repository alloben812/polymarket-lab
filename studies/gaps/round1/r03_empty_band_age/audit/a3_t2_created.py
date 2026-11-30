"""RND1-03 audit part 3 (post hoc, not deciding): T2 restricted to configs whose market was created by gamma createdAt
at most 24 h before 00:00 of the config start date (a 'fresh market' reading of 'fresh pool'). Own code.
usage: python3 -I a3_t2_created.py
"""
import json, os
import numpy as np, pandas as pd, pyarrow.parquet as pq
HERE = os.path.dirname(os.path.abspath(__file__)); REPO = os.path.abspath(os.path.join(HERE, "../../../../.."))
RYM = REPO + "/data/rewards_yield_map"; DAYS = ["2026-11-26", "2026-11-27", "2026-11-28", "2026-11-29"]
cands = sorted(json.load(open(RYM + "/candidates.json"))); P = json.load(open(RYM + "/params.json"))
def snap(f):
    o = {}
    for x in json.load(open(f)):
        o.setdefault(x["condition_id"], x)
    return o
OLD = snap(REPO + "/data/r3/reward_markets_all.json"); NEW = snap(RYM + "/reward_markets_2026-11-30T204919Z.json")
start = {}
for ci, cid in enumerate(cands):
    for d, p in P.get(cid, {}).items():
        x = (NEW if p["src"] == "new" else OLD)[cid]
        start[(ci, d)] = [c for c in x["rewards_config"] if c["start_date"][:10] <= d <= c["end_date"][:10]][0]["start_date"][:10]
G = json.load(open(RYM + "/gamma.json"))
cr = {ci: pd.Timestamp(G[c]["createdAt"]).value // 60_000_000_000 for ci, c in enumerate(cands) if G.get(c) and G[c].get("createdAt")}
fr = []
for i, d in enumerate(DAYS):
    for j in range(3):
        t = pq.read_table(f"{RYM}/build/min_{d}.s{j}.parquet", columns=["ci", "minute", "valid_s", "comp0"]).to_pandas()
        t = t[t.valid_s & t.comp0.notna()]; t["start"] = [start[(c, d)] for c in t.ci.values]; fr.append(t[t.start >= "2026-11-26"])
B = pd.concat(fr, ignore_index=True)
B["o"] = pd.to_datetime(B.start).values.astype("datetime64[m]").astype(np.int64)
g = B.groupby(["ci", "start"])
C = pd.DataFrame({"fm": g.minute.min(), "lm": g.minute.max(), "o": g.o.first(), "e10": B.minute.where(B.comp0 >= 10).groupby([B.ci, B.start]).min()}).reset_index()
C = C[(C.fm - C.o) < 1440]
C["cr"] = C.ci.map(cr)
def km(t, e):
    S = 1.0; med = None
    for u in np.unique(t):
        n = (t >= u).sum(); k = ((t == u) & e).sum(); S *= 1 - k / n
        if med is None and S <= 0.5: med = float(u)
    return med
out = {}
for nm, s in (("created_within_24h_before_start", C[C.cr >= C.o - 1440]), ("created_earlier", C[C.cr < C.o - 1440])):
    e = s.e10.notna().values; t = np.where(e, s.e10 - s.o, s.lm - s.o) / 60
    out[nm] = dict(n=len(s), events=int(e.sum()), median_h=km(t, e))
    # time from createdAt instead of 00:00 of start date (origin = max(createdAt, start 00:00))
    o2 = np.maximum(s.cr.values, s.o.values); t2 = np.where(e, s.e10 - o2, s.lm - o2) / 60
    out[nm]["median_h_from_max(created,start)"] = km(np.maximum(t2, 0), e)
print(json.dumps(out, indent=1))
json.dump(out, open(HERE + "/a3_numbers.json", "w"), indent=1)
