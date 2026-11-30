"""Part 2b (protocol): live poll of StatCan at the Canada GDP September release, 2026-11-30 13:30:00 UTC.
Read-only GETs/POSTs to public pages and the public CLOB books endpoint. Output: data/gaps_macro_nonus/live_statcan.jsonl"""
import hashlib, json, threading, time, re
import requests

T = 1796045400  # 2026-11-30 13:30:00 UTC
START, STOP = T - 20, T + 70
OUT = "/home/user/polymarket-lab/data/gaps_macro_nonus/live_statcan.jsonl"
UA = "release-timing-probe/1.0 (research; scripted, low rate)"  # honest UA: lab rule, no browser strings
TOK = ["102743665078104932943698645817004408640362543620578394608427598220459108289057",
       "67721874346077161902002303234365037422738767935766787208032651013152065150604",
       "84593725936097124212236497333912531795147872180891707695440373138736985875842",
       "36479207484125602159630105030373340453924638137085391654348588051881273566074",
       "112433827023497388574068452575423679942423809887834881187998437487423062490706",
       "34871641424399629145418812727041023020416592345348474750910466091550710049239"]
lock = threading.Lock()
fo = open(OUT, "a")


def rec(d):
    with lock:
        fo.write(json.dumps(d) + "\n"); fo.flush()


def worker(name, period, fn, t_from=START, t_to=STOP):
    s = requests.Session(); s.headers["User-Agent"] = UA
    while time.time() < t_from:
        time.sleep(0.05)
    while time.time() < t_to:
        t0 = time.time()
        try:
            r = fn(s)
            t1 = time.time()
            body = r.content
            d = {"src": name, "t0": t0, "t1": t1, "status": r.status_code, "len": len(body),
                 "sha": hashlib.sha1(body).hexdigest()[:12],
                 "h": {k: v for k, v in r.headers.items() if k.lower() in (
                     "age", "cache-control", "expires", "last-modified", "etag", "cf-cache-status", "date", "x-cache")}}
            txt = body.decode("utf-8", "ignore")
            if name.startswith("ind1"):
                m = re.search(r"Gross domestic product[^<]{0,200}", txt)
                d["gdp_snip"] = m.group(0)[:200] if m else None
                d["has_sept"] = ("September" in txt and "Gross domestic product" in txt)
            elif name == "wds":
                d["body"] = txt[:300]
            elif name == "article":
                m = re.search(r"<title>[^<]*</title>", txt); d["title"] = m.group(0) if m else None
                m = re.search(r"(?:rose|fell|edged|was essentially unchanged|increased|decreased|declined|grew)[^.<]{0,120}", txt)
                d["first_verb"] = m.group(0) if m else None
            elif name == "books":
                bk = []
                for b in r.json():
                    asks = [(float(x["price"]), float(x["size"])) for x in b.get("asks", [])]
                    bids = [(float(x["price"]), float(x["size"])) for x in b.get("bids", [])]
                    bk.append({"tok": b.get("asset_id", "")[-8:], "ts": b.get("timestamp"),
                               "asks": sorted(asks)[:6], "bids": sorted(bids, reverse=True)[:6]})
                d["books"] = bk
            elif name == "clobtime":
                d["body"] = txt[:40]
            rec(d)
        except Exception as e:
            rec({"src": name, "t0": t0, "err": repr(e)[:200]})
        dt = period - (time.time() - t0)
        if dt > 0:
            time.sleep(dt)


base = "https://www150.statcan.gc.ca"
# Rates set by the coordinator at 12:55 UTC (before any poll was sent): robots.txt of www150.statcan.gc.ca asks
# "Crawl-delay: 2" for pages, so the two pages alternate and together make one request per 2 s (each every 4 s);
# no cache-busting parameter (the pages are not edge-cached). The WDS API has its own published limit
# (25 requests/s per IP, WDS user guide), so 1 request/s there is far inside it.
jobs = [
    ("ind1", 4.0, lambda s: s.get(f"{base}/n1/dai-quo/ind1-eng.htm", timeout=5), START),
    ("article", 4.0, lambda s: s.get(f"{base}/n1/daily-quotidien/261130/dq261130a-eng.htm", timeout=5), START + 2),
    ("wds", 1.0, lambda s: s.post(f"{base}/t1/wds/rest/getDataFromVectorsAndLatestNPeriods", json=[{"vectorId": 65201210, "latestN": 1}], timeout=5)),
    ("books", 1.0, lambda s: s.post("https://clob.polymarket.com/books", json=[{"token_id": t} for t in TOK], timeout=5)),
    ("clobtime", 10.0, lambda s: s.get("https://clob.polymarket.com/time", timeout=5)),
]
rec({"src": "note", "t": time.time(), "text": "Coordinator change before the run: honest User-Agent (no browser string); "
     "pages ind1 and article polled every 4 s each, alternating (one page request per 2 s, robots.txt Crawl-delay 2); "
     "ind1_bust dropped; wds 1/s (inside the published WDS limit); books 1/s. Page timing resolution is therefore 4 s, WDS 1 s."})
ths = [threading.Thread(target=worker, args=j) for j in jobs]
for t in ths:
    t.start()
for t in ths:
    t.join()
rec({"src": "end", "t": time.time()})
