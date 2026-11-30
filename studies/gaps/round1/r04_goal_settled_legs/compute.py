"""RND1-04 events and fills (protocol.md, section "Rule"). usage: python3 -I compute.py <data_dir> <out_dir>
Reads data_dir/ext/<hour>.pkl (extract2.py) and data_dir/markets_r04.parquet. Writes out_dir/events.parquet, markets_status.parquet, groups.json."""
import sys, os, json, pickle, glob, math
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import extio
import numpy as np
import pandas as pd

D, OUT = sys.argv[1:3]
H = 3600000
EPS = 1e-9
BID_MIN, CAP, CAP2 = 0.97, 0.99, 0.995
DELAY = 1000
GUARD = 180000
MK = pd.read_parquet(f"{D}/markets_r04.parquet")
MK["start_ms"] = (MK.start.dt.as_unit("ns").astype("int64") // 10**6)
tags = sorted(os.path.basename(p)[:-4] for p in glob.glob(f"{D}/ext/*.npz"))
hrs = {t: int(pd.Timestamp(t.replace("T", " ") + ":00", tz="UTC").value // 10**6) for t in tags}
groups, cur = [], []
for t in tags:
    if cur and hrs[t] - hrs[cur[-1]] == H:
        cur.append(t)
    else:
        if cur: groups.append(cur)
        cur = [t]
if cur: groups.append(cur)


def close_ms(r):
    if r.closed is not None and str(r.closed) not in ("", "None", "nan"):
        try:
            ts = pd.Timestamp(r.closed)
            ts = ts.tz_convert("UTC") if ts.tzinfo else ts.tz_localize("UTC")
            return int(ts.value // 10**6)
        except Exception:
            pass
    return None


class Grp:
    def __init__(self, tg):
        ex = []
        for t in tg:
            ex.append(extio.load(f"{D}/ext/{t}.npz"))
        self.tags = tg
        self.g0 = ex[0]["h0"]; self.g1 = ex[-1]["h0"] + H
        self.open = ex[0]["open"]
        self.res = {}
        for e in ex:
            for ts, lag, m, w in e["res"]:
                self.res[m] = (ts + lag, w)
        self.pc = np.concatenate([e["pc"] for e in ex], axis=1)
        self.bba = np.concatenate([e["bba"] for e in ex], axis=1)
        self.sn = np.concatenate([e["sn"] for e in ex], axis=1)
        self.snl = {k: np.concatenate([e["snl"][k] for e in ex]) for k in ex[0]["snl"]}
        bl, al = self.snl["bl"], self.snl["al"]
        self.boff = np.r_[0, np.cumsum(bl)]; self.aoff = np.r_[0, np.cumsum(al)]
        del ex
        # per asset index
        self.pc_idx = self._idx(self.pc[2]); self.bba_idx = self._idx(self.bba[2]); self.sn_idx = self._idx(self.sn[2])

    @staticmethod
    def _idx(a):
        a = a.astype(np.int64)
        if len(a) == 0:
            return {}
        o = np.argsort(a, kind="stable")
        u, f = np.unique(a[o], return_index=True)
        l = np.r_[f[1:], len(a)]
        return {int(x): o[i:j] for x, i, j in zip(u, f, l)}

    def snap_levels(self, i):
        b0, b1 = self.boff[i], self.boff[i + 1]; a0, a1 = self.aoff[i], self.aoff[i + 1]
        bp, bz = self.snl["bp"][b0:b1], self.snl["bz"][b0:b1]
        ap, az = self.snl["ap"][a0:a1], self.snl["az"][a0:a1]
        return {float(p): float(z) for p, z in zip(bp, bz) if z > 0}, {float(p): float(z) for p, z in zip(ap, az) if z > 0}


class Book:
    """Receive-clock replay of the stored asset a (as studies/gaps/soccer_follow_books/compute.py Book)."""
    def __init__(self, G, a):
        self.G = G; self.a = a
        o = G.open.get(a)
        self.open = (dict(o[0]), dict(o[1])) if o else ({}, {})
        ii = G.sn_idx.get(a, np.zeros(0, np.int64))
        if len(ii):
            ts = G.sn[0][ii].astype(np.int64); ordn = G.sn[3][ii].astype(np.int64)
            oo = np.lexsort((ordn, ts)); ii = ii[oo]
        self.s_i = ii
        self.s_ts = G.sn[0][ii].astype(np.int64); self.s_rt = self.s_ts + G.sn[1][ii].astype(np.int64)
        jj = G.pc_idx.get(a, np.zeros(0, np.int64))
        c = G.pc[:, jj]
        if c.shape[1]:
            oo = np.lexsort((c[6], c[0])); c = c[:, oo]
        self.c_ts = c[0].astype(np.int64); self.c_rt = (c[0] + c[1]).astype(np.int64)
        self.c_p = c[3]; self.c_z = c[4]; self.c_b = c[5] > 0.5; self.c_o = c[6].astype(np.int64)
        self.c_sufmin = np.minimum.accumulate(self.c_rt[::-1])[::-1] if len(self.c_rt) else self.c_rt
        kk = G.bba_idx.get(a, np.zeros(0, np.int64))
        r = G.bba[:, kk]
        if r.shape[1]:
            oo = np.lexsort((r[5], r[0])); r = r[:, oo]
        rrt = (r[0] + r[1]).astype(np.int64)
        oo = np.argsort(rrt, kind="stable")
        ob = max(self.open[0]) if self.open[0] else 0.0
        ok = min(self.open[1]) if self.open[1] else 1.0
        self.r_rt = np.r_[G.g0, rrt[oo]]; self.r_bb = np.r_[ob, r[3][oo]]; self.r_bk = np.r_[ok, r[4][oo]]

    def at(self, q):
        G = self.G
        el = np.searchsorted(self.s_rt, q, side="right")
        el = np.nonzero(self.s_rt <= q)[0]
        if len(el):
            i = el[-1]
            sts = int(self.s_ts[i]); bids, asks = G.snap_levels(int(self.s_i[i]))
        else:
            sts = G.g0; bids, asks = dict(self.open[0]), dict(self.open[1])
        lo = int(np.searchsorted(self.c_ts, sts, side="left"))
        hi = int(np.searchsorted(self.c_sufmin, q, side="right")) if len(self.c_rt) else 0
        if hi > lo:
            idx = np.arange(lo, hi)[self.c_rt[lo:hi] <= q]
            for p, z, b in zip(self.c_p[idx], self.c_z[idx], self.c_b[idx]):
                d = bids if b else asks
                if z > 0:
                    d[float(p)] = float(z)
                else:
                    d.pop(float(p), None)
        return bids, asks, sts

    def recorded(self, q):
        k = np.searchsorted(self.r_rt, q, side="right") - 1
        return float(self.r_bb[k]), float(self.r_bk[k])

    def messages(self):
        """arrival-order messages: list of (rt, ts, ord, kind, ref) kind 0 snapshot (ref = index into G arrays) / 1 price change (ref = position)"""
        n0, n1 = len(self.s_i), len(self.c_ts)
        rt = np.r_[self.s_rt, self.c_rt]; ts = np.r_[self.s_ts, self.c_ts]
        so = self.G.sn[3][self.s_i].astype(np.int64) if n0 else np.zeros(0, np.int64)
        od = np.r_[so, self.c_o]
        kind = np.r_[np.zeros(n0, int), np.ones(n1, int)]
        ref = np.r_[self.s_i, np.arange(n1)]
        oo = np.lexsort((od, ts, rt))
        return rt[oo], ts[oo], kind[oo], ref[oo]


def sw(bids, asks, mirror):
    """side book from the stored asset book"""
    if mirror:
        return {round(1 - p, 4): z for p, z in asks.items()}, {round(1 - p, 4): z for p, z in bids.items()}
    return bids, asks


def bid_series(bk, mirror):
    """sequential arrival-order replay -> (times, side best bid) change points, starting at g0"""
    G = bk.G
    bids, asks = dict(bk.open[0]), dict(bk.open[1])
    bb = max(bids) if bids else 0.0; ba = min(asks) if asks else 1.0
    sts = G.g0
    tt = [G.g0]; bv = [(1 - ba) if mirror else bb]
    rt, ts, kind, ref = bk.messages()
    for r_, t_, k_, f_ in zip(rt, ts, kind, ref):
        if k_ == 0:
            if t_ < sts:
                continue
            sts = int(t_); bids, asks = G.snap_levels(int(f_))
            bb = max(bids) if bids else 0.0; ba = min(asks) if asks else 1.0
        else:
            if t_ < sts:
                continue
            p = float(bk.c_p[f_]); z = float(bk.c_z[f_])
            if bk.c_b[f_]:
                if z > 0:
                    bids[p] = z
                    if p > bb: bb = p
                else:
                    bids.pop(p, None)
                    if p == bb: bb = max(bids) if bids else 0.0
            else:
                if z > 0:
                    asks[p] = z
                    if p < ba: ba = p
                else:
                    asks.pop(p, None)
                    if p == ba: ba = min(asks) if asks else 1.0
        v = (1 - ba) if mirror else bb
        if v != bv[-1]:
            tt.append(int(r_)); bv.append(v)
    return np.array(tt, np.int64), np.round(np.array(bv, float), 4)


def buy(levels, budget, rate):
    sh = cost = fee = 0.0
    for p, z in levels:
        if budget <= 1e-9:
            break
        x = min(z, budget / max(p, 1e-6)); budget -= x * p; sh += x; cost += x * p; fee += x * rate * p * (1 - p)
    return sh, cost, fee


def depth(asks, cap):
    return sum(p * z for p, z in asks.items() if p <= cap + EPS)


def walk(bk, mirror, q, T):
    """time-weighted mean of best ask and of depth (<= 0.99, USD) of the side over [q, T]; also min / last side bid and levels"""
    bids, asks, sts = bk.at(q)
    sb, sa = sw(bids, asks, mirror)
    ba0 = min(sa) if sa else None
    rt, ts, kind, ref = bk.messages()
    i0 = int(np.searchsorted(rt, q, side="right"))
    t_prev = q
    acc_a = acc_d = 0.0; w_a = 0.0
    cur_a = ba0; cur_d = depth(sa, CAP); cur_b = max(sb) if sb else 0.0
    minb = cur_b
    G = bk.G
    for r_, t_, k_, f_ in zip(rt[i0:], ts[i0:], kind[i0:], ref[i0:]):
        if r_ > T:
            break
        if k_ == 0:
            if t_ < sts: continue
            sts = int(t_); bids, asks = G.snap_levels(int(f_))
        else:
            if t_ < sts: continue
            p = float(bk.c_p[f_]); z = float(bk.c_z[f_])
            d = bids if bk.c_b[f_] else asks
            if z > 0: d[p] = z
            else: d.pop(p, None)
        dt = r_ - t_prev
        if dt > 0:
            acc_d += cur_d * dt
            if cur_a is not None:
                acc_a += cur_a * dt; w_a += dt
        t_prev = max(t_prev, r_)
        sb, sa = sw(bids, asks, mirror)
        cur_a = min(sa) if sa else None; cur_d = depth(sa, CAP); cur_b = max(sb) if sb else 0.0
        minb = min(minb, cur_b)
    dt = T - t_prev
    if dt > 0:
        acc_d += cur_d * dt
        if cur_a is not None:
            acc_a += cur_a * dt; w_a += dt
    span = T - q
    return {"twm_ask": (acc_a / w_a if w_a > 0 else np.nan), "twm_ask_cover": (w_a / span if span > 0 else np.nan),
            "twm_depth": (acc_d / span if span > 0 else np.nan), "min_bid_after": minb, "last_bid": cur_b, "span_s": span / 1000.0}


rows, status = [], []
done_event = {}
chk = {"n": 0, "bid": 0, "ask": 0, "full": 0, "series_vs_book": 0, "series_vs_book_ok": 0}
gjson = []
for tg in groups:
    G = Grp(tg)
    gjson.append({"hours": tg, "g0": G.g0, "g1": G.g1})
    cand = np.nonzero((MK.start_ms.to_numpy() <= G.g1) & (MK.start_ms.to_numpy() + 3 * H >= G.g0))[0]
    # book-type row receive times per market (either token), for the alive tests
    allrt = {}
    for arr, lag_i in ((G.pc, 1), (G.bba, 1), (G.sn, 1)):
        a_ = arr[2].astype(np.int64) // 2; r_ = (arr[0] + arr[1]).astype(np.int64)
        for m_, idx in Grp._idx(a_).items():
            allrt.setdefault(m_, []).append(r_[idx])
    allrt = {m_: np.sort(np.concatenate(v)) for m_, v in allrt.items()}
    for m in cand:
        m = int(m)
        if m in done_event:
            continue
        a0, a1 = 2 * m, 2 * m + 1
        has_open = (a0 in G.open) or (a1 in G.open)
        has_rows = m in allrt
        r = MK.iloc[m]
        s = int(r.start_ms)
        if not (has_open or has_rows):
            status.append({"m": m, "group": tg[0], "status": "no_data"}); continue
        cnt = {}
        for a in (a0, a1):
            cnt[a] = len(G.pc_idx.get(a, ())) * 1_000_000 + len(G.sn_idx.get(a, ())) * 1000 + len(G.bba_idx.get(a, ()))
        astar = a1 if cnt[a1] > cnt[a0] else a0
        mirror = astar == a1
        bk = Book(G, astar)
        tt, bv = bid_series(bk, mirror)
        lo = max(s, G.g0); hi = min(s + 3 * H, G.g1)
        if lo >= hi:
            status.append({"m": m, "group": tg[0], "status": "no_window"}); continue
        b0 = float(bv[np.searchsorted(tt, lo, side="right") - 1])
        left_open = s < G.g0
        tb = None
        if b0 >= BID_MIN - EPS:
            if left_open:
                status.append({"m": m, "group": tg[0], "status": "censored_left_already_settled"}); continue
            tb = s
        else:
            i1 = int(np.searchsorted(tt, lo, side="right"))
            j = np.nonzero((tt[i1:] < hi) & (bv[i1:] >= BID_MIN - EPS))[0]
            if len(j):
                tb = int(tt[i1 + j[0]])
        if tb is None:
            status.append({"m": m, "group": tg[0], "status": "no_crossing", "left_open": left_open}); continue
        q = tb + GUARD + DELAY
        if q > G.g1:
            status.append({"m": m, "group": tg[0], "status": "censored_right", "left_open": left_open, "t_b": tb}); continue
        done_event[m] = True
        status.append({"m": m, "group": tg[0], "status": "event", "left_open": left_open, "t_b": tb})
        # exact replay check at t_b
        bids, asks, _ = bk.at(tb)
        sbid_tb = max(sw(bids, asks, mirror)[0]) if sw(bids, asks, mirror)[0] else 0.0
        chk["series_vs_book"] += 1; chk["series_vs_book_ok"] += int(sbid_tb >= BID_MIN - EPS)
        bidsg, asksg, _ = bk.at(tb + GUARD)
        sbg, sag = sw(bidsg, asksg, mirror)
        bid_g = max(sbg) if sbg else 0.0
        guard = bid_g >= BID_MIN - EPS
        res_t, res_w = G.res.get(m, (None, None))
        res0 = float(r.result0) if not pd.isna(r.result0) else np.nan
        cl = close_ms(r)
        if cl is None:
            cl = s + int(3.5 * H); cl_src = "start+3.5h"
        else:
            cl_src = "gamma_closedTime"
        row = {"m": m, "slug": r.slug, "event": r.event, "ltype": r.ltype, "fam": r.fam, "start_ms": s, "t_b_ms": tb, "q_ms": q, "g0": G.g0, "g1": G.g1,
               "left_open": left_open, "bid_at_guard": bid_g, "guard": bool(guard), "rate": float(r.fee_rate), "result0": res0,
               "close_ms": cl, "close_src": cl_src, "sbid_at_tb_book": sbid_tb, "res_row_ms": res_t if res_t is not None else np.nan,
               "resolved_before_q": bool(res_t is not None and res_t <= q), "mirror": bool(mirror)}
        ar = allrt.get(m, np.zeros(0, np.int64))
        row["alive60"] = bool(((ar >= q - 60000) & (ar <= q)).any())
        row["around60"] = bool(((ar >= q - 30000) & (ar <= q + 30000)).any())
        row["n_rows_q_pm30"] = int(((ar >= q - 30000) & (ar <= q + 30000)).sum())
        if guard:
            b, a_, _ = bk.at(q)
            sb, sa = sw(b, a_, mirror)
            rbb, rba = bk.recorded(q)
            if mirror:
                rbb, rba = 1 - rba, 1 - rbb
            bbq = max(sb) if sb else 0.0; baq = min(sa) if sa else 1.0
            okb = abs(bbq - rbb) < 1e-6; oka = abs(baq - rba) < 1e-6
            chk["n"] += 1; chk["bid"] += int(okb); chk["ask"] += int(oka); chk["full"] += int(okb and oka)
            row.update({"bid_q": bbq, "ask_q": min(sa) if sa else np.nan, "rec_bid": rbb, "rec_ask": rba, "chk_ok": bool(okb and oka),
                        "depth99_usd": depth(sa, CAP), "depth995_usd": depth(sa, CAP2), "has_ask": bool(sa)})
            lv99 = sorted((p, z) for p, z in sa.items() if p <= CAP + EPS)
            lv995 = sorted((p, z) for p, z in sa.items() if p <= CAP2 + EPS)
            for B in (50, 500):
                for nm, lv in (("99", lv99), ("995", lv995)):
                    sh, cost, fee = buy(lv, float(B), float(r.fee_rate))
                    pay = sh * res0 if not np.isnan(res0) else np.nan
                    row[f"b{B}_c{nm}_sh"] = sh; row[f"b{B}_c{nm}_cost"] = cost; row[f"b{B}_c{nm}_fee"] = fee
                    row[f"b{B}_c{nm}_net"] = pay - cost - fee if not np.isnan(pay) else np.nan
            # info moments
            for k in (90, 300, 600):
                tq = tb + k * 1000
                if tq <= G.g1:
                    b2, a2, _ = bk.at(tq)
                    sb2, sa2 = sw(b2, a2, mirror)
                    row[f"ask_{k}"] = min(sa2) if sa2 else np.nan
                    row[f"bid_{k}"] = max(sb2) if sb2 else 0.0
                    row[f"depth99_{k}"] = depth(sa2, CAP)
                else:
                    row[f"ask_{k}"] = row[f"bid_{k}"] = row[f"depth99_{k}"] = np.nan
            T = min(cl - 300000, G.g1)
            if T > q:
                w = walk(bk, mirror, q, T)
            else:
                w = {"twm_ask": np.nan, "twm_ask_cover": np.nan, "twm_depth": np.nan, "min_bid_after": np.nan, "last_bid": np.nan, "span_s": 0.0}
            row.update({k: v for k, v in w.items()})
            row["walk_end_ms"] = T
    # one row per event
        rows.append(row)
    del G
ev = pd.DataFrame(rows)
ev.to_parquet(f"{OUT}/events.parquet", index=False)
pd.DataFrame(status).to_parquet(f"{OUT}/markets_status.parquet", index=False)
json.dump({"groups": gjson, "chk": chk}, open(f"{OUT}/groups.json", "w"))
print("events", len(ev), "guard", int(ev.guard.sum()) if len(ev) else 0, "chk", chk)
print(pd.DataFrame(status).status.value_counts().to_dict())
