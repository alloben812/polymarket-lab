"""Data quality (protocol section 9): archive trades of 20 random markets vs the Data API tape.

usage: python3 -I crosscheck.py <hours dir> <out json>
Markets: fixed seed 20261130 among markets with >= 20 archive trades over the processed hours.
Compares, per market, trade notional (sum of price * size) and print counts over the processed hours
(Data API rows shifted by -2 s for block time).
"""
import glob, json, os, sys, datetime as dt, collections
import numpy as np, pyarrow.parquet as pq

sys.path.insert(0, "/home/user/polymarket-lab")
from pmlab import dataapi


def h0_of(tag):
    return int(dt.datetime.strptime(tag, "%Y-%m-%dT%H").replace(tzinfo=dt.timezone.utc).timestamp())


def main():
    hdir, out = sys.argv[1], sys.argv[2]
    hours = sorted(os.path.basename(f)[:13] for f in glob.glob(f"{hdir}/*.done.json"))
    hs = set(h0_of(t) for t in hours)
    ntr = collections.Counter(); usd = collections.defaultdict(float); per_hour = collections.defaultdict(dict)
    for f in sorted(glob.glob(f"{hdir}/*.mk.parquet")):
        tag = os.path.basename(f)[:13]
        t = pq.read_table(f, columns=["cid", "ntr", "usd"]).to_pydict()
        for c, n, u in zip(t["cid"], t["ntr"], t["usd"]):
            if n:
                ntr[c] += n; usd[c] += u; per_hour[c][h0_of(tag)] = (n, u)
    cands = sorted(c for c, n in ntr.items() if n >= 20)
    rng = np.random.default_rng(20261130)
    pick = list(rng.choice(cands, size=min(20, len(cands)), replace=False))
    res = []
    for c in pick:
        rows = []
        try:
            for r in dataapi.iter_trades(condition=c, max_rows=20000):
                rows.append(r)
        except Exception as ex:
            res.append({"cid": c, "error": repr(ex)}); continue
        api_n = 0; api_u = 0.0; api_h = collections.defaultdict(lambda: [0, 0.0])
        oldest = min((int(r["timestamp"]) for r in rows), default=None)
        for r in rows:
            ts = int(r["timestamp"]) - 2
            h = ts - ts % 3600
            if h in hs:
                api_n += 1; api_u += float(r["size"]) * float(r["price"]); api_h[h][0] += 1; api_h[h][1] += float(r["size"]) * float(r["price"])
        # restrict to hours fully covered by the fetched tape
        cov_h = [h for h in per_hour[c] if oldest is not None and h >= oldest]
        a_u = sum(per_hour[c][h][1] for h in cov_h); a_n = sum(per_hour[c][h][0] for h in cov_h)
        b_u = sum(api_h[h][1] for h in cov_h); b_n = sum(api_h[h][0] for h in cov_h)
        res.append({"cid": c, "archive_prints": a_n, "archive_usd": round(a_u, 2), "api_rows": b_n, "api_usd": round(b_u, 2),
                    "usd_ratio_archive_over_api": round(a_u / b_u, 3) if b_u else None, "hours_compared": len(cov_h),
                    "tape_rows_fetched": len(rows), "tape_truncated": len(rows) >= 20000})
        print(json.dumps(res[-1]), flush=True)
    ok = [r for r in res if r.get("usd_ratio_archive_over_api")]
    summ = {"markets": res, "median_usd_ratio": float(np.median([r["usd_ratio_archive_over_api"] for r in ok])) if ok else None,
            "within_5pct": sum(1 for r in ok if abs(r["usd_ratio_archive_over_api"] - 1) <= 0.05), "n_compared": len(ok)}
    json.dump(summ, open(out, "w"), indent=1)
    print("median ratio", summ["median_usd_ratio"], "within 5%", summ["within_5pct"], "of", len(ok))


if __name__ == "__main__":
    main()
