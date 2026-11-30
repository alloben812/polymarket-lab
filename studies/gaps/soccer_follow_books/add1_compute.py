"""Addendum 1: buyers B0 / S1 / S2 by signal delay and order size, on the events of the main protocol found at D = 5 s.
usage: python3 -I add1_compute.py <cur.pkl> <prev.pkl|-> <next.pkl|-> <markets.parquet> <events.parquet> <out_parquet> <out_json>
<events.parquet> = the D == 5 rows of the main run's event table of this hour (m, t0_ms, dir, L, rate, delay_ms, hold0, event).
The book replay (Book, buy, sell, levels, canon) is the code of compute.py copied unchanged; what is new: the order walks the asks of
the bought side from the best ask up to best ask + 0.02 (S2 also not above 0.97), sizes 50 / 500 / 5000, order moments
t0 + delay + matching delay, the S1 condition and the S2 side. Receive clock everywhere.
"""
import sys, json, pickle
import numpy as np
import pandas as pd

cur_p, prev_p, next_p, mk_p, ev_p, out_pq, out_js = sys.argv[1:8]
SIG = (5, 15, 30, 60, 120)
BS = (50, 500, 5000)
BUY = ("B0", "S1", "S2")
H = 3600000
BLOCK = 600000
SLIP = 0.02
S2CAP = 0.97
REAL = 0.10
EPS = 1e-9


def load(p):
    if p == "-":
        return None
    with open(p, "rb") as fh:
        return pickle.load(fh)


EC, EP, EN = load(cur_p), load(prev_p), load(next_p)
tag = EC["tag"]
h0 = int(pd.Timestamp(tag.replace("T", " ") + ":00", tz="UTC").value // 10**6)
MK = pd.read_parquet(mk_p)
EVT = pd.read_parquet(ev_p)
EVT = EVT[EVT.D == 5].copy()
EXS = [e for e in (EP, EC, EN) if e is not None]


def cat(key, exs, rows):
    parts = [e[key] for e in exs if e[key].shape[1]]
    return np.concatenate(parts, axis=1) if parts else np.zeros((rows, 0))


LT = cat("ltp", EXS, 7)
PCH = cat("pc", [EC] + ([EN] if EN else []), 7)
BBA = cat("bba", [EC] + ([EN] if EN else []), 6)
ALLRT = cat("allrt", EXS, 2)
BOOK = [b for e in ([EC] + ([EN] if EN else [])) for b in e["book"]]
RES = {}
for e in EXS:
    for ts, lag, m, w in e["res"]:
        RES[m] = (ts + lag, w)
OPEN = EC["open"]

if ALLRT.shape[1]:
    o2 = np.lexsort((ALLRT[1], ALLRT[0]))
    am = ALLRT[0][o2].astype(np.int64); art = ALLRT[1][o2].astype(np.int64)
else:
    am = np.zeros(0, np.int64); art = np.zeros(0, np.int64)

cnt = {}
for arr, w in ((PCH[2], 1_000_000), ):
    u, c = np.unique(arr.astype(np.int64), return_counts=True)
    for a_, c_ in zip(u, c):
        cnt[a_] = cnt.get(a_, 0) + c_ * w
for b in BOOK:
    cnt[b[3]] = cnt.get(b[3], 0) + 1000
u, c = np.unique(BBA[2].astype(np.int64), return_counts=True)
for a_, c_ in zip(u, c):
    cnt[a_] = cnt.get(a_, 0) + c_


def canon(m):
    a0, a1 = 2 * m, 2 * m + 1
    return a1 if cnt.get(a1, 0) > cnt.get(a0, 0) else a0


class Book:
    """copied from compute.py (receive-clock replay of the stored asset)"""

    def __init__(self, a):
        self.a = a
        o = OPEN.get(a)
        self.open = (dict(o[0]), dict(o[1])) if o else ({}, {})
        self.ob = (o[2], o[3]) if o else (0.0, 1.0)
        bs = sorted([b for b in BOOK if b[3] == a], key=lambda b: (b[0], b[2]))
        self.s_ts = np.array([b[0] for b in bs], np.int64); self.s_rt = np.array([b[0] + b[1] for b in bs], np.int64)
        self.s_b = [b[4] for b in bs]; self.s_a = [b[5] for b in bs]
        m = PCH[2].astype(np.int64) == a
        c = PCH[:, m]
        if c.shape[1]:
            oo = np.lexsort((c[6], c[0])); c = c[:, oo]
        self.c_ts = c[0].astype(np.int64); self.c_rt = (c[0] + c[1]).astype(np.int64)
        self.c_p = c[3]; self.c_z = c[4]; self.c_b = c[5] > 0.5
        self.c_sufmin = np.minimum.accumulate(self.c_rt[::-1])[::-1] if len(self.c_rt) else self.c_rt
        mb = BBA[2].astype(np.int64) == a
        r = BBA[:, mb]
        oo = np.lexsort((r[5], r[0])) if r.shape[1] else np.zeros(0, int)
        r = r[:, oo]
        rrt = (r[0] + r[1]).astype(np.int64)
        oo = np.argsort(rrt, kind="stable")
        self.r_rt = np.r_[h0, rrt[oo]]; self.r_bb = np.r_[self.ob[0], r[3][oo]]; self.r_bk = np.r_[self.ob[1], r[4][oo]]

    def at(self, q):
        el = np.nonzero(self.s_rt <= q)[0]
        if len(el):
            i = el[-1]
            sts = self.s_ts[i]; bids = dict(self.s_b[i]); asks = dict(self.s_a[i])
        else:
            sts = h0; bids, asks = dict(self.open[0]), dict(self.open[1])
        lo = int(np.searchsorted(self.c_ts, sts, side="left"))
        hi = int(np.searchsorted(self.c_sufmin, q, side="right")) if len(self.c_rt) else 0
        if hi > lo:
            idx = np.arange(lo, hi)[self.c_rt[lo:hi] <= q]
            for p, z, b in zip(self.c_p[idx], self.c_z[idx], self.c_b[idx]):
                d = bids if b else asks
                if z > 0:
                    d[p] = z
                else:
                    d.pop(p, None)
        return bids, asks

    def recorded(self, q):
        k = np.searchsorted(self.r_rt, q, side="right") - 1
        return float(self.r_bb[k]), float(self.r_bk[k])


BOOKS = {}
BCACHE = {}


def book0(m, q):
    key = (m, q)
    if key in BCACHE:
        return BCACHE[key]
    a = canon(m)
    if a not in BOOKS:
        BOOKS[a] = Book(a)
    b, s = BOOKS[a].at(q)
    if a % 2 == 1:
        b, s = {round(1 - p, 4): z for p, z in s.items()}, {round(1 - p, 4): z for p, z in b.items()}
    BCACHE[key] = (b, s)
    return b, s


def rec0(m, q):
    a = canon(m)
    if a not in BOOKS:
        BOOKS[a] = Book(a)
    bb, bk = BOOKS[a].recorded(q)
    if a % 2 == 1:
        bb, bk = 1 - bk, 1 - bb
    return bb, bk


def buy(levels_, budget, rate):
    sh = cost = fee = 0.0
    for c_, z in levels_:
        if budget <= 1e-9:
            break
        x = min(z, budget / max(c_, 1e-6)); budget -= x * c_; sh += x; cost += x * c_; fee += x * rate * c_ * (1 - c_)
    return sh, cost, fee


def side_levels(bids, asks, sg):
    """all levels of the bought side, bought-side price ascending: (price, size). sg +1: outcome 0 asks; -1: 1 - outcome 0 bids"""
    if sg > 0:
        return sorted(asks.items())
    return sorted((round(1 - p, 4), z) for p, z in bids.items())


def sell(bids, asks, long0, shares, rate):
    lv = sorted(bids.items(), reverse=True) if long0 else sorted([(round(1 - p, 4), z) for p, z in asks.items()], reverse=True)
    left = shares; pro = fee = 0.0
    for x, z in lv:
        if left <= 1e-9:
            break
        y = min(z, left); left -= y; pro += y * x; fee += y * rate * x * (1 - x)
    return pro, fee, left


rows = []
chk = {"n": 0, "full": 0}
cnts = {"events": 0, "orders_considered": 0, "no_order_resolved": 0, "dropped_not_alive": 0, "mid_missing": 0, "exit_missing_window": 0,
        "no_payer": 0}
for _, ev in EVT.iterrows():
    m = int(ev.m); t0 = int(ev.t0_ms); sgm = int(ev["dir"]); L = float(ev.L)
    mr = MK.iloc[m]
    rate = float(mr.fee_rate); dly = int(round(float(mr.delay_s) * 1000))
    cnts["events"] += 1
    res_t, res_w = RES.get(m, (None, None))
    hold0 = float(mr.result0) if not pd.isna(mr.result0) else np.nan
    res0 = (1.0 if res_w == 2 * m else 0.0) if (res_w is not None and res_w >= 0) else hold0
    # S1 condition: mid 600 s after t0 beyond L by 0.10 in the direction of the move, or resolved in that direction by then
    if res_t is not None and res_t <= t0 + BLOCK:
        mid0 = res0; mid_src = "result"
        real = (not np.isnan(res0)) and ((res0 >= 0.5) if sgm > 0 else (res0 < 0.5))
    else:
        qb, qk = rec0(m, t0 + BLOCK)
        ok = qb > 0 and qk < 1 and qk > qb and qk - qb <= 0.10 + EPS
        mid0 = (qb + qk) / 2 if ok else np.nan; mid_src = "mid" if ok else "none"
        if not ok:
            cnts["mid_missing"] += 1
            real = False
        else:
            real = (mid0 >= L + REAL - EPS) if sgm > 0 else (mid0 <= L - REAL + EPS)
    # exit book at t0 + 600 s + matching delay
    qx = t0 + BLOCK + dly
    xres = res_t is not None and res_t <= qx
    if xres:
        xb = xa = None
    else:
        xb, xa = book0(m, qx)
        if qx >= h0 + H and EN is None:
            cnts["exit_missing_window"] += 1
    payer = (1 if hold0 >= 0.5 else -1) if not np.isnan(hold0) else 0
    s0 = np.searchsorted(am, m, "left"); s1 = np.searchsorted(am, m, "right")
    seg = art[s0:s1]
    for dsig in SIG:
        q = t0 + dsig * 1000 + dly
        resolved = res_t is not None and res_t <= q
        alive = bool(((seg >= q - 60000) & (seg <= q)).any())
        if resolved:
            cnts["no_order_resolved"] += 1
        if not alive:
            cnts["dropped_not_alive"] += 1
        fb = fa = None
        okchk = None
        if not resolved and alive:
            fb, fa = book0(m, q)
            rb, rk = rec0(m, q)
            rbb = max(fb) if fb else 0.0; rba = min(fa) if fa else 1.0
            okchk = bool(abs(rbb - rb) < 1e-6 and abs(rba - rk) < 1e-6)
            chk["n"] += 1; chk["full"] += int(okchk)
        for buyer in BUY:
            if buyer == "S2":
                sg = payer
            else:
                sg = sgm
            cond = True
            reason = "placed"
            if resolved:
                cond = False; reason = "resolved_before_order"
            elif not alive:
                cond = False; reason = "not_alive"
            elif buyer == "S1" and not real:
                cond = False; reason = "no_signal_not_real"
            elif buyer == "S2" and payer == 0:
                cond = False; reason = "no_result"; cnts["no_payer"] += 1
            if cond:
                lv_all = side_levels(fb, fa, sg)
                best_ask = lv_all[0][0] if lv_all else np.nan
            else:
                lv_all = []; best_ask = np.nan
            for B in BS:
                r = {"tag": tag, "m": m, "event": mr.event, "buyer": buyer, "delay": dsig, "size": B, "dir": sgm, "L": L,
                     "real_move": bool(real), "mid600": mid0, "mid_src": mid_src, "t0_ms": t0, "q_ms": q, "rate": rate, "side": sg,
                     "placed": bool(cond), "reason": reason, "chk_ok": okchk, "best_ask": best_ask, "hold0": hold0,
                     "res_known_ms": res_t if res_t is not None else np.nan, "exit_resolved": bool(xres)}
                sent = float(B) if cond else 0.0
                sh = cost = fee = 0.0
                if cond and lv_all:
                    lim = best_ask + SLIP + EPS
                    if buyer == "S2":
                        lim = min(lim, S2CAP + EPS)
                    sh, cost, fee = buy([(p, z) for p, z in lv_all if p <= lim], float(B), rate)
                holdside = (hold0 if sg > 0 else 1 - hold0) if not np.isnan(hold0) else np.nan
                if sh > 0:
                    if xres:
                        resside = (res0 if sg > 0 else 1 - res0)
                        vx = sh * (resside if not np.isnan(resside) else holdside); xfee = 0.0; un = 0.0
                    else:
                        pro, xfee, un = sell(xb, xa, sg > 0, sh, rate)
                        vx = pro + un * holdside
                    vexit = vx - xfee
                    vhold = sh * holdside
                else:
                    vexit = vhold = 0.0
                    xfee = 0.0; un = 0.0
                r.update({"sent": sent, "filled": cost, "shares": sh, "mean_price": (cost / sh if sh > 0 else np.nan), "fee": fee,
                          "xfee": xfee, "unabsorbed": un, "exit_value": vexit, "hold_value": vhold,
                          "res_exit": (vexit - cost - fee) if sh > 0 else 0.0, "res_hold": (vhold - cost - fee) if sh > 0 else 0.0})
                if cond:
                    cnts["orders_considered"] += 1
                rows.append(r)
df = pd.DataFrame(rows)
df.to_parquet(out_pq, index=False)
json.dump({"tag": tag, "rows": int(len(df)), "chk": chk, "cnts": cnts, "has_prev": EP is not None, "has_next": EN is not None}, open(out_js, "w"))
print(tag, "rows", len(df), "chk", chk, "cnts", cnts, flush=True)
