"""Events and fills of the frozen NHL repricing-follow rule for one hour (protocol.md; event detection and the
follower identical to studies/gaps/exchange_sweep_books/audit/recompute.py lines 120-268).

usage: python3 -I compute.py <extract_k.pkl> <prev.pkl|-> <next.pkl|-> <allgames.parquet> <out_parquet> <out_json>

One row per event. Primary events = recompute.py detection on the hour alone (t0 in [40 s, 3000 s)). "All-times"
events = the same detection on the hour stitched to the last 120 s of the previous hour, any t0 (secondary table).
For each event and each D in {1,2,5,10,30} s and B in {20,50} USD: follower fill (side of the move), fade fill
(opposite side), and per B an assumed full fill at the limit price; valuations V_exit10 (sell into the book at
t_det + 600 s + L, unabsorbed shares held), V_mid10 (mid at t_det + 600 s or resolution), V_hold (market result).
"""
import sys, json, pickle
import numpy as np
import pandas as pd

ek_p, prev_p, next_p, games_p, out_pq, out_js = sys.argv[1:7]
DS = (1, 2, 5, 10, 30)
BS = (20, 50)
HOUR = 3600000


def load(p):
    if p == "-":
        return None
    with open(p, "rb") as fh:
        return pickle.load(fh)


EK, EP, EN = load(ek_p), load(prev_p), load(next_p)
tag = EK["tag"]
h0 = int(pd.Timestamp(tag.replace("T", " ") + ":00", tz="UTC").value // 10**6)
GA = pd.read_parquet(games_p)
GINFO = {}
for r in GA.itertuples(index=False):
    GINFO[bytes.fromhex(r.cid[2:])] = r
TOKRES = {}
for r in GA.itertuples(index=False):
    if r.result0 is not None and not pd.isna(r.result0):
        TOKRES[int(r.token0)] = float(r.result0); TOKRES[int(r.token1)] = float(r.result1)


def tokint(a):
    return int.from_bytes(a, "big") if isinstance(a, (bytes, bytearray)) else int(a)


class Hour:
    def __init__(self, E):
        self.E = E
        self.bba = E["bba"]; self.PC = E["pc"]; self.RES = E["res"]; self.BK = E["book"]; self.OPEN = E["open"]
        self.CAN = {}
        if len(self.bba):
            cnt = self.bba.groupby(["m", "a"]).size().reset_index(name="n").sort_values("n", ascending=False).drop_duplicates("m")
            self.CAN = dict(zip(cnt.m, cnt.a))
        self.resol = {}  # canonical asset -> (ts, value of canonical)
        self.resm = {}   # market -> (ts, winning asset)
        for ts, m, w in zip(self.RES.get("ts", []), self.RES.get("m", []), self.RES.get("win", [])):
            if w is not None:
                self.resm[m] = (int(ts), w)
                if m in self.CAN:
                    self.resol[self.CAN[m]] = (int(ts), 1.0 if w == self.CAN[m] else 0.0)
        self.PCg = {}
        if len(self.PC):
            for a, g in self.PC.groupby("a"):
                self.PCg[a] = list(g[["ts", "lag", "p", "z", "side", "ro"]].itertuples(index=False, name=None))
        self.books = {}
        self.series = {}

    def book(self, a):
        if a not in self.books:
            self.books[a] = Book(self, a)
        return self.books[a]

    def ser(self, a):
        """recorded best_bid_ask series of asset a, with the opening state at t = -1 (recompute.py lines 197-202)"""
        if a not in self.series:
            s = self.bba[self.bba.a == a].sort_values(["ts", "ro"]) if len(self.bba) else self.bba
            t = s.ts.to_numpy().astype(np.int64) if len(s) else np.zeros(0, np.int64)
            bb = np.nan_to_num(s.bb.to_numpy(), nan=0.0) if len(s) else np.zeros(0)
            bk = np.nan_to_num(s.bk.to_numpy(), nan=1.0) if len(s) else np.zeros(0)
            lag = s.lag.to_numpy().astype(np.int64) if len(s) else np.zeros(0, np.int64)
            o = self.OPEN.get(a)
            if o is not None:
                t = np.r_[-1, t]; bb = np.r_[o[2], bb]; bk = np.r_[o[3], bk]; lag = np.r_[0, lag]
            self.series[a] = (t, bb, bk, lag)
        return self.series[a]


class Book:
    """replay on the receive clock: messages ordered by row_ordinal, applied when ts + lag <= query (recompute.py)"""
    def __init__(self, H, a):
        o = H.OPEN.get(a)
        self.init = (dict(o[0]), dict(o[1])) if o else ({}, {})
        msgs = []
        if len(H.BK):
            for ts, lag, ro, bl, al in H.BK[H.BK.a == a][["ts", "lag", "ro", "bids", "asks"]].itertuples(index=False):
                msgs.append((ro, ts + lag, "S", (bl, al)))
        sub = H.PCg.get(a)
        if sub is not None:
            for ts, lag, p, z, sd, ro in sub:
                msgs.append((ro, ts + lag, "C", (round(p, 4), z, sd == "BUY")))
        msgs.sort(key=lambda x: x[0])
        self.msgs = msgs

    def at(self, q):
        bids, asks = dict(self.init[0]), dict(self.init[1])
        for ro, rt, k, v in self.msgs:
            if rt > q:
                continue
            if k == "S":
                bids, asks = dict(v[0]), dict(v[1])
            else:
                p, z, isb = v
                d = bids if isb else asks
                if z > 0:
                    d[p] = z
                else:
                    d.pop(p, None)
        return bids, asks


HK = Hour(EK)
HN = Hour(EN) if EN is not None else None
HP = Hour(EP) if EP is not None else None


def other_token(m, a):
    g = GINFO.get(m)
    if g is None:
        return None
    ai = tokint(a)
    if ai == int(g.token0):
        return int(g.token1).to_bytes(32, "big")
    if ai == int(g.token1):
        return int(g.token0).to_bytes(32, "big")
    return None


def book_any(m, a, q):
    """book of asset a (canonical of hour k) at hour-k time q; q >= 1 h reads the next hour (mirrored if the next hour
    stores the other token). Returns (bids, asks, where) or (None, None, 'missing')."""
    if q < HOUR:
        b, s = HK.book(a).at(q)
        return b, s, "k"
    if HN is None:
        return None, None, "missing"
    a2 = HN.CAN.get(m, a)
    b, s = HN.book(a2).at(q - HOUR)
    if a2 != a:
        b, s = {round(1 - p, 4): z for p, z in s.items()}, {round(1 - p, 4): z for p, z in b.items()}
    return b, s, "k+1"


def res_any(m, a):
    """(ts in hour-k ms, value of asset a) of the market resolution seen in hour k or k+1, else None"""
    if m in HK.resm:
        ts, w = HK.resm[m]
        return ts, (1.0 if w == a else 0.0)
    if HN is not None and m in HN.resm:
        ts, w = HN.resm[m]
        return ts + HOUR, (1.0 if w == a else 0.0)
    return None


def mid_ref(a, res_t_k, res_v_k, q):
    """recompute.py ref_at: resolution value if resolved by q (hour-k resolutions only), None beyond the hour,
    mid if two-sided with spread <= 0.10 else None"""
    if res_t_k is not None and res_t_k <= q:
        return res_v_k
    if q >= HOUR:
        return None
    t, bb, bk, _ = HK.ser(a)
    j = np.searchsorted(t, q, side="right") - 1
    if j < 0 or not (bb[j] > 0 and bk[j] < 1 and bk[j] > bb[j]) or bk[j] - bb[j] > 0.10:
        return None
    return float((bb[j] + bk[j]) / 2)


def mid_ext(m, a, res, q):
    """V_mid10 of the protocol: as mid_ref, but resolutions of hour k+1 count and q >= 1 h reads the next hour"""
    if res is not None and res[0] <= q:
        return res[1]
    if q < HOUR:
        return mid_ref(a, None, None, q)
    if HN is None:
        return None
    a2 = HN.CAN.get(m, a)
    t, bb, bk, _ = HN.ser(a2)
    j = np.searchsorted(t, q - HOUR, side="right") - 1
    if j < 0 or not (bb[j] > 0 and bk[j] < 1 and bk[j] > bb[j]) or bk[j] - bb[j] > 0.10:
        return None
    md = float((bb[j] + bk[j]) / 2)
    return md if a2 == a else 1 - md


def buy(levels, budget, rate):
    sh = cost = fee = 0.0
    for c_, z in levels:
        if budget <= 1e-9:
            break
        x = min(z, budget / max(c_, 1e-6)); budget -= x * c_; sh += x; cost += x * c_; fee += x * rate * c_ * (1 - c_)
    return sh, cost, fee


def levels_follow(bids, asks, sg, bb_d, bk_d):
    if sg > 0:
        lim = bk_d + 0.01
        return sorted([(p, z) for p, z in asks.items() if p <= lim + 1e-9])
    lim = bb_d - 0.01
    return sorted([(1 - p, z) for p, z in bids.items() if p >= lim - 1e-9])


def sell(bids, asks, long_token, shares, rate):
    """sell `shares` of the token (long_token) or of the other outcome into the book, no price limit.
    returns proceeds, fee, unabsorbed shares"""
    lv = sorted(bids.items(), reverse=True) if long_token else sorted([(1 - p, z) for p, z in asks.items()], reverse=True)
    left = shares; pro = fee = 0.0
    for x, z in lv:
        if left <= 1e-9:
            break
        y = min(z, left); left -= y; pro += y * x; fee += y * rate * x * (1 - x)
    return pro, fee, left


rows = []
chk = {"n": 0, "full": 0, "bid": 0, "ask": 0, "recv_n": 0, "recv_full": 0}
look = {"det_recv_after_order_d1": 0, "det_recv_after_order_d5": 0}
needs_next = False


def detect(t, bb, bk, mid, spr, two, i_from, primary):
    """recompute.py lines 228-248: returns list of (i, j, t0)"""
    out = []
    last = -10**12
    n = len(t)

    def state(q):
        return np.searchsorted(t, q, side="right") - 1
    for i in range(n):
        if t[i] < 0 and primary:
            continue
        if not two[i] or spr[i] > 0.10:
            continue
        j = state(t[i] - 5000)
        if j < 0 or not two[j] or spr[j] > 0.05 or not (0.05 <= mid[j] <= 0.95):
            continue
        if abs(mid[i] - mid[j]) < 0.05 - 1e-9:
            continue
        if t[i] - last < 60000:
            continue
        k0 = max(state(t[i] - 35000), 0)
        seg = mid[k0:j + 1]
        if seg.max() - seg.min() > 0.02 + 1e-9:
            continue
        last = t[i]
        m0 = mid[j]; sg = 1.0 if mid[i] > m0 else -1.0
        hits = [x for x in range(j + 1, i + 1) if sg * (mid[x] - m0) >= 0.01 - 1e-9]
        t0 = int(t[hits[0]]) if hits else int(t[i])
        if primary and not (40000 <= t0 < 3000000):
            continue
        if not primary and t[i] < 0:
            continue
        out.append((i, j, t0))
    return out


for m, a in HK.CAN.items():
    g = GINFO.get(m)
    rate = float(g.fee_rate) if g is not None else 0.05
    L = float(g.taker_delay) if g is not None else 1.0
    gk = g.game_key if g is not None else None
    t, bb, bk, lag = HK.ser(a)
    mid = (bb + bk) / 2; spr = bk - bb; two = (bb > 0) & (bk < 1) & (bk > bb)
    res_t_k, res_v_k = (HK.resol[a] if a in HK.resol else (None, None))
    res = res_any(m, a)
    res_t = res[0] if res is not None else 10**15
    hold_tok = TOKRES.get(tokint(a))
    if hold_tok is None and res is not None:
        hold_tok = res[1]
    sets = [("primary", t, bb, bk, mid, spr, two, lag, detect(t, bb, bk, mid, spr, two, 0, True))]
    # stitched series for the all-times table
    if HP is not None:
        pa_ = HP.CAN.get(m)
        tp = np.zeros(0, np.int64)
        if pa_ is not None:
            tp_, bbp, bkp, lagp = HP.ser(pa_)
            sel = (tp_ >= HOUR - 120000)
            tp, bbp, bkp, lagp = tp_[sel] - HOUR, bbp[sel], bkp[sel], lagp[sel]
            if pa_ != a:
                bbp, bkp = 1 - bkp, 1 - bbp
        if len(tp):
            t2 = np.r_[tp, t[t >= 0]]; bb2 = np.r_[bbp, bb[t >= 0]]; bk2 = np.r_[bkp, bk[t >= 0]]; lag2 = np.r_[lagp, lag[t >= 0]]
        else:
            t2, bb2, bk2, lag2 = t, bb, bk, lag
    else:
        t2, bb2, bk2, lag2 = t, bb, bk, lag
    mid2 = (bb2 + bk2) / 2; spr2 = bk2 - bb2; two2 = (bb2 > 0) & (bk2 < 1) & (bk2 > bb2)
    sets.append(("alltimes", t2, bb2, bk2, mid2, spr2, two2, lag2, detect(t2, bb2, bk2, mid2, spr2, two2, 0, False)))
    for kind, T, BB, BK_, MID, SPR, TWO, LAG, evs in sets:
        for (i, j, t0) in evs:
            tdet = int(T[i]); m0 = float(MID[j]); sg = 1.0 if MID[i] > m0 else -1.0
            bb_d, bk_d = float(BB[i]), float(BK_[i])
            r = {"tag": tag, "kind": kind, "game_key": gk, "cid": "0x" + m.hex(), "token": str(tokint(a)),
                 "dir": int(sg), "t0_ms": h0 + t0, "tdet_ms": h0 + tdet, "t0_in_hour": t0, "tdet_in_hour": tdet,
                 "m0": m0, "bb_det": bb_d, "bk_det": bk_d, "recv_det_ms": h0 + tdet + int(LAG[i]),
                 "rate": rate, "L": L, "hold_token": hold_tok if hold_tok is not None else np.nan,
                 "res_ms": (h0 + res_t) if res is not None else np.nan}
            # V_mid10
            mr = mid_ref(a, res_t_k, res_v_k, tdet + 600000)
            me = mid_ext(m, a, res, tdet + 600000)
            r["mid10_ref"] = mr if mr is not None else np.nan
            r["mid10"] = me if me is not None else np.nan
            if tdet + 600000 >= HOUR and HN is None and not (res is not None and res[0] <= tdet + 600000):
                needs_next = True
            # exit book at tdet + 600 s + L
            qx = tdet + 600000 + int(L * 1000)
            if res is not None and res[0] <= qx:
                xb, xa, xw = None, None, "resolved"
            else:
                xb, xa, xw = book_any(m, a, qx)
                if xw == "missing":
                    needs_next = True
            r["exit_where"] = xw
            r["bb_exit"] = (max(xb) if xb else 0.0) if xb is not None else np.nan
            r["bk_exit"] = (min(xa) if xa else 1.0) if xa is not None else np.nan
            hold_f = (hold_tok if sg > 0 else 1 - hold_tok) if hold_tok is not None else np.nan  # follower side value
            hold_x = (1 - hold_tok if sg > 0 else hold_tok) if hold_tok is not None else np.nan  # fade side value
            res_f = (res[1] if sg > 0 else 1 - res[1]) if res is not None else np.nan
            mid_f = (me if sg > 0 else 1 - me) if me is not None else np.nan
            mid_x = (1 - me if sg > 0 else me) if me is not None else np.nan
            midr_f = (mr if sg > 0 else 1 - mr) if mr is not None else np.nan

            def value_exit(shares, long_token, side_hold, side_res):
                if shares <= 0:
                    return 0.0, 0.0, 0.0
                if xw == "resolved":
                    return shares * side_res, 0.0, 0.0
                if xw == "missing":
                    return shares * side_hold, 0.0, shares
                pro, fee, left = sell(xb, xa, long_token, shares, rate)
                return pro + left * side_hold, fee, left
            for D in DS:
                q = tdet + int((D + L) * 1000)
                allowed = q < res_t
                r[f"ok_d{D}"] = bool(allowed)
                if D in (1, 5) and tdet + int(LAG[i]) > q:
                    look[f"det_recv_after_order_d{D}"] += 1
                if allowed:
                    fb, fa, fw = book_any(m, a, q)
                else:
                    fb, fa, fw = None, None, "resolved"
                if D == 5:
                    r["bb_fill"] = (max(fb) if fb else 0.0) if fb is not None else np.nan
                    r["bk_fill"] = (min(fa) if fa else 1.0) if fa is not None else np.nan
                    if fb is not None and fw == "k" and kind == "primary":
                        for qq in (tdet, q):
                            bq, aq = HK.book(a).at(qq)
                            jj = np.searchsorted(T, qq, side="right") - 1
                            rb = max(bq) if bq else 0.0; ra = min(aq) if aq else 1.0
                            chk["n"] += 1; chk["bid"] += int(abs(rb - BB[jj]) < 1e-6); chk["ask"] += int(abs(ra - BK_[jj]) < 1e-6)
                            chk["full"] += int(abs(rb - BB[jj]) < 1e-6 and abs(ra - BK_[jj]) < 1e-6)
                            # same check with the recorded rows placed at their receive time (protocol clock)
                            trc = T + LAG; o_ = np.argsort(trc, kind="stable")
                            k2 = np.searchsorted(trc[o_], qq, side="right") - 1
                            if k2 >= 0:
                                jr = o_[k2]
                                chk["recv_n"] += 1
                                chk["recv_full"] += int(abs(rb - BB[jr]) < 1e-6 and abs(ra - BK_[jr]) < 1e-6)
                lv_f = levels_follow(fb, fa, sg, bb_d, bk_d) if fb is not None else []
                lv_x = levels_follow(fb, fa, -sg, bb_d, bk_d) if fb is not None else []
                for B in BS:
                    for pre, lv, lt, sh_, sres, smid in (("", lv_f, sg > 0, hold_f, res_f, mid_f), ("f_", lv_x, sg < 0, hold_x, 1 - res_f if res is not None else np.nan, mid_x)):
                        sh, cost, fee = buy(lv, float(B), rate)
                        vx, xfee, unabs = value_exit(sh, lt, sh_, sres)
                        k = f"{pre}d{D}_b{B}"
                        r[f"{k}_sh"] = sh; r[f"{k}_cost"] = cost; r[f"{k}_fee"] = fee
                        r[f"{k}_vexit"] = vx; r[f"{k}_xfee"] = xfee; r[f"{k}_unabs"] = unabs
                        r[f"{k}_vmid"] = sh * smid if sh > 0 else (0.0 if not np.isnan(smid) else np.nan)
                        r[f"{k}_vhold"] = sh * sh_ if sh > 0 else 0.0
                        if pre == "" and D == 5 and B == 50:
                            r["d5_b50_vmidref"] = sh * midr_f if sh > 0 else (0.0 if not np.isnan(midr_f) else np.nan)
            # assumed full fill at the limit price (D-independent), follower side
            c_lim = (bk_d + 0.01) if sg > 0 else (1 - (bb_d - 0.01))
            for B in BS:
                sh = B / c_lim
                vx, xfee, unabs = value_exit(sh, sg > 0, hold_f, res_f)
                r[f"ff_b{B}_sh"] = sh; r[f"ff_b{B}_cost"] = float(B); r[f"ff_b{B}_fee"] = sh * rate * c_lim * (1 - c_lim)
                r[f"ff_b{B}_vexit"] = vx; r[f"ff_b{B}_xfee"] = xfee; r[f"ff_b{B}_vmid"] = sh * mid_f; r[f"ff_b{B}_vhold"] = sh * hold_f
            rows.append(r)

df = pd.DataFrame(rows)
if len(df):
    df.to_parquet(out_pq, index=False)
json.dump({"tag": tag, "events_primary": int((df.kind == "primary").sum()) if len(df) else 0,
           "events_alltimes": int((df.kind == "alltimes").sum()) if len(df) else 0, "chk": chk, "look": look,
           "needs_next": needs_next, "has_next": HN is not None, "has_prev": HP is not None,
           "markets": len(HK.CAN), "rows": EK["rows"]}, open(out_js, "w"))
print(tag, "primary", int((df.kind == "primary").sum()) if len(df) else 0, "alltimes", int((df.kind == "alltimes").sum()) if len(df) else 0,
      "chk", chk, "needs_next", needs_next, flush=True)
