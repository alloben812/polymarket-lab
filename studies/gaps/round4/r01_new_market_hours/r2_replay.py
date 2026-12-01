"""R4-01 step B: replay of the books of the worklist (market, day) pairs with s4_build.py's own replay code (30 s grid, receive-time
clock, quality gate), reduced to the output per minute boundary: valid (quality gate and two-sided, as valid_q), best YES bid and best
YES ask with displayed size >= msz (adjusted best prices, 0.001 units; -1 / 1001 when none), plain best bid / ask.
usage: python3 -I r2_replay.py [stop_hhmm]   (resumable: pairs done are skipped)"""
import datetime as dt, json, os, pickle, sys, time
import numpy as np, pandas as pd, pyarrow as pa, pyarrow.parquet as pq
import os as _os
LAB = _os.path.normpath(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "../../../..")); R0 = LAB + "/data/rewards_yield_map"; EXT = R0 + "/ext"; BLD = R0 + "/build"
OUT = LAB + "/data/round4_r01_new_market_hours"; os.makedirs(OUT + "/replay", exist_ok=True)
NL = 1001; NS = 2880
STOP = sys.argv[1] if len(sys.argv) > 1 else "06:12"
DAYS = ["2026-11-26", "2026-11-27", "2026-11-28", "2026-11-29", "2026-11-30"]
W = pd.read_parquet(OUT + "/worklist.parquet")
FACTS = {int(k): v for k, v in json.load(open(OUT + "/facts.json")).items()}
REC0 = dt.datetime(2026, 11, 26, tzinfo=dt.timezone.utc).timestamp()
op = pq.read_table(EXT + "/opening.parquet").to_pandas()


def ffill0(M):
    n = M.shape[0]
    idx = np.where(~np.isnan(M), np.arange(n, dtype=np.int32)[:, None], 0)
    np.maximum.accumulate(idx, axis=0, out=idx)
    return np.take_along_axis(M, idx, axis=0)


def best_bid_idx(mask):
    r = mask[:, ::-1]; a = r.argmax(axis=1)
    return np.where(r.any(axis=1), NL - 1 - a, -1)


def best_ask_idx(mask):
    a = mask.argmax(axis=1)
    return np.where(mask.any(axis=1), a, NL)


def initial_state(op, ci):
    st = {"bid": np.full(NL, np.nan, np.float32), "ask": np.full(NL, np.nan, np.float32), "known": False, "tick1": False,
          "rep": None, "last_ts": 0, "snap_ts": -1}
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
    st["bid"], st["ask"] = vb, va; st["known"] = True; st["snap_ts"] = int(r["asof"])
    if r["tick"] == r["tick"] and r["tick"] < 0.005:
        st["tick1"] = True
    return st


def load_hours(day, J, sub):
    evs, bks = [], []
    flt = [("ci", "in", [int(x) for x in sub])]
    nh = 0
    for h in range(24):
        tag = f"{day}T{h:02d}"
        if not os.path.exists(f"{EXT}/{tag}.done.json"):
            continue
        e = pq.read_table(f"{EXT}/{tag}.ev.s{J}.parquet", filters=flt).to_pandas(); e["hour"] = np.int8(h)
        for c in ("price", "size", "best_bid", "best_ask", "new_tick"):
            e[c] = e[c].astype(np.float32)
        evs.append(e)
        b = pq.read_table(f"{EXT}/{tag}.bk.s{J}.parquet", filters=flt).to_pandas(); b["hour"] = np.int8(h)
        bks.append(b); nh += 1
    return nh, (pd.concat(evs, ignore_index=True) if evs else None), (pd.concat(bks, ignore_index=True) if bks else None)


def replay(date, st, g, b, msz):
    """copy of s4_build.process_day for one market; returns valid, abb, aba, bb, ba at the 1440 minute boundaries"""
    d0 = dt.datetime.strptime(date, "%Y-%m-%d").replace(tzinfo=dt.timezone.utc)
    day0 = int(d0.timestamp() * 1000)
    S = day0 + 30_000 * np.arange(NS, dtype=np.int64)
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
        first_snap = int(b.rts.min()); snap_rts = np.sort(b.rts.values.astype(np.int64))
    fd = None
    if g is not None:
        et = g.et.values
        pc = g[et == 0]; fd = g[(et == 0) | (et == 3)]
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
        o = np.lexsort((e_ro, e_cls, e_ts))
        e_rts, e_side, e_lvl, e_sz = e_rts[o], e_side[o], e_lvl[o], e_sz[o]
        okl = (e_lvl >= 0) & (e_lvl < NL)
        pos = np.clip(np.searchsorted(S, e_rts, side="left") + 1, 1, NS + 1)
        mb = okl & (e_side == 0); ma = okl & (e_side == 1)
        MB[pos[mb], e_lvl[mb]] = e_sz[mb]; MA[pos[ma], e_lvl[ma]] = e_sz[ma]
    MB = ffill0(MB); MA = ffill0(MA)
    known = np.full(NS, st["known"])
    if first_snap is not None:
        known |= S >= first_snap
    Bz = np.nan_to_num(MB[1:NS + 1], nan=0.0); Az = np.nan_to_num(MA[1:NS + 1], nan=0.0)
    del MB, MA
    bb = best_bid_idx(Bz > 0); ba = best_ask_idx(Az > 0)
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
    elif st["rep"] is not None:
        rbs = np.full(NS, st["rep"][0]); ras = np.full(NS, st["rep"][1]); lts = np.full(NS, st["rep"][2])
    else:
        rbs = np.full(NS, np.nan); ras = np.full(NS, np.nan); lts = np.full(NS, -1)
    if snap_rts is not None:
        jb = np.searchsorted(snap_rts, S, side="right") - 1
        lsnap = np.where(jb >= 0, snap_rts[np.clip(jb, 0, None)], st["snap_ts"])
    else:
        lsnap = np.full(NS, st["snap_ts"])
    cmp_ = (lts > lsnap) & ~np.isnan(rbs)
    bbz = np.where(bb < 0, 0, bb); baz = np.where(ba > 1000, 1000, ba)
    rep_ok = ~cmp_ | ((np.nan_to_num(rbs) == bbz) & (np.nan_to_num(ras) == baz))
    valid = known & (bb >= 1) & (ba <= 999) & (bb < ba) & rep_ok
    ev = np.arange(0, NS, 2)
    abb = best_bid_idx(Bz[ev] >= msz); aba = best_ask_idx(Az[ev] >= msz)
    return valid[ev], abb.astype(np.int16), aba.astype(np.int16), bb[ev].astype(np.int16), ba[ev].astype(np.int16)


def past_stop():
    return time.strftime("%H:%M", time.gmtime()) >= STOP and time.strftime("%H", time.gmtime()) < "12"


order = []
for grp in ("A", "B"):
    sub = W[W.grp == grp]
    keys = sorted(set(zip(sub.shard, sub.di)))
    if grp == "B":
        rng = np.random.default_rng(20261201); rng.shuffle(keys)
    order += [(grp, j, di) for j, di in keys]
t0 = time.time()
for grp, J, di in order:
    f = f"{OUT}/replay/{grp}_s{J}_d{di}.parquet"
    if os.path.exists(f):
        continue
    if past_stop():
        print("STOP time reached before", grp, J, di, flush=True); break
    sub = W[(W.grp == grp) & (W.shard == J) & (W.di == di)]
    date = DAYS[di]
    prev = f"{BLD}/state/{DAYS[di - 1]}.s{J}.pkl" if di > 0 else None
    states = pickle.load(open(prev, "rb")) if prev else {}
    msz_of = dict(zip(sub.ci, sub.msz))
    outs = []
    cis = sorted(sub.ci.tolist())
    for a in range(0, len(cis), 100):
        chunk = cis[a:a + 100]
        nh, E, Bk = load_hours(date, J, chunk)
        fg, bg = {}, {}
        if E is not None and len(E):
            E = E.sort_values("ci", kind="stable"); civ = E.ci.values
            cuts = np.flatnonzero(np.diff(civ)) + 1
            st_ = np.concatenate([[0], cuts]); en_ = np.concatenate([cuts, [len(E)]])
            fg = {int(civ[x]): (x, z) for x, z in zip(st_, en_)}
        if Bk is not None and len(Bk):
            bg = {int(k): gg for k, gg in Bk.groupby("ci", sort=False)}
        for ci in chunk:
            st = states.get(ci)
            if st is None:
                st = (initial_state(op, ci) if not (FACTS[ci]["created"] and FACTS[ci]["created"] >= REC0) else {"bid": np.full(NL, np.nan, np.float32), "ask": np.full(NL, np.nan, np.float32), "known": False, "tick1": False, "rep": None, "last_ts": 0, "snap_ts": -1}) if di == 0 else {"bid": np.full(NL, np.nan, np.float32), "ask": np.full(NL, np.nan, np.float32), "known": False, "tick1": False, "rep": None, "last_ts": 0, "snap_ts": -1}
            st = dict(st)
            g = E.iloc[slice(*fg[ci])] if ci in fg else None
            b = bg.get(ci)
            if g is None and b is None and not st["known"]:
                v = np.zeros(1440, bool); abb = np.full(1440, -1, np.int16); aba = np.full(1440, NL, np.int16); bb = abb.copy(); ba = aba.copy()
            else:
                v, abb, aba, bb, ba = replay(date, st, g, b, float(msz_of[ci]))
            outs.append(pd.DataFrame({"ci": np.int32(ci), "minute_idx": (di * 1440 + np.arange(1440)).astype(np.int32), "valid": v, "abb": abb, "aba": aba, "bb": bb, "ba": ba}))
        del E, Bk
    pd.concat(outs, ignore_index=True).to_parquet(f, index=False)
    print(grp, "shard", J, "day", date, "markets", len(cis), "hours", nh, round(time.time() - t0), "s", flush=True)
print("DONE", time.strftime("%H:%M:%S", time.gmtime()))
