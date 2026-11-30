"""Addendum 2 hand check: events recomputed with naive loops (own snapshot + price-change replay on prefiltered rows, own recorded-quote lookup,
tq by scanning every receive time of the asset's rows, own fill walk) from the extract pickle, printed step by step and compared with the rows of
add2_compute.py.
usage: python3 -I add2_hand.py <data_dir> <tag> <market_code> [<market_code> ...]
"""
import sys, pickle
import pandas as pd

D, tag = sys.argv[1], sys.argv[2]
mcs = [int(x) for x in sys.argv[3:]]
MK = pd.read_parquet(f"{D}/markets.parquet")
EV = pd.read_parquet(f"{D}/add1/events/{tag}.parquet")
h0_cur = int(pd.Timestamp(tag.replace("T", " ") + ":00", tz="UTC").value // 10**6)
import os, numpy as np
nxt_tag = (pd.Timestamp(tag.replace("T", " ") + ":00") + pd.Timedelta(hours=1)).strftime("%Y-%m-%dT%H")
prv_tag = (pd.Timestamp(tag.replace("T", " ") + ":00") - pd.Timedelta(hours=1)).strftime("%Y-%m-%dT%H")


def merge(a, b):
    a = dict(a)
    a["pc"] = np.concatenate([a["pc"], b["pc"]], axis=1); a["bba"] = np.concatenate([a["bba"], b["bba"]], axis=1)
    a["book"] = list(a["book"]) + list(b["book"]); a["res"] = list(a["res"]) + list(b["res"])
    return a


def context(need_prev):
    EC = pickle.load(open(f"{D}/add2/extract/{tag}/{tag}.cur.pkl", "rb"))
    if need_prev:
        base = pickle.load(open(f"{D}/add2/extract/{prv_tag}/{prv_tag}.cur.pkl", "rb"))
        EC = merge(base, EC)  # base = previous hour: its opening state, then the hour's rows
    _np = f"{D}/add2/extract/{tag}/{nxt_tag}.next.pkl"
    if not os.path.exists(_np):
        _np = f"{D}/add2/extract/{nxt_tag}/{nxt_tag}.cur.pkl"
    if os.path.exists(_np):
        EC = merge(EC, pickle.load(open(_np, "rb")))
    f = "prev" if need_prev else "noprev"
    return EC, pd.read_parquet(f"{D}/add2/rows/{tag}.{f}.orders.parquet"), pd.read_parquet(f"{D}/add2/rows/{tag}.{f}.events.parquet")


LEADS = (120000, 60000, 30000, 10000, 3000, 1000, 1)
for m in mcs:
    ev = EV[EV.m == m].iloc[0]; mr = MK.iloc[m]
    _dly = int(round(float(mr.delay_s) * 1000))
    need_prev = int(ev.t0_ms) - 120000 - 60000 - _dly < h0_cur
    EC, ROWS, EROWS = context(need_prev)
    h0 = int(pd.Timestamp((prv_tag if need_prev else tag).replace("T", " ") + ":00", tz="UTC").value // 10**6)
    PC = EC["pc"]; BB = EC["bba"]
    res_rows = {mm: (ts + lag, w) for ts, lag, mm, w in EC["res"]}
    print("context:", "previous hour full extract + hour + next rows" if need_prev else "hour + next rows", "(base hour start", h0, ")")
    er = EROWS[EROWS.m == m].iloc[0]
    t0 = int(ev.t0_ms); sgm = int(ev["dir"]); L = float(ev.L)
    rate = float(mr.fee_rate); dly = int(round(float(mr.delay_s) * 1000)); hold0 = float(mr.result0)
    print("=" * 100)
    print("market", m, mr.slug, "t0", t0, "dir", sgm, "L", L, "hold0", hold0, "rate", rate, "delay ms", dly, "resolved rows in hour:", m in res_rows)
    cands = {}
    for i in range(PC.shape[1]):
        a_ = int(PC[2][i])
        if a_ // 2 == m:
            cands[a_] = cands.get(a_, 0) + 1
    a = max([2 * m, 2 * m + 1], key=lambda x: (cands.get(x, 0), x == 2 * m))
    print(" stored asset", a, "price_change rows", cands)
    snaps_all = [b for b in EC["book"] if b[3] == a]
    ch_all = [(int(PC[0][i]), int(PC[1][i]), int(PC[6][i]), float(PC[3][i]), float(PC[4][i]), PC[5][i] > 0.5) for i in range(PC.shape[1]) if int(PC[2][i]) == a]
    ch_all.sort()
    bb_all = [(int(BB[0][i]) + int(BB[1][i]), int(BB[5][i]), float(BB[3][i]), float(BB[4][i])) for i in range(BB.shape[1]) if int(BB[2][i]) == a]

    def book_at(q):
        sn = [b for b in snaps_all if b[0] + b[1] <= q]
        if sn:
            s = max(sn, key=lambda b: (b[0], b[2])); bids, asks, sts = dict(s[4]), dict(s[5]), s[0]
        else:
            o = EC["open"][a]; bids, asks, sts = dict(o[0]), dict(o[1]), h0
        for ts, lag, ro, p, z, isbid in ch_all:
            if ts >= sts and ts + lag <= q:
                d = bids if isbid else asks
                if z > 0:
                    d[p] = z
                else:
                    d.pop(p, None)
        if a % 2 == 1:
            bids, asks = {round(1 - p, 4): z for p, z in asks.items()}, {round(1 - p, 4): z for p, z in bids.items()}
        return bids, asks

    def recorded(q):
        best = None
        for rt, ro, bb, bk in bb_all:
            if rt <= q and (best is None or (rt, ro) >= best[0]):
                best = ((rt, ro), bb, bk)
        if best is None:
            o = EC["open"][a]; return o[2], o[3]
        return (best[1], best[2]) if a % 2 == 0 else (1 - best[2], 1 - best[1])

    def ask_side(q, sg):
        b, s = book_at(q)
        lv = sorted(s) if sg > 0 else sorted(round(1 - p, 4) for p in b)
        return lv[0] if lv else None

    # tq by scanning every receive time (both sides, snapshots) in (t0 - 120 s, t0 - 1 ms]
    times = sorted(set([t0 - 120000] + [ts + lag for ts, lag, ro, p, z, ib in ch_all if t0 - 120000 < ts + lag <= t0 - 1] +
                       [b[0] + b[1] for b in snaps_all if t0 - 120000 < b[0] + b[1] <= t0 - 1]))
    A = [ask_side(t, sgm) for t in times]
    a0 = A[0]
    print(" tq scan: %d distinct receive times; ask of the bought side at t0-120 s: %s; at t0-1 ms: %s" % (len(times), a0, A[-1]))
    k = len(times)
    def okc(x):
        return x is None or (a0 is not None and x >= a0 + 0.02 - 1e-9)
    while k > 0 and okc(A[k - 1]):
        k -= 1
    tq = t0 if k == len(times) else times[k]
    print(" tq = t0 - %d ms (rows: t0 - tq = %d ms, ask0 %s, ask_before %s)  -> %s" % (t0 - tq, er.t0_minus_tq_ms, er.ask0, er.ask_before_t0, "SAME" if (t0 - tq) == er.t0_minus_tq_ms else "DIFFERENT"))
    path = [(t0 - t, A[i]) for i, t in enumerate(times) if i == 0 or A[i] != A[i - 1]]
    print(" ask path (ms before t0, ask), changes only, last 12:", path[-12:])
    # real move
    qb, qk = recorded(t0 + 600000); mid = (qb + qk) / 2
    mid_ok = qb > 0 and qk < 1 and qk > qb and qk - qb <= 0.10 + 1e-9  # two-sided with spread <= 0.10, as in addendum 1; else the event counts as not real
    real = mid_ok and ((mid >= L + 0.10 - 1e-9) if sgm > 0 else (mid <= L - 0.10 + 1e-9))
    print(" recorded outcome-0 quotes at t0+600 s", qb, qk, "mid", mid, "real", real, "(rows:", er.real_move, ")")
    xb, xa = book_at(t0 + 600000 + dly)

    def sell_all(sg, sh):
        lv = sorted(xb.items(), reverse=True) if sg > 0 else sorted([(round(1 - p, 4), z) for p, z in xa.items()], reverse=True)
        left, pro, fee = sh, 0.0, 0.0
        for x, z in lv:
            if left <= 1e-9:
                break
            y = min(z, left); left -= y; pro += y * x; fee += y * rate * x * (1 - x)
        return pro, fee, left
    nsame = ndiff = 0
    for buyer in ("E0", "E1", "E2"):
        for X in LEADS:
            q = t0 - X
            bids, asks = book_at(q); rb, rk = recorded(q)
            sg = sgm if buyer != "E2" else (1 if hold0 >= 0.5 else -1)
            if buyer == "E1" and not real:
                print(f" {buyer} lead {X} ms: no order (move not real)"); continue
            lv = sorted(asks.items()) if sg > 0 else sorted((round(1 - p, 4), z) for p, z in bids.items())
            ba = lv[0][0] if lv else float('nan')
            print(f" {buyer} lead {X} ms: matched at t0-{X} ms (sent at t0-{X + dly}); replayed outcome-0 bid {max(bids) if bids else None} ask {min(asks) if asks else None} vs recorded {rb} {rk}; side {'outcome0' if sg > 0 else 'outcome1'}; best ask {ba}")
            for cap in (0.02, 0.10):
                for B in (50, 500, 5000):
                    lim = (ba if lv else 0.0) + cap + 1e-9
                    if buyer == "E2":
                        lim = min(lim, 0.97 + 1e-9)
                    budget = float(B); sh = cost = fee = 0.0; fills = []
                    for p, z in lv:
                        if p > lim or budget <= 1e-9:
                            break
                        x = min(z, budget / p); budget -= x * p; sh += x; cost += x * p; fee += x * rate * p * (1 - p); fills.append((p, round(x, 3)))
                    hs = hold0 if sg > 0 else 1 - hold0
                    pro, xf, un = sell_all(sg, sh)
                    vexit = pro + un * hs - xf
                    r = ROWS[(ROWS.m == m) & (ROWS.buyer == buyer) & (ROWS.lead_ms == X) & (ROWS["size"] == B) & (ROWS.cap == cap)].iloc[0]
                    res_exit = vexit - cost - fee if sh > 0 else 0.0; res_hold = sh * hs - cost - fee if sh > 0 else 0.0
                    ok = abs(r.filled - cost) < 1e-6 and abs(r.shares - sh) < 1e-6 and abs(r.res_exit - res_exit) < 1e-6 and abs(r.res_hold - res_hold) < 1e-6
                    nsame += ok; ndiff += (not ok)
                    if cap == 0.02 or B == 5000 or not ok:
                        print(f"   cap +{cap} B={B}: fills {fills[:6]}{'...' if len(fills) > 6 else ''} shares {sh:.3f} cost {cost:.4f} fee {fee:.4f}; exit sold {pro:.4f} fee {xf:.4f} unabs {un:.2f}; result exit {res_exit:.4f} hold {res_hold:.4f} | rows: filled {r.filled:.4f} exit {r.res_exit:.4f} hold {r.res_hold:.4f} -> {'SAME' if ok else 'DIFFERENT'}")
    print(f" compared order lines for market {m}: SAME {nsame}, DIFFERENT {ndiff}")
