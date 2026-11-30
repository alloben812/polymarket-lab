"""Step 3: gamma facts for candidate markets (closed included). UA research-probe/1.0, 0.6 s between requests
(gamma documents far higher limits). 429 -> pause >= 90 s; 403 final. Writes data/rewards_yield_map/gamma.json."""
import json, time, urllib.request, urllib.parse, sys
D = "/home/user/polymarket-lab/data/rewards_yield_map"
cands = json.load(open(D + "/candidates.json"))
ids = sorted(cands)
out = {}
try:
    out = json.load(open(D + "/gamma.json"))
except Exception:
    pass


def get(params):
    url = "https://gamma-api.polymarket.com/markets?" + urllib.parse.urlencode(params)
    for a in range(5):
        req = urllib.request.Request(url, headers={"User-Agent": "research-probe/1.0", "Accept": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                return json.loads(r.read())
        except urllib.error.HTTPError as e:
            if e.code == 429:
                ra = int(e.headers.get("Retry-After") or 0); print("429, pause", max(90, ra), file=sys.stderr); time.sleep(max(90, ra)); continue
            if e.code == 403:
                print("403 final", file=sys.stderr); sys.exit(2)
            print("HTTP", e.code, file=sys.stderr); time.sleep(5)
        except Exception as e:
            print("err", e, file=sys.stderr); time.sleep(5)
    return None


KEEP = ["conditionId", "slug", "question", "clobTokenIds", "outcomes", "outcomePrices", "closed", "closedTime", "endDate",
        "umaResolutionStatus", "orderPriceMinTickSize", "orderMinSize", "sportsMarketType", "volume24hr", "negRisk", "active", "startDate", "createdAt"]
B = 20
for i in range(0, len(ids), B):
    chunk = [c for c in ids[i:i + B] if c not in out]
    for closed in ("false", "true"):
        want = [c for c in chunk if c not in out]
        if not want:
            break
        rows = get([("condition_ids", c) for c in want] + [("include_tag", "true"), ("closed", closed), ("limit", str(len(want)))])
        time.sleep(0.6)
        for m in rows or []:
            r = {k: m.get(k) for k in KEEP}
            r["tags"] = [t.get("slug") for t in (m.get("tags") or []) if t.get("slug")]
            ev = (m.get("events") or [{}])[0]
            r["event_id"] = ev.get("id"); r["event_slug"] = ev.get("slug"); r["event_title"] = ev.get("title")
            out[m["conditionId"]] = r
    if (i // B) % 10 == 0:
        json.dump(out, open(D + "/gamma.json", "w")); print(i, len(out), flush=True)
json.dump(out, open(D + "/gamma.json", "w"))
print("done", len(out), "of", len(ids))
