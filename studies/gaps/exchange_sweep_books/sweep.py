"""Book sweep of one archive hour (protocol.md, sections 3-6). One process per hour.

usage: python3 -I sweep.py <YYYY-MM-DDTHH> [--cats all|cat1,cat2] [--out DIR]
Downloads the hour's opening_state + category data files into data/exchange_sweep_books/raw/<tag>/, processes each
category file, writes data/exchange_sweep_books/hours/<tag>.<cat>.{ev,rt,mk,q}.parquet / json and deletes the raw files.
"""
import json, os, subprocess, sys, time, datetime as dt
import numpy as np
import pyarrow as pa, pyarrow.parquet as pq, pyarrow.compute as pc

ROOT = "/home/user/polymarket-lab"
D = f"{ROOT}/data/exchange_sweep_books"
DS = "https://huggingface.co/datasets/chitoyuuri/polymarket-l2-v3-1-archive/resolve/main/v3.1"
API = "https://huggingface.co/api/datasets/chitoyuuri/polymarket-l2-v3-1-archive/tree/main/v3.1"
UA = "research-probe/1.0"

# ---- protocol constants (frozen in protocol.md) ----
MOVE = 0.05          # minimum mid move
WIN = 5000           # ms, move window
STAB = 30000         # ms, stability window before the pre-level
STAB_RANGE = 0.02    # max mid range in the stability window
PRE_SPREAD = 0.05    # max spread of the pre-level book
POST_SPREAD = 0.10   # max spread of the book at detection
PRE_LO, PRE_HI = 0.05, 0.95
FIRST_TICK = 0.01    # t0 = first update with the mid >= 1 tick off the pre-level in the move direction
REFR = 60000         # ms refractory per token
REF_H = 600000       # ms reference horizon (10 min)
T_LO, T_HI = 40000, 3000000   # events counted only with t0 - h0 in [40 s, 3000 s)
MARGIN = 0.02        # stale margin against the reference
DELAYS = [0.0, 0.25, 0.5, 1, 2, 5, 10, 30, 60, 120, 300]
UB_SIZES = [20, 50, 200]
RT_DELAYS = [1, 2, 5, 10, 30]
RT_SIZES = [20, 50]
RT_TICK = 0.01

CAT_RATE = {"sports": 0.05, "esports": 0.05, "finance": 0.05, "tech": 0.05, "ai": 0.05, "elections": 0.05,
            "politics": 0.01, "economy": 0.01, "earnings": 0.05, "business": 0.05, "pop-culture": 0.01,
            "weather": 0.01, "geopolitics": 0.0, "world": 0.05, "science": 0.05, "uncategorised": 0.05,
            "unknown": 0.05, "crypto": 0.01, "crypto.bitcoin": 0.01}


# ---- output schemas (fix 2026-11-30, CORRECTION.md): every file gets the same columns, whatever its first row ----
# pa.Table.from_pylist takes the columns from the first row only, so files whose first event was reverted or had no
# reference lost the stale / upper-bound / ref60 columns of every event. Tables are now built column by column from
# these fixed lists; a key missing in a row is written as null. L = taker-delay variants of all categories.
ALL_L = [0.0, 0.25, 1.0]
_F, _I, _S, _B = pa.float64(), pa.int64(), pa.string(), pa.bool_()


def _ev_schema():
    f = [("cid", _S), ("t0", _I), ("tdet", _I), ("m0", _F), ("sgn", _F), ("dmove", _F), ("ref", _F), ("ref_src", _S),
         ("conf", _B), ("chk", _I), ("ref60", _F), ("conf60", _B)]
    for dl in (0, 1, 2, 5, 10, 30):
        f += [(f"xg_{dl}", _F), (f"xf_{dl}", _F)]
    for Lx in ALL_L:
        for dl in (1, 2, 5, 10, 30):
            f += [(f"xubg50_{dl}_L{Lx:g}", _F), (f"xubf50_{dl}_L{Lx:g}", _F)]
    for dl in DELAYS:
        f += [(f"sh_{dl:g}", _F), (f"usd_{dl:g}", _F), (f"pg_{dl:g}", _F), (f"pf_{dl:g}", _F)]
        if dl in (1, 5, 60):
            f += [(f"rm_{dl:g}", _F), (f"tk_{dl:g}", _F)]
    for Lx in ALL_L:
        for dl in DELAYS[1:]:
            for S in UB_SIZES:
                f += [(f"ubg{S}_{dl:g}_L{Lx:g}", _F), (f"ubf{S}_{dl:g}_L{Lx:g}", _F)]
    return pa.schema(f)


def _rt_schema():
    f = [("cid", _S), ("tau", _I), ("m0", _F), ("sgn", _F), ("ptrig", _F), ("mark", _F), ("mark_src", _S), ("res", _F)]
    for Lx in ALL_L:
        for dl in RT_DELAYS:
            for S in RT_SIZES:
                k = f"{S}_{dl}_L{Lx:g}"
                f += [("sh" + k, _F), ("cost" + k, _F), ("ff" + k, _F)]
    return pa.schema(f)


EV_SCHEMA, RT_SCHEMA = _ev_schema(), _rt_schema()
NM_SCHEMA = pa.schema([("cid", _S), ("slug", _S), ("question", _S), ("outcomes", _S), ("assets", _S)])


def rows_to_table(rows, schema):
    """build a table column by column with a fixed schema; keys absent from a row become null; unknown keys fail"""
    names = set(schema.names)
    extra = {k for r in rows for k in r} - names
    if extra:
        raise ValueError(f"row keys not in schema: {sorted(extra)[:5]}")
    return pa.table({fld.name: pa.array([r.get(fld.name) for r in rows], type=fld.type) for fld in schema}, schema=schema)


def curl(url, path, tries=4):
    for a in range(tries):
        r = subprocess.run(["curl", "-s", "-L", "--fail", "-A", UA, "--max-time", "900", "-o", path, url])
        if r.returncode == 0 and os.path.exists(path) and os.path.getsize(path) > 0:
            return True
        time.sleep(3 + 7 * a)
    return False


def f64(col):
    return pc.cast(col, pa.float64()).to_numpy(zero_copy_only=False)


def idx_of(chunked, lookup):
    """dictionary column -> global int ids via a shared lookup dict bytes->id"""
    out = []
    for ch in chunked.chunks:
        if isinstance(ch.type, pa.DictionaryType):
            d = ch.dictionary.to_pylist()
            m = np.array([lookup.setdefault(x, len(lookup)) if x is not None else -1 for x in d], dtype=np.int64)
            ii = ch.indices.to_numpy(zero_copy_only=False)
            out.append(m[ii] if len(m) else np.full(len(ii), -1))
        else:
            out.append(np.array([lookup.setdefault(x, len(lookup)) if x is not None else -1 for x in ch.to_pylist()], dtype=np.int64))
    return np.concatenate(out) if out else np.zeros(0, dtype=np.int64)


class Meta:
    """per-market metadata for fee and taker delay; loaded from meta.parquet (built by meta.py) if present"""
    def __init__(self):
        self.m = {}
        p = f"{D}/meta/meta_min.parquet"
        if os.path.exists(p):
            t = pq.read_table(p, columns=["cid", "slug", "rate"]).to_pydict()
            for c, s, r in zip(t["cid"], t["slug"], t["rate"]):
                self.m[c] = (s, r)

    def rate_delay(self, cid, cat):
        s, r = self.m.get(cid, (None, None))
        s = s or ""
        if r is None or r != r:
            r = CAT_RATE.get(cat, 0.05)
            if cat.startswith("crypto") and ("updown-5m" in s or "updown-15m" in s) and s.startswith("btc"):
                r = 0.05
        if cat in ("sports", "esports") or cat.startswith("sports"):
            L = 0.0 if s.startswith("nba-") else 1.0
        elif cat.startswith("crypto") and ("updown" in s or "up-or-down" in s):
            L = 0.25
        else:
            L = 0.0
        return float(r), L


def opening(path):
    t = pq.read_table(path, columns=["market", "asset_id", "bids", "asks", "best_bid", "best_ask", "book_as_of", "resolved"])
    return t


class OpenState:
    """opening books: best prices for all assets, level lists parsed lazily"""
    def __init__(self, path):
        t = opening(path)
        self.t = t
        self.ix = {a: i for i, a in enumerate(t["asset_id"].to_pylist())}
        self.bb = np.nan_to_num(f64(t["best_bid"]), nan=0.0); self.bk = np.nan_to_num(f64(t["best_ask"]), nan=1.0)
        self.bids = t["bids"].combine_chunks() if t["bids"].num_chunks > 1 else t["bids"].chunk(0)
        self.asks = t["asks"].combine_chunks() if t["asks"].num_chunks > 1 else t["asks"].chunk(0)

    def get(self, a):
        i = self.ix.get(a)
        if i is None:
            return None
        return (float(self.bb[i]), float(self.bk[i]), None, None)

    def book(self, a):
        i = self.ix.get(a)
        if i is None:
            return None
        return (lv(self.bids[i].as_py()), lv(self.asks[i].as_py()))


def lv(lst):
    if not lst:
        return {}
    return {round(float(x["price"]), 4): float(x["size"]) for x in lst if x["size"] is not None and float(x["size"]) > 0}


def process_file(path, cat, h0, OS_by_asset, meta, qual):
    t_start = time.time()
    # a category can be split into parts (.p1, .p2, ...) by row_ordinal range: all parts are read as one file
    paths = path if isinstance(path, list) else [path]
    pfs = [pq.ParquetFile(x) for x in paths]
    look_a, look_m = {}, {}
    # identify row groups by event type
    groups = {}
    for fi, pf in enumerate(pfs):
        for g in range(pf.num_row_groups):
            et = pf.read_row_group(g, columns=["event_type"])["event_type"]
            vals = pc.unique(et.cast(pa.string())).to_pylist()
            for v in vals:
                groups.setdefault(v, []).append((fi, g))
    def rg(name, cols):
        gs = groups.get(name, [])
        if not gs:
            return None
        t = pa.concat_tables([pfs[fi].read_row_group(g, columns=cols + ["event_type"]) for fi, g in gs], promote_options="permissive")
        if len(pc.unique(t["event_type"].cast(pa.string()))) > 1:
            t = t.filter(pc.equal(t["event_type"].cast(pa.string()), name))
        return t
    # ---- best_bid_ask: mid series ----
    b = rg("best_bid_ask", ["timestamp", "recv_lag_ms", "market", "asset_id", "best_bid", "best_ask", "row_ordinal"])
    tr = rg("last_trade_price", ["timestamp", "recv_lag_ms", "market", "asset_id", "price", "size", "side"])
    mr = rg("market_resolved", ["timestamp", "market", "winning_asset_id"])
    nm = rg("new_market", ["timestamp", "market", "slug", "question", "outcomes", "assets_ids"])
    nm_rows = []
    if nm is not None and nm.num_rows:
        for mk_, sl, qu, oc, ai in zip(nm["market"].cast(pa.binary()).to_pylist(), nm["slug"].to_pylist(), nm["question"].to_pylist(),
                                       nm["outcomes"].to_pylist(), nm["assets_ids"].to_pylist()):
            nm_rows.append({"cid": "0x" + mk_.hex(), "slug": sl, "question": qu, "outcomes": json.dumps(oc),
                            "assets": json.dumps([x.hex() if isinstance(x, bytes) else str(x) for x in (ai or [])])})
    nrows = sum(x.metadata.num_rows for x in pfs)
    res = {"cat": cat, "rows": nrows}
    res["new_markets"] = nm_rows
    if b is None or b.num_rows == 0:
        return [], [], {}, res
    bm = idx_of(b["market"], look_m); ba = idx_of(b["asset_id"], look_a)
    bt = b["timestamp"].cast(pa.int64()).to_numpy() - h0
    blag = b["recv_lag_ms"].to_numpy()
    bb = np.nan_to_num(f64(b["best_bid"]), nan=0.0); bk = np.nan_to_num(f64(b["best_ask"]), nan=1.0)
    bro = b["row_ordinal"].to_numpy()
    del b
    # quality: receive lag and gaps (all bba rows)
    res["lag_p50"] = float(np.percentile(blag, 50)); res["lag_p99"] = float(np.percentile(blag, 99))
    ts_sorted = np.sort(bt[(bt >= 0) & (bt < 3600000)])
    if len(ts_sorted) > 1:
        gaps = np.diff(np.concatenate([[0], ts_sorted, [3600000]]))
        res["max_gap_s"] = float(gaps.max() / 1000); res["gaps_over_10s"] = int((gaps > 10000).sum())
        res["gaps_over_60s"] = int((gaps > 60000).sum())
    # canonical asset per market = asset with most bba rows
    pairs = np.stack([bm, ba], 1)
    up, cnt = np.unique(pairs, axis=0, return_counts=True)
    canon = {}
    best = {}
    for (m_, a_), c_ in zip(up.tolist(), cnt.tolist()):
        if c_ > best.get(m_, -1):
            best[m_] = c_; canon[m_] = a_
    inv_a = {v: k for k, v in look_a.items()}; inv_m = {v: k for k, v in look_m.items()}
    a2m = {}
    for m_, a_ in up.tolist():
        a2m[a_] = m_
    carr = np.full(len(look_m) + 1, -2, dtype=np.int64)
    for m_, a_ in canon.items():
        carr[m_] = a_
    is_can = ba == carr[bm]
    # prepend opening-state rows (state at h0) for canonical assets
    oa, ob, ok_ = [], [], []
    for m_, a_ in canon.items():
        o = OS_by_asset.get(inv_a[a_])
        if o is not None:
            oa.append(a_); ob.append(o[0]); ok_.append(o[1])
    sel = is_can & (bt < 3600000)
    A = np.concatenate([np.array(oa, dtype=np.int64), ba[sel]])
    T = np.concatenate([np.full(len(oa), -1, dtype=np.int64), bt[sel]])
    BB = np.concatenate([np.array(ob, dtype=float), bb[sel]]); BK = np.concatenate([np.array(ok_, dtype=float), bk[sel]])
    RO = np.concatenate([np.full(len(oa), -1, dtype=np.int64), bro[sel]])
    o_ = np.lexsort((RO, T, A))
    A, T, BB, BK = A[o_], T[o_], BB[o_], BK[o_]
    MID = (BB + BK) / 2; SPR = BK - BB
    V2 = (BB > 0) & (BK < 1) & (BK > BB)
    key = A * (1 << 23) + (T + 2)
    # per-asset range filter
    starts = np.r_[0, np.flatnonzero(np.diff(A)) + 1]; ends = np.r_[starts[1:], len(A)]
    mx = np.maximum.reduceat(MID, starts) if len(A) else np.zeros(0); mn = np.minimum.reduceat(MID, starts) if len(A) else np.zeros(0)
    act = np.zeros(len(A), bool)
    for s_, e_, a1, a2 in zip(starts, ends, mx, mn):
        if a1 - a2 >= MOVE:
            act[s_:e_] = True
    j5 = np.searchsorted(key, key - WIN, side="right") - 1
    okj = (j5 >= 0)
    j5c = np.clip(j5, 0, None)
    same = okj & (A[j5c] == A)
    mpre = MID[j5c]
    cand = act & same & V2 & (SPR <= POST_SPREAD) & V2[j5c] & (SPR[j5c] <= PRE_SPREAD) & (mpre >= PRE_LO) & (mpre <= PRE_HI) \
        & (np.abs(MID - mpre) >= MOVE - 1e-9) & (T >= 0)
    ci = np.flatnonzero(cand)
    # resolution map: canonical asset -> (t, value)
    resol = {}
    if mr is not None and mr.num_rows:
        for mk_, w_, tt in zip(mr["market"].cast(pa.binary()).to_pylist(), mr["winning_asset_id"].to_pylist(),
                               (mr["timestamp"].cast(pa.int64()).to_numpy() - h0).tolist()):
            mi = look_m.get(mk_)
            if mi is None or mi not in canon or w_ is None:
                continue
            ca = inv_a[canon[mi]]
            resol[canon[mi]] = (tt, 1.0 if w_ == ca else 0.0)
    def mid_at(a_, tq):
        k = a_ * (1 << 23) + (tq + 2)
        j = np.searchsorted(key, k, side="right") - 1
        if j < 0 or A[j] != a_:
            return None
        return MID[j] if V2[j] and SPR[j] <= POST_SPREAD else None
    def ref_at(a_, tq):
        r = resol.get(a_)
        if r is not None and r[0] <= tq:
            return r[1], "res"
        if tq >= 3600000:
            return None, None
        m = mid_at(a_, tq)
        return (m, "mid") if m is not None else (None, None)
    events = []
    last_ev = {}
    for i in ci.tolist():
        a_ = int(A[i]); ti = int(T[i])
        if ti - last_ev.get(a_, -10**9) < REFR:
            continue
        j = int(j5[i]); tpre = int(T[j]) if T[j] >= 0 else 0
        tpre = ti - WIN
        # stability: mid range over rows in [tpre - STAB, tpre] incl. state at tpre - STAB
        k0 = np.searchsorted(key, a_ * (1 << 23) + (tpre - STAB + 2), side="right") - 1
        k0 = max(k0, int(starts[np.searchsorted(starts, i, side="right") - 1]))
        seg = MID[k0:j + 1]
        if len(seg) == 0 or seg.max() - seg.min() > STAB_RANGE + 1e-9 or (T[k0] > tpre - STAB and T[k0] != -1 and tpre - STAB > 0 and False):
            continue
        m0 = float(MID[j]); sgn = 1.0 if MID[i] > m0 else -1.0
        # t0: first row in (j, i] with mid >= 1 tick off m0 in direction
        seg2 = MID[j + 1:i + 1]
        hit = np.flatnonzero(sgn * (seg2 - m0) >= FIRST_TICK - 1e-9)
        t0 = int(T[j + 1 + hit[0]]) if len(hit) else ti
        last_ev[a_] = ti
        if not (T_LO <= t0 < T_HI):
            continue
        ref, src = ref_at(a_, t0 + REF_H)
        events.append({"a": a_, "t0": t0, "tdet": ti, "m0": m0, "sgn": sgn, "dmove": float(MID[i] - m0), "ref": ref, "ref_src": src})
    # ---- trades (canonical-mapped) ----
    trades = {}
    tr_notional = {}
    tr_count = {}
    if tr is not None and tr.num_rows:
        tm = idx_of(tr["market"], look_m); ta = idx_of(tr["asset_id"], look_a)
        tt = tr["timestamp"].cast(pa.int64()).to_numpy() - h0
        tp = f64(tr["price"]); tz = f64(tr["size"]); ts_ = tr["side"].to_numpy(zero_copy_only=False)
        for m_, a_, t_, p_, z_, s_ in zip(tm.tolist(), ta.tolist(), tt.tolist(), tp.tolist(), tz.tolist(), ts_.tolist()):
            tr_notional[m_] = tr_notional.get(m_, 0.0) + p_ * z_
            tr_count[m_] = tr_count.get(m_, 0) + 1
            c_ = canon.get(m_)
            if c_ is None:
                continue
            if a_ != c_:
                p_ = 1.0 - p_; s_ = "SELL" if s_ == "BUY" else "BUY"
            trades.setdefault(c_, []).append((t_, p_, z_, 1 if s_ == "BUY" else -1))
        for c_ in trades:
            trades[c_].sort()
    # ---- real-time triggers (only past information) ----
    triggers = []
    for a_, L in trades.items():
        last = -10**9
        arr = L
        for k, (t_, p_, z_, s_) in enumerate(arr):
            if t_ < T_LO or t_ >= T_HI or t_ - last < REFR:
                continue
            tpre = t_ - WIN
            jj = np.searchsorted(key, a_ * (1 << 23) + (tpre + 2), side="right") - 1
            if jj < 0 or A[jj] != a_ or not V2[jj] or SPR[jj] > PRE_SPREAD:
                continue
            m0 = MID[jj]
            if not (PRE_LO <= m0 <= PRE_HI) or abs(p_ - m0) < MOVE - 1e-9:
                continue
            sgn = 1.0 if p_ > m0 else -1.0
            k0 = np.searchsorted(key, a_ * (1 << 23) + (tpre - STAB + 2), side="right") - 1
            if k0 < 0 or A[k0] != a_:
                k0 = jj
                while k0 > 0 and A[k0 - 1] == a_:
                    k0 -= 1
            seg = MID[k0:jj + 1]
            if seg.max() - seg.min() > STAB_RANGE + 1e-9:
                continue
            # another trade within the previous 3 s also >= MOVE off m0 in the same direction
            ok2 = False
            for q in range(k - 1, -1, -1):
                tq, pq_, _, _ = arr[q]
                if tq < t_ - 3000:
                    break
                if sgn * (pq_ - m0) >= MOVE - 1e-9:
                    ok2 = True; break
            if not ok2:
                continue
            last = t_
            triggers.append({"a": a_, "tau": t_, "m0": float(m0), "sgn": sgn, "ptrig": p_})
    # ---- book replay for event / trigger assets ----
    need = {e["a"] for e in events if e["ref"] is not None} | {x["a"] for x in triggers}
    ev_rows, rt_rows = [], []
    if need:
        need_b = {inv_a[a_] for a_ in need}
        pcs = {a_: [] for a_ in need}
        for fi, g in groups.get("price_change", []):
            t = pfs[fi].read_row_group(g, columns=["event_type", "timestamp", "asset_id", "price", "size", "side", "row_ordinal"])
            col = t["asset_id"]
            masks = []
            for ch in col.chunks:
                d = ch.dictionary.to_pylist()
                hitd = np.array([x in need_b for x in d], dtype=bool)
                masks.append(hitd[ch.indices.to_numpy(zero_copy_only=False)] if len(d) else np.zeros(len(ch), bool))
            msk = np.concatenate(masks)
            if not msk.any():
                continue
            t = t.filter(pa.array(msk))
            t = t.filter(pc.equal(t["event_type"].cast(pa.string()), "price_change"))
            aa = idx_of(t["asset_id"], look_a)
            tt = t["timestamp"].cast(pa.int64()).to_numpy() - h0
            pp = f64(t["price"]); zz = f64(t["size"]); sd = (t["side"].to_numpy(zero_copy_only=False) == "BUY")
            ro = t["row_ordinal"].to_numpy()
            for a_ in np.unique(aa).tolist():
                if a_ in pcs:
                    mm = aa == a_
                    pcs[a_].append((tt[mm], ro[mm], pp[mm], zz[mm], sd[mm]))
        bk_t = rg("book", ["timestamp", "recv_lag_ms", "asset_id", "bids", "asks", "row_ordinal"])
        snaps = {a_: [] for a_ in need}
        for a_ in need:
            o = OS_by_asset.book(inv_a[a_])
            if o is not None:
                snaps[a_].append((-10**9, -1, o[0], o[1]))
        if bk_t is not None and bk_t.num_rows:
            ab = idx_of(bk_t["asset_id"], look_a)
            mm = np.isin(ab, np.array(sorted(need)))
            if mm.any():
                sub = bk_t.filter(pa.array(mm))
                abs_ = ab[mm]
                # book rows carry the venue time of the book's last change and can arrive hours later:
                # a snapshot is placed at its receive time (timestamp + recv_lag_ms)
                tts = sub["timestamp"].cast(pa.int64()).to_numpy() + sub["recv_lag_ms"].to_numpy() - h0
                ros = sub["row_ordinal"].to_numpy()
                for a_, t_, r_, bl, al in zip(abs_.tolist(), tts.tolist(), ros.tolist(), sub["bids"].to_pylist(), sub["asks"].to_pylist()):
                    snaps[a_].append((t_, r_, lv(bl), lv(al)))
        books = {}
        for a_ in need:
            L = pcs[a_]
            if L:
                tt = np.concatenate([x[0] for x in L]); ro = np.concatenate([x[1] for x in L]); pp = np.concatenate([x[2] for x in L])
                zz = np.concatenate([x[3] for x in L]); sd = np.concatenate([x[4] for x in L])
                o_ = np.lexsort((ro, tt))
                books[a_] = (tt[o_], ro[o_], np.round(pp[o_], 4), zz[o_], sd[o_])
            else:
                books[a_] = (np.zeros(0, np.int64), np.zeros(0, np.int64), np.zeros(0), np.zeros(0), np.zeros(0, bool))
            snaps[a_].sort(key=lambda x: (x[0], x[1]))
        def side_at(a_, tq, bid):
            """levels dict of one side of canonical asset at time tq (ms rel h0)"""
            S = snaps[a_]
            base = None; bt_, br_ = -10**18, -10**18
            for s in S:
                if s[0] <= tq:
                    base = s; bt_, br_ = s[0], s[1]
                else:
                    break
            d = dict(base[2] if bid else base[3]) if base is not None else {}
            tt, ro, pp, zz, sd = books[a_]
            lo = np.searchsorted(tt, bt_, side="left"); hi = np.searchsorted(tt, tq, side="right")
            if hi > lo:
                seg = slice(lo, hi)
                m = (sd[seg] == bid) & ((tt[seg] > bt_) | (ro[seg] > br_))
                if m.any():
                    P = pp[seg][m]; Z = zz[seg][m]
                    # last per price
                    rp = P[::-1]; rz = Z[::-1]
                    u, first = np.unique(rp, return_index=True)
                    for p_, z_ in zip(u.tolist(), rz[first].tolist()):
                        if z_ > 0:
                            d[p_] = z_
                        else:
                            d.pop(p_, None)
            return d
        def lcat():
            if cat in ("sports", "esports") or cat.startswith("sports"):
                return [0.0, 1.0]
            if cat.startswith("crypto"):
                return [0.0, 0.25]
            return [0.0]
        LS = lcat()
        for e in events:
            a_ = e["a"]; cid = "0x" + inv_m[a2m[a_]].hex()
            row = {"cid": cid, "t0": e["t0"], "tdet": e["tdet"], "m0": e["m0"], "sgn": e["sgn"], "dmove": e["dmove"],
                   "ref": e["ref"], "ref_src": e["ref_src"]}
            if e["ref"] is None:
                row["conf"] = None
                ev_rows.append(row); continue
            conf = bool(e["sgn"] * (e["ref"] - e["m0"]) >= 0.5 * abs(e["dmove"]))
            row["conf"] = conf
            rres = resol.get(a_)
            res_t = rres[0] if rres else 10**12
            up = e["sgn"] > 0
            def stale_ref(tq, ref):
                # stale levels: (cost per share, shares, gross profit per share, price, fee factor p(1-p)); none after resolution
                if tq >= res_t:
                    return []
                d = side_at(a_, tq, bid=not up)
                lvls = []
                for p_, z_ in d.items():
                    if up and p_ <= ref - MARGIN + 1e-9:
                        lvls.append((p_, z_, ref - p_, p_, p_ * (1 - p_)))
                    elif (not up) and p_ >= ref + MARGIN - 1e-9:
                        lvls.append((1 - p_, z_, p_ - ref, p_, p_ * (1 - p_)))
                lvls.sort()
                return lvls
            # replay check: replayed top of book vs best_bid_ask state at t0 and t0 + 5 s
            nchk = 0
            for tq in (e["t0"], e["t0"] + 5000):
                if tq >= res_t:
                    continue
                k = a_ * (1 << 23) + (tq + 2); j = np.searchsorted(key, k, side="right") - 1
                if j >= 0 and A[j] == a_:
                    bd = side_at(a_, tq, True); ad = side_at(a_, tq, False)
                    rb = max(bd) if bd else 0.0; ra = min(ad) if ad else 1.0
                    nchk += int(abs(rb - BB[j]) < 1e-6 and abs(ra - BK[j]) < 1e-6)
                else:
                    nchk += 0
            row["chk"] = nchk
            # exploratory (protocol addendum): reference = mid at t0 + 60 s
            ref60, src60 = ref_at(a_, e["t0"] + 60000)
            row["ref60"] = ref60
            if ref60 is not None and e["sgn"] * (ref60 - e["m0"]) >= 0.5 * abs(e["dmove"]):
                row["conf60"] = True
                for dl in (0, 1, 2, 5, 10, 30):
                    lv_ = stale_ref(e["t0"] + int(dl * 1000), ref60)
                    row[f"xg_{dl}"] = sum(x[1] * x[2] for x in lv_); row[f"xf_{dl}"] = sum(x[1] * x[4] for x in lv_)
                for Lx in LS:
                    for dl in (1, 2, 5, 10, 30):
                        lv_ = stale_ref(e["t0"] + int((dl + Lx) * 1000), ref60)
                        budget = 50.0; g_ = 0.0; f_ = 0.0
                        for cost, z_, prof, p_, ff in lv_:
                            if budget <= 1e-9:
                                break
                            sh = min(z_, budget / max(cost, 1e-6))
                            budget -= sh * cost; g_ += sh * prof; f_ += sh * ff
                        row[f"xubg50_{dl}_L{Lx:g}"] = g_; row[f"xubf50_{dl}_L{Lx:g}"] = f_
            else:
                row["conf60"] = False
            if conf:
                ref = e["ref"]
                stale = lambda tq: stale_ref(tq, ref)
                st0 = None
                for dl in DELAYS:
                    lv_ = stale(e["t0"] + int(dl * 1000))
                    if dl == 0:
                        st0 = {x[3]: x[1] for x in lv_}
                    row[f"sh_{dl:g}"] = sum(x[1] for x in lv_)
                    row[f"usd_{dl:g}"] = sum(x[1] * x[0] for x in lv_)
                    row[f"pg_{dl:g}"] = sum(x[1] * x[2] for x in lv_)
                    row[f"pf_{dl:g}"] = sum(x[1] * x[4] for x in lv_)
                    if dl in (1, 5, 60):
                        now = {x[3]: x[1] for x in lv_}
                        removed = sum(max(0.0, z_ - now.get(p_, 0.0)) for p_, z_ in st0.items())
                        trd = 0.0
                        for (tq, pq_, zq, sq) in trades.get(a_, []):
                            if tq <= e["t0"]:
                                continue
                            if tq > e["t0"] + dl * 1000:
                                break
                            if up and sq > 0 and pq_ <= ref - MARGIN + 1e-9:
                                trd += zq
                            if (not up) and sq < 0 and pq_ >= ref + MARGIN - 1e-9:
                                trd += zq
                        row[f"rm_{dl:g}"] = removed; row[f"tk_{dl:g}"] = min(removed, trd)
                # upper bound order capture at delay + taker delay (both candidate taker delays of the category)
                for Lx in LS:
                    for dl in DELAYS[1:]:
                        lv_ = stale(e["t0"] + int((dl + Lx) * 1000))
                        for S in UB_SIZES:
                            budget = float(S); g_ = 0.0; f_ = 0.0
                            for cost, z_, prof, p_, ff in lv_:
                                if budget <= 1e-9:
                                    break
                                sh = min(z_, budget / max(cost, 1e-6))
                                budget -= sh * cost; g_ += sh * prof; f_ += sh * ff
                            row[f"ubg{S}_{dl:g}_L{Lx:g}"] = g_; row[f"ubf{S}_{dl:g}_L{Lx:g}"] = f_
            ev_rows.append(row)
        for x in triggers:
            a_ = x["a"]; cid = "0x" + inv_m[a2m[a_]].hex()
            up = x["sgn"] > 0
            mark, src = ref_at(a_, x["tau"] + REF_H)
            rr = resol.get(a_)
            row = {"cid": cid, "tau": x["tau"], "m0": x["m0"], "sgn": x["sgn"], "ptrig": x["ptrig"],
                   "mark": mark, "mark_src": src, "res": (rr[1] if rr else None)}
            for Lx in LS:
                for dl in RT_DELAYS:
                    tq = x["tau"] + int((dl + Lx) * 1000)
                    d = side_at(a_, tq, bid=not up) if (rr is None or tq < rr[0]) else {}
                    lvls = []
                    for p_, z_ in d.items():
                        if up and p_ <= x["ptrig"] + RT_TICK + 1e-9:
                            lvls.append((p_, z_, p_))
                        elif (not up) and p_ >= x["ptrig"] - RT_TICK - 1e-9:
                            lvls.append((1 - p_, z_, p_))
                    lvls.sort()
                    for S in RT_SIZES:
                        budget = float(S); sh_t = 0.0; cost_t = 0.0; ff_t = 0.0
                        for cost, z_, p_ in lvls:
                            if budget <= 1e-9:
                                break
                            sh = min(z_, budget / max(cost, 1e-6))
                            budget -= sh * cost; sh_t += sh; cost_t += sh * cost; ff_t += sh * p_ * (1 - p_)
                        k = f"{S}_{dl}_L{Lx:g}"
                        row["sh" + k] = sh_t; row["cost" + k] = cost_t; row["ff" + k] = ff_t
            rt_rows.append(row)
    # per-market summary (markets seen only in trades were added to the lookup after inv_m was built)
    inv_m = {v: k for k, v in look_m.items()}
    mk = {}
    for m_, a_ in canon.items():
        mk["0x" + inv_m[m_].hex()] = [tr_count.get(m_, 0), tr_notional.get(m_, 0.0), inv_a[a_].hex(), resol.get(a_, (None, None))[1]]
    for m_ in tr_count:
        c = "0x" + inv_m[m_].hex()
        if c not in mk:
            mk[c] = [tr_count[m_], tr_notional[m_], None, None]
    res.update({"markets": len(mk), "canon_assets": len(canon), "events": len(events), "events_ref": sum(1 for e in events if e["ref"] is not None),
                "triggers": len(triggers), "trades": int(sum(tr_count.values())), "notional": float(sum(tr_notional.values())),
                "secs": round(time.time() - t_start, 1)})
    return ev_rows, rt_rows, mk, res


def do_hour(tag, cats, outd=None):
    day, hh = tag[:10], tag[11:13]
    h0 = int(dt.datetime.strptime(tag, "%Y-%m-%dT%H").replace(tzinfo=dt.timezone.utc).timestamp()) * 1000
    outd = outd or f"{D}/hours"; os.makedirs(outd, exist_ok=True)
    done_flag = f"{outd}/{tag}.done.json"
    if os.path.exists(done_flag):
        return
    tmp = f"{D}/raw/{tag}"; os.makedirs(tmp, exist_ok=True)
    lst = f"{tmp}/tree.json"
    if not curl(f"{API}/{day}/{hh}?limit=1000", lst):
        print("tree FAILED", tag, flush=True); return
    names = [x["path"].split("/")[-1] for x in json.load(open(lst))]
    data = [n for n in names if n.endswith(".parquet") and "provenance" not in n and "opening_state" not in n
            and "x_market_index" not in n and "twin_check" not in n and "mirror_dropped" not in n and "book_dropped" not in n]
    op = f"{tmp}/open.parquet"
    if not curl(f"{DS}/{day}/{hh}/{tag}.opening_state.parquet", op):
        print("opening FAILED", tag, flush=True); return
    OS = OpenState(op)
    os.remove(op)
    idx = [n for n in names if ".x_market_index." in n]
    if idx and curl(f"{DS}/{day}/{hh}/{idx[0]}", f"{tmp}/idx.parquet"):
        it = pq.read_table(f"{tmp}/idx.parquet", columns=["market", "category", "sub_tag", "rows"])
        it = it.set_column(0, "market", it["market"].cast(pa.binary()))
        pq.write_table(it, f"{outd}/{tag}.index.parquet", compression="zstd")
        os.remove(f"{tmp}/idx.parquet")
    meta = Meta()
    summary = {"tag": tag, "files": [], "listed": data}
    import re as _re
    bycat = {}
    for fn in data:
        cat = fn[len(tag) + 1:-len(".parquet")]
        cat = _re.sub(r"\.p\d+$", "", cat)
        bycat.setdefault(cat, []).append(fn)
    for cat, fns in bycat.items():
        cat_base = cat
        if cats != "all" and cat_base not in cats:
            continue
        raws = []
        ok = True
        for fn in sorted(fns):
            raw = f"{tmp}/{fn}"
            if not curl(f"{DS}/{day}/{hh}/{fn}", raw):
                print("FAILED", fn, flush=True); summary["files"].append({"file": fn, "failed": True}); ok = False; break
            raws.append(raw)
        if not ok:
            for r_ in raws:
                os.remove(r_)
            continue
        fn = "+".join(sorted(fns))
        try:
            ev, rt, mk, res = process_file(raws, cat_base, h0, OS, meta, None)
        except Exception as ex:
            import traceback; traceback.print_exc()
            summary["files"].append({"file": fn, "error": repr(ex)})
            for r_ in raws:
                os.remove(r_)
            continue
        for r_ in raws:
            os.remove(r_)
        res["file"] = fn
        base = f"{outd}/{tag}.{cat}"
        if ev:
            pq.write_table(rows_to_table(ev, EV_SCHEMA), base + ".ev.parquet")
        if rt:
            pq.write_table(rows_to_table(rt, RT_SCHEMA), base + ".rt.parquet")
        pq.write_table(pa.table({"cid": list(mk.keys()), "ntr": [v[0] for v in mk.values()], "usd": [v[1] for v in mk.values()],
                                 "canon": [v[2] for v in mk.values()], "resv": [v[3] for v in mk.values()]}), base + ".mk.parquet")
        nmr = res.pop("new_markets", [])
        if nmr:
            pq.write_table(rows_to_table(nmr, NM_SCHEMA), base + ".nm.parquet")
        summary["files"].append(res)
        print(tag, cat, json.dumps(res), flush=True)
    for f in os.listdir(tmp):
        os.remove(f"{tmp}/{f}")
    os.rmdir(tmp)
    json.dump(summary, open(done_flag, "w"))


if __name__ == "__main__":
    args = sys.argv[1:]
    cats = "all"; outd = None
    if "--outdir" in args:
        i = args.index("--outdir"); outd = args[i + 1]; args = args[:i] + args[i + 2:]
    if "--cats" in args:
        i = args.index("--cats"); cats = args[i + 1]; args = args[:i] + args[i + 2:]
        cats = "all" if cats == "all" else set(cats.split(","))
    for tag in args:
        t0 = time.time()
        do_hour(tag, cats, outd)
        print("DONE", tag, round(time.time() - t0), "s", flush=True)
