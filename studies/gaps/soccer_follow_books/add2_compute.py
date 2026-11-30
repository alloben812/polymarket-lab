"""Addendum 2: buyers E0 / E1 / E2 who act BEFORE the first print t0 of a jump, and the market's own first reaction tq.
usage: python3 -I add2_compute.py <events.parquet> <markets.parquet> <filter noprev|prev> <out_prefix> <base.pkl> [more.pkl ...]
<events.parquet> = D == 5 rows of the main run's event table of one hour (add1/events/<tag>.parquet). The first pkl is the base (its opening state
and hour start are used by the replay); the others only add rows. filter noprev: events with t0 - 120 s - 60 s - matching delay >= hour start (base = the
hour's own extract); filter prev: the other events (base = previous hour's full extract, then the hour, then the next-hour rows).
Book replay (Book, buy, sell, canon) is the code of add1_compute.py / compute.py unchanged. Receive clock everywhere (timestamp + recv_lag_ms).
New: leads X in {120, 60, 30, 10, 3, 1, 0.001} s, matched moment q = t0 - X, sent moment q - matching delay; caps best ask + 0.02 and + 0.10;
tq (market's first reaction); buyers E0 / E1 / E2.
"""
import sys, json, pickle
import numpy as np
import pandas as pd

ev_p, mk_p, FILT, out_prefix = sys.argv[1:5]
pk = sys.argv[5:]
LEADS = (120000, 60000, 30000, 10000, 3000, 1000, 1)  # ms before t0
BS = (50, 500, 5000)
CAPS = (0.02, 0.10)
BUY = ("E0", "E1", "E2")
H = 3600000
BLOCK = 600000
S2CAP = 0.97
REAL = 0.10
EPS = 1e-9
TQ_WIN = 120000
TQ_STEP = 0.02


def load(p):
    with open(p, "rb") as fh:
        return pickle.load(fh)


EXS = [load(p) for p in pk]
EC0 = EXS[0]
h0 = int(pd.Timestamp(EC0["tag"].replace("T", " ") + ":00", tz="UTC").value // 10**6)
MK = pd.read_parquet(mk_p)
EVT = pd.read_parquet(ev_p)
EVT = EVT[EVT.D == 5].copy()
# event filter by need of the previous hour
need = []
for _, e in EVT.iterrows():
    mr = MK.iloc[int(e.m)]
    dly_ = int(round(float(mr.delay_s) * 1000))
    hh = int(pd.Timestamp(e.tag.replace("T", " ") + ":00", tz="UTC").value // 10**6)
    need.append(int(e.t0_ms) - TQ_WIN - 60000 - dly_ < hh)
need = np.array(need, bool)
EVT = EVT[need] if FILT == "prev" else EVT[~need]
if len(EVT) == 0:
    json.dump({"rows": 0, "events": 0, "filter": FILT}, open(out_prefix + ".json", "w"))
    sys.exit(0)


def cat(key, exs, rows):
    parts = [e[key] for e in exs if e[key].shape[1]]
    return np.concatenate(parts, axis=1) if parts else np.zeros((rows, 0))


LT = cat("ltp", EXS, 7)
PCH = cat("pc", EXS, 7)
BBA = cat("bba", EXS, 6)
ALLRT = cat("allrt", EXS, 2)
BOOK = [b for e in EXS for b in e["book"]]
RES = {}
for e in EXS:
    for ts, lag, m, w in e["res"]:
        RES[m] = (ts + lag, w)
OPEN = EC0["open"]
has_next = len(EXS) > 1

if ALLRT.shape[1]:
    o2 = np.lexsort((ALLRT[1], ALLRT[0]))
    am = ALLRT[0][o2].astype(np.int64); art = ALLRT[1][o2].astype(np.int64)
else:
    am = np.zeros(0, np.int64); art = np.zeros(0, np.int64)

cnt = {}
u, c = np.unique(PCH[2].astype(np.int64), return_counts=True)
for a_, c_ in zip(u, c):
    cnt[a_] = cnt.get(a_, 0) + c_ * 1_000_000
for b in BOOK:
    cnt[b[3]] = cnt.get(b[3], 0) + 1000
u, c = np.unique(BBA[2].astype(np.int64), return_counts=True)
for a_, c_ in zip(u, c):
    cnt[a_] = cnt.get(a_, 0) + c_


def canon(m):
    a0, a1 = 2 * m, 2 * m + 1
    return a1 if cnt.get(a1, 0) > cnt.get(a0, 0) else a0


class Book:
    """copied from add1_compute.py (receive-clock replay of the stored asset)"""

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


def getbook(a):
    if a not in BOOKS:
        BOOKS[a] = Book(a)
    return BOOKS[a]


def book0(m, q):
    key = (m, q)
    if key in BCACHE:
        return BCACHE[key]
    a = canon(m)
    b, s = getbook(a).at(q)
    if a % 2 == 1:
        b, s = {round(1 - p, 4): z for p, z in s.items()}, {round(1 - p, 4): z for p, z in b.items()}
    BCACHE[key] = (b, s)
    return b, s


def rec0(m, q):
    a = canon(m)
    bb, bk = getbook(a).recorded(q)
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


def best_ask_side(m, q, sg):
    b, s = book0(m, q)
    lv = side_levels(b, s, sg)
    return lv[0][0] if lv else None


def reaction(m, t0, sg):
    """tq: earliest moment in [t0 - 120 s, t0) from which the best ask of the side of the move stays >= its value at t0 - 120 s + 0.02 up to
    t0 - 1 ms (state received before the first print), or the ask side is empty up to then; none -> t0. Returns (tq, a0, a_end, n_times)."""
    lo = t0 - TQ_WIN; hi = t0 - 1
    a = canon(m); bk = getbook(a)
    relevant_b = ((a % 2 == 0) == (sg < 0))  # price-change side flag (True = bids of the stored asset) that moves the bought side's asks
    ts_ = set()
    msk = (bk.c_rt > lo) & (bk.c_rt <= hi) & (bk.c_b == relevant_b)
    ts_.update(int(x) for x in bk.c_rt[msk])
    msk2 = (bk.s_rt > lo) & (bk.s_rt <= hi)
    ts_.update(int(x) for x in bk.s_rt[msk2])
    times = [lo] + sorted(ts_)
    A = []
    for tm in times:
        x = best_ask_side(m, tm, sg)
        A.append(np.inf if x is None else x)
    a0 = A[0]
    a0_none = not np.isfinite(a0)

    def ok(x):
        return (not np.isfinite(x)) or ((not a0_none) and x >= a0 + TQ_STEP - EPS)

    k = len(times)
    while k > 0 and ok(A[k - 1]):
        k -= 1
    tq = t0 if k == len(times) else times[k]
    return tq, (None if a0_none else a0), (None if not np.isfinite(A[-1]) else A[-1]), len(times)


rows = []
erows = []
chk = {"n": 0, "full": 0}
cnts = {"events": 0, "dropped_not_alive": 0, "no_order_resolved": 0, "mid_missing": 0, "exit_missing_window": 0, "no_payer": 0, "placed": 0}
for _, ev in EVT.iterrows():
    m = int(ev.m); t0 = int(ev.t0_ms); sgm = int(ev["dir"]); L = float(ev.L)
    mr = MK.iloc[m]
    rate = float(mr.fee_rate); dly = int(round(float(mr.delay_s) * 1000))
    cnts["events"] += 1
    res_t, res_w = RES.get(m, (None, None))
    hold0 = float(mr.result0) if not pd.isna(mr.result0) else np.nan
    res0 = (1.0 if res_w == 2 * m else 0.0) if (res_w is not None and res_w >= 0) else hold0
    if res_t is not None and res_t <= t0 + BLOCK:
        mid0 = res0; mid_src = "result"
        real = (not np.isnan(res0)) and ((res0 >= 0.5) if sgm > 0 else (res0 < 0.5))
    else:
        qb, qk = rec0(m, t0 + BLOCK)
        ok_ = qb > 0 and qk < 1 and qk > qb and qk - qb <= 0.10 + EPS
        mid0 = (qb + qk) / 2 if ok_ else np.nan; mid_src = "mid" if ok_ else "none"
        if not ok_:
            cnts["mid_missing"] += 1
            real = False
        else:
            real = (mid0 >= L + REAL - EPS) if sgm > 0 else (mid0 <= L - REAL + EPS)
    qx = t0 + BLOCK + dly
    xres = res_t is not None and res_t <= qx
    if xres:
        xb = xa = None
    else:
        xb, xa = book0(m, qx)
        if not has_next and qx >= h0 + H:
            cnts["exit_missing_window"] += 1
    payer = (1 if hold0 >= 0.5 else -1) if not np.isnan(hold0) else 0
    s0 = np.searchsorted(am, m, "left"); s1 = np.searchsorted(am, m, "right")
    seg = art[s0:s1]
    # market's first reaction
    tq, a0, a_end, ntimes = reaction(m, t0, sgm)
    erows.append({"tag": ev.tag, "m": m, "event": mr.event, "t0_ms": t0, "tq_ms": tq, "t0_minus_tq_ms": t0 - tq, "ask0": a0, "ask_before_t0": a_end,
                  "dir": sgm, "L": L, "real_move": bool(real), "mid600": mid0, "mid_src": mid_src, "delay_ms": dly, "n_times": ntimes,
                  "alive120": bool(((seg >= t0 - TQ_WIN - 60000) & (seg <= t0 - TQ_WIN)).any())})
    for X in LEADS:
        q = t0 - X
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
            sg = payer if buyer == "E2" else sgm
            cond = True; reason = "placed"
            if resolved:
                cond = False; reason = "resolved_before_order"
            elif not alive:
                cond = False; reason = "not_alive"
            elif buyer == "E1" and not real:
                cond = False; reason = "no_signal_not_real"
            elif buyer == "E2" and payer == 0:
                cond = False; reason = "no_result"; cnts["no_payer"] += 1
            if cond:
                lv_all = side_levels(fb, fa, sg)
                best_ask = lv_all[0][0] if lv_all else np.nan
            else:
                lv_all = []; best_ask = np.nan
            holdside = (hold0 if sg > 0 else 1 - hold0) if not np.isnan(hold0) else np.nan
            Ls = L if sg > 0 else 1 - L
            for cap in CAPS:
                for B in BS:
                    r = {"tag": ev.tag, "m": m, "event": mr.event, "buyer": buyer, "lead_ms": X, "size": B, "cap": cap, "dir": sgm, "L": L, "L_side": Ls,
                         "real_move": bool(real), "mid600": mid0, "mid_src": mid_src, "t0_ms": t0, "q_ms": q, "sent_ms": q - dly, "rate": rate, "side": sg,
                         "placed": bool(cond), "reason": reason, "chk_ok": okchk, "best_ask": best_ask, "hold0": hold0,
                         "res_known_ms": res_t if res_t is not None else np.nan, "exit_resolved": bool(xres), "t0_minus_tq_ms": t0 - tq}
                    sent = float(B) if cond else 0.0
                    sh = cost = fee = 0.0
                    if cond and lv_all:
                        lim = best_ask + cap + EPS
                        if buyer == "E2":
                            lim = min(lim, S2CAP + EPS)
                        sh, cost, fee = buy([(p, z) for p, z in lv_all if p <= lim], float(B), rate)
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
                        vexit = vhold = 0.0; xfee = 0.0; un = 0.0
                    r.update({"sent": sent, "filled": cost, "shares": sh, "mean_price": (cost / sh if sh > 0 else np.nan), "fee": fee,
                              "xfee": xfee, "unabsorbed": un, "exit_value": vexit, "hold_value": vhold,
                              "res_exit": (vexit - cost - fee) if sh > 0 else 0.0, "res_hold": (vhold - cost - fee) if sh > 0 else 0.0})
                    if cond:
                        cnts["placed"] += 1
                    rows.append(r)
pd.DataFrame(rows).to_parquet(out_prefix + ".orders.parquet", index=False)
pd.DataFrame(erows).to_parquet(out_prefix + ".events.parquet", index=False)
json.dump({"rows": len(rows), "events": len(erows), "filter": FILT, "chk": chk, "cnts": cnts, "base": EC0["tag"]}, open(out_prefix + ".json", "w"))
print(out_prefix, "events", len(erows), "rows", len(rows), "chk", chk, "cnts", cnts, flush=True)
