"""Auditor's own stage-1 replay on hours fixed by sha1('R3-02-audit:'+tag) (2 Part S, 2 Part F), chosen before any value was looked at.
Own book replay (full book, no zone filter), own event / alive / t0-state / exit; compared with the executor's ev records."""
import sys, os, gzip, pickle, json, hashlib, collections, gc
import numpy as np, pandas as pd
D = "/home/user/polymarket-lab/data/r02_sports_postgame_bid/"; SD = "/home/user/polymarket-lab/data/soccer_follow_books/"
G = {"soccer-top-ml": 105, "soccer-other-ml": 105, "soccer-intl-ml": 105, "nba-ml": 130, "nfl-ml": 180, "cfb-ml": 180, "tennis-ml": 60, "esports-dota2-ml": 60, "esports-cs2-ml": 60}
U = pd.read_parquet(D + "universe_all.parquet")
U = U[U.smt == "moneyline"].set_index("cid")
ms = lambda x: None if pd.isna(x) else int(x.value // 10**6)
k = lambda t: hashlib.sha1(("R3-02-audit:" + t).encode()).hexdigest()
Sh = sorted([t for t in os.listdir(SD + "add2/extract") if not t.startswith(".")], key=k)[:2]
Fh = sorted([f[:13] for f in os.listdir(D + "exF")], key=k)[:2]
P = lambda x: int(round(x * 10000))
tot = collections.Counter()
diffs = []
for part, tag in [("S", t) for t in Sh] + [("F", t) for t in Fh]:
    h0 = int(pd.Timestamp(tag + ":00:00", tz="UTC").value // 10**6); h1 = h0 + 3600000
    if part == "S":
        raw = pickle.load(open(SD + f"add2/extract/{tag}/{tag}.cur.pkl", "rb"))
        mb = pd.read_parquet(SD + "markets_base.parquet", columns=["cid", "token0", "token1", "fam"])
        codes = {}
        for i, c in enumerate(mb.cid):
            if c in U.index and mb.fam.iat[i] in ("soccer-top-ml", "soccer-other-ml"):
                r = U.loc[c]
                if ms(r.S) + G[r.fam] * 60000 <= h1 and (pd.isna(r.closed) or ms(r.closed) > h0) and r.tok0 == mb.token0.iat[i] and r.tok1 == mb.token1.iat[i]:
                    codes[i] = c
    else:
        raw = pickle.load(gzip.open(D + f"exF/{tag}.pkl.gz", "rb"))
        el = pd.read_csv(D + f"eligF/{tag}.csv"); codes = {i: c for i, c in enumerate(el.cid)}
        bad = [c for c in el.cid if not (ms(U.loc[c].S) + G[U.loc[c].fam] * 60000 <= h1 and (pd.isna(U.loc[c].closed) or ms(U.loc[c].closed) > h0))]
        print("F eligibility violations", len(bad))
    ex = {e["cid"]: e for e in pickle.load(gzip.open(D + f"ev/{part}_{tag}.pkl.gz", "rb"))["events"]}
    pc = raw["pc"]; pca = pc[2].astype(np.int64); bba = raw["bba"]; bbaa = bba[2].astype(np.int64); lt = raw["ltp"]; lta = lt[2].astype(np.int64)
    books = collections.defaultdict(list)
    for b in raw["book"]: books[b[3]].append(b)
    res = collections.defaultdict(list)
    for r in raw["res"]: res[r[2]].append(r[0] + r[1])
    for m, cid in codes.items():
        a0, a1 = 2 * m, 2 * m + 1; r = U.loc[cid]; SG = ms(r.S) + G[r.fam] * 60000; closed = ms(r.closed)
        sel = (pca == a0) | (pca == a1)
        n0 = int((pca[sel] == a0).sum()) + len(books[a0]); n1 = int((pca[sel] == a1).sum()) + len(books[a1])
        if n0 and n1: tot["both_tokens_have_book_rows"] += 1
        st = a1 if n1 > n0 else a0; ot = a0 if st == a1 else a1
        msgs = []  # (rt, ts, ro, kind, payload)
        c = pc[:, sel & (pca == st)]
        for j in range(c.shape[1]):
            msgs.append((c[0, j] + c[1, j], c[0, j], c[6, j], 0, (P(c[3, j]), c[4, j], c[5, j] > 0.5)))
        for b in books[st]:
            msgs.append((b[0] + b[1], b[0], b[2], 1, b))
        msgs.sort(key=lambda x: (x[0], x[1], x[2]))
        o = raw["open"].get(st)
        bids = {P(p): z for p, z in o[0].items() if z > 0} if o else {}
        asks = {P(p): z for p, z in o[1].items() if z > 0} if o else {}
        has_state = o is not None
        sts = h0
        def bb(): return max(bids) if bids else 0
        def ba(): return min(asks) if asks else 99999
        T = [h0]; BA = [bb()]; AK = [ba()]; snapsT = []
        states = []  # keep (rt, bids copy, asks copy) lazily only around t0 later
        for (rt, ts, ro, kd, pl) in msgs:
            if kd == 1:
                if ts < sts: continue
                sts = ts; bids = {P(p): z for p, z in pl[4].items() if z > 0}; asks = {P(p): z for p, z in pl[5].items() if z > 0}; has_state = True
            else:
                if ts < sts: continue
                px, z, isb = pl; d = bids if isb else asks
                if z > 0: d[px] = z
                else: d.pop(px, None)
            T.append(int(rt)); BA.append(bb()); AK.append(ba())
        T = np.array(T); BA = np.array(BA); AK = np.array(AK)
        bidX = {"A": BA, "B": np.where(AK < 99999, 10000 - AK, 0)}
        rr = min(res[m]) if res[m] else 1 << 60
        cands = []
        for X, Y in (("A", "B"), ("B", "A")):
            h = (bidX[X] >= 9800) & ~(bidX[Y] >= 9800)
            i = 0; n = len(T)
            while i < n:
                if not h[i]: i += 1; continue
                j = i
                while j + 1 < n and h[j + 1]: j += 1
                a = T[i]; b = T[j + 1] if j + 1 < n else h1
                q = max(SG, a + 300000)
                if q < b and q < rr and q < h1:
                    cands.append((q, X, i == 0)); break
                i = j + 1
        e = ex.get(cid)
        if not cands:
            tot["no_event_mine"] += 1
            if e is not None: diffs.append(("event_only_executor", tag, cid[:12])); tot["mismatch_event"] += 1
            continue
        cands.sort(); q, X, lo = cands[0]
        if e is None:
            diffs.append(("event_only_mine", tag, cid[:12], q, X)); tot["mismatch_event"] += 1; continue
        tot["events_both"] += 1
        sx = st if X == "A" else ot
        if e["q"] != q or e["side_asset"] != sx or e["left_open"] != lo:
            diffs.append(("q/side", tag, cid[:12], e["q"] - q, e["side_asset"] == sx, e["left_open"], lo)); tot["mismatch_q_side"] += 1; continue
        # alive: book-type rows of either token in [q-120 s, q]
        rts = [(pc[0, sel] + pc[1, sel])]
        rts.append(np.array([b[0] + b[1] for a in (a0, a1) for b in books[a]], dtype=float))
        sb = (bbaa == a0) | (bbaa == a1); rts.append(bba[0, sb] + bba[1, sb])
        allb = np.concatenate(rts)
        alive = bool(((allb >= q - 120000) & (allb <= q)).any())
        if alive != e["alive"]: diffs.append(("alive", tag, cid[:12], e["alive"], alive)); tot["mismatch_alive"] += 1
        tot["alive_mine"] += alive
        # state at t0 (sequential)
        t0 = q + 1000
        i0 = int(np.searchsorted(T, t0, side="right") - 1)
        # recompute book at t0 from scratch for ahead
        o = raw["open"].get(st)
        bids = {P(p): z for p, z in o[0].items() if z > 0} if o else {}; asks = {P(p): z for p, z in o[1].items() if z > 0} if o else {}; sts = h0
        for (rt, ts, ro, kd, pl) in msgs:
            if rt > t0: break
            if kd == 1:
                if ts < sts: continue
                sts = ts; bids = {P(p): z for p, z in pl[4].items() if z > 0}; asks = {P(p): z for p, z in pl[5].items() if z > 0}
            else:
                if ts < sts: continue
                px, z, isb = pl; d = bids if isb else asks
                if z > 0: d[px] = z
                else: d.pop(px, None)
        if X == "A": bx, ax = bids, asks
        else: bx = {10000 - p: z for p, z in asks.items()}; ax = {10000 - p: z for p, z in bids.items()}
        bax = min(ax) if ax else None
        ah = {p: float(bx.get(p, 0.0)) for p in (9900, 9950, 9970, 9990)}
        if bax != e["best_ask_X"]: diffs.append(("best_ask_t0", tag, cid[:12], e["best_ask_X"], bax)); tot["mismatch_ask"] += 1
        if any(abs(ah[p] - e["ahead"][p]) > 1e-6 for p in ah): diffs.append(("ahead", tag, cid[:12], e["ahead"], ah)); tot["mismatch_ahead"] += 1
        # exit: first book-type message after t0 where side bid < 9500 (own replay of stored token) or a bba row says so
        bxs = bidX[X]
        jj = np.nonzero((T > t0) & (bxs < 9500))[0]
        ext = int(T[jj[0]]) if len(jj) else 1 << 60
        sbb = bba[:, sb]; rtb = sbb[0] + sbb[1]; isx = sbb[2].astype(np.int64) == sx
        bv = np.where(isx, np.round(sbb[3] * 10000), 10000 - np.round(sbb[4] * 10000))
        kk = np.nonzero((rtb > t0) & (bv < 9500))[0]
        if len(kk): ext = min(ext, int(rtb[kk].min()))
        ext = None if ext >= h1 else ext
        if ext != e["exit_t"]: diffs.append(("exit", tag, cid[:12], e["exit_t"], ext)); tot["mismatch_exit"] += 1
        # prints in the hour
        pl_ = lt[:, (lta == a0) | (lta == a1)]; npr = int(((pl_[0] + pl_[1]) < h1).sum())
        if npr != e["prints"].shape[1]: diffs.append(("prints", tag, cid[:12], e["prints"].shape[1], npr)); tot["mismatch_prints"] += 1
        # won from gamma
        op = json.loads(r.op); w = (1 if op[0 if sx == a0 else 1] == "1" else 0) if sorted(op) == ["0", "1"] else None
        if w != e["won"]: tot["mismatch_won"] += 1
    print(part, tag, "eligible", len(codes), "executor events", len(ex), dict(tot), flush=True)
    del raw, pc, bba, lt, books; gc.collect()
print("TOTAL", dict(tot))
for d in diffs[:60]: print(d)
print("ndiffs", len(diffs))
