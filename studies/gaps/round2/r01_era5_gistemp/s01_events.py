"""Step 1: discover closed monthly 'Temperature Increase' and 'hottest' events via gamma public-search; save raw."""
import sys, json
sys.path.insert(0, "/home/user/polymarket-lab/studies/gaps/round2/r01_era5_gistemp")
import common as C
G = "https://gamma-api.polymarket.com/public-search"
found = {}
for q in ["Temperature Increase (ºC)", "Temperature Increase", "1st, 2nd, or 3rd hottest", "hottest on record", "hottest month", "hottest year", "global temperature", "NASA GISS"]:
    for status in ["closed", "active"]:
        page = 1
        while True:
            d = C.get(G, {"q": q, "events_status": status, "limit_per_type": 50, "page": page})
            for e in d.get("events", []):
                found[e["slug"]] = e
            if not d.get("pagination", {}).get("hasMore"):
                break
            page += 1
            if page > 6: break
    print(q, len(found), flush=True)
json.dump(found, open(C.DATA + "/events_search_raw.json", "w"))
for s, e in sorted(found.items(), key=lambda kv: kv[1].get("endDate") or ""):
    print(e.get("endDate", "")[:10], e.get("closed"), len(e.get("markets") or []), s, "|", e["title"])
