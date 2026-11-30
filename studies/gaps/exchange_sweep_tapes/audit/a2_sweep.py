"""Audit sensitivity over ALL families: protocol event definition vs a thin-book definition (pre-level = last 3
prints within 1 h), real-time trigger for R1 (the 10c print must be seen by t0+5), decision rule re-applied.
Reads the study's normalised tapes (validated against the original caches by a1 on 371 markets: identical numbers).
Usage: python3 -I a2_sweep.py <sample_cache.json> <cache_tapes_dir> <universe.json> <out.json>"""
import gzip, json, sys, os, bisect, statistics, collections, random
from multiprocessing import Pool
SAMPLE, TAPES, UNI, OUT = sys.argv[1:5]
W = 90 / 7.0
SPORT = ("nfl-", "cfb-", "nba-", "cbb-", "wnba-", "mlb-", "nhl-", "soccer-", "tennis-", "mma-", "cricket-", "golf-", "f1-", "sports-", "esports-")
def rate_of(m):
    if m.get("feeRate") is not None: return float(m["feeRate"])
    f = m["fam"]
    if f.startswith(SPORT) or f in ("crypto-updown-5m-btc", "crypto-updown-15m-btc") or f.startswith(("finance", "tech", "elections", "other")): return .05
    if f == "geopolitics": return 0.0
    return .01
def ld_of(f):
    if f.startswith("nba-"): return 0
    return 1 if f.startswith(SPORT) or f.startswith("crypto-updown") or f == "finance-updown-short" else 0
def res_of(m):
    try: op = [float(v) for v in m.get("op") or []]
    except Exception: return None
    return op[0] if sorted(op) == [0.0, 1.0] else None
def buyq(r, side):
    if r[1] == 1 and r[2] == side: return r[3]
    if r[1] == 0 and r[2] != side: return 1 - r[3]
    return None
def fill(rows, ts, a, side, limit, value, rate, budget=50):
    spent = pnl = 0.0
    for k in range(bisect.bisect_left(ts, a), bisect.bisect_right(ts, a + 5)):
        q = buyq(rows[k], side)
        if q is None or q > limit or q <= 0: continue
        take = min(rows[k][4] * 0.5, (budget - spent) / q)
        if take <= 0: break
        spent += take * q; pnl += take * (value - q - rate * q * (1 - q))
        if spent >= budget - 1e-9: break
    return pnl, spent > 0
def events(rows, m, thin):
    ts = [r[0] for r in rows]; xs = [r[3] if r[2] == 0 else 1 - r[3] for r in rows]; n = len(rows)
    res = res_of(m); rate = rate_of(m); ld = ld_of(m["fam"]); out = []; i = 0
    while i < n:
        t = ts[i]
        if not thin:
            if t - 300 < ts[0]: i += 1; continue
            lo = bisect.bisect_left(ts, t - 300); hi = bisect.bisect_left(ts, t)
            if hi - lo < 5: i += 1; continue
        else:
            hi = bisect.bisect_left(ts, t); lo = max(0, hi - 3)
            if hi - lo < 3 or t - ts[lo] > 3600: i += 1; continue
        pw = xs[lo:hi]
        if max(pw) - min(pw) > 0.04: i += 1; continue
        L = statistics.median(pw)
        if not (0.05 <= L <= 0.95) or abs(xs[i] - L) < 0.03: i += 1; continue
        s = 1 if xs[i] > L else -1
        jh = bisect.bisect_right(ts, t + 10)
        tj = next((ts[k] for k in range(i, jh) if (xs[k] - L) * s >= 0.10), None)
        if tj is None: i += 1; continue
        t0 = t
        a = bisect.bisect_left(ts, t0 + 540); b = bisect.bisect_right(ts, t0 + 660)
        if b - a >= 3: P = statistics.median(xs[a:b])
        else:
            a2 = bisect.bisect_left(ts, t0 + 300); b2 = bisect.bisect_right(ts, t0 + 600)
            P = statistics.median(xs[max(a2, b2 - 3):b2]) if b2 > a2 else None
        conf = (s * (P - L) >= 0.10) if P is not None else (res is not None and res == (1.0 if s > 0 else 0.0))
        side = 0 if s > 0 else 1
        Vs = (P if s > 0 else 1 - P) if P is not None else ((res if s > 0 else 1 - res) if res is not None else None)
        e = {"ev": m.get("event") or m["cid"], "part": m["part"], "conf": conf, "s5": 0.0, "left5": 0.0, "ub": 0.0, "r1": None, "r1f": False}
        if conf:
            V = Vs if P is not None else 1.0; hiq = None
            for k in range(bisect.bisect_left(ts, t0), bisect.bisect_right(ts, t0 + 600)):
                q = buyq(rows[k], side); xk = xs[k] if s > 0 else 1 - xs[k]
                if q is not None and q <= V - 0.02 and ts[k] - t0 >= 5:
                    pr = rows[k][4] * (V - q - rate * q * (1 - q)); e["s5"] += pr
                    if hiq is not None and q <= hiq - 0.02: e["left5"] += pr
                hiq = xk if hiq is None else max(hiq, xk)
            e["ub"] = fill(rows, ts, t0 + 5 + ld, side, V - 0.02, V, rate)[0]
        if Vs is not None and tj - t0 <= 5:      # real-time trigger: the 10c print is already public at t0+5
            seg = [xs[k] if s > 0 else 1 - xs[k] for k in range(i, bisect.bisect_right(ts, t0 + 5))]
            e["r1"], e["r1f"] = fill(rows, ts, t0 + 5 + ld, side, max(seg), Vs, rate)
        out.append(e)
        i = max(bisect.bisect_left(ts, t0 + 600), i + 1)
    return out
def load(cid):
    rows = json.load(gzip.open(os.path.join(TAPES, cid + ".jsonl.gz"), "rt"))
    rows.reverse(); rows.sort(key=lambda r: r[0]); return rows
def fam_job(args):
    fam, ms = args
    out = {}
    for thin in (False, True):
        evs = []
        for m in ms:
            try: evs += events(load(m["cid"]), m, thin)
            except FileNotFoundError: pass
        c = [e for e in evs if e["conf"]]
        r1 = collections.defaultdict(float); fills = collections.Counter(); half = collections.Counter()
        for e in evs:
            if e["r1"] is not None:
                r1[e["ev"]] += e["r1"]; half[e["part"]] += e["r1"]
                if e["r1f"]: fills[e["ev"]] += 1
        tot = sum(r1.values()); vals = list(r1.values()); rnd = random.Random(1); bs = []
        if vals:
            for _ in range(2000): bs.append(sum(rnd.choice(vals) for _ in vals))
            bs.sort()
        ci = [round(bs[100], 1), round(bs[1899], 1)] if bs else [0, 0]
        top = max((abs(v) for v in vals), default=0)
        s5 = sum(e["s5"] for e in c)
        crit = {"c1_stale5_ge25pw": s5 / W >= 25, "c2_both_halves_pos_ci_gt0": half["early"] > 0 and half["late"] > 0 and ci[0] > 0,
                "c3_top_le30_ge10clusters": tot > 0 and top / tot <= 0.30 and len(fills) >= 10}
        out["thin" if thin else "protocol"] = {"events": len(evs), "confirmed": len(c), "stale5_pw": round(s5 / W, 1),
            "left5_pw": round(sum(e["left5"] for e in c) / W, 1), "UB5_pw": round(sum(e["ub"] for e in c) / W, 2),
            "R1rt5_pw": round(tot / W, 2), "R1rt5_early_late": [round(half["early"], 1), round(half["late"], 1)],
            "R1rt5_ci90_total": ci, "R1_clusters_with_fills": len(fills), "passes": all(crit.values()), "crit": crit}
    return fam, out
def main():
    sample = json.load(open(SAMPLE)); uni = json.load(open(UNI))["families"]
    by = collections.defaultdict(list)
    for m in sample: by[m["fam"]].append(m)
    jobs = sorted(by.items(), key=lambda kv: -len(kv[1]))
    res = {}
    with Pool(2) as p:
        for fam, out in p.imap_unordered(fam_job, jobs):
            ms = by[fam]; sv = sum(m.get("vol") or 0 for m in ms)
            out["markets"] = len(ms); out["early_markets"] = sum(m["part"] == "early" for m in ms)
            out["family_markets"] = uni[fam]["markets"]; out["family_volume"] = uni[fam]["volume"]; out["sample_volume"] = round(sv)
            out["vol_share"] = round(sv / uni[fam]["volume"], 4) if uni[fam]["volume"] else None
            res[fam] = out; print(fam, json.dumps(out), flush=True)
    json.dump(res, open(OUT, "w"), indent=1)
if __name__ == "__main__":
    main()
