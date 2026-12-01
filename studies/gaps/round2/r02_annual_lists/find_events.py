"""Step 2: find the 2025 events of the three publications through gamma public-search (metadata only, no trades)."""
import json, sys, time, os
from pmlab.http import get_json
G = "https://gamma-api.polymarket.com/public-search"
queries = sys.argv[1:]
D = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "..", "data", "r02_annual_lists")
U=os.path.join(D, "search_union.json")
seen = {e["id"]: e for e in json.load(open(U))} if os.path.exists(U) else {}
for q in queries:
    for status in ("closed", "active"):
        for page in (1, 2):
            try:
                d = get_json(G, {"q": q, "events_status": status, "limit_per_type": 40, "page": page})
            except Exception as e:
                print("ERR", q, status, page, str(e)[:100]); break
            evs = d.get("events") or []
            for e in evs:
                seen[e["id"]] = e
            if not evs: break
            time.sleep(2)
rows = []
for e in seen.values():
    rows.append((e.get("endDate") or "", e["id"], e["slug"], e["title"], e.get("closed"), round(float(e.get("volume") or 0)), len(e.get("markets") or [])))
rows.sort()
for r in rows:
    if '2025-11' < r[0] < '2026-06': print(r)
json.dump(list(seen.values()), open(U, "w"))
