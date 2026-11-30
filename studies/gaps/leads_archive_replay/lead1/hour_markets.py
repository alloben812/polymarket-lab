"""Write the gamma rows of the 12 windows of one hour. usage: python3 -I hour_markets.py <markets.jsonl> <tag> <out_json>"""
import json, sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from hours import tag_ts
mj, tag, out = sys.argv[1:4]
want = {f"btc-updown-5m-{tag_ts(tag) + 300 * k}": tag_ts(tag) + 300 * k for k in range(12)}
rows = {}
for l in open(mj):
    try:
        r = json.loads(l)
    except ValueError:
        continue
    if r["slug_asked"] in want:
        r["t0"] = want[r["slug_asked"]]; rows[r["slug_asked"]] = r
res = [rows.get(s, {"slug_asked": s, "t0": t, "slug": None, "missing_in_list": True}) for s, t in want.items()]
json.dump(res, open(out, "w"))
print(",".join(r["cid"] for r in res if r.get("cid")))
