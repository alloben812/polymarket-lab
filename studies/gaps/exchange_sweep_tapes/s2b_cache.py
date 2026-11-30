"""Step 2b (protocol Amendment 1): build the sample from whole-market tapes already on disk.
Usage: python3 -I s2b_cache.py <out_dir>   (writes <out_dir>/<cid>.jsonl.gz, status.jsonl and ../sample_cache.json)"""
import collections, glob, gzip, json, os, sys
from datetime import datetime, timezone
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from families import raw_family, parent

ROOT = HERE.parents[2]
DATA = ROOT / "data"
OUT = Path(sys.argv[1])
OUT.mkdir(parents=True, exist_ok=True)
CAP, ROWS_CAP, MIN_MARKETS = 150, 4000, 200
LO, HI, SPLIT = "2026-09-01", "2026-11-29", "2026-10-16"
DIRS = ["exchange_sweep_tapes/raw/tapes", "tape", "gaps_maker_edge/tapes", "gaps_copy/tape", "gaps_cross_venue_signal/tapes",
        "gaps_sports_lag/tapes", "gaps_weather_obs/tape", "gaps_news/tapes", "mentions_tapes", "culture_tapes",
        "gaps_counter/tapes", "gaps_resolution_bonds/tapes", "gaps_sched_census/tapes", "gaps_econ/tapes",
        "gaps_macro_nonus/tapes", "econ_tapes", "gaps_earnings/tapes", "gaps_earnings/tapes_b", "politics_wallets/tapes",
        "gaps_levels/tape"]


def closed_day(r):
    return (r.get("closedTime") or r.get("endDate") or "")[:10]


def closed_ts(r):
    c = r.get("closedTime") or r.get("endDate")
    try:
        c = c.replace("+00", "+00:00") if c.endswith("+00") else c.replace("Z", "+00:00")
        return datetime.fromisoformat(c).timestamp()
    except Exception:
        return None


def universe():
    rows = {}
    for p in sorted(glob.glob(str(DATA / "gaps_calibration_map/listing/*.jsonl.gz"))):
        for l in gzip.open(p, "rt"):
            r = json.loads(l)
            rows[r["cid"]] = r
    uni = [r for r in rows.values() if LO <= closed_day(r) <= HI and r.get("cid")]
    for r in uni:
        r["fam"] = raw_family(r)
    for _ in range(4):
        cnt = collections.Counter(r["fam"] for r in uni)
        small = {f for f, n in cnt.items() if n < MIN_MARKETS}
        if not small:
            break
        for r in uni:
            if r["fam"] in small:
                r["fam"] = parent(r["fam"]) if parent(r["fam"]) != r["fam"] else "other"
    return uni


def load_any(path):
    if path.endswith(".pkl"):
        return None
    op = gzip.open if path.endswith(".gz") else open
    with op(path, "rt") as f:
        txt = f.read()
    txt = txt.strip()
    if not txt:
        return None
    if path.endswith(".jsonl.gz") or path.endswith(".jsonl"):
        try:
            obj = json.loads(txt)
        except Exception:
            obj = [json.loads(l) for l in txt.splitlines() if l.strip()]
    else:
        obj = json.loads(txt)
    if isinstance(obj, dict):
        obj = obj.get("rows") or obj.get("data") or []
    return obj


def norm(obj, m):
    """-> list of [t, buy, oi, p, z, w] or None."""
    outs = [str(o).lower() for o in (m.get("outcomes") or [])]
    toks = [str(t) for t in (m.get("tokens") or [])]

    def oi_of(o):
        if isinstance(o, int):
            return o
        o = str(o)
        if o in toks:
            return toks.index(o)
        if o.lower() in outs:
            return outs.index(o.lower())
        return None

    res = []
    for r in obj:
        try:
            if isinstance(r, dict):
                t = int(r.get("t", r.get("timestamp")))
                side = r.get("side") if r.get("side") in ("BUY", "SELL") else r.get("s")
                if "i" in r:
                    oi = int(r["i"])
                elif "outcome_index" in r:
                    oi = int(r["outcome_index"])
                elif "o" in r:
                    oi = oi_of(r["o"])
                elif "tok" in r:
                    oi = oi_of(r["tok"])
                else:
                    oi = oi_of(r.get("outcome"))
                p = float(r.get("p", r.get("price")))
                z = r.get("z", r.get("size"))
                if z is None:
                    z = r.get("s")
                z = float(z)
                w = r.get("w") or r.get("proxy_wallet") or ""
            elif isinstance(r, list):
                if len(r) == 6 and isinstance(r[1], int):  # this study: [t, buy, oi, p, z, w]
                    res.append([int(r[0]), r[1], r[2], float(r[3]), float(r[4]), r[5]])
                    continue
                if len(r) == 7 and isinstance(r[1], str) and r[1].startswith("0x"):  # econ_tapes [t,w,side,oi,p,z,name]
                    t, w, side, oi, p, z = int(r[0]), r[1], r[2], int(r[3]), float(r[4]), float(r[5])
                elif len(r) == 7 and r[1] in ("BUY", "SELL"):  # census/econ/macro [t,side,oi,outcome,p,z,w]
                    t, side, oi, p, z, w = int(r[0]), r[1], int(r[2]), float(r[4]), float(r[5]), r[6]
                elif len(r) == 6 and r[1] in ("BUY", "SELL") and isinstance(r[2], str):  # bonds [t,side,token,p,z,w]
                    t, side, oi, p, z, w = int(r[0]), r[1], oi_of(r[2]), float(r[3]), float(r[4]), r[5]
                elif len(r) == 6 and r[1] in ("BUY", "SELL"):  # politics [t,side,oi,p,z,w]
                    t, side, oi, p, z, w = int(r[0]), r[1], int(r[2]), float(r[3]), float(r[4]), r[5]
                elif len(r) == 5 and r[1] in ("BUY", "SELL"):  # levels [t,side,o,z,p]
                    t, side, oi, z, p, w = int(r[0]), r[1], oi_of(r[2]), float(r[3]), float(r[4]), ""
                else:
                    return None
            else:
                return None
        except Exception:
            return None
        if side not in ("BUY", "SELL") or oi not in (0, 1) or not (0 < p < 1.0001):
            return None
        res.append([t, 1 if side == "BUY" else 0, oi, p, z, w or ""])
    return res


def main():
    uni = universe()
    by_cid = {r["cid"]: r for r in uni}
    files = collections.defaultdict(list)
    for d in DIRS:
        for p in glob.glob(str(DATA / d / "0x*")):
            cid = os.path.basename(p).split(".")[0].split("_")[0]
            if cid in by_cid and not p.endswith(".tmp"):
                files[cid].append(p)
    fam_c = collections.defaultdict(list)
    for cid in files:
        fam_c[by_cid[cid]["fam"]].append(cid)
    sample, stat = [], open(OUT / "status.jsonl", "w")
    rej = collections.Counter()
    for f, lst in sorted(fam_c.items()):
        lst.sort(key=lambda c: -(by_cid[c].get("vol") or 0))
        k = 0
        for cid in lst:
            if k >= CAP:
                break
            m = by_cid[cid]
            best, src = None, None
            for p in files[cid]:
                try:
                    rows = norm(load_any(p) or [], m)
                except Exception:
                    rows = None
                if rows and (best is None or len(rows) > len(best)):
                    best, src = rows, p
            if not best or len(best) < 10:
                rej["parse_or_small"] += 1
                continue
            best.sort(key=lambda r: r[0])
            ct = closed_ts(m)
            if ct and best[-1][0] < ct - 86400:
                rej["ends_early"] += 1
                continue
            n_all = len(best)
            best = best[-ROWS_CAP:]
            best.reverse()
            best.sort(key=lambda r: r[0])  # stamp ascending, newest first within a stamp (same layout as s2)
            with gzip.open(OUT / f"{cid}.jsonl.gz", "wt") as g:
                json.dump(best, g)
            k += 1
            rec = {"cid": cid, "fam": f, "rank": k, "rows": len(best), "rows_all": n_all, "pages": 0, "truncated": True,
                   "cut": n_all > ROWS_CAP, "usd": round(sum(r[3] * r[4] for r in best), 2), "src": src.split("/data/")[1].split("/0x")[0],
                   "no_wallet": not best[0][5]}
            stat.write(json.dumps(rec) + "\n")
            sample.append({"cid": cid, "slug": m["slug"], "fam": f, "rank": k, "vol": m.get("vol"), "event": m.get("event"),
                           "closed": m.get("closedTime") or m.get("endDate"), "part": "early" if closed_day(m) < SPLIT else "late",
                           "outcomes": m.get("outcomes"), "feeRate": m.get("feeRate"), "negRisk": m.get("negRisk"),
                           "smt": m.get("sportsMarketType"), "tags": m.get("tags"), "op": m.get("op")})
        print(f, len(lst), k, flush=True)
    stat.close()
    json.dump(sample, open(OUT.parent / "sample_cache.json", "w"))
    print("sample", len(sample), dict(rej))


if __name__ == "__main__":
    main()
