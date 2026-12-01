"""Tape per labelled market from the public data API (/v2/trades?condition=, taker rows, newest first, keyset paging), until a row older than
the earliest decision time of the market's windows minus 1 h. Only side, price, size, timestamp, token_id, outcome_index are kept (no wallet or
profile fields). Writes data/.../tapes/<cid>.json"""
import sys, os, json, csv
sys.path.insert(0, "/home/user/polymarket-lab/studies/gaps/round2/r03_decided_earthquakes")
import net
from datetime import datetime
D = "/home/user/polymarket-lab/data/r03_decided_earthquakes/"
os.makedirs(D + "tapes", exist_ok=True)
rows = [r for r in csv.DictReader(open(D + "labels.csv")) if r["late"] == "0"]
need = {}
for r in rows:
    t = int(datetime.fromisoformat(r["decision"]).timestamp())
    need[r["cid"]] = min(need.get(r["cid"], 10**12), t)
n = 0
for cid, t0 in need.items():
    fn = D + f"tapes/{cid}.json"
    if os.path.exists(fn):
        continue
    out, cur, pages = [], None, 0
    while True:
        u = f"https://data-api.polymarket.com/v2/trades?condition={cid}&limit=500&taker_only=true" + (f"&cursor={cur}" if cur else "")
        b = net.get(u)
        pages += 1
        if b is None:
            out = None; break
        d = json.loads(b)
        for x in d["data"]:
            out.append(dict(side=x["side"], price=x["price"], size=x["size"], ts=x["timestamp"], token=x["token_id"], oi=x["outcome_index"]))
        cur = (d.get("pagination") or {}).get("next_cursor")
        if not d["data"] or not cur or min(x["timestamp"] for x in d["data"]) < t0 - 3600 or pages > 40:
            break
    json.dump(dict(cid=cid, rows=out, pages=pages, complete=bool(out is not None and not cur)), open(fn, "w"))
    n += 1
    print(n, len(need), cid[:10], None if out is None else len(out), pages, flush=True)
