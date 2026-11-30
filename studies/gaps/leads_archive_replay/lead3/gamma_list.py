"""Gamma listing of the four market classes of lead 3 (docs/forward-tests.md, Зацепка 3), closed and open.

usage: python3 -I gamma_list.py <out_dir>
Own urllib client, User-Agent research-probe/1.0, >= 0.6 s between requests (gamma limit 2/s), gzip.
Per UTC day of endDate 2026-08-17..2026-12-01: tag_slug in (multi-strikes, hit-price, daily, weekly; weekly carries the "between" ladders), closed=true and
closed=false, paged by offset. Writes <out_dir>/events.jsonl.gz (raw events as returned) and markets.parquet is
built by build_markets.py. No outcome is used for selection.
"""
import sys, os, json, gzip, time, urllib.request, urllib.parse, datetime as dt

OUT = sys.argv[1]
UA = "research-probe/1.0"
G = "https://gamma-api.polymarket.com/events"
last = [0.0]


def get(params):
    for a in range(6):
        w = 0.6 - (time.time() - last[0])
        if w > 0:
            time.sleep(w)
        last[0] = time.time()
        req = urllib.request.Request(G + "?" + urllib.parse.urlencode(params),
                                     headers={"User-Agent": UA, "Accept-Encoding": "gzip"})
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                b = r.read()
                if r.headers.get("Content-Encoding") == "gzip":
                    b = gzip.decompress(b)
                return json.loads(b)
        except urllib.error.HTTPError as e:
            if e.code == 403:
                raise
            if e.code == 429:
                ra = int(e.headers.get("Retry-After") or 90)
                time.sleep(max(90, ra))
            else:
                time.sleep(5)
        except Exception:
            time.sleep(5)
    raise RuntimeError("gamma failed %s" % params)


seen = set()
n = 0
with gzip.open(os.path.join(OUT, "events.jsonl.gz"), "wt") as fo:
    d = dt.date(2026, 8, 17)
    while d <= dt.date(2026, 12, 1):
        lo = d.isoformat() + "T00:00:00Z"
        hi = (d + dt.timedelta(days=1)).isoformat() + "T00:00:00Z"
        for tag in ("multi-strikes", "hit-price", "daily", "weekly"):
            for closed in ("true", "false"):
                off = 0
                while True:
                    page = get({"tag_slug": tag, "closed": closed, "end_date_min": lo, "end_date_max": hi,
                                "limit": 100, "offset": off})
                    for e in page:
                        if e.get("id") in seen:
                            continue
                        seen.add(e.get("id"))
                        fo.write(json.dumps(e) + "\n")
                        n += 1
                    if len(page) < 100:
                        break
                    off += 100
        print(d, "events so far", n, flush=True)
        d += dt.timedelta(days=1)
print("done", n)
