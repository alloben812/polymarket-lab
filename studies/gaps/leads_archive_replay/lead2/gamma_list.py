"""Market list of lead 2 from gamma (closed and open events, tag mention-markets). No outcome is used for selection.
usage: python3 -I gamma_list.py <out_dir>
Own urllib client, UA research-probe/1.0, 0.6 s between requests (gamma limit 2/s), 429 -> wait Retry-After (>= 90 s).
Writes <out_dir>/events_raw.json (raw events) and <out_dir>/markets.json (filtered markets with all fields needed).
"""
import json, re, sys, time, urllib.request, urllib.error, datetime as dt, os

OUT = sys.argv[1]
UA = "research-probe/1.0"
G = "https://gamma-api.polymarket.com/events/keyset"
last = [0.0]


def get(url):
    for a in range(6):
        w = 0.6 - (time.time() - last[0])
        if w > 0:
            time.sleep(w)
        last[0] = time.time()
        req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            if e.code == 403:
                raise
            if e.code == 429:
                ra = e.headers.get("Retry-After")
                time.sleep(max(90, int(ra) if ra and ra.isdigit() else 90))
                continue
            time.sleep(5)
        except Exception:
            time.sleep(5)
    raise RuntimeError("failed " + url)


def walk(closed):
    cur = None
    out = []
    while True:
        u = f"{G}?tag_slug=mention-markets&closed={closed}&limit=200" + (f"&after_cursor={cur}" if cur else "")
        d = get(u)
        rows = d.get("events") or []
        out += rows
        cur = d.get("next_cursor")
        print(closed, len(out), flush=True)
        if not cur or not rows:
            return out


def ts(s):
    if not s:
        return None
    try:
        return dt.datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp()
    except Exception:
        return None


def jf(v):
    if isinstance(v, str):
        try:
            return json.loads(v)
        except Exception:
            return None
    return v


PERIOD = ("this-week", "in-january", "in-february", "in-march", "in-april", "in-may", "in-june", "in-july",
          "in-august", "in-september", "in-october", "in-november", "in-december",
          "headlines", "this-month", "week-of", "by-", "in-2026", "this-year")


def etype(slug):
    if "earnings" in slug:
        return "earnings"
    if any(k in slug for k in PERIOD):
        return "period"
    return "live"


if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    evs = {}
    for c in ("true", "false"):
        for e in walk(c):
            evs[e["id"]] = e
    evs = list(evs.values())
    json.dump(evs, open(f"{OUT}/events_raw.json", "w"))
    A0 = dt.datetime(2026, 8, 18, tzinfo=dt.timezone.utc).timestamp()
    A1 = dt.datetime(2026, 11, 30, 6, tzinfo=dt.timezone.utc).timestamp()  # archive end (last hour 2026-11-30T05)
    M = []
    nev = {"all": len(evs)}
    for e in evs:
        slug = e.get("slug") or ""
        ty = etype(slug)
        st = ts(e.get("startTime"))
        cr = ts(e.get("creationDate") or e.get("createdAt"))
        if ty == "period":
            nev["period"] = nev.get("period", 0) + 1; continue
        if not (st and cr and st - cr >= 3600):
            nev["start_bad"] = nev.get("start_bad", 0) + 1; continue
        if not (st - 6 * 3600 >= A0 and st - 300 < A1):
            nev["outside"] = nev.get("outside", 0) + 1; continue
        mk = []
        for m in e.get("markets") or []:
            outs = jf(m.get("outcomes"))
            q = (m.get("question") or "").replace("“", '"').replace("”", '"')
            if outs != ["Yes", "No"]:
                continue
            if not re.search(r'"[^"]+"', q):
                continue
            if re.search(r"\d+\+\s*times", q, re.I):
                continue
            toks = jf(m.get("clobTokenIds")) or []
            if len(toks) != 2:
                continue
            fs = m.get("feeSchedule")
            mk.append(dict(cid=m.get("conditionId"), q=m.get("question"), mslug=m.get("slug"), event=slug,
                           event_id=e["id"], ty=ty, start=st, created=cr, yes=str(toks[0]), no=str(toks[1]),
                           closed_t=ts(m.get("closedTime")), end=ts(m.get("endDate")),
                           min_size=float(m.get("orderMinSize") or 5), fee_type=m.get("feeType"),
                           fee_rate=(fs or {}).get("rate") if isinstance(fs, dict) else None,
                           op=jf(m.get("outcomePrices")), umastat=m.get("umaResolutionStatus"),
                           mcreated=ts(m.get("createdAt")), start_raw=e.get("startTime")))
        if mk:
            fc = min((x["closed_t"] for x in mk if x["closed_t"]), default=None)
            for x in mk:
                x["start_after_first_close"] = bool(fc and st > fc)
            M += mk
            nev["kept"] = nev.get("kept", 0) + 1
        else:
            nev["no_market"] = nev.get("no_market", 0) + 1
    json.dump(M, open(f"{OUT}/markets.json", "w"))
    print(nev, "markets", len(M), flush=True)
