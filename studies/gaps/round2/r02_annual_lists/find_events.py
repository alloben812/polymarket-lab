"""Step 2: find the 2025 events of the three publications through gamma public-search (metadata only, no trades)."""
import json, sys, time
from pmlab.http import get_json
G = "https://gamma-api.polymarket.com/public-search"
queries = sys.argv[1:]
seen = {}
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
for r in rows: print(r)
json.dump(list(seen.values()), open("/home/user/polymarket-lab/data/r02_annual_lists/search_raw.json", "w"))
