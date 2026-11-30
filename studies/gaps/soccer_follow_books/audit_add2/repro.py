"""Audit of addendum 2: independent recompute of tq and E0/E1/E2 orders for one hour. Own book rebuild.
usage: python3 -I repro.py <tag> <out_prefix>
Book of the stored token: all rows (snapshots + price changes) RECEIVED by q, applied in venue-timestamp order
(last received snapshot by venue ts, then price changes with venue ts >= its ts). Token not stored = mirror (1 - p, bids<->asks).
"""
import sys, os, glob, pickle, json
import numpy as np, pandas as pd

D = "/home/user/polymarket-lab/data/soccer_follow_books"
TAG, OUT = sys.argv[1:3]
LEADS = (30000, 3000, 1)
SIZES = (50, 5000)
CAPS = (0.02, 0.10)
HOUR = 3600000
T = lambda s: int(pd.Timestamp(s.replace("T", " ") + ":00", tz="UTC").value // 10**6)

MK = pd.read_parquet(f"{D}/markets.parquet")
EV = pd.read_parquet(f"{D}/add1/events/{TAG}.parquet")
EV = EV[EV.D == 5]
hs = T(TAG)
prevtag = (pd.Timestamp(hs, unit="ms", tz="UTC") - pd.Timedelta(hours=1)).strftime("%Y-%m-%dT%H")


def ld(p):
    with open(p, "rb") as f:
        return pickle.load(f)


cur = sorted(glob.glob(f"{D}/add2/extract/{TAG}/*.cur.pkl"))
nxt = sorted(glob.glob(f"{D}/add2/extract/{TAG}/*.next.pkl"))
prv = sorted(glob.glob(f"{D}/add2/extract/{prevtag}/{prevtag}.cur.pkl"))


class Src:
    def __init__(self, files, base):
        X = [ld(p) for p in files]
        self.base = base
        self.open = X[0]["open"]
        self.pc = np.concatenate([x["pc"] for x in X if x["pc"].shape[1]], axis=1)
        self.snap = [b for x in X for b in x["book"]]
        self.allrt = np.concatenate([x["allrt"] for x in X if x["allrt"].shape[1]], axis=1)
        self.bba = np.concatenate([x["bba"] for x in X if x["bba"].shape[1]], axis=1)
        self.res = {}
        for x in X:
            for ts, lag, m, w in x["res"]:
                self.res[m] = (ts + lag, w)
        self.cache = {}

    def tok(self, m):
        n0 = int((self.pc[2] == 2 * m).sum()); n1 = int((self.pc[2] == 2 * m + 1).sum())
        if n0 == n1 == 0:
            s0 = sum(1 for b in self.snap if b[3] == 2 * m); s1 = sum(1 for b in self.snap if b[3] == 2 * m + 1)
            return 2 * m + 1 if s1 > s0 else 2 * m
        return 2 * m + 1 if n1 > n0 else 2 * m

    def rows(self, a):
        if a not in self.cache:
            k = self.pc[2] == a
            c = self.pc[:, k]
            o = np.lexsort((c[6], c[0]))
            c = c[:, o]
            sn = sorted([b for b in self.snap if b[3] == a], key=lambda b: (b[0], b[2]))
            self.cache[a] = dict(ts=c[0].astype(np.int64), rt=(c[0] + c[1]).astype(np.int64), p=c[3], z=c[4], bid=c[5] > 0.5,
                                 sts=np.array([b[0] for b in sn], np.int64), srt=np.array([b[0] + b[1] for b in sn], np.int64), sn=sn)
        return self.cache[a]

    def book(self, m, q):
        """outcome-0 view: (bids, asks) dicts"""
        a = self.tok(m); R = self.rows(a)
        rec = np.nonzero(R["srt"] <= q)[0]
        if len(rec):
            j = rec[np.argmax(R["sts"][rec])]
            j = rec[R["sts"][rec] == R["sts"][j]][-1]
            b0 = R["sn"][j]; bids = dict(b0[4]); asks = dict(b0[5]); st = b0[0]
        else:
            o = self.open.get(a)
            bids, asks = (dict(o[0]), dict(o[1])) if o else ({}, {}); st = self.base
        sel = np.nonzero((R["ts"] >= st) & (R["rt"] <= q))[0]
        for i in sel:
            d = bids if R["bid"][i] else asks
            if R["z"][i] > 0:
                d[R["p"][i]] = R["z"][i]
            else:
                d.pop(R["p"][i], None)
        if a % 2:
            bids, asks = {round(1 - p, 4): z for p, z in asks.items()}, {round(1 - p, 4): z for p, z in bids.items()}
        return bids, asks

    def alive(self, m, q):
        k = self.allrt[0] == m
        r = self.allrt[1][k]
        return bool(((r >= q - 60000) & (r <= q)).any())

    def recq(self, m, q):
        a = self.tok(m)
        k = self.bba[2] == a
        r = self.bba[:, k]
        rt = r[0] + r[1]
        o = np.lexsort((r[5], rt)); rt = rt[o]; r = r[:, o]
        i = np.searchsorted(rt, q, side="right") - 1
        if i < 0:
            o0 = self.open.get(a); bb, bk = (o0[2], o0[3]) if o0 else (0.0, 1.0)
        else:
            bb, bk = r[3][i], r[4][i]
        if a % 2:
            bb, bk = 1 - bk, 1 - bb
        return float(bb), float(bk)


def side_asks(bids, asks, sg):
    """asks of the side bought (outcome 0 if sg>0 else outcome 1) ascending"""
    return sorted(asks.items()) if sg > 0 else sorted((round(1 - p, 4), z) for p, z in bids.items())


def side_bids(bids, asks, sg):
    return sorted(bids.items(), reverse=True) if sg > 0 else sorted(((round(1 - p, 4), z) for p, z in asks.items()), reverse=True)


S_cur = Src(cur + nxt, hs)
S_prv = Src(prv + cur + nxt, hs - HOUR) if prv else None

orows, erows = [], []
for _, e in EV.iterrows():
    m = int(e.m); t0 = int(e.t0_ms); sg = int(e["dir"]); L = float(e.L)
    mr = MK.iloc[m]; dly = int(round(float(mr.delay_s) * 1000)); rate = float(mr.fee_rate)
    need_prev = t0 - 120000 - 60000 - dly < hs
    S = S_prv if need_prev else S_cur
    # tq: moments = every receive time of any row of the stored token in (t0-120s, t0-1ms], plus t0-120s
    a = S.tok(m); R = S.rows(a)
    lo, hi = t0 - 120000, t0 - 1
    tms = np.unique(np.r_[R["rt"][(R["rt"] > lo) & (R["rt"] <= hi)], R["srt"][(R["srt"] > lo) & (R["srt"] <= hi)]])
    times = [lo] + [int(x) for x in tms]
    A = []
    for tm in times:
        b, s = S.book(m, tm); lv = side_asks(b, s, sg)
        A.append(lv[0][0] if lv else None)
    a0 = A[0]
    good = [(x is None) or (a0 is not None and x >= a0 + 0.02 - 1e-9) for x in A]
    k = len(times)
    while k > 0 and good[k - 1]:
        k -= 1
    tq = t0 if k == len(times) else times[k]
    # strict reading: run of "above" only or run of "empty" only
    def run(pred):
        kk = len(times)
        while kk > 0 and pred(A[kk - 1]):
            kk -= 1
        return t0 if kk == len(times) else times[kk]
    tq_strict = min(run(lambda x: x is None), run(lambda x: x is not None and a0 is not None and x >= a0 + 0.02 - 1e-9))
    # real move
    res_t, res_w = S.res.get(m, (None, None))
    hold0 = float(mr.result0) if not pd.isna(mr.result0) else np.nan
    r0 = (1.0 if res_w == 2 * m else 0.0) if (res_w is not None and res_w >= 0) else hold0
    if res_t is not None and res_t <= t0 + 600000:
        real = (not np.isnan(r0)) and ((r0 >= 0.5) if sg > 0 else (r0 < 0.5))
    else:
        bb, bk = S.recq(m, t0 + 600000)
        okm = bb > 0 and bk < 1 and bk > bb and bk - bb <= 0.10 + 1e-9
        mid = (bb + bk) / 2
        real = bool(okm and ((mid >= L + 0.1 - 1e-9) if sg > 0 else (mid <= L - 0.1 + 1e-9)))
    # liveness of the market at t0-1ms (last row age) for the stale attack
    k_ = S.allrt[0] == m; rr = S.allrt[1][k_]
    last_before = {X: int((t0 - X) - rr[rr <= t0 - X].max()) if (rr <= t0 - X).any() else -1 for X in LEADS}
    erows.append(dict(tag=TAG, m=m, t0_ms=t0, tq_ms=tq, tq_strict_ms=tq_strict, real=bool(real), ask0=a0, need_prev=need_prev,
                      age30=last_before[30000], age3=last_before[3000], age0=last_before[1]))
    qx = t0 + 600000 + dly
    xres = res_t is not None and res_t <= qx
    xb, xa = (None, None) if xres else S.book(m, qx)
    payer = (1 if hold0 >= 0.5 else -1) if not np.isnan(hold0) else 0
    for X in LEADS:
        q = t0 - X
        alive = S.alive(m, q); resolved = res_t is not None and res_t <= q
        b, s = S.book(m, q)
        for buyer in ("E0", "E1", "E2"):
            sd = payer if buyer == "E2" else sg
            placed = alive and not resolved and not (buyer == "E1" and not real) and not (buyer == "E2" and payer == 0)
            lv = side_asks(b, s, sd) if placed else []
            hs_ = (hold0 if sd > 0 else 1 - hold0)
            for cap in CAPS:
                for B in SIZES:
                    sh = cost = fee = 0.0
                    if lv:
                        lim = lv[0][0] + cap + 1e-9
                        if buyer == "E2":
                            lim = min(lim, 0.97 + 1e-9)
                        left = float(B)
                        for p, z in lv:
                            if p > lim or left <= 1e-9:
                                break
                            x = min(z, left / p); left -= x * p; sh += x; cost += x * p; fee += x * rate * p * (1 - p)
                    rx = rh = 0.0
                    if sh > 0:
                        if xres:
                            rs = r0 if sd > 0 else 1 - r0
                            vx = sh * (rs if not np.isnan(rs) else hs_)
                        else:
                            left = sh; vx = 0.0
                            for p, z in side_bids(xb, xa, sd):
                                if left <= 1e-9:
                                    break
                                y = min(z, left); left -= y; vx += y * p - y * rate * p * (1 - p)
                            vx += left * hs_
                        rx = vx - cost - fee; rh = sh * hs_ - cost - fee
                    orows.append(dict(tag=TAG, m=m, buyer=buyer, lead_ms=X, size=B, cap=cap, placed=bool(placed), filled=cost, shares=sh,
                                      res_exit=rx, res_hold=rh, best_ask=(lv[0][0] if lv else np.nan)))
pd.DataFrame(orows).to_csv(OUT + ".orders.csv", index=False)
pd.DataFrame(erows).to_csv(OUT + ".events.csv", index=False)
print(TAG, len(erows), "events", len(orows), "orders")
