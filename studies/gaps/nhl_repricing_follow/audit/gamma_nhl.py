"""Auditor: independent NHL match-winner market list from gamma (tag_slug=nhl), neutral UA, 0.7 s between requests.
usage: python3 -I gamma_nhl.py <out_json>
Keeps every market whose slug starts with nhl- ; records sportsMarketType, tokens, outcome prices, gameStartTime."""
import sys, json, time, urllib.request, urllib.parse, gzip

out = sys.argv[1]
UA = {"User-Agent": "research-probe/1.0", "Accept-Encoding": "gzip"}


def get(url, params):
    u = url + "?" + urllib.parse.urlencode(params)
    for a in range(4):
        try:
            r = urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=60)
            b = r.read()
            if r.headers.get("Content-Encoding") == "gzip":
                b = gzip.decompress(b)
            return json.loads(b)
        except urllib.error.HTTPError as e:
            if e.code == 403:
                raise
            time.sleep(70 if e.code == 429 else 5)
    raise RuntimeError(u)


rows = {}
for closed in ("true", "false"):
    off = 0
    while True:
        ev = get("https://gamma-api.polymarket.com/events", {"tag_slug": "nhl", "closed": closed, "limit": 100,
                                                              "offset": off, "start_date_min": "2026-08-01T00:00:00Z"})
        time.sleep(0.7)
        if not ev:
            break
        for e in ev:
            for m in e.get("markets") or []:
                s = m.get("slug") or ""
                if not s.startswith("nhl-"):
                    continue
                rows[m["conditionId"]] = {k: m.get(k) for k in ("slug", "sportsMarketType", "clobTokenIds", "outcomes",
                                                                  "outcomePrices", "gameStartTime", "eventStartTime",
                                                                  "secondsDelay", "feeSchedule", "closed", "question")}
                rows[m["conditionId"]]["event_slug"] = e.get("slug")
        off += len(ev)
        if off > 20000:
            break
json.dump(rows, open(out, "w"))
print(len(rows))
