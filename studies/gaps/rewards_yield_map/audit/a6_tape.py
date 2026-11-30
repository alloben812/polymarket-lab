"""Audit: Data API trades of the account's 10 reporting-period markets, 1 request per 2 s, pages back to 2026-11-28 00:00 UTC.
Saves raw JSON per market under data/rewards_yield_map/audit/tape/<ci>/ (each in its own directory)."""
import json, os, sys, time, urllib.request, urllib.parse, urllib.error, datetime as dt
A = "/home/user/polymarket-lab/data/rewards_yield_map"
C = sorted(json.load(open(A + "/candidates.json")))
CIS = [167, 144, 405, 1204, 781, 1346, 803, 1340, 1375, 133]
T0 = int(dt.datetime(2026, 11, 28, tzinfo=dt.timezone.utc).timestamp())
log = {"requests": 0, "429": 0, "403": 0, "codes": {}}
gap = 2.0
def get(q):
    req = urllib.request.Request("https://data-api.polymarket.com/v2/trades?" + urllib.parse.urlencode(q), headers={"User-Agent": "research-probe/1.0", "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read())
for ci in CIS:
    d = f"{A}/audit/tape/{ci}"; os.makedirs(d, exist_ok=True)
    cursor, page, done = None, 0, False
    while page < 30 and not done:
        q = {"condition": C[ci], "limit": 1000} if cursor is None else {"condition": C[ci], "cursor": cursor}
        try:
            x = get(q); log["requests"] += 1
        except urllib.error.HTTPError as e:
            log["requests"] += 1; log["codes"][str(e.code)] = log["codes"].get(str(e.code), 0) + 1
            if e.code == 429:
                log["429"] += 1
                if log["429"] >= 2:
                    log["stopped"] = "repeated 429"; json.dump(log, open(f"{A}/audit/tape/log.json", "w")); sys.exit(0)
                time.sleep(max(90, int(e.headers.get("Retry-After") or 0))); gap = 5.0; continue
            if e.code == 403:
                log["403"] += 1; log["stopped"] = "403"; json.dump(log, open(f"{A}/audit/tape/log.json", "w")); sys.exit(0)
            time.sleep(gap); page += 1; continue
        json.dump(x, open(f"{d}/p{page}.json", "w")); page += 1
        time.sleep(gap)
        rows = x.get("data") if isinstance(x, dict) else x
        cursor = (x.get("pagination") or {}).get("next_cursor") if isinstance(x, dict) else None
        if not rows or not cursor:
            done = True
        elif min(int(r.get("timestamp", 0)) for r in rows) < T0:
            done = True
json.dump(log, open(f"{A}/audit/tape/log.json", "w")); print(log)
