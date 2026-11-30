"""Events and fills of the frozen football follow-the-jump rule for one hour (protocol.md, section "The rule").
usage: python3 -I compute.py <cur.pkl> <prev.pkl|-> <next.pkl|-> <markets.parquet> <out_parquet> <out_json>
Clock: receive time = timestamp + recv_lag_ms. Prints: last_trade_price rows mapped to the implied price of outcome 0.
One output row per (event, D) with D in {1,2,5,10}; for B in {20,50}: follower fill, fade fill, valuations; assumed full fill.
Events are counted for the hour of their t0 (receive clock). Exit code 3 = gamma data of an event market not pulled yet.
"""
import sys, json, pickle
import numpy as np
import pandas as pd

cur_p, prev_p, next_p, mk_p, out_pq, out_js = sys.argv[1:7]
DS = (1, 2, 5, 10)
BS = (20, 50)
H = 3600000
PRE, MINP, STAB, STARTDEV, EVDEV, BLOCK = 300000, 5, 0.04, 0.03, 0.10, 600000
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

# prints per market (market code = asset code // 2), implied price of outcome 0, receive time
ac = LT[2].astype(np.int64)
mcode = ac // 2
rt = LT[0].astype(np.int64) + LT[1].astype(np.int64)
imp = np.where(ac % 2 == 0, LT[3], 1.0 - LT[3])
imp = np.round(imp, 4)
order = np.lexsort((LT[6], LT[0], rt, mcode))
mcode, rt, imp = mcode[order], rt[order], imp[order]
um, first = np.unique(mcode, return_index=True)
last = np.r_[first[1:], len(mcode)]

# all rows (alive check), sorted by (market, receive time)
if ALLRT.shape[1]:
    o2 = np.lexsort((ALLRT[1], ALLRT[0]))
    am = ALLRT[0][o2].astype(np.int64); art = ALLRT[1][o2].astype(np.int64)
else:
    am = np.zeros(0, np.int64); art = np.zeros(0, np.int64)

# canonical (stored) asset per market: most price_change rows, then book rows, then bba rows, else token0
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
    """Receive-clock replay of the stored asset (as in leads_archive_replay/lead1/compute.py): a message counts once
    timestamp + recv_lag_ms <= q; state = latest eligible snapshot by venue timestamp (else the hour's opening state, changes
    from the hour start), then every eligible price change with venue timestamp >= the snapshot's, in (timestamp, row_ordinal)
    order; a change sets the absolute size of its level."""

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


def book0(m, q):
    """book of outcome 0 of market m at q: (bids, asks); mirrored when the stored asset is token1"""
    a = canon(m)
    if a not in BOOKS:
        BOOKS[a] = Book(a)
    b, s = BOOKS[a].at(q)
    if a % 2 == 1:
        b, s = {round(1 - p, 4): z for p, z in s.items()}, {round(1 - p, 4): z for p, z in b.items()}
    return b, s


def rec0(m, q):
    a = canon(m)
    if a not in BOOKS:
        BOOKS[a] = Book(a)
    bb, bk = BOOKS[a].recorded(q)
    if a % 2 == 1:
        bb, bk = 1 - bk, 1 - bb
    return bb, bk


def buy(levels, budget, rate):
    sh = cost = fee = 0.0
    for c_, z in levels:
        if budget <= 1e-9:
            break
        x = min(z, budget / max(c_, 1e-6)); budget -= x * c_; sh += x; cost += x * c_; fee += x * rate * c_ * (1 - c_)
    return sh, cost, fee


def levels(bids, asks, sg, lim):
    """levels of the side sg (+1 buys outcome 0 at its asks, -1 buys outcome 1 through outcome 0's bids), bought-side price
    at most lim: list of (bought price, size) ascending"""
    if sg > 0:
        return sorted([(p, z) for p, z in asks.items() if p <= lim + EPS])
    return sorted([(round(1 - p, 4), z) for p, z in bids.items() if 1 - p <= lim + EPS])


def sell(bids, asks, long0, shares, rate):
    lv = sorted(bids.items(), reverse=True) if long0 else sorted([(round(1 - p, 4), z) for p, z in asks.items()], reverse=True)
    left = shares; pro = fee = 0.0
    for x, z in lv:
        if left <= 1e-9:
            break
        y = min(z, left); left -= y; pro += y * x; fee += y * rate * x * (1 - x)
    return pro, fee, left


rows = []
chk = {"n": 0, "full": 0, "bid": 0, "ask": 0, "norec": 0}
cnts = {"candidates": 0, "events": 0, "dropped_not_alive": 0, "no_order_resolved": 0, "lookahead_violations": 0,
        "markets_with_prints": int(len(um)), "exit_missing": 0}
need_gamma = []
lo_t = (h0 - H + PRE) if EP is not None else (h0 + PRE)
for ui, m in enumerate(um):
    sl = slice(first[ui], last[ui])
    r, pr = rt[sl], imp[sl]
    if len(r) < MINP + 1:
        continue
    left = np.searchsorted(r, r - PRE, "left"); right = np.searchsorted(r, r, "left")
    cands = []
    for i in range(len(r)):
        if r[i] < lo_t or r[i] >= h0 + H:
            continue
        a_, b_ = left[i], right[i]
        if b_ - a_ < MINP:
            continue
        w = pr[a_:b_]
        if w.max() - w.min() > STAB + EPS:
            continue
        L = float(np.median(w))
        if not (0.05 - EPS <= L <= 0.95 + EPS):
            continue
        if round(abs(pr[i] - L), 4) < STARTDEV - EPS:
            continue
        cands.append((i, L, b_ - a_))
    if not cands:
        continue
    cnts["candidates"] += sum(1 for c_ in cands if c_[0] is not None and r[c_[0]] >= h0)
    mr = MK.iloc[m]
    for D in DS:
        blocked = -(1 << 60)
        for (i, L, npre) in cands:
            if r[i] <= blocked:
                continue
            j0 = int(np.searchsorted(r, r[i], "left")); j1 = int(np.searchsorted(r, r[i] + D * 1000, "right"))
            w = pr[j0:j1]
            dev = np.round(w - L, 4)
            k = int(np.argmax(np.abs(dev)))
            if abs(dev[k]) < EVDEV - EPS:
                continue
            blocked = r[i] + BLOCK
            if r[i] < h0:
                continue  # only used for blocking
            if not bool(mr.gamma_seen):
                need_gamma.append(int(m)); continue
            sg = 1 if dev[k] > 0 else -1
            ext = float(w.max() if sg > 0 else w.min())
            lastpr = float(pr[j1 - 1])
            t0 = int(r[i])
            if rt[sl][j1 - 1] > t0 + D * 1000:
                cnts["lookahead_violations"] += 1
            cnts["events"] += 1
            rate = float(mr.fee_rate)
            dly = int(round(float(mr.delay_s) * 1000))
            q = t0 + D * 1000 + dly
            res_t, res_w = RES.get(int(m), (None, None))
            resolved = res_t is not None and res_t <= q
            s0 = np.searchsorted(am, m, "left"); s1 = np.searchsorted(am, m, "right")
            seg = art[s0:s1]
            alive = bool(((seg >= q - 60000) & (seg <= q)).any())
            hold0 = float(mr.result0) if not pd.isna(mr.result0) else np.nan
            res0 = (1.0 if res_w == 2 * int(m) else 0.0) if (res_w is not None and res_w >= 0) else hold0
            holdf = (hold0 if sg > 0 else 1 - hold0)
            holdx = (1 - hold0 if sg > 0 else hold0)
            resf = (res0 if sg > 0 else 1 - res0) if res_t is not None else np.nan
            row = {"tag": tag, "m": int(m), "event": mr.event, "D": D, "dir": sg, "L": L, "ext": ext, "last_pr": lastpr,
                   "n_pre": int(npre), "n_win": int(j1 - j0), "t0_ms": t0, "q_ms": q, "rate": rate, "delay_ms": dly,
                   "resolved_before_order": bool(resolved), "alive": alive,
                   "res_ms": res_t if res_t is not None else np.nan, "hold0": hold0,
                   "last_used_rt": int(rt[sl][j1 - 1]), "t0_ms_in_hour": t0 - h0}
            c_lim = ext if sg > 0 else 1 - ext
            row["c_lim"] = c_lim
            fade_lim = (1 - lastpr + 0.01) if sg > 0 else (lastpr + 0.01)
            row["c_lim_fade"] = fade_lim
            if resolved:
                cnts["no_order_resolved"] += 1
            if not alive:
                cnts["dropped_not_alive"] += 1
            if resolved or not alive:
                rows.append(row); continue
            fb, fa = book0(m, q)
            rb, rk = rec0(m, q)
            rbb = max(fb) if fb else 0.0; rba = min(fa) if fa else 1.0
            row["bb_fill"] = rbb; row["ba_fill"] = rba; row["rec_bb"] = rb; row["rec_ba"] = rk
            chk["n"] += 1
            okb = abs(rbb - rb) < 1e-6; oka = abs(rba - rk) < 1e-6
            chk["bid"] += int(okb); chk["ask"] += int(oka); chk["full"] += int(okb and oka)
            row["chk_ok"] = bool(okb and oka)
            # exit
            qx = t0 + BLOCK + dly
            xres = res_t is not None and res_t <= qx
            if xres:
                xb = xa = None
            else:
                xb, xa = book0(m, qx)
                if qx >= h0 + H and EN is None:
                    cnts["exit_missing"] += 1
            # mid at t0 + 600 s (recorded best prices, two-sided, spread <= 0.10) or the result
            if res_t is not None and res_t <= t0 + BLOCK:
                mid0 = res0
            else:
                qb, qk = rec0(m, t0 + BLOCK)
                mid0 = (qb + qk) / 2 if (qb > 0 and qk < 1 and qk > qb and qk - qb <= 0.10 + EPS) else np.nan
            row["mid0_10"] = mid0
            row["exit_resolved"] = bool(xres)

            def vexit(sh, long0, sidehold, sideres):
                if sh <= 0:
                    return 0.0, 0.0, 0.0
                if xres:
                    return sh * (sideres if not np.isnan(sideres) else sidehold), 0.0, 0.0
                pro, fee, lefts = sell(xb, xa, long0, sh, rate)
                return pro + lefts * sidehold, fee, lefts
            midf = (mid0 if sg > 0 else 1 - mid0)
            midx = (1 - mid0 if sg > 0 else mid0)
            for B in BS:
                for pre, sd, lim, sidehold, sideres, sidemid in (("", sg, c_lim, holdf, resf, midf),
                                                                 ("f_", -sg, fade_lim, holdx, (1 - resf) if not np.isnan(resf) else np.nan, midx)):
                    sh, cost, fee = buy(levels(fb, fa, sd, lim), float(B), rate)
                    vx, xfee, un = vexit(sh, sd > 0, sidehold, sideres)
                    kk = f"{pre}b{B}"
                    row[f"{kk}_sh"] = sh; row[f"{kk}_cost"] = cost; row[f"{kk}_fee"] = fee
                    row[f"{kk}_vexit"] = vx; row[f"{kk}_xfee"] = xfee; row[f"{kk}_unabs"] = un
                    row[f"{kk}_vmid"] = sh * sidemid if sh > 0 else (0.0 if not np.isnan(sidemid) else np.nan)
                    row[f"{kk}_vhold"] = sh * sidehold if sh > 0 else 0.0
                # assumed full fill at the limit price (follower)
                sh = B / c_lim
                vx, xfee, un = vexit(sh, sg > 0, holdf, resf)
                row[f"ff_b{B}_sh"] = sh; row[f"ff_b{B}_cost"] = float(B); row[f"ff_b{B}_fee"] = sh * rate * c_lim * (1 - c_lim)
                row[f"ff_b{B}_vexit"] = vx; row[f"ff_b{B}_xfee"] = xfee
                row[f"ff_b{B}_vmid"] = sh * midf if not np.isnan(midf) else np.nan; row[f"ff_b{B}_vhold"] = sh * holdf
            rows.append(row)

if need_gamma:
    json.dump({"tag": tag, "need_gamma_markets": sorted(set(need_gamma))}, open(out_js, "w"))
    print(tag, "needs gamma for", len(set(need_gamma)), "markets", flush=True)
    sys.exit(3)
df = pd.DataFrame(rows)
if len(df):
    df.to_parquet(out_pq, index=False)
_ar = EC["allrt"]
_in = (_ar[1] >= h0) & (_ar[1] < h0 + H) if _ar.shape[1] else np.zeros(0, bool)
mk_rows = sorted(set(int(x) for x in _ar[0][_in])) if _ar.shape[1] else []
json.dump({"tag": tag, "rows": int(len(df)), "chk": chk, "cnts": cnts, "has_prev": EP is not None, "has_next": EN is not None,
           "open_assets": len(OPEN), "mk_rows": mk_rows}, open(out_js, "w"))
print(tag, "rows", len(df), "chk", chk, "cnts", cnts, flush=True)
