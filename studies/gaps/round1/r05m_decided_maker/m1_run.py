"""RND1-05M step 1: replay of the books of the scored labelled market-days, our two-sided quote at the known value, the model reward
(score and share functions copied unchanged from rewards_yield_map/s4_build.py) and fills against prints.
usage: python3 -I m1_run.py
Reads data/r05_decided_rewarded/{labels.json,mdays.csv}, out/label_vs_settlement.csv of the parent, ext extracts of the rewards yield map.
Writes data/r05m_decided_maker/{minutes.csv,windows.csv,rel.csv}. Settlement is read only in m2_tables.py.
"""
import csv, datetime as dt, json, os, sys, time
import numpy as np, pandas as pd, pyarrow.parquet as pq

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../../.."))
RYM = ROOT + "/data/rewards_yield_map"; EXT = RYM + "/ext"
PAR = ROOT + "/data/r05_decided_rewarded"
OUT = ROOT + "/data/r05m_decided_maker"
PARR = ROOT + "/studies/gaps/round1/r05_decided_rewarded/out"
os.makedirs(OUT, exist_ok=True)
NL = 1001
LIVE_RECENT = 30 * 60 * 1000
OFFSETS = {"T60": 60000, "T600": 600000}
REL_LO, REL_HI = -30, 120          # minutes relative to T, grid of 1 minute (others' score before and after T)

labels = json.load(open(PAR + "/labels.json"))
md = pd.read_csv(PAR + "/mdays.csv")
LAB = {v["ci"]: (cid, v) for cid, v in labels.items()}
lvs = pd.read_csv(PARR + "/label_vs_settlement.csv")
SCORED = set(lvs[lvs.agree.notna()].ci.astype(int))
hours = []
for d in ("26", "27", "28", "29", "30"):
    for h in range(24):
        tag = f"2026-11-{d}T{h:02d}"
        if os.path.exists(f"{EXT}/{tag}.done.json"):
            hours.append(tag)
op = pq.read_table(EXT + "/opening.parquet").to_pandas()


# ---------------------------------------------------------------- copied unchanged from s4_build.py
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


# ---------------------------------------------------------------- replay helpers (logic of r05 s2_replay.py)
def vec_pair(isno, bp, bs, ap, az):
    bp = np.rint(np.asarray(bp, float) * 1000).astype(np.int64); bs = np.asarray(bs, np.float64)
    ap = np.rint(np.asarray(ap, float) * 1000).astype(np.int64); az = np.asarray(az, np.float64)
    okb = (bp >= 0) & (bp < NL); oka = (ap >= 0) & (ap < NL)
    vb = np.zeros(NL); va = np.zeros(NL)
    if isno:
        va[1000 - bp[okb]] = bs[okb]; vb[1000 - ap[oka]] = az[oka]
    else:
        vb[bp[okb]] = bs[okb]; va[ap[oka]] = az[oka]
    return vb, va


def load_chunk(cis):
    evs, bks = [], []
    flt = [("ci", "in", [int(x) for x in cis])]
    for tag in hours:
        for j in range(3):
            evs.append(pq.read_table(f"{EXT}/{tag}.ev.s{j}.parquet", filters=flt).to_pandas())
            bks.append(pq.read_table(f"{EXT}/{tag}.bk.s{j}.parquet", filters=flt).to_pandas())
    return pd.concat(evs, ignore_index=True), pd.concat(bks, ignore_index=True)


def ctime_ms(s):
    return int(pd.Timestamp(s).timestamp() * 1000)


def replay_probes(ci, E, B, probes):
    """state of the YES-term book at each probe time (receive clock). Returns dict t -> state and prints/rows info."""
    ev = E[E.ci == ci]; bk = B[B.ci == ci]
    pc = ev[ev.et == 0]
    px = np.rint(pc.price.values * 1000).astype(np.int64)
    isno = pc.isno.values; buy = pc.buy.values
    lvl = np.where(isno, 1000 - px, px)
    side = np.where(isno, buy, ~buy).astype(np.int8)          # 0 = YES bid, 1 = YES ask
    sz = pc["size"].values
    ts_l = pc.ts.values; rts_l = pc.rts.values; ro_l = pc.ro.values
    items = [(ts_l[i], 1, ro_l[i], rts_l[i], int(side[i]), int(lvl[i]), float(sz[i]), -1) for i in range(len(pc))]
    snaps = []
    for r in bk.itertuples(index=False):
        vb, va = vec_pair(bool(r.isno), r.bid_px, r.bid_sz, r.ask_px, r.ask_sz)
        snaps.append((vb, va))
        items.append((r.ts, 0, r.ro, r.rts, -1, -1, 0.0, len(snaps) - 1))
    tk = ev[ev.et == 2]
    for r in tk.itertuples(index=False):
        items.append((r.ts, 2, r.ro, r.rts, -1, -1, float(r.new_tick), -1))
    items.sort(key=lambda x: (x[0], x[1], x[2]))
    vis = np.maximum.accumulate(np.array([x[3] for x in items], np.int64)) if items else np.zeros(0, np.int64)
    fd = ev[(ev.et == 0) | (ev.et == 3)]
    o2 = np.lexsort((fd.ro.values, fd.ts.values))
    fno = fd.isno.values[o2]
    pbb = np.rint(np.nan_to_num(fd.best_bid.values[o2], nan=0.0) * 1000); pba = np.rint(np.nan_to_num(fd.best_ask.values[o2], nan=1.0) * 1000)
    rb = np.where(fno, 1000 - pba, pbb); ra = np.where(fno, 1000 - pbb, pba)
    fts = fd.rts.values[o2].astype(np.int64)
    o3 = np.argsort(fts, kind="stable"); fts = fts[o3]; rb = rb[o3]; ra = ra[o3]
    snap_rts = np.sort(bk.rts.values.astype(np.int64))
    any_rts = np.sort(np.concatenate([ev.rts.values.astype(np.int64), snap_rts]))
    B_ = np.zeros(NL); A_ = np.zeros(NL); known = False; tick1 = False; offgrid_seen = False
    rows = op[op.ci == ci]
    if len(rows):
        rr = rows[rows.isno == 0]
        r = rr.iloc[0] if len(rr) else rows.iloc[0]
        B_, A_ = vec_pair(bool(r.isno), r.bid_px, r.bid_sz, r.ask_px, r.ask_sz); known = True
        if r["tick"] == r["tick"] and r["tick"] < 0.005:
            tick1 = True
    ix = np.arange(NL)
    pos = 0
    out = {}
    ev_ = len(items)
    for t in sorted(set(probes)):
        while pos < ev_ and vis[pos] <= t:
            _, kind, _, _, sd, lv, s, si = items[pos]
            if kind == 0:
                vb, va = snaps[si]; known = True
                B_ = vb.copy(); A_ = va.copy()
                if ((vb > 0) & (ix % 10 != 0)).any() or ((va > 0) & (ix % 10 != 0)).any():
                    offgrid_seen = True; tick1 = True
            elif kind == 1:
                if 0 <= lv < NL:
                    (B_ if sd == 0 else A_)[lv] = s
                    if s > 0 and lv % 10 != 0:
                        offgrid_seen = True; tick1 = True
            else:
                if s == s:
                    tick1 = True if s < 0.005 else offgrid_seen
            pos += 1
        bbz = int(np.flatnonzero(B_ > 0)[-1]) if (B_ > 0).any() else 0
        baz = int(np.flatnonzero(A_ > 0)[0]) if (A_ > 0).any() else 1000
        j = np.searchsorted(fts, t, side="right") - 1
        js = np.searchsorted(snap_rts, t, side="right") - 1
        lsnap = int(snap_rts[js]) if js >= 0 else -1
        lts = int(fts[j]) if j >= 0 else -1
        cmp_ = j >= 0 and lts > lsnap
        rep_ok = (not cmp_) or (int(rb[j]) == bbz and int(ra[j]) == baz)
        ja = np.searchsorted(any_rts, t, side="right") - 1
        recent = ja >= 0 and (t - int(any_rts[ja])) <= LIVE_RECENT
        out[t] = (B_.copy(), A_.copy(), bool(known), bool(rep_ok), bool(recent), 1 if tick1 else 10)
    # prints (receive clock), YES terms
    tr = ev[ev.et == 1]
    ypx = np.where(tr.isno.values, 1000 - np.rint(tr.price.values * 1000), np.rint(tr.price.values * 1000)).astype(np.int64)
    bidside = np.where(tr.isno.values, tr.buy.values, ~tr.buy.values).astype(bool)
    o = np.argsort(tr.rts.values, kind="stable")
    prints = (tr.rts.values.astype(np.int64)[o], ypx[o], tr["size"].values.astype(float)[o], bidside[o])
    return out, prints, any_rts


def one_side(B, A, msz, v_idx, off, valid=True):
    """others' score (no orders of ours) at the raw midpoint of the levels with size >= msz. returns (c_cons, c_sum, has_mid)."""
    Bz = B[None, :]; Az = A[None, :]
    mszv = np.array([msz]); vv = np.array([v_idx])
    abb = best_bid_idx(Bz >= mszv[:, None]); aba = best_ask_idx(Az >= mszv[:, None])
    if abb[0] < 0 or aba[0] > NL - 1:
        return 0.0, 0.0, 0
    mid = np.array([(abb[0] + aba[0]) / 2.0])
    q1 = side_score(Bz, mid, vv, mszv, True, off)[0]; q2 = side_score(Az, mid, vv, mszv, False, off)[0]
    inner = 100.0 <= mid[0] <= 900.0
    lo, hi = min(q1, q2), max(q1, q2)
    return (lo + (hi - lo) / 3.0 if inner else lo), q1 + q2, 1


def make_windows():
    rows = []
    x = md[(md.labelled == 1) & (md.open_on_day == 1) & (md.post_decision_in_day == 1)]
    for r in x.itertuples(index=False):
        Ds = int(dt.datetime.strptime(r.date, "%Y-%m-%d").replace(tzinfo=dt.timezone.utc).timestamp() * 1000)
        De = Ds + 86400000
        hi = De
        if isinstance(r.closed_time, str) and r.closed_time:
            hi = min(hi, ctime_ms(r.closed_time))
        T = int(r.T_ms)
        for tag, off in OFFSETS.items():
            lo = max(Ds, T + off)
            if lo < hi:
                rows.append(dict(ci=r.ci, date=r.date, tag=tag, lo=lo, hi=hi, T=T, R=float(r.rate), msz=float(r.msz), v=float(r.v)))
    return pd.DataFrame(rows)


def main():
    W = make_windows()
    W = W[W.ci.isin(SCORED)].reset_index(drop=True)
    print("windows", len(W), "markets", W.ci.nunique(), flush=True)
    cis = sorted(W.ci.unique())
    minutes, winfo, rel = [], [], []
    t0 = time.time()
    CH = 6
    for a in range(0, len(cis), CH):
        chunk = cis[a:a + CH]
        E, B = load_chunk(chunk)
        for ci in chunk:
            cid, lab = LAB[ci]
            Wc = W[W.ci == ci]
            T = lab["T_ms"]; yes_label = int(lab["label_yes"])
            probes = []
            for w in Wc.itertuples(index=False):
                k = 0
                while w.lo + 60000 * k + 30000 <= w.hi:
                    probes.append(w.lo + 60000 * k); probes.append(w.lo + 60000 * k + 30000); k += 1
            for j in range(REL_LO, REL_HI + 1):
                probes.append(T + 60000 * j)
            st, prints, any_rts = replay_probes(ci, E, B, probes)
            p_ts, p_px, p_sz, p_bs = prints
            # relative grid, one per (ci): others' score at the raw midpoint, 1-minute grid around T
            for w in Wc[Wc.tag == "T60"].head(1).itertuples(index=False):
                v_idx = w.v * 10.0; off = np.arange(0, int(np.ceil(v_idx)) + 2)
                for j in range(REL_LO, REL_HI + 1):
                    B_, A_, known, rep_ok, recent, tk = st[T + 60000 * j]
                    c, cs, hm = one_side(B_, A_, w.msz, v_idx, off)
                    rel.append((ci, j, c, cs, hm, int(known), int(rep_ok), int(recent)))
            for w in Wc.itertuples(index=False):
                if w.lo + 30000 > w.hi:
                    continue
                v_idx = w.v * 10.0; off = np.arange(0, int(np.ceil(v_idx)) + 2)
                msz = w.msz
                n_rows_in = int(((any_rts >= w.lo) & (any_rts < w.hi)).sum())
                known0 = st[w.lo][2]
                winfo.append(dict(ci=ci, date=w.date, tag=w.tag, lo=w.lo, hi=w.hi, T=T, R=w.R, msz=msz, v=w.v, label_yes=yes_label,
                                  rows_in_window=n_rows_in, known_at_start=int(known0)))
                k = 0
                while w.lo + 60000 * k + 30000 <= w.hi:
                    tq = w.lo + 60000 * k; ts_ = tq + 30000
                    Bq, Aq, knq, rokq, recq, tick = st[tq]
                    Bs, As, kns, roks, recs, _ = st[ts_]
                    valid_q = knq and rokq
                    valid_s = kns and roks
                    live = knq and rokq and recq
                    bb = int(np.flatnonzero(Bq > 0)[-1]) if (Bq > 0).any() else -1
                    ba = int(np.flatnonzero(Aq > 0)[0]) if (Aq > 0).any() else NL
                    wq = max(int(np.floor(min(v_idx, 30.0) / tick)) * tick, 2 * tick)
                    if yes_label == 0:
                        qb0, qa0 = tick, tick + wq
                    else:
                        qa0, qb0 = 1000 - tick, 1000 - tick - wq
                    ok_px_b = 1 <= qb0 <= 999; ok_px_a = 1 <= qa0 <= 999
                    cross_b = bool(ba <= qb0); cross_a = bool(bb >= qa0)
                    pl_b = bool(valid_q and ok_px_b and not cross_b); pl_a = bool(valid_q and ok_px_a and not cross_a)
                    # fills in (tq, tq + 60 s] and (tq, tq + 30 s]
                    e1 = min(tq + 60000, w.hi)
                    i0 = np.searchsorted(p_ts, tq, side="right"); i1 = np.searchsorted(p_ts, e1, side="right")
                    i2 = np.searchsorted(p_ts, tq + 30000, side="right")
                    px = p_px[i0:i1]; sz = p_sz[i0:i1]; bs = p_bs[i0:i1]
                    fb_mask = bs & (px <= qb0); fa_mask = (~bs) & (px >= qa0)
                    fillb = min(msz, float(sz[fb_mask].sum())) if pl_b else 0.0
                    filla = min(msz, float(sz[fa_mask].sum())) if pl_a else 0.0
                    pxh = p_px[i0:i2]; bsh = p_bs[i0:i2]
                    firstb = bool(pl_b and (bsh & (pxh <= qb0)).any()); firsta = bool(pl_a and ((~bsh) & (pxh >= qa0)).any())
                    live_b = np.array([pl_b and not firstb]); live_a = np.array([pl_a and not firsta])
                    qb_arr = np.array([float(qb0) if pl_b else np.nan]); qa_arr = np.array([float(qa0) if pl_a else np.nan])
                    mszv = np.array([msz]); vv = np.array([v_idx])
                    abb_s = best_bid_idx(Bs[None, :] >= mszv[:, None]); aba_s = best_ask_idx(As[None, :] >= mszv[:, None])
                    sh, sh1, c = shares(Bs[None, :], As[None, :], abb_s, aba_s, qb_arr, qa_arr, live_b, live_a, vv, mszv, np.array([valid_s]), off)
                    share = float(sh[0]); cval = float(c[0])
                    # others' score at the raw midpoint of the sample book (fallback / D2b)
                    c_raw, cs_raw, hm_raw = one_side(Bs, As, msz, v_idx, off)
                    minutes.append((ci, w.date, w.tag, k, tq, (tq - T) / 1000.0, tick, bb, ba, qb0, qa0, int(pl_b), int(pl_a), int(cross_b), int(cross_a),
                                    int(valid_q), int(valid_s), int(live), share, cval, c_raw, cs_raw, hm_raw, w.R / 1440.0 * share,
                                    fillb, filla, int(firstb), int(firsta), yes_label))
                    k += 1
            print(ci, lab["slug"][:55], "windows", len(Wc), round(time.time() - t0), flush=True)
        del E, B
    cols = ["ci", "date", "tag", "k", "tq", "rel_s", "tick", "bb", "ba", "qb", "qa", "placed_b", "placed_a", "cross_b", "cross_a", "valid_q", "valid_s",
            "live", "share", "c_adj", "c_raw", "csum_raw", "has_mid_raw", "reward_raw", "fill_b", "fill_a", "first_b", "first_a", "label_yes"]
    pd.DataFrame(minutes, columns=cols).to_csv(OUT + "/minutes.csv", index=False)
    pd.DataFrame(winfo).to_csv(OUT + "/windows.csv", index=False)
    pd.DataFrame(rel, columns=["ci", "rel_min", "c_cons", "c_sum", "has_mid", "known", "rep_ok", "recent"]).to_csv(OUT + "/rel.csv", index=False)
    print("done", len(minutes), len(winfo), len(rel), flush=True)


main()
