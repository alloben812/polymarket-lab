"""Fetch the NHL 2026 series events from gamma (closed), save raw JSON pages (untrusted data).
usage: python3 -I gamma_games.py <out_dir>
Neutral UA, at most 2 requests a second."""
import sys, json, time, urllib.request, urllib.parse, os
out = sys.argv[1]; os.makedirs(out, exist_ok=True)
UA = "research-probe/1.0"
def get(url, params):
    u = url + "?" + urllib.parse.urlencode(params)
    for att in range(4):
        try:
            req = urllib.request.Request(u, headers={"User-Agent": UA, "Accept": "application/json"})
            with urllib.request.urlopen(req, timeout=60) as r:
                return json.loads(r.read())
        except urllib.error.HTTPError as e:
            if e.code == 403: raise
            if e.code == 429:
                time.sleep(max(60, int(e.headers.get("Retry-After") or 60))); continue
            time.sleep(3)
    raise RuntimeError(u)
allev = []
for closed in ("true", "false"):
    off = 0
    while True:
        d = get("https://gamma-api.polymarket.com/events", {"series_id": 10346, "closed": closed, "limit": 50, "offset": off,
                                                            "order": "startDate", "ascending": "true"})
        time.sleep(0.6)
        if not d: break
        allev += d; off += 50
        print(closed, off, len(allev), flush=True)
        if len(d) < 50: break
json.dump(allev, open(f"{out}/gamma_nhl_events.json", "w"))
print("events", len(allev))
