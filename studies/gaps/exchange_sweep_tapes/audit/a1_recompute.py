"""Audit: independent recomputation from the ORIGINAL cached tapes (not the author's normalised copies).
Usage: python3 -I a1_recompute.py <data_dir> <status.jsonl> <out.json> fam1 [fam2 ...]
Own parser, own event finder (protocol.md text), own stale/UB/R1 code; imports nothing from the study."""
import gzip, json, sys, glob, statistics, collections, os
DATA, STATUS, OUT = sys.argv[1], sys.argv[2], sys.argv[3]
FAMS = sys.argv[4:]
W = 90 / 7.0

def listing():
    d = {}
    for p in sorted(glob.glob(os.path.join(DATA, "gaps_calibration_map/listing/*.jsonl.gz"))):
        for l in gzip.open(p, "rt"):
            r = json.loads(l); d[r["cid"]] = r
    return d

def read_src(path):
    op = gzip.open if path.endswith(".gz") else open
    txt = op(path, "rt").read().strip()
    try:
        obj = json.loads(txt)
    except Exception:
        obj = [json.loads(x) for x in txt.splitlines() if x.strip()]
    if isinstance(obj, dict):
        obj = obj.get("rows") or []
    return obj

def parse(obj, m):
    outs = [o.lower() for o in m["outcomes"]]
    rows = []
    for r in obj:
        if not isinstance(r, dict):
            return None
        o = str(r.get("o", r.get("outcome", ""))).lower()
        if o not in outs:
            return None
        side = r["side"] if r.get("side") in ("BUY", "SELL") else r["s"]
        z = r["z"] if "z" in r else (r["size"] if "size" in r else r["s"])
        rows.append((int(r["t"]), side == "BUY", outs.index(o), float(r["p"]), float(z), r.get("w") or ""))
    if rows and rows[0][0] > rows[-1][0]:
        rows.reverse()                  # newest-first file (API order) -> oldest first
    rows.sort(key=lambda x: x[0])       # stable
    return rows[-4000:]

def x0(r):  # implied price of outcome 0
    return r[3] if r[2] == 0 else 1 - r[3]

def buyq(r, side):  # equivalent buy price of outcome `side`
    if r[1] and r[2] == side: return r[3]
    if (not r[1]) and r[2] != side: return 1 - r[3]
    return None

FAMRATE = {"soccer": .05, "weather": .01, "esports": .05, "geopolitics": 0.0, "economics": .01}
def rate_of(m, fam):
    if m.get("feeRate") is not None: return float(m["feeRate"])
    for k, v in FAMRATE.items():
        if fam.startswith(k): return v
    return .05

def delay_of(fam):
    return 1 if fam.startswith(("soccer", "esports", "nfl", "tennis", "crypto-updown")) else 0

def resolved(m):
    try:
        op = [float(v) for v in m.get("op") or []]
    except Exception:
        return None
    return op[0] if sorted(op) == [0.0, 1.0] else None

def fill(rows, a, side, limit, value, budget, rate, share=0.5):
    spent = pnl = 0.0; n = 0
    for r in rows:
        if r[0] < a: continue
        if r[0] > a + 5: break
        q = buyq(r, side)
        if q is None or q > limit or q <= 0: continue
        take = min(r[4] * share, (budget - spent) / q)
        if take <= 0: break
        spent += take * q; pnl += take * (value - q - rate * q * (1 - q)); n += 1
        if spent >= budget - 1e-9: break
    return pnl, spent

def events(rows, m, fam, thin=False):
    ts = [r[0] for r in rows]; xs = [x0(r) for r in rows]; n = len(rows)
    res = resolved(m); rate = rate_of(m, fam); ld = delay_of(fam)
    out = []; i = 0; tfirst = ts[0] if ts else 0
    import bisect
    while i < n:
        t = ts[i]
        if not thin:
            if t - 300 < tfirst: i += 1; continue
            lo = bisect.bisect_left(ts, t - 300); hi = bisect.bisect_left(ts, t)
            pw = xs[lo:hi]
            if len(pw) < 5: i += 1; continue
        else:  # audit variant: last 3 prints within 1 h before t (thin books)
            hi = bisect.bisect_left(ts, t); lo = max(0, hi - 3)
            pw = xs[lo:hi]
            if len(pw) < 3 or t - ts[lo] > 3600: i += 1; continue
        if max(pw) - min(pw) > 0.04: i += 1; continue
        L = statistics.median(pw)
        if not (0.05 <= L <= 0.95) or abs(xs[i] - L) < 0.03: i += 1; continue
        s = 1 if xs[i] > L else -1
        jh = bisect.bisect_right(ts, t + 10)
        devs = [(xs[k] - L) * s for k in range(i, jh)]
        if max(devs) < 0.10: i += 1; continue
        t_jump = next(ts[k] for k in range(i, jh) if (xs[k] - L) * s >= 0.10)  # when the 10c print is seen
        t0 = t
        a = bisect.bisect_left(ts, t0 + 540); b = bisect.bisect_right(ts, t0 + 660)
        if b - a >= 3: P = statistics.median(xs[a:b])
        else:
            a2 = bisect.bisect_left(ts, t0 + 300); b2 = bisect.bisect_right(ts, t0 + 600)
            P = statistics.median(xs[max(a2, b2 - 3):b2]) if b2 > a2 else None
        conf = (s * (P - L) >= 0.10) if P is not None else (res is not None and res == (1.0 if s > 0 else 0.0))
        side = 0 if s > 0 else 1
        Vs = (P if s > 0 else 1 - P) if P is not None else ((res if s > 0 else 1 - res) if res is not None else None)
        e = {"cid": m["cid"], "event": m.get("event"), "t0": t0, "L": L, "conf": conf, "part": m["part"], "tj": t_jump - t0}
        if conf:
            V = Vs if P is not None else 1.0
            b6 = bisect.bisect_right(ts, t0 + 600); bk = collections.Counter(); left5 = 0.0
            hiq = None
            for k in range(bisect.bisect_left(ts, t0), b6):
                q = buyq(rows[k], side)
                xk = xs[k] if s > 0 else 1 - xs[k]
                if q is not None and q <= V - 0.02:
                    dt = ts[k] - t0
                    pr = rows[k][4] * (V - q - rate * q * (1 - q))
                    key = "0-5" if dt < 5 else "5+"
                    bk[key] += pr
                    # left behind: someone already printed the moved-to side >= q+0.02 at an earlier stamp
                    if dt >= 5 and hiq is not None and q <= hiq - 0.02: left5 += pr
                if ts[k] < ts[min(k + 1, n - 1)] or k == b6 - 1:
                    pass
                hiq = xk if hiq is None else max(hiq, xk)
            e["stale"] = dict(bk); e["left5"] = left5
            e["UB5"] = fill(rows, t0 + 5 + ld, side, V - 0.02, V, 50, rate)[0]
        if Vs is not None:
            kk = bisect.bisect_right(ts, t0 + 5)
            seg = [xs[k] if s > 0 else 1 - xs[k] for k in range(i, kk)]
            e["R1_5"] = fill(rows, t0 + 5 + ld, side, max(seg), Vs, 50, rate)[0]
            e["R1_5_rt"] = e["R1_5"] if t_jump - t0 <= 5 else 0.0   # real-time trigger: 10c seen by t0+5
        out.append(e)
        i = max(bisect.bisect_left(ts, t0 + 600), i + 1)
    return out

def main():
    lst = listing()
    st = [json.loads(l) for l in open(STATUS)]
    res = {}
    for fam in FAMS:
        recs = [r for r in st if r["fam"] == fam]
        agg = collections.Counter(); evs_all = []; nm = 0; nrows = 0; mism = 0; evset = set(); evs_thin = []
        for r in recs:
            m = dict(lst[r["cid"]]); m["cid"] = r["cid"]
            day = (m.get("closedTime") or m.get("endDate"))[:10]
            m["part"] = "early" if day < "2026-10-16" else "late"
            src = glob.glob(os.path.join(DATA, r["src"], r["cid"] + "*"))
            best = None
            for p in src:
                rows = parse(read_src(p), m)
                if rows and (best is None or len(rows) > len(best)): best = rows
            if not best: continue
            nm += 1; nrows += len(best); evset.add(m.get("event"))
            if len(best) != r["rows"]: mism += 1
            evs_all += events(best, m, fam)
            evs_thin += events(best, m, fam, thin=True)
        def summ(evs):
            c = [e for e in evs if e["conf"]]
            s5 = sum(e["stale"].get("5+", 0) for e in c); s05 = sum(e["stale"].get("0-5", 0) for e in c)
            byev = collections.Counter()
            for e in c: byev[e["event"]] += e["stale"].get("5+", 0)
            top = byev.most_common(3)
            r1 = collections.Counter(); r1rt = collections.Counter()
            for e in evs:
                if "R1_5" in e: r1[e["part"]] += e["R1_5"]; r1rt[e["part"]] += e["R1_5_rt"]
            return {"events": len(evs), "confirmed": len(c), "stale_0_5": round(s05), "stale_5plus": round(s5),
                    "stale_5plus_per_week": round(s5 / W, 1), "left_behind_5plus_per_week": round(sum(e["left5"] for e in c) / W, 1),
                    "top3_event_share_5plus": [(k, round(v / s5, 3)) for k, v in top] if s5 else [],
                    "UB5_50_per_week": round(sum(e["UB5"] for e in c) / W, 2),
                    "R1_5_50_per_week": round(sum(r1.values()) / W, 2), "R1_5_early_late": [round(r1["early"], 1), round(r1["late"], 1)],
                    "R1_5_realtime_trigger_per_week": round(sum(r1rt.values()) / W, 2),
                    "share_events_10c_after_5s": round(sum(1 for e in evs if e["tj"] > 5) / max(1, len(evs)), 3)}
        res[fam] = {"markets": nm, "distinct_events": len(evset), "rows": nrows, "row_count_mismatch_vs_author": mism,
                    "protocol": summ(evs_all), "thin_book_variant": summ(evs_thin)}
        print(fam, json.dumps(res[fam]), flush=True)
    json.dump(res, open(OUT, "w"), indent=1)

main()
