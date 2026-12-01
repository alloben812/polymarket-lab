"""R4-05 extraction pass (R4-04 final pass + trigger engine and book snapshots, see mk_extract.py): for the candidate births (new_market rows, non-sports) read each archive hour, keep their prints, replay their
books (canonical token) and write: prints with the pre-print book, a change-only adjusted-midpoint series on a 60 s grid for the first
34 h of each market, depth near the midpoint at 1 h after the first record, late (+7 d) best bid/ask rows, resolutions.
usage: python3 -I s2_extract.py <first hour tag> <last hour tag> <deadline HH:MM UTC> [--gamma]
One process (threads: one HF download in flight, one gamma request stream). Raw hour files are deleted after processing."""
import os as _os
_REPO = _os.path.abspath(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), *([".."] * 4)))
import json, os, sys, time, heapq, pickle, subprocess, threading, queue, re, datetime as dt, collections
import numpy as np
import pyarrow as pa, pyarrow.parquet as pq, pyarrow.compute as pc

ROOT = _REPO
OUT = f"{ROOT}/data/round4_r05_birth_favourite"
HR = f"{OUT}/hours_fix"
os.makedirs(HR, exist_ok=True)
DS = "https://huggingface.co/datasets/chitoyuuri/polymarket-l2-v3-1-archive/resolve/main/v3.1"
API = "https://huggingface.co/api/datasets/chitoyuuri/polymarket-l2-v3-1-archive/tree/main/v3.1"
UA = "research-probe/1.0"
SKIP = {"sports", "sports.cfb", "sports.nba"}
MSZ = 5.0
GRID = 60000
H = 3600000
WIN_AGE = 50 * H
TRADE_AGE = 24 * H
LATE0, LATE1 = 160 * H, 194 * H
DEPTH_AGE = 1 * H
# ---- R4-05 ADDITION: constants -------------------------------------------------------------------------
W0 = int(dt.datetime(2026, 11, 25, 2, tzinfo=dt.timezone.utc).timestamp() * 1000)     # birth window [W0, W1)
W1 = int(dt.datetime(2026, 11, 28, 18, tzinfo=dt.timezone.utc).timestamp() * 1000)
RECORD_END = int(dt.datetime(2026, 11, 30, 0, tzinfo=dt.timezone.utc).timestamp() * 1000)
CREATED = {}
DELAYS_F = (5000, 60000, 300000)      # entry delays after the trigger (ms); 60 s decides, 5 s and 300 s are sensitivities
DELAYS_G = (60000,)
SNAP_AGE = 24 * H                     # exit 24 h after the entry moment


def rss_mb():
    for ln in open('/proc/self/status'):
        if ln.startswith('VmRSS'): return int(ln.split()[1]) // 1024
    return 0


def curl(url, path, tries=4):
    for a in range(tries):
        r = subprocess.run(["curl", "-s", "-L", "--fail", "-A", UA, "--max-time", "900", "-o", path, url])
        if r.returncode == 0 and os.path.exists(path) and os.path.getsize(path) > 0:
            return True
        time.sleep(3 + 7 * a)
    return False


def fetch_hour(tag):
    day, hh = tag[:10], tag[11:13]
    tmp = f"{OUT}/raw/{tag}"; os.makedirs(tmp, exist_ok=True)
    if not curl(f"{API}/{day}/{hh}?limit=1000", f"{tmp}/tree.json"):
        return None
    names = [x["path"].split("/")[-1] for x in json.load(open(f"{tmp}/tree.json"))]
    data = [n for n in names if n.endswith(".parquet") and not any(k in n for k in ("provenance", "opening_state", "x_market_index", "twin_check", "mirror_dropped", "book_dropped"))]
    bycat = {}
    for fn in data:
        cat = re.sub(r"\.p\d+$", "", fn[len(tag) + 1:-len(".parquet")])
        bycat.setdefault(cat, []).append(fn)
    res = {}
    for cat, fns in bycat.items():
        if cat in SKIP:
            continue
        paths = []
        for fn in sorted(fns):
            p = f"{tmp}/{fn}"
            if not curl(f"{DS}/{day}/{hh}/{fn}", p):
                return None
            paths.append(p)
        res[cat] = paths
    return res


def cand_mask(col, cset, bm=None):
    """bm = (i, K): only markets whose last id byte modulo K is i (memory batches of one big file)"""
    ok = (lambda x: x in cset) if bm is None else (lambda x: x in cset and x[-1] % bm[1] == bm[0])
    outs = []
    for ch in col.chunks:
        if isinstance(ch.type, pa.DictionaryType):
            d = np.array([ok(x) for x in ch.dictionary.to_pylist()], dtype=bool)
            ii = ch.indices.to_numpy(zero_copy_only=False)
            outs.append(d[ii] if len(d) else np.zeros(len(ii), bool))
        else:
            outs.append(np.array([ok(x) for x in ch.to_pylist()], dtype=bool))
    return np.concatenate(outs) if outs else np.zeros(0, bool)


def f64(col):
    return pc.cast(col, pa.float64()).to_numpy(zero_copy_only=False)


def lv(lst):
    if not lst:
        return {}
    return {round(float(x["price"]), 4): float(x["size"]) for x in lst if x["size"] is not None and float(x["size"]) > 0}


def best(book):
    b, a = book
    pbb = max(b) if b else np.nan
    pbk = min(a) if a else np.nan
    abb = max((p for p, s in b.items() if s >= MSZ), default=np.nan)
    abk = min((p for p, s in a.items() if s >= MSZ), default=np.nan)
    return pbb, pbk, abb, abk


def proc_file(paths, cat, tag, st, cset, out, cset_rep, batch=None):
    pfs = [pq.ParquetFile(p) for p in paths]
    cols = ["event_type", "timestamp", "recv_lag_ms", "market", "asset_id", "best_bid", "best_ask", "price", "size", "side", "row_ordinal"]
    tabs = []; book_groups = []; res_tabs = []
    for fi, pf in enumerate(pfs):
        for g in range(pf.num_row_groups):
            t = pf.read_row_group(g, columns=cols + ["winning_asset_id"])
            m = cand_mask(t["market"], cset, batch)
            if not m.any():
                continue
            t = t.filter(pa.array(m))
            et = t["event_type"].cast(pa.string())
            if pc.any(pc.equal(et, "book")).as_py():
                book_groups.append((fi, g))
            keep = pc.or_(pc.or_(pc.equal(et, "price_change"), pc.equal(et, "last_trade_price")),
                          pc.or_(pc.equal(et, "best_bid_ask"), pc.equal(et, "market_resolved")))
            # markets that are not replayed (short crypto slugs, reported apart): keep only prints and resolutions
            rp = cand_mask(t["market"], cset_rep, batch)
            bookish = pc.or_(pc.equal(et, "price_change"), pc.equal(et, "best_bid_ask"))
            keep = pc.and_(keep, pc.or_(pa.array(rp), pc.invert(bookish)))
            t = t.filter(keep)
            if t.num_rows:
                tabs.append(t)
    books = []
    for fi, g in book_groups:
        t = pfs[fi].read_row_group(g, columns=["event_type", "timestamp", "recv_lag_ms", "market", "asset_id", "row_ordinal", "bids", "asks"])
        m = cand_mask(t["market"], cset_rep, batch)
        m &= (t["event_type"].cast(pa.string()).to_numpy(zero_copy_only=False) == "book")
        if m.any():
            books.append(t.filter(pa.array(m)))
    stats = {"cat": cat, "cand_rows": int(sum(t.num_rows for t in tabs)), "book_rows": int(sum(t.num_rows for t in books))}
    if not tabs and not books:
        return stats
    T = pa.concat_tables(tabs, promote_options="permissive") if tabs else None
    B = pa.concat_tables(books, promote_options="permissive") if books else None
    # ---- common arrays -----
    mk_lookup, as_lookup = {}, {}
    def ids(col, lk):
        o = []
        for ch in col.chunks:
            d = ch.dictionary.to_pylist() if isinstance(ch.type, pa.DictionaryType) else None
            if d is not None:
                m = np.array([lk.setdefault(x, len(lk)) if x is not None else -1 for x in d], dtype=np.int64)
                ii = ch.indices.to_numpy(zero_copy_only=False)
                o.append(m[ii] if len(m) else np.full(len(ii), -1))
            else:
                o.append(np.array([lk.setdefault(x, len(lk)) if x is not None else -1 for x in ch.to_pylist()], dtype=np.int64))
        return np.concatenate(o) if o else np.zeros(0, np.int64)
    parts = []
    if T is not None:
        et = np.array([{"price_change": 2, "last_trade_price": 1, "best_bid_ask": 3, "market_resolved": 4}[x] for x in T["event_type"].cast(pa.string()).to_pylist()], dtype=np.int8) if T.num_rows < 0 else None
        ets = T["event_type"].cast(pa.string())
        et = np.zeros(T.num_rows, np.int8)
        for nm_, v in (("price_change", 2), ("last_trade_price", 1), ("best_bid_ask", 3), ("market_resolved", 4)):
            et[pc.equal(ets, nm_).to_numpy(zero_copy_only=False)] = v
        tm = ids(T["market"], mk_lookup); ta = ids(T["asset_id"], as_lookup)
        tt = T["timestamp"].cast(pa.int64()).to_numpy() + T["recv_lag_ms"].to_numpy()
        tro = T["row_ordinal"].to_numpy()
        tp, tz = f64(T["price"]), f64(T["size"]); tsd = (T["side"].to_numpy(zero_copy_only=False) == "BUY")
        tbb, tbk = f64(T["best_bid"]), f64(T["best_ask"])
        rep_T = cand_mask(T["market"], cset_rep, batch)
        wa = T["winning_asset_id"].to_pylist() if (et == 4).any() else None
    inv_m = {v: k for k, v in mk_lookup.items()}; inv_a = {v: k for k, v in as_lookup.items()}
    # book rows
    if B is not None:
        bm = ids(B["market"], mk_lookup); ba = ids(B["asset_id"], as_lookup)
        bt = B["timestamp"].cast(pa.int64()).to_numpy() + B["recv_lag_ms"].to_numpy()
        bro = B["row_ordinal"].to_numpy()
        inv_m = {v: k for k, v in mk_lookup.items()}; inv_a = {v: k for k, v in as_lookup.items()}
    # ---- first seen (recv time of the first row of any kind) -----
    fs_new = {}
    allm = []; allt = []
    if T is not None: allm.append(tm); allt.append(tt)
    if B is not None: allm.append(bm); allt.append(bt)
    allm = np.concatenate(allm); allt = np.concatenate(allt)
    o = np.lexsort((allt, allm)); am_, at_ = allm[o], allt[o]
    first = np.r_[True, am_[1:] != am_[:-1]]
    for m_, t_ in zip(am_[first].tolist(), at_[first].tolist()):
        mb = inv_m[m_]
        if mb not in st["first_seen"]:
            st["first_seen"][mb] = t_; fs_new[mb] = t_
    fsv = np.zeros(len(mk_lookup) + 1, dtype=np.int64)
    for mb, m_ in mk_lookup.items():
        fsv[m_] = st["first_seen"].get(mb, 0)
    # canonical asset per market: asset of earliest book-type row (price_change, book) else bba
    canon = st["canon"]
    bk_m, bk_a, bk_t = [], [], []
    if T is not None:
        s = (et == 2); bk_m.append(tm[s]); bk_a.append(ta[s]); bk_t.append(tt[s])
    if B is not None:
        bk_m.append(bm); bk_a.append(ba); bk_t.append(bt)
    if bk_m:
        bk_m = np.concatenate(bk_m); bk_a = np.concatenate(bk_a); bk_t = np.concatenate(bk_t)
        o = np.lexsort((bk_t, bk_m)); m2, a2 = bk_m[o], bk_a[o]
        f2 = np.r_[True, m2[1:] != m2[:-1]]
        for m_, a_ in zip(m2[f2].tolist(), a2[f2].tolist()):
            mb = inv_m[m_]
            if mb not in canon:
                canon[mb] = inv_a[a_]
        # distinct book-type assets per market (diagnostic)
        pr = np.unique(np.stack([bk_m, bk_a], 1), axis=0)
        cnt = collections.Counter(pr[:, 0].tolist())
        stats["markets_two_book_assets"] = int(sum(1 for v in cnt.values() if v > 1))
    # fallback for markets with no price_change / book row yet: the bba asset with most rows
    if T is not None:
        sb = (et == 3)
        if sb.any():
            pr, cn_ = np.unique(np.stack([tm[sb], ta[sb]], 1), axis=0, return_counts=True)
            bestc = {}
            for (m_, a_), c_ in zip(pr.tolist(), cn_.tolist()):
                if c_ > bestc.get(m_, (0, None))[0]:
                    bestc[m_] = (c_, a_)
            for m_, (c_, a_) in bestc.items():
                mb = inv_m[m_]
                if mb not in canon:
                    canon[mb] = inv_a[a_]; st.setdefault("canon_from_bba", set()).add(mb)
    canon_arr = np.full(len(mk_lookup) + 1, -5, dtype=np.int64)
    for mb, m_ in mk_lookup.items():
        c_ = canon.get(mb)
        if c_ is not None:
            canon_arr[m_] = as_lookup.get(c_, -7)   # -7: canonical asset has no rows in this file
    # ---- build event arrays ----
    EV_t, EV_k, EV_ro, EV_m, EV_a, EV_x, EV_y, EV_z, EV_w = [], [], [], [], [], [], [], [], []
    off_canon = 0
    if T is not None:
        age = tt - fsv[tm]
        sel_pc = (et == 2) & (age < WIN_AGE) & rep_T
        ok = sel_pc & (ta == canon_arr[tm])
        off_canon += int((sel_pc & ~ok).sum())
        n = ok.sum()
        EV_t.append(tt[ok]); EV_k.append(np.full(n, 2, np.int8)); EV_ro.append(tro[ok]); EV_m.append(tm[ok]); EV_a.append(ta[ok])
        EV_x.append(tsd[ok].astype(np.float64)); EV_y.append(tp[ok]); EV_z.append(tz[ok]); EV_w.append(np.zeros(n))
        sel_tr = (et == 1) & (age < TRADE_AGE)
        n = sel_tr.sum()
        tix = np.arange(n, dtype=np.float64)
        for kk, dly in ((1, 0), (3, 100), (4, 1000)):
            sk = sel_tr if kk == 1 else (sel_tr & rep_T)
            nk = int(sk.sum())
            ixk = tix if kk == 1 else np.cumsum(sel_tr)[sk].astype(np.float64) - 1
            EV_t.append(tt[sk] - dly); EV_k.append(np.full(nk, kk, np.int8)); EV_ro.append(tro[sk]); EV_m.append(tm[sk]); EV_a.append(ta[sk])
            EV_x.append(tsd[sk].astype(np.float64)); EV_y.append(tp[sk]); EV_z.append(tz[sk]); EV_w.append(ixk)
        # late bba rows (+7 d window) canonical token only
        late = (et == 3) & (age >= LATE0) & (age < LATE1)
        late_rows = {"cid": [], "t": [], "bb": [], "bk": []}
        li = np.flatnonzero(late)
        for i in li.tolist():
            if ta[i] == canon_arr[tm[i]]:
                late_rows["cid"].append("0x" + inv_m[int(tm[i])].hex()); late_rows["t"].append(int(tt[i])); late_rows["bb"].append(float(tbb[i])); late_rows["bk"].append(float(tbk[i]))
        out["late"] = late_rows
        # resolutions
        ri = np.flatnonzero(et == 4)
        rr = {"cid": [], "t": [], "winner": []}
        for i, w in zip(ri.tolist(), [wa[j] for j in ri.tolist()] if wa is not None else []):
            rr["cid"].append("0x" + inv_m[int(tm[i])].hex()); rr["t"].append(int(tt[i])); rr["winner"].append(w.hex() if isinstance(w, bytes) else None)
        out["res"] = rr
    if B is not None:
        ageb = bt - fsv[bm]
        okb = (ageb < WIN_AGE) & (ba == canon_arr[bm])
        off_canon += int(((ageb < WIN_AGE) & ~okb).sum())
        bidx = np.flatnonzero(okb)
        EV_t.append(bt[bidx]); EV_k.append(np.zeros(len(bidx), np.int8)); EV_ro.append(bro[bidx]); EV_m.append(bm[bidx]); EV_a.append(ba[bidx])
        EV_x.append(np.zeros(len(bidx))); EV_y.append(np.zeros(len(bidx))); EV_z.append(np.zeros(len(bidx))); EV_w.append(bidx.astype(np.float64))
        bids_l = B["bids"].to_pylist(); asks_l = B["asks"].to_pylist()
    stats["off_canon_rows"] = off_canon
    if not EV_t or sum(len(x) for x in EV_t) == 0:
        return stats
    Et = np.concatenate(EV_t); Ek = np.concatenate(EV_k); Ero = np.concatenate(EV_ro); Em = np.concatenate(EV_m); Ea = np.concatenate(EV_a)
    Ex = np.concatenate(EV_x); Ey = np.concatenate(EV_y); Ez = np.concatenate(EV_z); Ew = np.concatenate(EV_w).astype(np.int64)
    order = np.lexsort((Ero, Ek, Et))     # time, then kind (0 book, 1 trade, 2 price_change), then row_ordinal
    Et, Ek, Em, Ea, Ex, Ey, Ez, Ew = [x[order] for x in (Et, Ek, Em, Ea, Ex, Ey, Ez, Ew)]
    books_st = st["books"]
    tr_rows = []
    mid_rows = []
    dep_rows = []
    dirty = {}
    next_grid = (int(Et[0]) // GRID + 1) * GRID
    depth_heap = st["depth_heap"]
    last_adj = st["last_adj"]
    def emit(gt):
        for key, ma in dirty.items():
            bk = books_st.get(key)
            if bk is None: continue
            pbb, pbk, abb, abk = best(bk)
            adj = (abb + abk) / 2 if (abb == abb and abk == abk) else np.nan
            v = (adj, pbb, pbk)
            lv_ = last_adj.get(key)
            if lv_ is None or not all((x == y) or (x != x and y != y) for x, y in zip(v, lv_)):
                last_adj[key] = v
                mid_rows.append((ma, gt, adj, pbb, pbk, abb, abk))
        dirty.clear()
        while depth_heap and depth_heap[0][0] <= gt:
            due, key, ma = heapq.heappop(depth_heap)
            bk = books_st.get(key)
            if bk is None: continue
            pbb, pbk, abb, abk = best(bk)
            if pbb == pbb and pbk == pbk:
                mid = (pbb + pbk) / 2
                bu = sum(p * s for p, s in bk[0].items() if mid - 0.05 - 1e-9 <= p <= mid + 1e-9)
                au = sum(p * s for p, s in bk[1].items() if mid - 1e-9 <= p <= mid + 0.05 + 1e-9)
                dep_rows.append((ma, gt, mid, bu, au, 1))
            else:
                dep_rows.append((ma, gt, np.nan, np.nan, np.nan, 0))
    seen_depth = st["depth_seen"]
    pre100, pre1000 = {}, {}
    NEV = len(Et)
    # ---- R4-05 ADDITION: snapshot queue of this file ---------------------------------------------------
    last_upd, last_trade, trig = st["last_upd"], st["last_trade"], st["trig"]
    lh, keep_pending = [], []
    for e in st["snap_pending"]:
        (lh if e[2] in mk_lookup else keep_pending).append(e)
    st["snap_pending"] = keep_pending
    heapq.heapify(lh)
    snap_rows, trig_rows = [], []
    def snap_row(e, due_state_note=0):
        due, _sq, mb_, kind, d, phase = e
        cn = st["canon"].get(mb_)
        bk_ = books_st.get(cn) if cn is not None else None
        if bk_ is None:
            bids_, asks_ = [], []
        else:
            bids_ = sorted(bk_[0].items(), key=lambda x: -x[0]); asks_ = sorted(bk_[1].items())
        return (mb_, kind, d, phase, due, cn, [x[0] for x in bids_], [x[1] for x in bids_], [x[0] for x in asks_], [x[1] for x in asks_],
                last_upd.get(cn, -1) if cn is not None else -1, last_trade.get(mb_, -1), due_state_note)
    def take_snaps(t_next):
        # the book displayed at the due moment = the state after every event with time <= due; taken before the first event with time > due
        while lh and lh[0][0] < t_next:
            snap_rows.append(snap_row(heapq.heappop(lh)))
    del T, tabs
    for b0 in range(0, NEV, 200000):
      sl = slice(b0, b0 + 200000)
      Etl, Ekl, Eml, Eal, Exl, Eyl, Ezl, Ewl = [x[sl].tolist() for x in (Et, Ek, Em, Ea, Ex, Ey, Ez, Ew)]
      for i in range(len(Etl)):
          t = Etl[i]
          if t >= next_grid:
              emit(next_grid)
              next_grid = (t // GRID + 1) * GRID
          if lh and lh[0][0] < t:
              take_snaps(t)
          ma = Eml[i]; key = Eal[i]; k = Ekl[i]
          mb = inv_m[ma]
          if k >= 3 or k == 1:
              cn = st["canon"].get(mb)
              bk = books_st.get(cn) if cn is not None else None
              if k == 1:
                  j = int(Ewl[i])
                  p100 = pre100.get(j, (np.nan,) * 4); p1000 = pre1000.get(j, (np.nan,) * 4)
                  tr_rows.append((mb, inv_a[key], cn, t, Eyl[i], Ezl[i], int(Exl[i]), p100[0], p100[1], p100[2], p100[3], p1000[0], p1000[1]))
                  # ---- R4-05 ADDITION: trigger engine (taker buys only; births only; replayed markets only) ----
                  if Exl[i] == 1.0:
                      cr = CREATED.get(mb)
                      if cr is not None and W0 <= cr < W1 and mb in cset_rep and 0 <= t - cr < 6 * H:
                          fs_ = st["first_seen"].get(mb)
                          if fs_ is not None and -300000 <= fs_ - cr <= H:
                              p_ = Eyl[i]
                              tg = trig.get(mb)
                              kind_ = None
                              if 0.70 - 1e-9 <= p_ <= 0.90 + 1e-9 and (tg is None or "F" not in tg):
                                  kind_ = "F"
                              elif p_ < 0.30 - 1e-9 and (tg is None or "G" not in tg):
                                  kind_ = "G"
                              if kind_ is not None:
                                  trig.setdefault(mb, {})[kind_] = t
                                  trig_rows.append((mb, kind_, t, inv_a[key], p_, Ezl[i], cr))
                                  for d_ in (DELAYS_F if kind_ == "F" else DELAYS_G):
                                      for ph_, off_ in ((0, 0), (1, SNAP_AGE)):
                                          st["seq"] += 1
                                          heapq.heappush(lh, (t + d_ + off_, st["seq"], mb, kind_, d_, ph_))
                  last_trade[mb] = t
              else:
                  (pre100 if k == 3 else pre1000)[int(Ewl[i])] = best(bk) if (bk is not None and (bk[0] or bk[1])) else (np.nan,) * 4
              continue
          akey = inv_a[key]
          bk = books_st.get(akey)
          if bk is None:
              bk = books_st[akey] = ({}, {})
              if mb not in seen_depth:
                  seen_depth.add(mb)
                  heapq.heappush(depth_heap, (st["first_seen"][mb] + DEPTH_AGE, akey, mb))
          last_upd[akey] = t
          if k == 2:
              d = bk[0] if Exl[i] else bk[1]
              p = round(Eyl[i], 4); s_ = Ezl[i]
              if s_ > 0: d[p] = s_
              else: d.pop(p, None)
              dirty[akey] = mb
          else:
              j = Ewl[i]
              bk[0].clear(); bk[1].clear()
              bk[0].update(lv(bids_l[j])); bk[1].update(lv(asks_l[j]))
              dirty[akey] = mb
    emit(next_grid)
    st["snap_pending"].extend(lh)       # R4-05 ADDITION
    out["snap"] = snap_rows; out["trig"] = trig_rows
    # write
    out["tr"] = tr_rows; out["mid"] = mid_rows; out["dep"] = dep_rows; out["fs_new"] = fs_new
    stats["trades"] = len(tr_rows); stats["mid_rows"] = len(mid_rows); stats["events"] = NEV
    return stats


def write_hour(tag, out_all, stats):
    def hx(b): return "0x" + b.hex() if isinstance(b, bytes) else None
    tr = out_all["tr"]
    pq.write_table(pa.table({"cid": [hx(r[0]) for r in tr], "asset": [r[1].hex() for r in tr], "canon": [r[2].hex() if r[2] else None for r in tr],
                             "t": pa.array([r[3] for r in tr], pa.int64()), "price": pa.array([r[4] for r in tr], pa.float64()),
                             "size": pa.array([r[5] for r in tr], pa.float64()), "buy": pa.array([r[6] for r in tr], pa.int8()),
                             "pbb": pa.array([r[7] for r in tr], pa.float64()), "pbk": pa.array([r[8] for r in tr], pa.float64()),
                             "abb": pa.array([r[9] for r in tr], pa.float64()), "abk": pa.array([r[10] for r in tr], pa.float64()),
                             "pbb1": pa.array([r[11] for r in tr], pa.float64()), "pbk1": pa.array([r[12] for r in tr], pa.float64())}), f"{HR}/{tag}.tr.parquet")
    md = out_all["mid"]
    pq.write_table(pa.table({"cid": [hx(r[0]) for r in md], "t": pa.array([r[1] for r in md], pa.int64()), "adj": pa.array([r[2] for r in md], pa.float64()),
                             "pbb": pa.array([r[3] for r in md], pa.float64()), "pbk": pa.array([r[4] for r in md], pa.float64()),
                             "abb": pa.array([r[5] for r in md], pa.float64()), "abk": pa.array([r[6] for r in md], pa.float64())}), f"{HR}/{tag}.mid.parquet")
    dp = out_all["dep"]
    pq.write_table(pa.table({"cid": [hx(r[0]) for r in dp], "t": pa.array([r[1] for r in dp], pa.int64()), "mid": pa.array([r[2] for r in dp], pa.float64()),
                             "bid_usd": pa.array([r[3] for r in dp], pa.float64()), "ask_usd": pa.array([r[4] for r in dp], pa.float64()),
                             "ok": pa.array([r[5] for r in dp], pa.int8())}), f"{HR}/{tag}.dep.parquet")
    lt = out_all["late"]
    pq.write_table(pa.table({"cid": pa.array(lt["cid"], pa.string()), "t": pa.array(lt["t"], pa.int64()), "bb": pa.array(lt["bb"], pa.float64()), "bk": pa.array(lt["bk"], pa.float64())}), f"{HR}/{tag}.late.parquet")
    rs = out_all["res"]
    pq.write_table(pa.table({"cid": pa.array(rs["cid"], pa.string()), "t": pa.array(rs["t"], pa.int64()), "winner": pa.array(rs["winner"], pa.string())}), f"{HR}/{tag}.res.parquet")
    sn = out_all["snap"]
    pq.write_table(pa.table({"cid": [hx(r[0]) for r in sn], "kind": [r[1] for r in sn], "delay_ms": pa.array([r[2] for r in sn], pa.int32()),
                             "phase": pa.array([r[3] for r in sn], pa.int8()), "due": pa.array([r[4] for r in sn], pa.int64()),
                             "canon": [r[5].hex() if r[5] else None for r in sn],
                             "bid_p": pa.array([r[6] for r in sn], pa.list_(pa.float64())), "bid_s": pa.array([r[7] for r in sn], pa.list_(pa.float64())),
                             "ask_p": pa.array([r[8] for r in sn], pa.list_(pa.float64())), "ask_s": pa.array([r[9] for r in sn], pa.list_(pa.float64())),
                             "last_upd": pa.array([r[10] for r in sn], pa.int64()), "last_trade": pa.array([r[11] for r in sn], pa.int64()),
                             "finalized": pa.array([r[12] for r in sn], pa.int8())}), f"{HR}/{tag}.snap.parquet")
    tg = out_all["trig"]
    pq.write_table(pa.table({"cid": [hx(r[0]) for r in tg], "kind": [r[1] for r in tg], "t": pa.array([r[2] for r in tg], pa.int64()),
                             "asset": [r[3].hex() for r in tg], "price": pa.array([r[4] for r in tg], pa.float64()),
                             "size": pa.array([r[5] for r in tg], pa.float64()), "created_ms": pa.array([r[6] for r in tg], pa.int64())}), f"{HR}/{tag}.trig.parquet")
    fs = out_all["fs_new"]
    pq.write_table(pa.table({"cid": [hx(k) for k in fs], "t_first": pa.array(list(fs.values()), pa.int64())}), f"{HR}/{tag}.fs.parquet")
    json.dump(stats, open(f"{HR}/{tag}.done.json", "w"))


def main():
    pa.set_memory_pool(pa.system_memory_pool())
    import ctypes, gc
    libc = ctypes.CDLL('libc.so.6')
    first, last, deadline = sys.argv[1], sys.argv[2], sys.argv[3]
    if "--gamma" in sys.argv:
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import s1_gamma
        threading.Thread(target=s1_gamma.run, daemon=True).start()
    c = pq.read_table(f"{OUT}/cands_fix.parquet", columns=["cid", "klass"]).to_pydict()
    cset = {bytes.fromhex(x[2:]) for x, k in zip(c["cid"], c["klass"]) if k in ("other", "short_crypto_slug", "esports")}
    cset_rep = {bytes.fromhex(x[2:]) for x, k in zip(c["cid"], c["klass"]) if k in ("other", "esports")}
    # ---- R4-05 ADDITION: creation times from the public market records (R4-04's copy, plus the esports records requested for this test)
    for fn in ("gamma_births_r04.jsonl", "gamma_esports.jsonl"):
        if os.path.exists(f"{OUT}/{fn}"):
            for ln in open(f"{OUT}/{fn}"):
                r = json.loads(ln)
                if r.get("createdAt"):
                    CREATED[bytes.fromhex(r["cid"][2:])] = int(dt.datetime.fromisoformat(r["createdAt"].replace("Z", "+00:00")).timestamp() * 1000)
    print("created times loaded", len(CREATED), flush=True)
    hours = []
    t = dt.datetime.strptime(first, "%Y-%m-%dT%H"); tl = dt.datetime.strptime(last, "%Y-%m-%dT%H")
    while t <= tl:
        hours.append(t.strftime("%Y-%m-%dT%H")); t += dt.timedelta(hours=1)
    stp = f"{OUT}/state_fix.pkl"
    if os.path.exists(stp):
        st = pickle.load(open(stp, "rb"))
    else:
        st = {"first_seen": {}, "canon": {}, "books": {}, "depth_heap": [], "last_adj": {}, "depth_seen": set(), "done": [],
              "last_upd": {}, "last_trade": {}, "trig": {}, "snap_pending": [], "seq": 0}
    todo = [h for h in hours if h not in st["done"] and not os.path.exists(f"{HR}/{h}.done.json")]
    dl_h, dl_m = map(int, deadline.split(":"))
    q = queue.Queue(maxsize=1)
    slot = threading.Semaphore(1)
    def producer():
        for h in todo:
            slot.acquire()          # the next hour is downloaded only after the consumer has worked through most of the current one
            r = None
            for att in range(4):
                try:
                    r = fetch_hour(h)
                except Exception as ex:
                    r = None
                if r is not None: break
                time.sleep(60)
            q.put((h, r))
        q.put(None)
    threading.Thread(target=producer, daemon=True).start()
    while True:
        item = q.get()
        if item is None: break
        tag, files = item
        t0 = time.time()
        now = dt.datetime.now(dt.timezone.utc)
        if (now.hour, now.minute) >= (dl_h, dl_m):
            print("deadline reached before", tag, flush=True); break
        if files is None:
            print("FETCH FAILED after retries", tag, "- abort, no hole", flush=True); os._exit(1)
        out_all = {"tr": [], "mid": [], "dep": [], "snap": [], "trig": [], "late": {"cid": [], "t": [], "bb": [], "bk": []}, "res": {"cid": [], "t": [], "winner": []}, "fs_new": {}}
        stats = {"tag": tag, "files": []}
        tot_b = sum(os.path.getsize(p) for ps in files.values() for p in ps); done_b = 0; released = False
        for cat, paths in sorted(files.items(), key=lambda kv: -sum(os.path.getsize(p) for p in kv[1])):
            out = {}
            try:
                K = 4 if cat == "weather" else (2 if cat == "esports" else 1)      # the weather file has ~6 million candidate rows an hour: processed in 4 market batches
                outs_b = []
                for bi in range(K):
                    ob = {}
                    s = proc_file(paths, cat, tag, st, cset, ob, cset_rep, (bi, K) if K > 1 else None)
                    s['rss_mb'] = rss_mb(); s['batch'] = bi
                    gc.collect(); libc.malloc_trim(0)
                    outs_b.append(ob)
                    if K > 1: stats["files"].append(s)
                for ob in outs_b:
                    for k_ in ("tr", "mid", "dep", "snap", "trig"): out.setdefault(k_, []).extend(ob.get(k_, []))
                    for k_ in ("late", "res"):
                        for kk_, vv_ in ob.get(k_, {}).items(): out.setdefault(k_, {}).setdefault(kk_, []).extend(vv_)
                    out.setdefault("fs_new", {}).update(ob.get("fs_new", {}))
                if s['rss_mb'] > 2300: raise MemoryError('rss over 2300 MB')
            except BaseException:
                import traceback; traceback.print_exc()
                print("ABORT: error in", tag, cat, "- no silent holes; hour not written", flush=True)
                os._exit(1)
            if K == 1: stats["files"].append(s)
            gc.collect(); libc.malloc_trim(0)
            for p in paths:
                done_b += os.path.getsize(p); os.remove(p)
            if not released and done_b > 0.6 * tot_b:
                released = True; slot.release()
            for k in ("tr", "mid", "dep", "snap", "trig"):
                out_all[k] += out.get(k, [])
            for k in ("late", "res"):
                for kk, vv in out.get(k, {}).items(): out_all[k][kk] += vv
            out_all["fs_new"].update(out.get("fs_new", {}))
        # ---- R4-05 ADDITION: after the last hour, snapshots still pending whose due moment lies inside the record are taken from the final state
        if tag == last:
            fin, rest = [], []
            for e in st["snap_pending"]:
                (fin if e[0] <= RECORD_END else rest).append(e)
            for e in fin:
                mb_ = e[2]; cn = st["canon"].get(mb_); bk_ = st["books"].get(cn) if cn is not None else None
                bids_ = sorted(bk_[0].items(), key=lambda x: -x[0]) if bk_ else []; asks_ = sorted(bk_[1].items()) if bk_ else []
                out_all["snap"].append((mb_, e[3], e[4], e[5], e[0], cn, [x[0] for x in bids_], [x[1] for x in bids_], [x[0] for x in asks_], [x[1] for x in asks_],
                                        st["last_upd"].get(cn, -1) if cn is not None else -1, st["last_trade"].get(mb_, -1), 1))
            st["snap_pending"] = rest
            stats["final_snaps"] = len(fin); stats["pending_after_record"] = len(rest)
        # retire books of markets older than the window (free memory)
        stats["secs"] = round(time.time() - t0, 1)
        write_hour(tag, out_all, stats)
        st["done"].append(tag)
        # drop books of assets whose market is past the window
        tnow = int(dt.datetime.strptime(tag, "%Y-%m-%dT%H").replace(tzinfo=dt.timezone.utc).timestamp() * 1000) + H
        drop = [a for a in st["books"] if a not in st["canon"].values() and False]
        dead = {a for m, a in st["canon"].items() if tnow - st["first_seen"].get(m, tnow) > WIN_AGE + H}
        for a in dead:
            st["books"].pop(a, None); st["last_adj"].pop(a, None); st["last_upd"].pop(a, None)
        pickle.dump(st, open(stp + ".tmp", "wb")); os.replace(stp + ".tmp", stp)
        if not released: slot.release()
        try:
            for f in os.listdir(f"{OUT}/raw/{tag}"): os.remove(f"{OUT}/raw/{tag}/{f}")
            os.rmdir(f"{OUT}/raw/{tag}")
        except Exception: pass
        print(tag, "done", round(time.time() - t0, 1), "s; trades", len(out_all["tr"]), "mid rows", len(out_all["mid"]), "books", len(st["books"]), flush=True)
    print("FINISHED", flush=True)


if __name__ == "__main__":
    main()
