"""Which raw families ended in the tape study's 'other' bucket. Usage: python3 -I other_check.py <repo>"""
import collections, glob, gzip, json, sys
from pathlib import Path
R = Path(sys.argv[1]); sys.path.insert(0, str(R / "studies/gaps/exchange_sweep_tapes"))
from families import raw_family
c = collections.Counter(); v = collections.Counter(); bw = collections.Counter()
seen = set()
for p in sorted(glob.glob(str(R / "data/gaps_calibration_map/listing/*.jsonl.gz"))):
    for l in gzip.open(p, "rt"):
        r = json.loads(l)
        if r["cid"] in seen: continue
        seen.add(r["cid"])
        d = (r.get("closedTime") or r.get("endDate") or "")[:10]
        if not ("2026-09-01" <= d <= "2026-11-29"): continue
        f = raw_family(r); c[f] += 1; v[f] += r.get("vol") or 0
for f, n in sorted(c.items(), key=lambda x: -v[x[0]]):
    if n < 200: print(f, n, round(v[f]))
