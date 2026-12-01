"""R4-05: one refresh of the public market records of the trigger markets that were not closed (or closed without a 0/1 result) in R4-04's copy,
so that outcomes that appeared after 06:10 UTC on 1 Dec are used. Same request rules as s1_gamma_esports.py (it imports its `get`: 100 ids per
request, one request per 2.1 s, User-Agent research-probe/1.0, 429 -> 90 s pause, 403 -> stop). Only closed=true is asked: only closed markets matter.
Writes data/round4_r05_birth_favourite/gamma_refresh.jsonl (same fields as the other gamma files); s4_marks.py lets it override."""
import glob, json, os, sys
import pyarrow.parquet as pq, pyarrow as pa
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import s1_gamma_esports as g
D = g.OUT
cids = set()
for f in glob.glob(f"{D}/hours/*.trig.parquet"):
    cids |= set(pq.read_table(f, columns=["cid"]).to_pydict()["cid"])
old = {}
for fn in ("gamma_births_r04.jsonl", "gamma_esports.jsonl"):
    for ln in open(f"{D}/{fn}"):
        r = json.loads(ln); old[r["cid"]] = r
def settled01(r):
    try:
        v = [float(x) for x in json.loads(r.get("outcomePrices") or "[]")]
    except Exception:
        return False
    return bool(r.get("closed")) and v in ([1.0, 0.0], [0.0, 1.0])
want = sorted(c for c in cids if c in old and not settled01(old[c]))
g.log(f"refresh start trigger_markets={len(cids)} not_settled_in_copy={len(want)}")
out = open(f"{D}/gamma_refresh.jsonl", "w")
n = 0
for i in range(0, len(want), 100):
    for m in g.get(want[i:i + 100], "true"):
        cid = m.get("conditionId")
        if not cid: continue
        ev = (m.get("events") or [None])[0]; ev = ev if isinstance(ev, dict) else {}
        r = dict(old.get(cid, {}))
        for k in ("closed", "closedTime", "outcomePrices", "endDate", "clobTokenIds", "outcomes"):
            if k in m: r[k] = m[k]
        out.write(json.dumps(r) + "\n"); n += 1
out.close()
g.log(f"refresh finished records={n}")
print("trigger markets", len(cids), "asked", len(want), "records returned", n)
