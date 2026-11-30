"""Step 3: repricing events, stale prints and small-taker simulations per market (definitions: protocol.md).
Usage: python3 -I s3_events.py <sample.json> <tapes_dir> <out.jsonl.gz>"""
import gzip, json, math, os, sys
import numpy as np

SAMPLE, TAPES, OUT = sys.argv[1], sys.argv[2], sys.argv[3]
PRE, PRE_N, PRE_RANGE, LMIN, LMAX = 300, 5, 0.04, 0.05, 0.95
START_DEV, JUMP, JUMP_WIN, GAP_AFTER = 0.03, 0.10, 10, 600
MARGIN = 0.02
BUCKETS = [0, 1, 2, 5, 10, 30, 120, 601]
DELAYS = [1, 2, 5, 10, 30]
BUDGETS = [20, 50]
FILL_WIN = 5

FAM_RATE = [("crypto-updown-5m-btc", 0.05), ("crypto-updown-15m-btc", 0.05), ("crypto-", 0.01), ("esports-", 0.05),
            ("finance-", 0.05), ("tech-ai", 0.05), ("elections", 0.05), ("politics", 0.01), ("economics", 0.01),
            ("culture-", 0.01), ("counters", 0.01), ("weather-", 0.01), ("mentions", 0.01), ("geopolitics", 0.0),
            ("other", 0.05)]
SPORTS = ("nfl-", "cfb-", "nba-", "cbb-", "wnba-", "mlb-", "nhl-", "soccer-", "tennis-", "mma-", "cricket-", "golf-",
          "f1-", "sports-")


def fee_rate(m):
    if m.get("feeRate") is not None:
        return float(m["feeRate"])
    f = m["fam"]
    if f.startswith(SPORTS):
        return 0.05
    for k, r in FAM_RATE:
        if f.startswith(k):
            return r
    return 0.05


def taker_delay(m):
    f = m["fam"]
    if f.startswith("nba-"):
        return 0
    if f.startswith(SPORTS) or f.startswith("esports-") or f.startswith("crypto-updown-") or f == "finance-updown-short":
        return 1
    return 0


def resolution(m):
    try:
        op = [float(x) for x in (m.get("op") or [])]
    except Exception:
        return None
    if len(op) == 2 and sorted(op) == [0.0, 1.0]:
        return op[0]  # payout of outcome 0
    return None


def bucket(dt):
    for i in range(len(BUCKETS) - 1):
        if BUCKETS[i] <= dt < BUCKETS[i + 1]:
            return i
    return None


def side_price(row, side):
    """Equivalent price of buying outcome `side` implied by this taker print, or None."""
    t, buy, oi, p, z, w = row
    if buy == 1 and oi == side:
        return p
    if buy == 0 and oi != side:
        return 1.0 - p
    return None


def sim(rows, ts, a, side, limit, value, budget, share, rate):
    lo = int(np.searchsorted(ts, a, "left"))
    hi = int(np.searchsorted(ts, a + FILL_WIN, "right"))
    spent = fee = pnl = sh = 0.0
    for k in range(lo, hi):
        q = side_price(rows[k], side)
        if q is None or q > limit or q <= 0:
            continue
        avail = rows[k][4] * (0.5 if share else 1.0)
        take = min(avail, (budget - spent) / q)
        if take <= 0:
            break
        f = rate * q * (1 - q) * take
        spent += take * q
        fee += f
        pnl += take * (value - q) - f
        sh += take
        if spent >= budget - 1e-9:
            break
    return round(pnl, 4), round(spent, 4), round(sh, 3)


def market_events(m, rows, truncated):
    if len(rows) < PRE_N + 2:
        return []
    ts = np.array([r[0] for r in rows], dtype=np.int64)
    xs = np.array([r[3] if r[2] == 0 else 1.0 - r[3] for r in rows])
    t_first = ts[0]
    res = resolution(m)
    rate = fee_rate(m)
    ld = taker_delay(m)
    out = []
    i = 0
    n = len(rows)
    while i < n:
        t = ts[i]
        if truncated and t - PRE < t_first:
            i += 1
            continue
        lo = int(np.searchsorted(ts, t - PRE, "left"))
        hi = int(np.searchsorted(ts, t, "left"))
        if hi - lo < PRE_N:
            i += 1
            continue
        pw = xs[lo:hi]
        if pw.max() - pw.min() > PRE_RANGE:
            i += 1
            continue
        L = float(np.median(pw))
        if not (LMIN <= L <= LMAX) or abs(xs[i] - L) < START_DEV:
            i += 1
            continue
        s = 1 if xs[i] > L else -1
        j_hi = int(np.searchsorted(ts, t + JUMP_WIN, "right"))
        dev = (xs[i:j_hi] - L) * s
        if dev.max() < JUMP:
            i += 1
            continue
        t0 = int(t)
        J = float(s * dev.max())
        # post level
        a = int(np.searchsorted(ts, t0 + 540, "left")); b = int(np.searchsorted(ts, t0 + 660, "right"))
        P10 = None
        if b - a >= 3:
            P10 = float(np.median(xs[a:b]))
        else:
            a2 = int(np.searchsorted(ts, t0 + 300, "left")); b2 = int(np.searchsorted(ts, t0 + 600, "right"))
            if b2 > a2:
                P10 = float(np.median(xs[max(a2, b2 - 3):b2]))
        if P10 is not None:
            conf = s * (P10 - L) >= JUMP
        else:
            conf = res is not None and ((s > 0 and res == 1.0) or (s < 0 and res == 0.0))
        right = 0 if s > 0 else 1
        V = None
        if conf:
            V = (P10 if s > 0 else 1 - P10) if P10 is not None else 1.0
        ev = {"cid": m["cid"], "fam": m["fam"], "part": m["part"], "rank": m["rank"], "event": m.get("event"),
              "slug": m["slug"], "t0": t0, "L": round(L, 4), "J": round(J, 4), "P10": None if P10 is None else round(P10, 4),
              "conf": bool(conf), "res": res, "rate": rate, "ld": ld}
        # stale prints
        if conf:
            k_hi = int(np.searchsorted(ts, t0 + 600, "right"))
            usd = [0.0] * 7; prof = [0.0] * 7; sp = []
            for k in range(i, k_hi):
                q = side_price(rows[k], right)
                if q is None or q > V - MARGIN:
                    continue
                dt = int(ts[k] - t0)
                bi = bucket(dt)
                z = rows[k][4]
                pr = z * (V - q - rate * q * (1 - q))
                usd[bi] += q * z; prof[bi] += pr
                sp.append([dt, rows[k][5][:10], round(pr, 3), round(q * z, 2)])
            ev["V"] = round(V, 4); ev["stale_usd"] = [round(x, 2) for x in usd]; ev["stale_prof"] = [round(x, 2) for x in prof]
            ev["sp"] = sp
        # value of the moved-to side for P&L
        if P10 is not None:
            Vs = P10 if s > 0 else 1 - P10
        elif res is not None:
            Vs = res if s > 0 else 1 - res
        else:
            Vs = None
        sims = {}
        if Vs is not None:
            for d in DELAYS:
                arr = t0 + d + ld
                kk = int(np.searchsorted(ts, t0 + d, "right"))
                seg = xs[i:kk]
                if len(seg) == 0:
                    continue
                ext = float(seg.max()) if s > 0 else float(1 - seg.min())
                last = float(seg[-1]) if s > 0 else float(1 - seg[-1])
                for B in BUDGETS:
                    for share in (1, 0):
                        if conf:
                            sims[f"UB|{d}|{B}|{share}"] = sim(rows, ts, arr, right, V - MARGIN, V, B, share, rate)
                        sims[f"R1|{d}|{B}|{share}"] = sim(rows, ts, arr, right, ext, Vs, B, share, rate)
                        sims[f"R2|{d}|{B}|{share}"] = sim(rows, ts, arr, right, last - MARGIN, Vs, B, share, rate)
        ev["sims"] = sims
        out.append(ev)
        nxt = int(np.searchsorted(ts, t0 + GAP_AFTER, "left"))
        i = max(nxt, i + 1)
    return out


def main():
    sample = {m["cid"]: m for m in json.load(open(SAMPLE))}
    status = {}
    for l in open(os.path.join(TAPES, "status.jsonl")):
        r = json.loads(l)
        if "rows" in r:
            status[r["cid"]] = r
    nev = 0
    with gzip.open(OUT + ".tmp", "wt") as f:
        for k, (cid, st) in enumerate(status.items()):
            m = sample.get(cid)
            if m is None:
                continue
            rows = json.load(gzip.open(os.path.join(TAPES, f"{cid}.jsonl.gz"), "rt"))
            # API gives newest first; s2 sorted by stamp (stable) -> within a stamp the order is newest first; restore
            rows.reverse()
            rows.sort(key=lambda r: r[0])
            evs = market_events(m, rows, st.get("truncated", False))
            for e in evs:
                f.write(json.dumps(e) + "\n")
            nev += len(evs)
            if k % 500 == 0:
                print(k, nev, flush=True)
    os.replace(OUT + ".tmp", OUT)
    print("done markets", len(status), "events", nev)


if __name__ == "__main__":
    main()
