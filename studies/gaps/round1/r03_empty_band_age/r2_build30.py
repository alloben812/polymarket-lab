"""Step 6 phase B: rebuild the YES-token book of every candidate market of one shard on a 30-second grid, day by day
(state carried), and derive per minute what the quoter needs (weather protocol 4.2-4.5, generalised): quote prices for
the four placements (k = 0, 1, 2 ticks behind the best bid; 'h' = half band), band checks, reward shares at the
t_m + 30 s sample for the three liveness cases (bound C and one-maker C'), share at t_m (account ranking), competitors'
score, extreme print prices per half minute, mids at every minute boundary, prints, and quality counters.

usage: python3 -I s4_build.py <shard> <nshards> <day> [<day> ...]     (days in order; state saved per day in build/state)
Reads data/rewards_yield_map/ext/<tag>.ev.s<j>.parquet, .bk.s<j>.parquet, opening.parquet, params.json, candidates.json.
Writes data/rewards_yield_map/build/min_<day>.s<j>.parquet (in-universe market-minutes, explicit schema),
mid_<day>.s<j>.npy (+ cis), prints_<day>.s<j>.parquet, md_<day>.s<j>.parquet (market-day facts), qc_<day>.s<j>.json.
"""
import datetime as dt, json, os, pickle, sys, time
import numpy as np, pandas as pd, pyarrow as pa, pyarrow.parquet as pq
import os as _os
REPO = _os.path.abspath(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "../../../.."))

ROOT = REPO + "/data/rewards_yield_map"
EXT = ROOT + "/ext"; BLD = REPO + "/data/r03_empty_band_age/build30"; PREVBLD = ROOT + "/build"
os.makedirs(BLD + "/state", exist_ok=True)
NL = 1001
NS = 2880
PL = ("0", "1", "2", "h")

params = json.load(open(REPO + "/data/r03_empty_band_age/params30.json"))
cands = json.load(open(ROOT + "/candidates.json"))
CIDS = sorted(cands)
J = int(sys.argv[1]); NSH = int(sys.argv[2]); DAYS = sys.argv[3:]
MY = [i for i in range(len(CIDS)) if i % NSH == J]
MYPOS = {ci: li for li, ci in enumerate(MY)}


def ffill0(M):
    n = M.shape[0]
    idx = np.where(~np.isnan(M), np.arange(n, dtype=np.int32)[:, None], 0)
    np.maximum.accumulate(idx, axis=0, out=idx)
    return np.take_along_axis(M, idx, axis=0)


def best_bid_idx(mask):
    r = mask[:, ::-1]
    a = r.argmax(axis=1)
    return np.where(r.any(axis=1), NL - 1 - a, -1)


def best_ask_idx(mask):
    a = mask.argmax(axis=1)
    return np.where(mask.any(axis=1), a, NL)


def side_score(M, mid, v_idx, msz, bid, off):
    if bid:
        base = np.floor(mid).astype(np.int64); lv = base[:, None] - off[None, :]; s = mid[:, None] - lv
    else:
        base = np.ceil(mid).astype(np.int64); lv = base[:, None] + off[None, :]; s = lv - mid[:, None]
    okl = (lv >= 0) & (lv < NL) & (s >= 0) & (s < v_idx[:, None])
    sz = np.take_along_axis(M, np.clip(lv, 0, NL - 1), axis=1)
    okl &= sz >= msz[:, None]
    w = ((v_idx[:, None] - s) / v_idx[:, None]) ** 2
    return np.where(okl, sz * w, 0.0).sum(axis=1)


def shares(B, A, abb, aba, qb, qa, live_b, live_a, v_idx, msz, valid, off):
    amb = np.where(live_b, np.maximum(abb, qb), abb).astype(float)
    ama = np.where(live_a, np.minimum(aba, qa), aba).astype(float)
    have = (amb >= 0) & (ama <= NL - 1) & valid & (v_idx > 0) & ~np.isnan(qb) & ~np.isnan(qa)
    midz = np.where(have, (amb + ama) / 2.0, 500.0)
    vz = np.where(v_idx > 0, v_idx, 1.0)
    q1c = side_score(B, midz, vz, msz, True, off)
    q2c = side_score(A, midz, vz, msz, False, off)
    qbz = np.nan_to_num(qb, nan=-1e9); qaz = np.nan_to_num(qa, nan=1e9)
    sb = midz - qbz; sa = qaz - midz
    q1u = np.where(live_b & (sb >= 0) & (sb < vz) & (qbz < ama), msz * ((vz - sb) / vz) ** 2, 0.0)
    q2u = np.where(live_a & (sa >= 0) & (sa < vz) & (qaz > amb), msz * ((vz - sa) / vz) ** 2, 0.0)
    inner = (midz >= 100.0) & (midz <= 900.0)
    lo_u, hi_u = np.minimum(q1u, q2u), np.maximum(q1u, q2u)
    qu = np.where(inner, np.maximum(lo_u, hi_u / 3.0), lo_u)
    lo_c, hi_c = np.minimum(q1c, q2c), np.maximum(q1c, q2c)
    c_cons = np.where(inner, lo_c + (hi_c - lo_c) / 3.0, lo_c)
    c_one = np.where(inner, np.maximum(lo_c, hi_c / 3.0), lo_c)
    with np.errstate(invalid="ignore", divide="ignore"):
        sh = np.where(have & (qu > 0), qu / (qu + c_cons), 0.0)
        sh1 = np.where(have & (qu > 0), qu / (qu + c_one), 0.0)
    return sh, sh1, np.where(have, c_cons, np.nan)


def load_hours(day, sub=None):
    evs, bks = [], []
    flt = [("ci", "in", [int(x) for x in sub])] if sub is not None else None
    for h in range(24):
        tag = f"{day}T{h:02d}"
        f = f"{EXT}/{tag}.ev.s{J}.parquet"
        if not os.path.exists(f"{EXT}/{tag}.done.json"):
            continue
        e = pq.read_table(f, filters=flt).to_pandas()
        e["hour"] = np.int8(h)
        for c in ("price", "size", "best_bid", "best_ask", "new_tick"):
            e[c] = e[c].astype(np.float32)
        evs.append(e)
        b = pq.read_table(f"{EXT}/{tag}.bk.s{J}.parquet", filters=flt).to_pandas(); b["hour"] = np.int8(h)
        bks.append(b)
    nh = len(evs)
    E = pd.concat(evs, ignore_index=True) if evs else None
    B = pd.concat(bks, ignore_index=True) if bks else None
    return nh, E, B


MIN_SCHEMA = None


def to_table(df):
    fields = []
    for c in df.columns:
        dtp = df[c].dtype
        t = {np.dtype("int32"): pa.int32(), np.dtype("int64"): pa.int64(), np.dtype("float32"): pa.float32(),
             np.dtype("float64"): pa.float64(), np.dtype("bool"): pa.bool_(), np.dtype("int16"): pa.int16(), np.dtype("int8"): pa.int8()}[dtp]
        fields.append((c, t))
    return pa.Table.from_pandas(df, schema=pa.schema(fields), preserve_index=False)


def initial_state(op, ci):
    st = {"bid": np.full(NL, np.nan, np.float32), "ask": np.full(NL, np.nan, np.float32), "known": False, "tick1": False,
          "rep": None, "last_ts": 0, "snap_ts": -1}
    if op is None:
        return st
    rows = op[op.ci == ci]
    if not len(rows):
        return st
    rr = rows[rows.isno == 0]
    r = rr.iloc[0] if len(rr) else rows.iloc[0]
    isno = bool(r.isno == 1)
    vb = np.zeros(NL, np.float32); va = np.zeros(NL, np.float32)
    bp = np.rint(np.asarray(r.bid_px, float) * 1000).astype(np.int64); bs = np.asarray(r.bid_sz, np.float32)
    ap = np.rint(np.asarray(r.ask_px, float) * 1000).astype(np.int64); az = np.asarray(r.ask_sz, np.float32)
    okb = (bp >= 0) & (bp < NL); oka = (ap >= 0) & (ap < NL)
    if isno:
        va[1000 - bp[okb]] = bs[okb]; vb[1000 - ap[oka]] = az[oka]
    else:
        vb[bp[okb]] = bs[okb]; va[ap[oka]] = az[oka]
    st["bid"], st["ask"] = vb, va
    st["known"] = True
    st["snap_ts"] = int(r["asof"])
    if r["tick"] == r["tick"] and r["tick"] < 0.005:
        st["tick1"] = True
    return st


def process_day(date, states, op):
    d0 = dt.datetime.strptime(date, "%Y-%m-%d").replace(tzinfo=dt.timezone.utc)
    day0 = int(d0.timestamp() * 1000)
    S = day0 + 30_000 * np.arange(NS, dtype=np.int64)
    qc = {"date": date, "shard": J, "hours": 0, "markets_with_rows": 0, "rows": 0,
          "print_side": {"bid_at_or_below_mid": 0, "bid_above_mid": 0, "ask_at_or_above_mid": 0, "ask_below_mid": 0}}
    mids = np.full((len(MY), 1440), np.nan, np.float32)
    out_rows, prints, mdays = [], [], []
    n_inst = n_valid = n_qc_bad = n_unknown = n_cmp = 0
    in_day = True   # RND1-03 edit (b)
    NSUB = 4
    for sub in range(NSUB):
      SUBM = MY[sub::NSUB]
      nh, E, Bk = load_hours(date, SUBM)
      qc["hours"] = nh
      qc["rows"] += 0 if E is None else len(E)
      fg, bg = {}, {}
      if E is not None and len(E):
        E = E.sort_values("ci", kind="stable")
        civ = E.ci.values
        cuts = np.flatnonzero(np.diff(civ)) + 1
        st_ = np.concatenate([[0], cuts]); en_ = np.concatenate([cuts, [len(E)]])
        fg = {int(civ[a]): (a, z) for a, z in zip(st_, en_)}
      if Bk is not None and len(Bk):
        bg = {int(k): g for k, g in Bk.groupby("ci", sort=False)}
      for ci in SUBM:
        li = MYPOS[ci]
        cid = CIDS[ci]
        p = params.get(cid, {}).get(date) if in_day else None
        if ci not in states:
            states[ci] = initial_state(op, ci)
        st = states[ci]
        g = E.iloc[slice(*fg[ci])] if ci in fg else None
        b = bg.get(ci)
        if g is None and b is None and not st["known"]:
            continue
        MB = np.full((NS + 2, NL), np.nan, np.float32); MA = np.full((NS + 2, NL), np.nan, np.float32)
        MB[0] = st["bid"]; MA[0] = st["ask"]
        ev_ts, ev_rts, ev_cls, ev_ro, ev_side, ev_lvl, ev_sz = [], [], [], [], [], [], []
        first_snap = None; snap_rts = None
        if b is not None and len(b):
            for r in b.itertuples(index=False):
                isno = bool(r.isno)
                bp = np.rint(np.asarray(r.bid_px, float) * 1000).astype(np.int64); bs = np.asarray(r.bid_sz, np.float32)
                ap = np.rint(np.asarray(r.ask_px, float) * 1000).astype(np.int64); az = np.asarray(r.ask_sz, np.float32)
                okb = (bp >= 0) & (bp < NL); oka = (ap >= 0) & (ap < NL)
                vb = np.zeros(NL, np.float32); va = np.zeros(NL, np.float32)
                if isno:
                    va[1000 - bp[okb]] = bs[okb]; vb[1000 - ap[oka]] = az[oka]
                else:
                    vb[bp[okb]] = bs[okb]; va[ap[oka]] = az[oka]
                for sd, vec in ((0, vb), (1, va)):
                    ev_ts.append(np.full(NL, r.ts, np.int64)); ev_rts.append(np.full(NL, r.rts, np.int64)); ev_cls.append(np.zeros(NL, np.int8))
                    ev_ro.append(np.full(NL, r.ro, np.int64)); ev_side.append(np.full(NL, sd, np.int8))
                    ev_lvl.append(np.arange(NL, dtype=np.int64)); ev_sz.append(vec)
            first_snap = int(b.rts.min())
            snap_rts = np.sort(b.rts.values.astype(np.int64))
        pc = tr = tk = fd = None
        if g is not None:
            qc["markets_with_rows"] += 1
            et = g.et.values
            pc = g[et == 0]; tr = g[et == 1]; tk = g[et == 2]; fd = g[(et == 0) | (et == 3)]
            if len(pc):
                isno = pc.isno.values
                px = np.rint(pc.price.values.astype(np.float64) * 1000).astype(np.int64)
                buy = pc.buy.values
                lvl = np.where(isno, 1000 - px, px)
                sd = np.where(isno, buy, ~buy).astype(np.int8)
                ev_ts.append(pc.ts.values.astype(np.int64)); ev_rts.append(pc.rts.values.astype(np.int64)); ev_cls.append(np.ones(len(pc), np.int8))
                ev_ro.append(pc.ro.values.astype(np.int64)); ev_side.append(sd); ev_lvl.append(lvl); ev_sz.append(pc["size"].values.astype(np.float32))
        if ev_ts:
            e_ts = np.concatenate(ev_ts); e_rts = np.concatenate(ev_rts); e_cls = np.concatenate(ev_cls); e_ro = np.concatenate(ev_ro)
            e_side = np.concatenate(ev_side); e_lvl = np.concatenate(ev_lvl); e_sz = np.concatenate(ev_sz)
            o = np.lexsort((e_ro, e_cls, e_ts))                     # venue time; snapshots before changes; row_ordinal in a type
            e_rts, e_side, e_lvl, e_sz = e_rts[o], e_side[o], e_lvl[o], e_sz[o]
            okl = (e_lvl >= 0) & (e_lvl < NL)
            pos = np.searchsorted(S, e_rts, side="left") + 1           # visible from the first instant at/after receive time
            pos = np.clip(pos, 1, NS + 1)
            mb = okl & (e_side == 0); ma = okl & (e_side == 1)
            MB[pos[mb], e_lvl[mb]] = e_sz[mb]
            MA[pos[ma], e_lvl[ma]] = e_sz[ma]
            st["last_ts"] = max(st["last_ts"], int(e_ts.max()))
        MB = ffill0(MB); MA = ffill0(MA)
        known = np.full(NS, st["known"])
        if first_snap is not None:
            known |= S >= first_snap
        carry_b = np.nan_to_num(MB[NS + 1], nan=0.0).copy(); carry_a = np.nan_to_num(MA[NS + 1], nan=0.0).copy()
        Bm = MB[1:NS + 1]; Am = MA[1:NS + 1]
        Bz = np.nan_to_num(Bm, nan=0.0); Az = np.nan_to_num(Am, nan=0.0)
        del MB, MA, Bm, Am
        bb = best_bid_idx(Bz > 0); ba = best_ask_idx(Az > 0)
        # feed-reported best (YES terms): last price_change / best_bid_ask row received at or before the instant
        if fd is not None and len(fd):
            isno = fd.isno.values
            pbb = np.rint(np.nan_to_num(fd.best_bid.values.astype(np.float64), nan=0.0) * 1000)
            pba = np.rint(np.nan_to_num(fd.best_ask.values.astype(np.float64), nan=1.0) * 1000)
            rb = np.where(isno, 1000 - pba, pbb); ra = np.where(isno, 1000 - pbb, pba)
            o2 = np.lexsort((fd.ro.values, fd.ts.values))
            pts = fd.rts.values[o2].astype(np.int64); rb = rb[o2]; ra = ra[o2]
            o3 = np.argsort(pts, kind="stable"); pts = pts[o3]; rb = rb[o3]; ra = ra[o3]
            j = np.searchsorted(pts, S, side="right") - 1
            has = j >= 0
            rbs = np.where(has, rb[np.clip(j, 0, None)], np.nan); ras = np.where(has, ra[np.clip(j, 0, None)], np.nan)
            lts = np.where(has, pts[np.clip(j, 0, None)], -1)
            if st["rep"] is not None:
                rbs = np.where(has, rbs, st["rep"][0]); ras = np.where(has, ras, st["rep"][1]); lts = np.where(has, lts, st["rep"][2])
            st["rep"] = (float(rb[-1]), float(ra[-1]), int(pts[-1]))
        elif st["rep"] is not None:
            rbs = np.full(NS, st["rep"][0]); ras = np.full(NS, st["rep"][1]); lts = np.full(NS, st["rep"][2])
        else:
            rbs = np.full(NS, np.nan); ras = np.full(NS, np.nan); lts = np.full(NS, -1)
        if snap_rts is not None:
            jb = np.searchsorted(snap_rts, S, side="right") - 1
            lsnap = np.where(jb >= 0, snap_rts[np.clip(jb, 0, None)], st["snap_ts"])
            st["snap_ts"] = int(snap_rts[-1])
        else:
            lsnap = np.full(NS, st["snap_ts"])
        cmp_ = (lts > lsnap) & ~np.isnan(rbs)
        bbz = np.where(bb < 0, 0, bb); baz = np.where(ba > 1000, 1000, ba)
        rep_ok = ~cmp_ | ((np.nan_to_num(rbs) == bbz) & (np.nan_to_num(ras) == baz))
        valid = known & (bb >= 1) & (ba <= 999) & (bb < ba) & rep_ok
        n_inst += NS; n_valid += int(valid.sum()); n_qc_bad += int((known & ~rep_ok).sum()); n_unknown += int((~known).sum())
        n_cmp += int((known & cmp_).sum())
        offgrid = ((Bz[:, np.arange(NL) % 10 != 0] > 0).any(axis=1)) | ((Az[:, np.arange(NL) % 10 != 0] > 0).any(axis=1))
        t1 = np.maximum.accumulate(offgrid | st["tick1"])
        if tk is not None and len(tk):
            for r in tk.sort_values("ts").itertuples(index=False):
                if r.new_tick == r.new_tick:
                    if r.new_tick < 0.005:
                        t1 = t1 | (S >= r.rts)
                    else:
                        t1 = t1 & ~((S >= r.rts) & ~offgrid)
        tick = np.where(t1, 1, 10)
        st["bid"] = carry_b; st["ask"] = carry_a
        st["known"] = bool(known[-1])
        st["tick1"] = bool(t1[-1])
        ev = np.arange(0, NS, 2); od = ev + 1
        mids[li] = np.where(valid[ev], (bb[ev] + ba[ev]) / 2000.0, np.nan)
        # prints (all markets, all days): YES price, side, venue time
        if tr is not None and len(tr):
            isno = tr.isno.values
            px = np.rint(tr.price.values.astype(np.float64) * 1000)
            ypx = np.where(isno, 1000 - px, px)
            buy = tr.buy.values
            bidside = np.where(isno, buy, ~buy)
            tts = tr.ts.values.astype(np.int64)
            prints.append(pd.DataFrame({"ci": np.full(len(tr), ci, np.int32), "ts": tts, "ypx": ypx.astype(np.int16),
                                        "size": tr["size"].values.astype(np.float32), "bidside": bidside.astype(bool)}))
            jj = np.searchsorted(S, tts, side="right") - 1          # last instant at or before the print
            okj = (jj >= 0) & valid[np.clip(jj, 0, NS - 1)]
            mid_at = (bb[np.clip(jj, 0, NS - 1)] + ba[np.clip(jj, 0, NS - 1)]) / 2.0
            ps = qc["print_side"]
            ps["bid_at_or_below_mid"] += int((okj & bidside & (ypx <= mid_at)).sum()); ps["bid_above_mid"] += int((okj & bidside & (ypx > mid_at)).sum())
            ps["ask_at_or_above_mid"] += int((okj & ~bidside & (ypx >= mid_at)).sum()); ps["ask_below_mid"] += int((okj & ~bidside & (ypx < mid_at)).sum())
        if p is None or p["rate"] < 20 or p["msz"] <= 0 or p["v"] <= 0:
            continue
        # universe cost test at the first valid minute of the day: min size x (YES bid + NO bid)
        vq = np.flatnonzero(valid[ev])
        if not len(vq):
            mdays.append((ci, date, p["rate"], p["msz"], p["v"], np.nan, -1, 0)); continue
        f0 = ev[vq[0]]
        cost = p["msz"] * (bb[f0] + (1000 - ba[f0])) / 1000.0
        mdays.append((ci, date, p["rate"], p["msz"], p["v"], float(cost), int(vq[0]), int(valid[ev].sum())))
        if cost > 200:
            continue
        minbid = np.full(NS, np.inf); maxask = np.full(NS, -np.inf); nprint = np.zeros(NS, np.int32)
        if tr is not None and len(tr):
            j = np.ceil((tts - day0) / 30_000.0).astype(np.int64) - 1
            okj = (j >= 0) & (j < NS)
            np.minimum.at(minbid, j[okj & bidside], ypx[okj & bidside])
            np.maximum.at(maxask, j[okj & ~bidside], ypx[okj & ~bidside])
            np.add.at(nprint, j[okj], 1)
        msz = np.full(1440, p["msz"]); v_idx = np.full(1440, p["v"] * 10.0)
        off = np.arange(0, int(np.ceil(p["v"] * 10.0)) + 2)
        mszq = msz
        abb_q = best_bid_idx(Bz[ev] >= mszq[:, None]); aba_q = best_ask_idx(Az[ev] >= mszq[:, None])
        abb_s = best_bid_idx(Bz[od] >= mszq[:, None]); aba_s = best_ask_idx(Az[od] >= mszq[:, None])
        rec = {"ci": np.full(1440, ci, np.int32), "minute": (day0 // 60_000 + np.arange(1440)).astype(np.int64),
               "R": np.full(1440, p["rate"], np.float32), "msz": msz.astype(np.float32), "v": np.full(1440, p["v"], np.float32),
               "bb": bb[ev].astype(np.int16), "ba": ba[ev].astype(np.int16), "tick": tick[ev].astype(np.int16),
               "valid_q": valid[ev], "valid_s": valid[od],
               "minbid0": minbid[ev].astype(np.float32), "minbid1": minbid[od].astype(np.float32),
               "maxask0": maxask[ev].astype(np.float32), "maxask1": maxask[od].astype(np.float32),
               "nprint": (nprint[ev] + nprint[od]).astype(np.int32)}
        T = np.ones(1440, bool); Fz = np.zeros(1440, bool)
        bbq = bb[ev].astype(float); baq = ba[ev].astype(float); tq = tick[ev].astype(float)
        for k in PL:
            if k == "h":
                have = valid[ev] & (abb_q >= 0) & (aba_q <= NL - 1)
                amid = (abb_q + aba_q) / 2.0
                qb = np.floor((amid - v_idx / 2.0) / tq + 1e-9) * tq
                qa = np.ceil((amid + v_idx / 2.0) / tq - 1e-9) * tq
                post = (qb < baq) & (qa > bbq)                       # never cross the book (no taker quote)
                qb = np.where(have & post, qb, np.nan); qa = np.where(have & post, qa, np.nan)
            else:
                kk = int(k)
                qb = bbq - kk * tq; qa = baq + kk * tq
            price_ok = valid[ev] & ~np.isnan(qb) & (np.nan_to_num(qb, nan=-1) >= tq) & (np.nan_to_num(qa, nan=2000) <= 1000 - tq)
            qbz = np.nan_to_num(qb, nan=-1e9); qaz = np.nan_to_num(qa, nan=1e9)
            mid2 = (np.maximum(abb_q, qbz) + np.minimum(aba_q, qaz)) / 2.0
            in_both = price_ok & (mid2 - qbz < v_idx) & (qaz - mid2 < v_idx)
            mid_b = (np.maximum(abb_q, qbz) + aba_q) / 2.0
            in_bid = price_ok & (aba_q <= NL - 1) & (mid_b - qbz < v_idx) & (mid_b - qbz >= 0)
            mid_a = (abb_q + np.minimum(aba_q, qaz)) / 2.0
            in_ask = price_ok & (abb_q >= 0) & (qaz - mid_a < v_idx) & (qaz - mid_a >= 0)
            vs = valid[od]
            sh_both, sh1_both, c_s = shares(Bz[od], Az[od], abb_s, aba_s, qb, qa, T, T, v_idx, msz, vs, off)
            sh_bid, sh1_bid, _ = shares(Bz[od], Az[od], abb_s, aba_s, qb, qa, T, Fz, v_idx, msz, vs, off)
            sh_ask, sh1_ask, _ = shares(Bz[od], Az[od], abb_s, aba_s, qb, qa, Fz, T, v_idx, msz, vs, off)
            sh0, _, _ = shares(Bz[ev], Az[ev], abb_q, aba_q, qb, qa, T, T, v_idx, msz, valid[ev], off)
            f32 = lambda x: np.asarray(x, np.float32)
            rec.update({f"qb{k}": f32(qb), f"qa{k}": f32(qa), f"in_both{k}": in_both, f"in_bid{k}": in_bid, f"in_ask{k}": in_ask,
                        f"sh_both{k}": f32(sh_both), f"sh_bid{k}": f32(sh_bid), f"sh_ask{k}": f32(sh_ask),
                        f"sh1_both{k}": f32(sh1_both), f"sh1_bid{k}": f32(sh1_bid), f"sh1_ask{k}": f32(sh1_ask), f"sh0_{k}": f32(sh0),
                        f"comp{k}": f32(c_s)})
        out_rows.append(pd.DataFrame(rec))
    qc.update(instants=n_inst, valid_pct=round(100 * n_valid / max(n_inst, 1), 3), qc_mismatch_pct=round(100 * n_qc_bad / max(n_inst, 1), 3),
              unknown_pct=round(100 * n_unknown / max(n_inst, 1), 3), compared_pct=round(100 * n_cmp / max(n_inst, 1), 3))
    return mids, out_rows, prints, mdays, qc


if __name__ == "__main__":
    op = pq.read_table(EXT + "/opening.parquet").to_pandas()
    for date in DAYS:
        t0 = time.time()
        prev = (dt.datetime.strptime(date, "%Y-%m-%d") - dt.timedelta(days=1)).strftime("%Y-%m-%d")
        sf = f"{PREVBLD}/state/{prev}.s{J}.pkl"
        states = pickle.load(open(sf, "rb")) if os.path.exists(sf) else {}
        if date != "2026-11-26" and not states:
            print("WARNING: no carried state for", date, flush=True)
        mids, rows, prints, mdays, qc = process_day(date, states, op if date == "2026-11-26" else None)
        np.save(f"{BLD}/mid_{date}.s{J}.npy", mids)
        np.save(f"{BLD}/cis.s{J}.npy", np.array(MY, np.int32))
        if rows:
            D = pd.concat(rows, ignore_index=True)
            pq.write_table(to_table(D), f"{BLD}/min_{date}.s{J}.parquet", compression="zstd")
            qc["rows_out"] = len(D); qc["valid_q_pct_out"] = round(100 * float(D.valid_q.mean()), 3)
        P = pd.concat(prints, ignore_index=True) if prints else pd.DataFrame({"ci": np.zeros(0, np.int32), "ts": np.zeros(0, np.int64),
                                                                              "ypx": np.zeros(0, np.int16), "size": np.zeros(0, np.float32), "bidside": np.zeros(0, bool)})
        pq.write_table(to_table(P), f"{BLD}/prints_{date}.s{J}.parquet")
        MD = pd.DataFrame(mdays, columns=["ci", "date", "R", "msz", "v", "cost", "first_valid_min", "valid_minutes"])
        MD = MD.astype({"ci": np.int32, "R": np.float64, "msz": np.float64, "v": np.float64, "cost": np.float64, "first_valid_min": np.int32, "valid_minutes": np.int32})
        sch = pa.schema([("ci", pa.int32()), ("date", pa.string()), ("R", pa.float64()), ("msz", pa.float64()), ("v", pa.float64()),
                         ("cost", pa.float64()), ("first_valid_min", pa.int32()), ("valid_minutes", pa.int32())])
        pq.write_table(pa.Table.from_pandas(MD, schema=sch, preserve_index=False), f"{BLD}/md_{date}.s{J}.parquet")
        pickle.dump(states, open(f"{BLD}/state/{date}.s{J}.pkl", "wb"))
        json.dump({c: s["last_ts"] for c, s in states.items()}, open(f"{BLD}/last_ts_{date}.s{J}.json", "w"))
        qc["seconds"] = round(time.time() - t0)
        json.dump(qc, open(f"{BLD}/qc_{date}.s{J}.json", "w"))
        print(json.dumps(qc), flush=True)
