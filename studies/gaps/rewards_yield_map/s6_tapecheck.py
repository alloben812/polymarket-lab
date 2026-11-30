"""Check: archive prints against the Data API tape (protocol 'Recording gaps'), NOTES_IMPL choice 18.
usage: python3 -I s6_tapecheck.py fetch      (sample + download, 1 request per 2 s, resumable)
       python3 -I s6_tapecheck.py compare    (writes out/tapecheck.json, out/tapecheck_md.csv)"""
import datetime as dt, glob, json, os, random, sys, time, urllib.request, urllib.parse, urllib.error
import numpy as np, pandas as pd

ROOT = "/home/user/polymarket-lab/data/rewards_yield_map"; BLD = ROOT + "/build"; TAPE = ROOT + "/tape"
RES = "/home/user/polymarket-lab/studies/gaps/rewards_yield_map/out"
os.makedirs(TAPE, exist_ok=True)
DAYS = ["2026-11-26", "2026-11-27", "2026-11-28", "2026-11-29"]
T0 = int(dt.datetime(2026, 11, 26, tzinfo=dt.timezone.utc).timestamp())
cands = json.load(open(ROOT + "/candidates.json")); CIDS = sorted(cands)
MAXPAGES = 25


def universe():
    md = pd.concat([pd.read_parquet(f) for f in glob.glob(BLD + "/md_2026-11-2[6-9].s*.parquet")], ignore_index=True)
    md = md[md.cost <= 200]
    return md


def sample():
    md = universe()
    cids = sorted({CIDS[i] for i in md.ci.unique()})
    return random.Random(7).sample(cids, 40), md


def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "research-probe/1.0", "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read())


def fetch():
    S, _ = sample()
    json.dump(S, open(TAPE + "/sample.json", "w"))
    gap = 2.0; n429 = 0; log = {"requests": 0, "429": 0, "stopped": None}
    for cid in S:
        out = TAPE + f"/{cid}.json"
        if os.path.exists(out):
            continue
        rows, cursor, pages, reached = [], None, 0, False
        while pages < MAXPAGES:
            q = {"condition": cid, "limit": 1000} if cursor is None else {"condition": cid, "cursor": cursor}
            try:
                d = get("https://data-api.polymarket.com/v2/trades?" + urllib.parse.urlencode(q)); log["requests"] += 1
            except urllib.error.HTTPError as e:
                log["requests"] += 1
                if e.code == 429:
                    log["429"] += 1; n429 += 1
                    if gap >= 5.0:
                        log["stopped"] = f"429 again at 1 request per 5 s ({cid})"
                        json.dump(log, open(TAPE + "/fetchlog.json", "w")); print(log); return
                    ra = int(e.headers.get("Retry-After") or 0)
                    time.sleep(max(90, ra)); gap = 5.0; continue
                if e.code == 403:
                    log["stopped"] = "403"; json.dump(log, open(TAPE + "/fetchlog.json", "w")); print(log); return
                time.sleep(gap); continue
            time.sleep(gap)
            pages += 1
            rr = d.get("data") or []
            rows += rr
            cursor = (d.get("pagination") or {}).get("next_cursor")
            if not rr or not cursor or min(r["timestamp"] for r in rr) < T0:
                reached = (not rr) or (not cursor) or min(r["timestamp"] for r in rr) < T0
                break
        keep = [{k: r.get(k) for k in ("side", "token_id", "size", "price", "timestamp", "outcome_index", "transaction_hash")} for r in rows]
        json.dump({"rows": keep, "pages": pages, "reached_start": reached}, open(out, "w"))
        print(cid[:10], "pages", pages, "rows", len(keep), "reached", reached, flush=True)
    log["gap_final"] = gap
    json.dump(log, open(TAPE + "/fetchlog.json", "w")); print(log)


def compare():
    S = json.load(open(TAPE + "/sample.json"))
    md = universe()
    P = pd.concat([pd.read_parquet(f) for f in glob.glob(BLD + "/prints_2026-11-2[6-9].s*.parquet")], ignore_index=True)
    out = []; pdiff = []
    for cid in S:
        f = TAPE + f"/{cid}.json"
        if not os.path.exists(f):
            continue
        T = json.load(open(f)); ci = CIDS.index(cid)
        api = pd.DataFrame(T["rows"])
        tk0 = cands[cid]["tokens"][0]
        if len(api):
            api["ypx"] = np.where(api.token_id.astype(str) == tk0, api.price.astype(float), 1.0 - api.price.astype(float))
            api["date"] = pd.to_datetime(api.timestamp, unit="s").dt.strftime("%Y-%m-%d")
            api["hour"] = (api.timestamp // 3600).astype(int)
            oldest = api.timestamp.min()
        else:
            oldest = None
        ar = P[P.ci == ci].copy()
        ar["t"] = ar.ts / 1000.0; ar["ypx"] = ar.ypx / 1000.0
        ar["date"] = pd.to_datetime(ar.ts, unit="ms").dt.strftime("%Y-%m-%d"); ar["hour"] = (ar.ts // 3_600_000).astype(int)
        for d in sorted(md[md.ci == ci].date.unique()):
            d0 = int(dt.datetime.strptime(d, "%Y-%m-%d").replace(tzinfo=dt.timezone.utc).timestamp())
            covered = T["reached_start"] or (oldest is not None and oldest <= d0)
            a = api[api.date == d] if len(api) else api
            b = ar[ar.date == d]
            row = {"cid": cid, "date": d, "covered": bool(covered), "api_trades": int(len(a)), "archive_prints": int(len(b))}
            if covered and len(a):
                bt = b.t.values; bp = b.ypx.values; o = np.argsort(bt); bt = bt[o]; bp = bp[o]
                unmatched = 0
                for t, p in zip(a.timestamp.values, a.ypx.values):
                    lo, hi = np.searchsorted(bt, t - 60), np.searchsorted(bt, t + 6)
                    ok = np.abs(bp[lo:hi] - p) <= 0.0005
                    if ok.any():
                        pdiff.append(float(np.min(np.abs(bp[lo:hi] - p))))
                    else:
                        unmatched += 1
                hours_gap = len(set(a.hour) - set(b.hour))
                row.update(unmatched=unmatched, unmatched_share=unmatched / len(a), hours_with_api_no_archive=hours_gap,
                           misses=bool(unmatched / len(a) > 0.05 or hours_gap > 0))
            out.append(row)
    R = pd.DataFrame(out)
    R.to_csv(RES + "/tapecheck_md.csv", index=False)
    comp = R[R.covered & (R.api_trades > 0)]
    res = dict(sample_markets=len(S), market_days=int(len(R)), compared_with_api_trades=int(len(comp)),
               covered_no_api_trades=int((R.covered & (R.api_trades == 0)).sum()), not_covered=int((~R.covered).sum()),
               missing_market_days=int(comp.misses.sum()) if len(comp) else 0,
               share_missing=float(comp.misses.mean()) if len(comp) else None,
               share_missing_over_all_covered=float(comp.misses.sum() / max(int(R.covered.sum()), 1)),
               api_trades=int(comp.api_trades.sum()) if len(comp) else 0, archive_prints=int(comp.archive_prints.sum()) if len(comp) else 0,
               unmatched_trades=int(comp.unmatched.sum()) if len(comp) else 0, matched_price_absdiff_max=max(pdiff) if pdiff else None,
               fetchlog=json.load(open(TAPE + "/fetchlog.json")) if os.path.exists(TAPE + "/fetchlog.json") else None)
    json.dump(res, open(RES + "/tapecheck.json", "w"), indent=1, default=float)
    print(json.dumps(res, indent=1, default=float))


if __name__ == "__main__":
    fetch() if sys.argv[1] == "fetch" else compare()
