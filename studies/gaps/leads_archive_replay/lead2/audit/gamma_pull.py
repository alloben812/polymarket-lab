# Own gamma pull of mention-markets events (closed and open). UA research-probe/1.0, >= 0.6 s between requests.
import json, sys, time, urllib.request, urllib.error
out = sys.argv[1]
UA = "research-probe/1.0"
def get(u):
    for a in range(5):
        try:
            req = urllib.request.Request(u, headers={"User-Agent": UA, "Accept": "application/json"})
            with urllib.request.urlopen(req, timeout=60) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            if e.code == 403: raise
            if e.code == 429:
                time.sleep(max(90, int(e.headers.get("Retry-After") or 0))); continue
            time.sleep(5)
        except Exception:
            time.sleep(5)
    raise RuntimeError(u)
ev = []
for closed in ("true", "false"):
    cur = None
    while True:
        u = f"https://gamma-api.polymarket.com/events/keyset?tag_slug=mention-markets&closed={closed}&limit=50" + (f"&after_cursor={cur}" if cur else "")
        d = get(u); time.sleep(0.7)
        ev += d.get("events") or d.get("data") or []
        cur = d.get("next_cursor")
        if not cur or not (d.get("events") or d.get("data")): break
json.dump(ev, open(out, "w"))
print("events", len(ev))
