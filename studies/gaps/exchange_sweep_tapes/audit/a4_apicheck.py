"""Audit: compare fresh Data API pages (first 1000 rows, newest first) with the cached tapes used by the study.
Usage: python3 -I a4_apicheck.py <api_dir> <data_root> <status.jsonl>"""
import sys, json, glob, gzip, os, collections
api, root, status = sys.argv[1:4]
st = {json.loads(l)["cid"]: json.loads(l) for l in open(status)}
for p in sorted(glob.glob(os.path.join(api, "*.p1.json"))):
    cid = os.path.basename(p).split(".")[0]
    d = json.load(open(p)); rows = d.get("data") or []
    keys = sorted(rows[0].keys()) if rows else []
    fresh = collections.Counter((int(r["timestamp"]), r["side"], str(r["outcome"]).lower(), round(float(r["price"]), 4), round(float(r["size"]), 4)) for r in rows)
    src = glob.glob(os.path.join(root, st[cid]["src"], cid + "*"))[0]
    txt = (gzip.open if src.endswith(".gz") else open)(src, "rt").read().strip()
    try: obj = json.loads(txt)
    except Exception: obj = [json.loads(x) for x in txt.splitlines() if x.strip()]
    if isinstance(obj, dict): obj = obj.get("rows")
    cached = collections.Counter((int(r["t"]), r["s"], str(r["o"]).lower(), round(float(r["p"]), 4), round(float(r["z"]), 4)) for r in obj)
    tmin = min(k[0] for k in fresh)
    cached_win = collections.Counter({k: v for k, v in cached.items() if k[0] >= tmin})
    inter = sum((fresh & cached_win).values())
    print(cid[:12], "fresh rows", len(rows), "cached rows in same time span", sum(cached_win.values()), "matching", inter,
          "fresh-only", sum((fresh - cached_win).values()), "cached-only", sum((cached_win - fresh).values()),
          "dup rows fresh", sum(v - 1 for v in fresh.values() if v > 1), "has_more", bool((d.get("pagination") or {}).get("next_cursor")),
          "fields", keys)
