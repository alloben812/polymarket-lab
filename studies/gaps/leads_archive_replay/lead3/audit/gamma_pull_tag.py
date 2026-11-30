"""Same as gamma_pull.py with the tag as <out>@<tag>. usage: gamma_pull_tag.py <out.jsonl.gz>@<tag> <day>:<h0>:<h1> ...
For each day, events with tag_slug=crypto and endDate in [day h0:00, day h1:00) UTC, closed true and false, paged.
UA research-probe/1.0, >= 0.6 s between requests, 429 -> wait max(95, Retry-After), 403 final."""
import sys, json, gzip, time, urllib.request, urllib.parse, urllib.error
UA = "research-probe/1.0"; G = "https://gamma-api.polymarket.com/events"; last = [0.0]
def get(p):
    for a in range(5):
        w = 0.6 - (time.time() - last[0])
        if w > 0: time.sleep(w)
        last[0] = time.time()
        rq = urllib.request.Request(G + "?" + urllib.parse.urlencode(p), headers={"User-Agent": UA, "Accept-Encoding": "gzip"})
        try:
            with urllib.request.urlopen(rq, timeout=60) as r:
                b = r.read()
                return json.loads(gzip.decompress(b) if r.headers.get("Content-Encoding") == "gzip" else b)
        except urllib.error.HTTPError as e:
            if e.code == 403: raise
            time.sleep(max(95, int(e.headers.get("Retry-After") or 0)) if e.code == 429 else 5)
    raise RuntimeError(p)
out = gzip.open(sys.argv[1].split("@")[0], "wt"); seen = set()
for spec in sys.argv[2:]:
    d, h0, h1 = spec.split(":")
    import datetime as dt
    a = dt.datetime.fromisoformat(d) + dt.timedelta(hours=int(h0)); b = dt.datetime.fromisoformat(d) + dt.timedelta(hours=int(h1))
    n = 0
    for closed in ("true", "false"):
        off = 0
        while True:
            ev = get({"tag_slug": sys.argv[1].split("@")[1], "end_date_min": a.strftime("%Y-%m-%dT%H:%M:%SZ"),
                      "end_date_max": b.strftime("%Y-%m-%dT%H:%M:%SZ"), "closed": closed, "limit": 500, "offset": off})
            for e in ev:
                if e["id"] in seen: continue
                seen.add(e["id"]); out.write(json.dumps(e) + "\n"); n += 1
            if not ev: break
            off += len(ev)
    print(spec, n, flush=True)
out.close()
