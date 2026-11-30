"""Market list for lead 1 from gamma by slug btc-updown-5m-<t0>, 12 windows per archive hour, hours in sha1 order.
usage: python3 -I gamma_list.py <out_jsonl>
No outcome-based filter: every slug of the rule is asked for; the result fields are only stored.
UA research-probe/1.0, at most ~1.6 requests a second, 429 -> wait max(90, Retry-After) s, 403 -> stop.
"""
import json, os, sys, time, urllib.request, urllib.error, urllib.parse
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from hours import ordered_tags, tag_ts

out = sys.argv[1]
done = set()
if os.path.exists(out):
    for l in open(out):
        r = json.loads(l); done.add(r["slug_asked"])
tags = ordered_tags()
slugs = [f"btc-updown-5m-{tag_ts(t) + 300 * k}" for t in tags for k in range(12)]
todo = [s for s in slugs if s not in done]
print("slugs", len(slugs), "todo", len(todo), flush=True)
B = 40
fo = open(out, "a")
for i in range(0, len(todo), B):
    batch = todo[i:i + B]
    q = "&".join("slug=" + urllib.parse.quote(s) for s in batch) + "&closed=true&limit=100"
    url = "https://gamma-api.polymarket.com/markets?" + q
    for att in range(6):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "research-probe/1.0"})
            with urllib.request.urlopen(req, timeout=60) as r:
                data = json.loads(r.read())
            break
        except urllib.error.HTTPError as e:
            if e.code == 403:
                print("403 final", flush=True); sys.exit(2)
            if e.code == 429:
                w = max(90, int(e.headers.get("Retry-After") or 0)); print("429 wait", w, flush=True); time.sleep(w)
            else:
                print("http", e.code, flush=True); time.sleep(5)
        except Exception as e:  # noqa
            print("err", e, flush=True); time.sleep(5)
    else:
        print("give up batch", i, flush=True); continue
    got = {}
    for m in data:
        ev = (m.get("events") or [{}])[0]
        got[m.get("slug")] = {
            "slug": m.get("slug"), "cid": m.get("conditionId"), "tokens": json.loads(m.get("clobTokenIds") or "[]"),
            "outcomes": json.loads(m.get("outcomes") or "[]"), "op": json.loads(m.get("outcomePrices") or "[]"),
            "orderMinSize": m.get("orderMinSize"), "feeSchedule": m.get("feeSchedule"), "feeType": m.get("feeType"),
            "secondsDelay": m.get("secondsDelay"), "eventStartTime": m.get("eventStartTime"), "endDate": m.get("endDate"),
            "closed": m.get("closed"), "uma": m.get("umaResolutionStatus"), "tick": m.get("orderPriceMinTickSize"),
            "eventMetadata": ev.get("eventMetadata"), "resolutionSource": m.get("resolutionSource")}
    for s in batch:
        r = got.get(s) or {"slug": None}
        r["slug_asked"] = s
        fo.write(json.dumps(r) + "\n")
    fo.flush()
    time.sleep(0.65)
print("done", flush=True)
