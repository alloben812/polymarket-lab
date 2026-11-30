"""Step 2: download whole-market tapes (Data API v2 trades?condition=), newest first, at most PAGES pages of 1000 rows.
Order: round robin by rank (rank 1 of every family, then rank 2, ...), so that a stop at the deadline leaves every
family with the same top-r. A 403 stops the download; a 429 pauses >= 60 s and doubles the gap; a third 429 stops it.
Usage: python3 -I s2_fetch.py <sample.json> <out_dir> <pages_cap> <threads> <deadline_epoch>"""
import gzip, json, os, sys, threading, time, urllib.error, urllib.request
from concurrent.futures import ThreadPoolExecutor

SAMPLE, OUT, PAGES, THREADS, DEADLINE = sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4]), float(sys.argv[5])
URL = "https://data-api.polymarket.com/v2/trades"
UA = "research-probe/1.0"
os.makedirs(OUT, exist_ok=True)
STATUS = os.path.join(OUT, "status.jsonl")
stop = threading.Event()
lock = threading.Lock()
GAP = [0.35]  # seconds between requests in total (<= ~2.9 req/s); doubled after every 429
_last = [0.0]
REFUSALS = [0]
PAUSE_UNTIL = [0.0]


def get(params):
    q = "&".join(f"{k}={v}" for k, v in params.items())
    for attempt in range(4):
        with lock:
            w = max(_last[0] + GAP[0], PAUSE_UNTIL[0]) - time.monotonic()
            if w > 0:
                time.sleep(w)
            _last[0] = time.monotonic()
        try:
            req = urllib.request.Request(f"{URL}?{q}", headers={"User-Agent": UA, "Accept": "application/json"})
            with urllib.request.urlopen(req, timeout=60) as r:
                return json.loads(r.read())
        except urllib.error.HTTPError as e:
            if e.code == 403:
                stop.set()
                raise RuntimeError("refused 403")
            if e.code == 429:
                with lock:
                    REFUSALS[0] += 1
                    GAP[0] *= 2
                    ra = e.headers.get("Retry-After") if e.headers else None
                    PAUSE_UNTIL[0] = time.monotonic() + max(60.0, float(ra) if ra and ra.isdigit() else 0.0)
                    print("429 #", REFUSALS[0], "gap now", GAP[0], flush=True)
                    if REFUSALS[0] >= 3:
                        stop.set()
                        raise RuntimeError("refused 429 (third time, stop)")
                continue
            time.sleep(2 + 3 * attempt)
        except Exception:
            time.sleep(2 + 3 * attempt)
    raise RuntimeError("failed after retries")


def one(m):
    cid = m["cid"]
    path = os.path.join(OUT, f"{cid}.jsonl.gz")
    if os.path.exists(path) or stop.is_set() or time.time() > DEADLINE:
        return None
    rows, cursor, pages, more = [], None, 0, False
    try:
        while pages < PAGES:
            params = {"condition": cid, "limit": 1000}
            if cursor:
                params["cursor"] = cursor
            d = get(params)
            data = d.get("data") or []
            for x in data:
                rows.append([int(x["timestamp"]), 1 if x["side"] == "BUY" else 0, int(x.get("outcome_index") or 0),
                             float(x["price"]), float(x["size"]), x.get("proxy_wallet") or ""])
            pages += 1
            cursor = (d.get("pagination") or {}).get("next_cursor")
            more = bool((d.get("pagination") or {}).get("has_more")) and bool(cursor) and bool(data)
            if not more:
                break
    except Exception as e:
        rec = {"cid": cid, "fam": m["fam"], "rank": m["rank"], "err": str(e)[:200]}
        with open(STATUS, "a") as f:
            f.write(json.dumps(rec) + "\n")
        return rec
    rows.sort(key=lambda r: r[0])
    tmp = path + ".tmp"
    with gzip.open(tmp, "wt") as f:
        json.dump(rows, f)
    os.replace(tmp, path)
    rec = {"cid": cid, "fam": m["fam"], "rank": m["rank"], "rows": len(rows), "pages": pages, "truncated": more,
           "usd": round(sum(r[3] * r[4] for r in rows), 2), "t_first": rows[0][0] if rows else None}
    with open(STATUS, "a") as f:
        f.write(json.dumps(rec) + "\n")
    return rec


def main():
    sample = json.load(open(SAMPLE))
    sample.sort(key=lambda m: (m["rank"], m["fam"]))
    t0 = time.time()
    n = 0
    with ThreadPoolExecutor(THREADS) as ex:
        for rec in ex.map(one, sample):
            n += 1
            if rec and n % 50 == 0:
                print(n, round(time.time() - t0), rec, flush=True)
            if stop.is_set():
                print("STOPPED: refusal", flush=True)
                break
    print("done", n, round(time.time() - t0), flush=True)


if __name__ == "__main__":
    main()
