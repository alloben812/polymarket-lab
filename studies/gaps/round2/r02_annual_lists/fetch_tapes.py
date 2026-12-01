"""Whole-market tapes of the 21 winner legs, newest first, from the public data API (v2 trades by condition).
>= 2.0 s between requests per host, 90 s pause on 429, 403 stops. Walks back until the oldest row is older than S = C - 48 h
(D3/D4) or the cursor ends. Stores only t, outcome_index, outcome, side, price, size (no wallet, no tx)."""
import json, sys, time, gzip, os, urllib.request, urllib.error, urllib.parse
from datetime import datetime, timezone
UA = "research-probe/1.0"
BASE = "https://data-api.polymarket.com/v2/trades"
import os
D = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "..", "data", "r02_annual_lists")
_last = [0.0]
nreq = {"n": 0, "429": 0, "403": 0, "other_err": 0}

def get(url, params):
    full = url + "?" + urllib.parse.urlencode(params)
    for attempt in range(6):
        wait = _last[0] + 2.05 - time.monotonic()
        if wait > 0: time.sleep(wait)
        _last[0] = time.monotonic(); nreq["n"] += 1
        try:
            with urllib.request.urlopen(urllib.request.Request(full, headers={"User-Agent": UA, "Accept": "application/json"}), timeout=60) as r:
                return json.loads(r.read())
        except urllib.error.HTTPError as e:
            if e.code == 429:
                nreq["429"] += 1; print("429, pause 90 s", flush=True); time.sleep(90); continue
            if e.code == 403:
                nreq["403"] += 1; raise SystemExit("403 from data-api: host is final-closed")
            nreq["other_err"] += 1; print("HTTP", e.code, full[:120], flush=True); time.sleep(5 * (attempt + 1))
        except Exception as e:
            nreq["other_err"] += 1; print("ERR", str(e)[:100], flush=True); time.sleep(5 * (attempt + 1))
    raise RuntimeError("failed " + full)

def ts(s):
    s = s.replace(" ", "T")
    if s.endswith("+00"): s += ":00"
    return int(datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp())

rows = json.load(open(f"{D}/events_legs.json"))
U = {e["id"]: e for e in json.load(open(f"{D}/search_union.json"))}
C = {}
for r in rows:
    if r["role"] == "headline":
        C[r["pub"]] = min(ts(m["closedTime"]) for m in U[r["event_id"]]["markets"] if m.get("closedTime"))
json.dump(C, open(f"{D}/C_by_pub.json", "w"))
jobs = [r for r in rows if r["role"] in ("headline", "side")]
jobs.sort(key=lambda r: (r["role"] != "headline", r["pub"]))
MAXPAGES = int(sys.argv[1]) if len(sys.argv) > 1 else 300
for r in jobs:
    path = f"{D}/tape_{r['condition']}.json.gz"
    if os.path.exists(path): continue
    S = C[r["pub"]] - 48 * 3600
    out, cursor, pages, status = [], None, 0, "exhausted"
    while True:
        params = {"condition": r["condition"], "limit": 1000}
        if cursor: params["cursor"] = cursor
        d = get(BASE, params)
        data = d.get("data") or []
        for x in data:
            out.append([int(x["timestamp"]), x.get("outcome_index"), x.get("outcome"), x["side"], float(x["price"]), float(x["size"])])
        pages += 1
        cursor = (d.get("pagination") or {}).get("next_cursor")
        if not cursor or not data: break
        if out and out[-1][0] < S - 3600: status = "reached S-1h"; break
        if pages >= MAXPAGES: status = "page cap"; break
    with gzip.open(path + ".tmp", "wt") as f:
        json.dump({"pub": r["pub"], "event_id": r["event_id"], "condition": r["condition"], "role": r["role"], "status": status, "pages": pages, "n": len(out), "S": S, "rows": out}, f)
    os.replace(path + ".tmp", path)
    print(r["pub"], r["role"], r["event_id"], r["winner_leg"][:25], "rows", len(out), "pages", pages, status,
          "oldest", datetime.fromtimestamp(out[-1][0], timezone.utc).isoformat() if out else None, "S", datetime.fromtimestamp(S, timezone.utc).isoformat(), flush=True)
print("requests", nreq, flush=True)
