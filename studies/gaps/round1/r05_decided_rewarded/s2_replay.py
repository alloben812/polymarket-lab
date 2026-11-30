"""RND1-05 step 2: replay of the order-level books of the labelled markets and takeable levels (protocol Rule).
usage: python3 -I s2_replay.py
Reads labels.json, mdays.csv, ext extracts of the rewards yield map. Writes data/r05_decided_rewarded/takes.csv (one row per taken
level) and evals.csv (one row per evaluation time). No settlement is read here.
"""
import csv, datetime as dt, json, os, sys, time
import numpy as np, pandas as pd, pyarrow.parquet as pq

ROOT = "/home/user/polymarket-lab"
RYM = ROOT + "/data/rewards_yield_map"; EXT = RYM + "/ext"
DAT = ROOT + "/data/r05_decided_rewarded"
NL = 1001
WIN = 5000          # ms, continuous display requirement
DIAG = os.environ.get("R05_DIAG") == "1"      # diagnostic pass (pre-decision window, 30 s grid), not a deciding number
STEP = 30000 if DIAG else 60000
LIVE_RECENT = 30 * 60 * 1000
labels = json.load(open(DAT + "/labels.json"))
md = pd.read_csv(DAT + "/mdays.csv")
cands = json.load(open(RYM + "/candidates.json"))
CIDS = sorted(cands)
LAB = {v["ci"]: (cid, v) for cid, v in labels.items()}
hours = []
for d in ("26", "27", "28", "29", "30"):
    for h in range(24):
        tag = f"2026-11-{d}T{h:02d}"
        if os.path.exists(f"{EXT}/{tag}.done.json"):
            hours.append(tag)
print("hours", len(hours), flush=True)
op = pq.read_table(EXT + "/opening.parquet").to_pandas()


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


def eval_times(ci, T, windows):
    out = []
    t_first = T + WIN
    for lo, hi, D in windows:
        k0 = -(-(lo - t_first) // STEP)
        k0 = k0 if DIAG else max(0, k0)
        t = t_first + k0 * STEP
        while t < hi:
            out.append((t, D)); t += STEP
    return out


def replay_market(ci, cid, lab, E, B, windows, vmap):
    T = lab["T_ms"]
    yes_winner = lab["label_yes"] == 1
    ev = E[E.ci == ci]
    bk = B[B.ci == ci]
    # ---- build the ordered event list ----
    pc = ev[ev.et == 0]
    px = np.rint(pc.price.values * 1000).astype(np.int64)
    isno = pc.isno.values; buy = pc.buy.values
    lvl = np.where(isno, 1000 - px, px)
    side = np.where(isno, buy, ~buy).astype(np.int8)       # 0 = YES bid, 1 = YES ask
    keys, kinds = [], []
    # kind 0 = snapshot (index into snaps), 1 = change
    snaps = []
    ts_l = list(pc.ts.values); rts_l = list(pc.rts.values); ro_l = list(pc.ro.values)
    sz = pc["size"].values
    items = [(ts_l[i], 1, ro_l[i], rts_l[i], int(side[i]), int(lvl[i]), float(sz[i]), -1) for i in range(len(pc))]
    for r in bk.itertuples(index=False):
        vb, va = vec_pair(bool(r.isno), r.bid_px, r.bid_sz, r.ask_px, r.ask_sz)
        snaps.append((vb, va))
        items.append((r.ts, 0, r.ro, r.rts, -1, -1, 0.0, len(snaps) - 1))
    items.sort(key=lambda x: (x[0], x[1], x[2]))
    vis = np.maximum.accumulate(np.array([x[3] for x in items], np.int64)) if items else np.zeros(0, np.int64)
    # feed rows (price_change, best_bid_ask) for the liveness gate
    fd = ev[(ev.et == 0) | (ev.et == 3)]
    o2 = np.lexsort((fd.ro.values, fd.ts.values))
    fno = fd.isno.values[o2]
    pbb = np.rint(np.nan_to_num(fd.best_bid.values[o2], nan=0.0) * 1000); pba = np.rint(np.nan_to_num(fd.best_ask.values[o2], nan=1.0) * 1000)
    rb = np.where(fno, 1000 - pba, pbb); ra = np.where(fno, 1000 - pbb, pba)
    fts = fd.rts.values[o2].astype(np.int64)
    o3 = np.argsort(fts, kind="stable"); fts = fts[o3]; rb = rb[o3]; ra = ra[o3]
    snap_rts = np.sort(bk.rts.values.astype(np.int64))
    any_rts = np.sort(np.concatenate([ev.rts.values.astype(np.int64), snap_rts]))
    # ---- initial state ----
    B_ = np.zeros(NL); A_ = np.zeros(NL); known = False
    rows = op[op.ci == ci]
    if len(rows):
        rr = rows[rows.isno == 0]
        r = rr.iloc[0] if len(rr) else rows.iloc[0]
        B_, A_ = vec_pair(bool(r.isno), r.bid_px, r.bid_sz, r.ask_px, r.ask_sz); known = True
    evt = eval_times(ci, T, windows)
    n_items = len(items)
    pos = 0
    appear = np.full(NL, -1, np.int64)                       # time the level last appeared (-1 = before the replay)
    taken_rec = {}                                           # level -> index in takes (flag set)
    takes, evals = [], []
    first_snap = int(snap_rts[0]) if len(snap_rts) else None

    def apply(k):
        nonlocal B_, A_, known
        _, kind, _, _, sd, lv, s, si = items[k]
        t_v = int(vis[k])
        if kind == 0:
            vb, va = snaps[si]
            known = True
            if yes_winner:
                gone = (A_ > 0) & (va == 0); new = (A_ == 0) & (va > 0)
                tgt = va
            else:
                gone = (B_ > 0) & (vb == 0); new = (B_ == 0) & (vb > 0)
                tgt = vb
            for lv_ in np.flatnonzero(gone):
                if lv_ in taken_rec:
                    takes[taken_rec.pop(lv_)]["death"] = t_v
            appear[np.flatnonzero(new)] = t_v
            B_ = vb.copy(); A_ = va.copy()
            return None
        if lv < 0 or lv >= NL:
            return None
        arr = B_ if sd == 0 else A_
        old = arr[lv]
        arr[lv] = s
        watch = (sd == 1 and yes_winner) or (sd == 0 and not yes_winner)
        if watch:
            if s == 0 and old > 0 and lv in taken_rec:
                takes[taken_rec.pop(lv)]["death"] = t_v
            if old == 0 and s > 0:
                appear[lv] = t_v
        return (sd, lv, s)

    for (t, D) in evt:
        # advance to t - WIN
        while pos < n_items and vis[pos] <= t - WIN:
            apply(pos); pos += 1
        # window start state of the watched side
        side_arr = A_ if yes_winner else B_
        mn = side_arr.copy()
        k = pos
        while k < n_items and vis[k] <= t:
            r_ = apply(k)
            k += 1
            if items[k - 1][1] == 0:
                vb, va = snaps[items[k - 1][7]]
                np.minimum(mn, va if yes_winner else vb, out=mn)
            elif r_ is not None:
                sd, lv, s = r_
                if (sd == 1) == yes_winner:
                    mn[lv] = min(mn[lv], s)
        pos = k
        # state is now at t
        # liveness
        j = np.searchsorted(fts, t, side="right") - 1
        js = np.searchsorted(snap_rts, t, side="right") - 1
        lsnap = int(snap_rts[js]) if js >= 0 else -1
        lts = int(fts[j]) if j >= 0 else -1
        bbz = int(np.flatnonzero(B_ > 0)[-1]) if (B_ > 0).any() else 0
        baz = int(np.flatnonzero(A_ > 0)[0]) if (A_ > 0).any() else 1000
        cmp_ = j >= 0 and lts > lsnap
        rep_ok = (not cmp_) or (int(rb[j]) == bbz and int(ra[j]) == baz)
        ja = np.searchsorted(any_rts, t, side="right") - 1
        recent = ja >= 0 and (t - int(any_rts[ja])) <= LIVE_RECENT
        live = bool(known and rep_ok and recent)
        # takeable levels
        if yes_winner:
            lv_idx = np.flatnonzero((mn > 0) & (np.arange(NL) <= 985) & (np.arange(NL) >= 1) & (A_ > 0))
        else:
            lv_idx = np.flatnonzero((mn > 0) & (np.arange(NL) >= 15) & (np.arange(NL) <= 999) & (B_ > 0))
        new_n = 0
        _ix = np.arange(NL)
        if yes_winner:
            _im = (A_ > 0) & (_ix <= 985) & (_ix >= 1)
            inst_sh = float(A_[_im].sum())
        else:
            _im = (B_ > 0) & (_ix >= 15) & (_ix <= 999)
            inst_sh = float(B_[_im].sum())
        inst_n = int(_im.sum())
        vv = vmap.get(D, 4.5)
        mid = (bbz + baz) / 2.0 if (bbz > 0 and baz < 1000) else None
        for lv_ in lv_idx:
            if lv_ in taken_rec:
                continue
            q = lv_ if yes_winner else 1000 - lv_
            if mid is None:
                inband = 0; dist = np.nan
            else:
                dist = (lv_ - mid) if yes_winner else (mid - lv_)
                inband = int(dist < vv * 10)
            rec = {"ci": ci, "date": D, "t": t, "level_q": int(q), "size": float(mn[lv_]), "full_size_now": float(side_arr_at(A_, B_, yes_winner)[lv_]),
                   "inband": inband, "dist": float(dist) if dist == dist else "", "live": int(live), "appear": int(appear[lv_]),
                   "death": -1}
            takes.append(rec); taken_rec[lv_] = len(takes) - 1; new_n += 1
        evals.append({"ci": ci, "date": D, "t": t, "live": int(live), "known": int(known), "rep_ok": int(rep_ok), "recent": int(recent),
                      "n_levels_depth": int(len(lv_idx)), "n_new_taken": new_n, "inst_levels": inst_n, "inst_shares": inst_sh, "t_rel_s": (t - T) / 1000.0})
    return takes, evals


def side_arr_at(A_, B_, yes_winner):
    return A_ if yes_winner else B_


def main():
    wins = {}
    vmaps = {}
    for r in md[(md.labelled == 1) & (md.open_on_day == 1)].itertuples(index=False):
        D = r.date
        Ds = int(dt.datetime.strptime(D, "%Y-%m-%d").replace(tzinfo=dt.timezone.utc).timestamp() * 1000)
        De = Ds + 86400000
        hi = De
        if isinstance(r.closed_time, str) and r.closed_time:
            ct = pd.Timestamp(r.closed_time)
            hi = min(hi, int(ct.timestamp() * 1000))
        T = int(r.T_ms)
        lo = max(Ds, T + WIN)
        if DIAG:
            if LAB[r.ci][1]["slug"].startswith("polyv2"):
                continue
            lo = T - 1800000; hi = T + 600000
            if D != LAB[r.ci][1]["T"][:10] and D != LAB[r.ci][1]["obs_date"]:
                continue
        if lo >= hi:
            continue
        wins.setdefault(r.ci, []).append((lo, hi, D))
        vmaps.setdefault(r.ci, {})[D] = float(r.v)
    cis = sorted(wins)
    print("labelled markets with a post-decision window:", len(cis), flush=True)
    all_takes, all_evals = [], []
    CH = 8
    t0 = time.time()
    for a in range(0, len(cis), CH):
        chunk = cis[a:a + CH]
        E, B = load_chunk(chunk)
        for ci in chunk:
            cid, lab = LAB[ci]
            tk, evl = replay_market(ci, cid, lab, E, B, wins[ci], vmaps[ci])
            all_takes += tk; all_evals += evl
            print(ci, lab["slug"][:60], "evals", len(evl), "takes", len(tk), round(time.time() - t0), flush=True)
        del E, B
    sfx = "_diag" if DIAG else ""
    pd.DataFrame(all_takes).to_csv(DAT + f"/takes{sfx}.csv", index=False)
    pd.DataFrame(all_evals).to_csv(DAT + f"/evals{sfx}.csv", index=False)
    print("done", len(all_takes), len(all_evals))


main()
