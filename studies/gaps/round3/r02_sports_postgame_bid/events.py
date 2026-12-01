"""Stage 1: events, book state at t0, archive tape of the order window, per hour (NOTES_IMPL.md sections 1-5).
usage: python3 -I events.py S|F [tag ...]      (no tags: every hour of the part)
Writes data/r02_sports_postgame_bid/ev/<part>_<tag>.pkl.gz : dict(summary, events[list of dicts]) ; events carry numpy arrays of prints.
Prices are integers x 10000. Time = epoch ms. Receive time rt = timestamp + recv_lag_ms."""
import sys, os, glob, pickle, gzip, json, math, collections
import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
D = os.path.abspath(HERE + "/../../../../data/r02_sports_postgame_bid") + "/"
SDIR = os.path.abspath(HERE + "/../../../../data/soccer_follow_books") + "/"
H = 3600000
GMIN = {"soccer-top-ml": 105, "soccer-other-ml": 105, "soccer-intl-ml": 105, "nba-ml": 130, "nfl-ml": 180, "cfb-ml": 180, "tennis-ml": 60, "esports-dota2-ml": 60, "esports-cs2-ml": 60}
PS = (9900, 9950, 9970, 9990)
HOLD_MS, ALIVE_MS, FROZEN_MS, SIX_H = int(os.environ.get("R02_HOLD_MS", 300000)), 120000, 600000, 6 * 3600000
THR = int(os.environ.get("R02_THR", 9800))   # information variants only; the frozen rule is 300000 / 9800
EVDIR = os.environ.get("R02_EVDIR", "ev")
os.makedirs(D + EVDIR, exist_ok=True)


def zone(p):
    return (p >= 9000) | (p <= 1000)


def lvl_int(d):
    return {int(round(p * 10000)): z for p, z in d.items() if (int(round(p * 10000)) >= 9000 or int(round(p * 10000)) <= 1000) and z > 0}


class HourData:
    """normalized rows of the eligible assets of one hour"""
    pass


def to_ms(x):
    return None if pd.isna(x) else int(x.value // 10**6)


def universe():
    U = pd.read_parquet(D + "universe_all.parquet")
    U = U[U.smt == "moneyline"].copy()
    U["S_ms"] = U.S.map(to_ms); U["closed_ms"] = U.closed.map(to_ms)
    U = U.set_index("cid")
    return U


def normalize(e, codes_map, h0, is_S):
    """e: raw extract dict. codes_map: market code -> cid for the eligible markets. Returns HourData."""
    hd = HourData()
    hd.h0, hd.h1 = h0, h0 + H
    mk = np.array(sorted(codes_map), dtype=np.int64)
    assets = np.concatenate([2 * mk, 2 * mk + 1])
    # ---- tick inference first rt of a price not multiple of 0.01 / 0.001 (before the zone filter), per market
    big = 1 << 60
    f1 = {m: big for m in mk}; f2 = {m: big for m in mk}
    def note(m, rt, prices):
        pr = np.asarray(prices, dtype=np.int64)
        if (pr % 100 != 0).any(): f1[m] = min(f1[m], rt)
        if (pr % 10 != 0).any(): f2[m] = min(f2[m], rt)
    # price changes
    pcx = e["pc"]
    ca = pcx[2].astype(np.int64)
    sel = np.isin(ca, assets)
    pcx = pcx[:, sel]; ca = ca[sel]
    pint = np.round(pcx[3] * 10000).astype(np.int64)
    rt = (pcx[0] + pcx[1]).astype(np.int64)
    mm = ca // 2
    for kind, cond in ((1, pint % 100 != 0), (2, pint % 10 != 0)):
        if cond.any():
            tgt = f1 if kind == 1 else f2
            order = np.nonzero(cond)[0]
            # earliest per market
            for m in np.unique(mm[order]):
                tgt[m] = min(tgt[m], int(rt[order][mm[order] == m].min()))
    z = zone(pint)
    hd.pc = np.stack([pcx[0][z], pcx[1][z], ca[z].astype(float), pint[z].astype(float), pcx[4][z], pcx[5][z], pcx[6][z]])
    # prints
    lt = e["ltp"]
    la = lt[2].astype(np.int64)
    sel = np.isin(la, assets)
    lt = lt[:, sel]; la = la[sel]
    lint = np.round(lt[3] * 10000).astype(np.int64)
    lrt = (lt[0] + lt[1]).astype(np.int64)
    lm = la // 2
    for kind, cond in ((1, lint % 100 != 0), (2, lint % 10 != 0)):
        if cond.any():
            tgt = f1 if kind == 1 else f2
            for m in np.unique(lm[cond]):
                tgt[m] = min(tgt[m], int(lrt[cond][lm[cond] == m].min()))
    hd.ltp = np.stack([lt[0], lt[1], la.astype(float), lint.astype(float), lt[4], lt[5], lt[6]])
    # best_bid_ask
    bb = e["bba"]
    ba_ = bb[2].astype(np.int64)
    sel = np.isin(ba_, assets)
    bb = bb[:, sel]; ba_ = ba_[sel]
    bbi = np.round(bb[3] * 10000).astype(np.int64); bki = np.round(bb[4] * 10000).astype(np.int64)
    brt = (bb[0] + bb[1]).astype(np.int64)
    bm = ba_ // 2
    for arr in (bbi, bki):
        for kind, cond in ((1, arr % 100 != 0), (2, arr % 10 != 0)):
            if cond.any():
                tgt = f1 if kind == 1 else f2
                for m in np.unique(bm[cond]):
                    tgt[m] = min(tgt[m], int(brt[cond][bm[cond] == m].min()))
    hd.bba = np.stack([bb[0], bb[1], ba_.astype(float), bbi.astype(float), bki.astype(float), bb[5]])
    # book snapshots
    books = []
    aset = set(int(a) for a in assets)
    for (ts, lag, ro, a, bids, asks) in e["book"]:
        if a not in aset:
            continue
        m = a // 2
        pr = np.array([int(round(p * 10000)) for p in list(bids) + list(asks)], dtype=np.int64)
        if len(pr):
            note(m, ts + lag, pr)
        books.append((ts, lag, ro, a, lvl_int(bids), lvl_int(asks)))
    hd.book = books
    hd.f1, hd.f2 = f1, f2
    # opening state
    op = {}
    for a, v in e["open"].items():
        if a in aset:
            bids, asks, bbv, bkv = v[0], v[1], v[2], v[3]
            tk = v[4] if len(v) > 4 else None
            m = a // 2
            pr = np.array([int(round(p * 10000)) for p in list(bids) + list(asks)], dtype=np.int64)
            op[a] = (lvl_int(bids), lvl_int(asks), tk)
    hd.open = op
    # resolved
    res = {}
    for ts, lag, m, w in e["res"]:
        if m in codes_map:
            r = ts + lag
            if m not in res or r < res[m][0]:
                res[m] = (r, w)
    hd.res = res
    hd.tick = [t for t in e.get("tick", []) if t[3] in codes_map]
    # book-type receive times = allrt minus prints (multiset difference)
    al = e["allrt"]
    am = al[0].astype(np.int64); art = al[1].astype(np.int64)
    sel = np.isin(am, mk)
    am = am[sel]; art = art[sel]
    SH = 42
    ka = am * (1 << SH) + art
    kl = lm * (1 << SH) + lrt
    ua, ca_ = np.unique(ka, return_counts=True)
    ul, cl_ = np.unique(kl, return_counts=True)
    diff = ca_.copy()
    idx = np.searchsorted(ua, ul)
    ok = (idx < len(ua)) & (ua[np.minimum(idx, len(ua) - 1)] == ul)
    diff[idx[ok]] -= cl_[ok]
    keys = ua[diff > 0]
    bm_ = keys >> SH; brt_ = keys & ((1 << SH) - 1)
    hd.btype = {int(m): brt_[bm_ == m] for m in np.unique(bm_)}
    return hd


def group(arr, col_asset, m):
    """columns of arr whose asset belongs to market m"""
    a = arr[col_asset].astype(np.int64)
    return arr[:, (a == 2 * m) | (a == 2 * m + 1)]


def book_at(hd, a, q, pc_a, snaps):
    """exact Book.at replay of stored asset a at receive time q (NOTES 3). pc_a: 7 x n price changes of a (sorted by ts, ro); snaps: list of snapshots of a sorted by (ts, ro)."""
    best = None
    for s in snaps:
        if s[0] + s[1] <= q:
            if best is None or (s[0], s[2]) >= (best[0], best[2]):
                best = s
    if best is not None:
        sts = best[0]; bids = dict(best[4]); asks = dict(best[5])
    else:
        sts = hd.h0
        o = hd.open.get(a)
        bids, asks = (dict(o[0]), dict(o[1])) if o else ({}, {})
    if pc_a.shape[1]:
        rt = (pc_a[0] + pc_a[1]).astype(np.int64)
        m = (rt <= q) & (pc_a[0] >= sts)
        c = pc_a[:, m]
        if c.shape[1]:
            oo = np.lexsort((c[6], c[0])); c = c[:, oo]
            for p, z, b in zip(c[3].astype(np.int64).tolist(), c[4].tolist(), c[5].tolist()):
                d = bids if b > 0.5 else asks
                if z > 0:
                    d[p] = z
                else:
                    d.pop(p, None)
    return bids, asks, (best is not None) or (a in hd.open)


def timeline(hd, a, pc_a, snaps):
    """sequential replay; returns arrays t, bbA, askA (state after each message that changes best bid / best ask), starting with the opening state at h0, and the number of messages."""
    o = hd.open.get(a)
    bids, asks = (dict(o[0]), dict(o[1])) if o else ({}, {})
    has_open = o is not None
    sts = hd.h0
    nsn = len(snaps)
    n_pc = pc_a.shape[1]
    rt_pc = (pc_a[0] + pc_a[1]).astype(np.int64) if n_pc else np.zeros(0, np.int64)
    rt_sn = np.array([s[0] + s[1] for s in snaps], dtype=np.int64)
    kind = np.concatenate([np.zeros(n_pc, np.int8), np.ones(nsn, np.int8)])
    rts = np.concatenate([rt_pc, rt_sn])
    tss = np.concatenate([pc_a[0].astype(np.int64) if n_pc else np.zeros(0, np.int64), np.array([s[0] for s in snaps], dtype=np.int64)])
    ros = np.concatenate([pc_a[6].astype(np.int64) if n_pc else np.zeros(0, np.int64), np.array([s[2] for s in snaps], dtype=np.int64)])
    idx = np.concatenate([np.arange(n_pc), np.arange(nsn)])
    oo = np.lexsort((ros, tss, rts))
    P_p = pc_a[3].astype(np.int64).tolist() if n_pc else []
    P_z = pc_a[4].tolist() if n_pc else []
    P_b = (pc_a[5] > 0.5).tolist() if n_pc else []
    bb = max(bids) if bids else 0
    ak = min(asks) if asks else 99999
    T = [hd.h0]; BB = [bb]; AK = [ak]
    for i in oo.tolist():
        if kind[i] == 1:
            s = snaps[idx[i]]
            if s[0] < sts:
                continue
            sts = s[0]; bids = dict(s[4]); asks = dict(s[5])
        else:
            if tss[i] < sts:
                continue
            j = idx[i]
            d = bids if P_b[j] else asks
            if P_z[j] > 0:
                d[P_p[j]] = P_z[j]
            else:
                d.pop(P_p[j], None)
        nb = max(bids) if bids else 0
        na = min(asks) if asks else 99999
        if nb != bb or na != ak:
            bb, ak = nb, na
            T.append(int(rts[i])); BB.append(bb); AK.append(ak)
    return np.array(T, dtype=np.int64), np.array(BB, dtype=np.int64), np.array(AK, dtype=np.int64), len(oo), has_open


def runs(T, cond, h1):
    out = []
    n = len(T)
    i = 0
    while i < n:
        if cond[i]:
            j = i
            while j + 1 < n and cond[j + 1]:
                j += 1
            b = int(T[j + 1]) if j + 1 < n else h1
            out.append((int(T[i]), b, i == 0))
            i = j + 1
        else:
            i += 1
    return out


def process_market(hd, m, info, cid):
    """returns (event dict or None, reason)"""
    SG = info["S_ms"] + GMIN[info["fam"]] * 60000
    a0, a1 = 2 * m, 2 * m + 1
    # stored asset
    cnt = collections.Counter()
    pcg = group(hd.pc, 2, m)
    for a in pcg[2].astype(np.int64):
        cnt[a] += 1000000
    snaps_all = [b for b in hd.book if b[3] // 2 == m]
    for b in snaps_all:
        cnt[b[3]] += 1000
    bbag = group(hd.bba, 2, m)
    for a in bbag[2].astype(np.int64):
        cnt[a] += 1
    a_star = a1 if cnt.get(a1, 0) > cnt.get(a0, 0) else a0
    other = a1 if a_star == a0 else a0
    if not cnt and not any(a in hd.open for a in (a0, a1)):
        return None, "no_data"
    pc_a = pcg[:, pcg[2].astype(np.int64) == a_star]
    if pc_a.shape[1]:
        oo = np.lexsort((pc_a[6], pc_a[0])); pc_a = pc_a[:, oo]
    snaps = sorted([b for b in snaps_all if b[3] == a_star], key=lambda b: (b[0], b[2]))
    T, BB, AK, nmsg, has_open = timeline(hd, a_star, pc_a, snaps)
    BBB = np.where(AK <= 1000, 10000 - AK, 0)
    condA = (BB >= THR) & ~(BBB >= THR)
    condB = (BBB >= THR) & ~(BB >= THR)
    res = hd.res.get(m)
    res_rt = res[0] if res else (1 << 60)
    cands = []
    for X, cond in (("A", condA), ("B", condB)):
        for a, b, lo in runs(T, cond, hd.h1):
            q = max(SG, a + HOLD_MS)
            if q < b and q < res_rt and q < hd.h1:
                cands.append((q, X, a, b, lo))
                break
    if not cands:
        anyhold = bool(condA.any() or condB.any())
        return None, "hold_but_no_valid_q" if anyhold else "never_hold"
    cands.sort()
    q, X, a_run, b_run, left_open = cands[0]
    X_asset = a_star if X == "A" else other
    t0 = q + 1000
    ev = dict(cid=cid, m=m, fam=info["fam"], slug=info["slug"], game=info["event"], S_ms=info["S_ms"], SG=SG, closed_ms=info["closed_ms"], q=q, t0=t0, side=X, side_asset=X_asset,
              side_token=0 if X_asset == a0 else 1, left_open=bool(left_open), run_start=a_run, run_end=b_run, h0=hd.h0, h1=hd.h1, a_star=a_star, n_msgs=nmsg, has_open=has_open,
              op=info["op"], fee=info["fee"], both_runs=[(c[0], c[1]) for c in cands])
    # outcome
    try:
        opv = json.loads(info["op"]) if isinstance(info["op"], str) else info["op"]
        opv = [float(x) for x in opv]
        if sorted(opv) == [0.0, 1.0]:
            ev["won"] = int(opv[ev["side_token"]] == 1.0)
        else:
            ev["won"] = None
    except Exception:
        ev["won"] = None
    # alive
    bt = hd.btype.get(m, np.zeros(0, np.int64))
    ev["alive"] = bool(((bt >= q - ALIVE_MS) & (bt <= q)).any())
    ev["n_book_rows_120"] = int(((bt >= q - ALIVE_MS) & (bt <= q)).sum())
    # state at t0 (exact) and sequential state at t0
    bids, asks, have = book_at(hd, a_star, t0, pc_a, snaps)
    ev["state_at_t0"] = bool(have)
    if X == "A":
        bx, ax = bids, asks
    else:
        bx = {10000 - p: z for p, z in asks.items()}; ax = {10000 - p: z for p, z in bids.items()}
    ev["best_ask_X"] = min(ax) if ax else None
    ev["best_bid_X"] = max(bx) if bx else None
    ev["ahead"] = {p: float(bx.get(p, 0.0)) for p in PS}
    # sequential value at t0
    i0 = int(np.searchsorted(T, t0, side="right") - 1)
    sbb, sak = int(BB[i0]), int(AK[i0])
    sbx = sbb if X == "A" else (10000 - sak if sak <= 1000 else 0)
    sax = (sak if sak < 99999 else None) if X == "A" else ((10000 - sbb) if sbb >= 9000 else None)
    ev["seq_match"] = bool((sbx == (ev["best_bid_X"] or 0)) and (sax == ev["best_ask_X"]))
    # tick
    ev["tick_inferred"] = 10 if hd.f2.get(m, 1 << 60) <= t0 else (100 if hd.f1.get(m, 1 << 60) <= t0 else 100 * 1)
    ev["tick_inferred"] = 1 if hd.f2.get(m, 1 << 60) <= t0 else (10 if hd.f1.get(m, 1 << 60) <= t0 else 100)   # in 1e-4 units: 1 = 0.0001, 10 = 0.001, 100 = 0.01
    tk = None
    for (ts, lag, a, mc, nt) in sorted(hd.tick):
        if mc == m and ts + lag <= t0:
            tk = int(round(nt * 10000))
    if tk is None:
        o = hd.open.get(a_star) or hd.open.get(other)
        if o and o[2]:
            tk = int(round(o[2] * 10000))
    ev["tick_recorded"] = tk
    # order end pieces
    # exit: first book-type row after t0 with best bid X < 9500
    if X == "A":
        low = BB < 9500
    else:
        low = ~(AK <= 500)
    exit_t = 1 << 60
    if low[i0]:
        later = bt[bt > t0]
        if len(later):
            exit_t = int(later.min())
    jj = np.nonzero(low & (T > t0))[0]
    if len(jj):
        exit_t = min(exit_t, int(T[jj[0]]))
    bbq = bbag
    if bbq.shape[1]:
        rtb = (bbq[0] + bbq[1]).astype(np.int64)
        isx = bbq[2].astype(np.int64) == X_asset
        bxv = np.where(isx, bbq[3], 10000 - bbq[4])
        mk_ = (rtb > t0) & (bxv < 9500)
        if mk_.any():
            exit_t = min(exit_t, int(rtb[mk_].min()))
    ev["exit_t"] = None if exit_t >= (1 << 60) or exit_t >= hd.h1 else exit_t
    ev["res_rt"] = None if res_rt >= (1 << 60) else int(res_rt)
    ev["res_winner_is_side"] = None if not res or res[1] < 0 else int(res[1] == X_asset)
    # prints of the market inside the coverage, side-sellers inside the order window up to coverage end
    lg = group(hd.ltp, 2, m)
    lrt = (lg[0] + lg[1]).astype(np.int64)
    oo = np.lexsort((lg[6], lg[0], lrt)); lg = lg[:, oo]; lrt = lrt[oo]
    inh = lrt < hd.h1
    ev["prints"] = np.stack([lrt[inh], lg[0][inh], lg[6][inh], lg[2][inh], lg[3][inh], lg[4][inh], lg[5][inh]]).astype(np.float64)  # rt, ts, ro, asset, price_int, size, buy
    # frozen-later flag over all prints after q inside coverage (end of window decided at stage 2; here the coverage end)
    pr_rt = lrt[inh & (lrt >= q)]
    fz = []
    for r in pr_rt.tolist():
        lo_ = np.searchsorted(bt, r - FROZEN_MS, side="left"); hi_ = np.searchsorted(bt, r, side="right")
        fz.append(hi_ - lo_ == 0)
    ev["frozen_print_rt"] = [int(r) for r, f in zip(pr_rt.tolist(), fz) if f]
    # recorded best bid/ask check against the replay at q
    if bbag.shape[1]:
        rtb = (bbag[0] + bbag[1]).astype(np.int64)
        isa = bbag[2].astype(np.int64) == a_star
        k = np.nonzero(isa & (rtb <= q))[0]
        if len(k):
            kk = k[np.lexsort((bbag[5][k], rtb[k]))[-1]]
            ev["rec_bba_at_q"] = (int(bbag[3][kk]), int(bbag[4][kk]))
    i1 = int(np.searchsorted(T, q, side="right") - 1)
    ev["replay_at_q"] = (int(BB[i1]), int(AK[i1]))
    ev["timeline_n"] = len(T)
    return ev, "event"


def run_hour(part, tag, U):
    h0 = int(pd.Timestamp(tag.replace("T", " ") + ":00", tz="UTC").value // 10**6)
    h1 = h0 + H
    if part == "S":
        e = pickle.load(open(SDIR + f"add2/extract/{tag}/{tag}.cur.pkl", "rb"))
        mb = pd.read_parquet(SDIR + "markets_base.parquet", columns=["cid", "token0", "token1", "fam"])
        codes = {}
        cid_of = mb.cid.tolist()
        for i, c in enumerate(cid_of):
            if c in U.index and mb.fam.iat[i] in ("soccer-top-ml", "soccer-other-ml"):
                r = U.loc[c]
                if r.S_ms + GMIN[r.fam] * 60000 <= h1 and (pd.isna(r.closed_ms) or r.closed_ms > h0) and r.tok0 == mb.token0.iat[i] and r.tok1 == mb.token1.iat[i]:
                    codes[i] = c
    else:
        e = pickle.load(gzip.open(D + f"exF/{tag}.pkl.gz", "rb"))
        el = pd.read_csv(D + f"eligF/{tag}.csv")
        codes = {i: c for i, c in enumerate(el.cid)}
    hd = normalize(e, codes, h0, part == "S")
    summ = dict(tag=tag, part=part, eligible=len(codes), reasons=collections.Counter())
    evs = []
    for m, cid in codes.items():
        r = U.loc[cid]
        info = dict(fam=r.fam, S_ms=int(r.S_ms), closed_ms=None if pd.isna(r.closed_ms) else int(r.closed_ms), slug=r.slug, event=r.event, op=r.op, fee=r.fee)
        ev, why = process_market(hd, m, info, cid)
        summ["reasons"][why] += 1
        if ev is not None:
            ev["part"] = part; ev["tag"] = tag
            evs.append(ev)
    summ["reasons"] = dict(summ["reasons"])
    summ["no_rows_but_open"] = None
    out = dict(summary=summ, events=evs)
    with gzip.open(D + f"{EVDIR}/{part}_{tag}.pkl.gz", "wb", compresslevel=3) as fh:
        pickle.dump(out, fh, protocol=4)
    return summ


if __name__ == "__main__":
    part = sys.argv[1]
    U = universe()
    if len(sys.argv) > 2:
        tags = sys.argv[2:]
    elif part == "S":
        tags = sorted(os.listdir(SDIR + "add2/extract"))
        tags = [t for t in tags if not t.startswith(".") and os.path.exists(SDIR + f"add2/extract/{t}/{t}.cur.pkl")]
    else:
        tags = sorted(os.path.basename(f)[:-7] for f in glob.glob(D + "exF/*.pkl.gz"))
    import time
    for tag in tags:
        if os.path.exists(D + f"{EVDIR}/{part}_{tag}.pkl.gz") and "--force" not in sys.argv:
            continue
        t = time.time()
        try:
            s = run_hour(part, tag, U)
            print(part, tag, round(time.time() - t, 1), s["eligible"], s["reasons"], flush=True)
        except Exception as ex:
            import traceback; traceback.print_exc()
            print(part, tag, "ERROR", repr(ex), flush=True)
