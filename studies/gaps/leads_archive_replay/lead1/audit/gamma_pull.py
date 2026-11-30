"""Auditor's own gamma pull for BTC 5m windows (lead 1 audit). Independent of the author's gamma_list.py.
usage: python3 -I gamma_pull.py <slugs_txt> <out_jsonl>
One slug per line in slugs_txt. 20 slugs per request, closed=true, then any slug not returned is asked alone without
the closed filter. UA research-probe/1.0, >= 0.6 s between requests (gamma limit 2/s). 429 -> sleep Retry-After (>= 90 s).
"""
import sys, json, time, urllib.request, urllib.parse, urllib.error

slugs_p, out_p = sys.argv[1:3]
slugs = [s.strip() for s in open(slugs_p) if s.strip()]
URL = "https://gamma-api.polymarket.com/markets"
UA = {"User-Agent": "research-probe/1.0"}
last = [0.0]


def get(params):
    for attempt in range(4):
        dt = time.time() - last[0]
        if dt < 0.6:
            time.sleep(0.6 - dt)
        last[0] = time.time()
        req = urllib.request.Request(URL + "?" + urllib.parse.urlencode(params, doseq=True), headers=UA)
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                return json.loads(r.read())
        except urllib.error.HTTPError as e:
            if e.code == 403:
                raise
            if e.code == 429:
                time.sleep(max(90, int(e.headers.get("Retry-After") or 90)))
                continue
            time.sleep(5)
        except Exception:  # noqa
            time.sleep(5)
    return None


KEEP = ["slug", "conditionId", "clobTokenIds", "outcomes", "outcomePrices", "orderMinSize", "feeSchedule", "endDate",
        "closed", "umaResolutionStatus", "eventStartTime", "startDate", "question"]
got = {}
for i in range(0, len(slugs), 20):
    chunk = slugs[i:i + 20]
    rows = get([("slug", s) for s in chunk] + [("closed", "true"), ("limit", "100")]) or []
    for r in rows:
        got[r.get("slug")] = {k: r.get(k) for k in KEEP}
miss = [s for s in slugs if s not in got]
for s in miss:
    rows = get([("slug", s)]) or []
    for r in rows:
        got[r.get("slug")] = {k: r.get(k) for k in KEEP}
with open(out_p, "w") as fh:
    for s in slugs:
        fh.write(json.dumps({"slug_asked": s, "m": got.get(s)}) + "\n")
print("asked", len(slugs), "returned", sum(1 for s in slugs if s in got), "retried alone", len(miss), flush=True)
