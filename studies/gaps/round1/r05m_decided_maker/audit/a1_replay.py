"""Auditor's own replay for RND1-05M (no import of the executor's code).
usage: python3 -I a1_replay.py [all|sample]
Builds windows from the parent's mdays.csv + labels.json + label_vs_settlement.csv, replays the YES book from the
rewards_yield_map extracts in receive-time order, places the protocol's quote, scores it with an independent
implementation of the venue formula as the rewards study states it, allocates R/1440 x share, and finds fills.
Writes audit/a_minutes.csv.
"""
import os, sys, json, glob, datetime as dt
import numpy as np, pandas as pd, pyarrow.parquet as pq

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "../../../../.."))
EXT = ROOT + "/data/rewards_yield_map/ext"
PAR = ROOT + "/data/r05_decided_rewarded"
PARO = ROOT + "/studies/gaps/round1/r05_decided_rewarded/out"
N = 1001

labels = json.load(open(PAR + "/labels.json"))
byci = {v["ci"]: v for v in labels.values()}
md = pd.read_csv(PAR + "/mdays.csv")
lvs = pd.read_csv(PARO + "/label_vs_settlement.csv")
scored = set(lvs.loc[lvs.agree.notna(), "ci"].astype(int))

rows = []
for r in md.itertuples(index=False):
    if not (r.labelled == 1 and r.open_on_day == 1 and r.post_decision_in_day == 1 and r.ci in scored):
        continue
    d0 = int(pd.Timestamp(r.date + "T00:00:00Z").timestamp() * 1000)
    end = d0 + 86400000
    if isinstance(r.closed_time, str) and r.closed_time:
        end = min(end, int(pd.Timestamp(r.closed_time).timestamp() * 1000))
    T = int(byci[r.ci]["T_ms"])
    lo = max(d0, T + 60000)
    if lo < end:
        rows.append((r.ci, r.date, lo, end, T, float(r.rate), float(r.msz), float(r.v), int(byci[r.ci]["label_yes"])))
W = pd.DataFrame(rows, columns=["ci", "date", "lo", "hi", "T", "R", "msz", "v", "lab"])
if len(sys.argv) > 1 and sys.argv[1] == "sample":
    s = pd.read_csv(HERE + "/sample_md.csv")
    W = W.merge(s[["ci", "date"]], on=["ci", "date"])
print("windows", len(W), "markets", W.ci.nunique(), flush=True)

tags = sorted(os.path.basename(p)[:13] for p in glob.glob(EXT + "/*.done.json"))
op = pq.read_table(EXT + "/opening.parquet").to_pandas()


def put(vb, va, isno, bp, bs, ap, az):
    for p, s in zip(bp, bs):
        k = int(round(p * 1000))
        if 0 <= k < N:
            if isno: va[1000 - k] = s
            else: vb[k] = s
    for p, s in zip(ap, az):
        k = int(round(p * 1000))
        if 0 <= k < N:
            if isno: vb[1000 - k] = s
            else: va[k] = s


def score_side(levels_sz, mid, v, bid, msz):
    tot = 0.0
    idx = np.nonzero(levels_sz >= msz)[0]
    for L in idx:
        s = (mid - L) if bid else (L - mid)
        if 0 <= s < v:
            tot += levels_sz[L] * ((v - s) / v) ** 2
    return tot


out = []
cis = sorted(W.ci.unique())
for a in range(0, len(cis), 8):
    ch = [int(x) for x in cis[a:a + 8]]
    f = [("ci", "in", ch)]
    E = pd.concat([pq.read_table(f"{EXT}/{t}.ev.s{j}.parquet", filters=f, columns=["et", "ts", "rts", "ci", "isno", "price", "size", "buy", "ro"]).to_pandas()
                   for t in tags for j in range(3)], ignore_index=True)
    K = pd.concat([pq.read_table(f"{EXT}/{t}.bk.s{j}.parquet", filters=f).to_pandas() for t in tags for j in range(3)], ignore_index=True)
    for ci in ch:
        e = E[E.ci == ci]; k = K[K.ci == ci]
        pcs = e[e.et == 0]
        items = [(int(r.rts), int(r.ts), int(r.ro), 1, bool(r.isno), float(r.price), float(r.size), bool(r.buy)) for r in pcs.itertuples(index=False)]
        snaps = list(k.itertuples(index=False))
        items += [(int(r.rts), int(r.ts), int(r.ro), 0, i, 0, 0, 0) for i, r in enumerate(snaps)]
        items.sort(key=lambda x: (x[0], x[1], x[3], x[2]))
        tr = e[e.et == 1].sort_values("rts")
        p_t = tr.rts.values.astype(np.int64)
        p_px = np.where(tr.isno.values, 1000 - np.rint(tr.price.values * 1000), np.rint(tr.price.values * 1000)).astype(int)
        p_sz = tr["size"].values.astype(float)
        p_bid = np.where(tr.isno.values, tr.buy.values, ~tr.buy.values.astype(bool)).astype(bool)
        vb = np.zeros(N); va = np.zeros(N)
        o = op[op.ci == ci]
        if len(o):
            o2 = o[o.isno == 0]; r = (o2 if len(o2) else o).iloc[0]
            put(vb, va, bool(r.isno), r.bid_px, r.bid_sz, r.ask_px, r.ask_sz)
        Wc = W[W.ci == ci]
        probes = []
        for w in Wc.itertuples(index=False):
            m = 0
            while w.lo + 60000 * m + 30000 <= w.hi:
                probes += [(w.lo + 60000 * m, w, m, 0), (w.lo + 60000 * m + 30000, w, m, 1)]; m += 1
        probes.sort(key=lambda x: x[0])
        pos = 0; offgrid = False; state = {}
        for t, w, m, half in probes:
            while pos < len(items) and items[pos][0] <= t:
                it = items[pos]
                if it[3] == 0:
                    r = snaps[it[4]]; vb[:] = 0; va[:] = 0
                    put(vb, va, bool(r.isno), r.bid_px, r.bid_sz, r.ask_px, r.ask_sz)
                else:
                    _, _, _, _, isno, p, s, buy = it
                    kk = int(round(p * 1000))
                    if 0 <= kk < N:
                        if isno:
                            (va if buy else vb)[1000 - kk] = s
                        else:
                            (vb if buy else va)[kk] = s
                pos += 1
            nz = np.nonzero((vb > 0) | (va > 0))[0]
            if len(nz) and (nz % 10 != 0).any(): offgrid = True
            state[(w.ci, w.date, m, half)] = (vb.copy(), va.copy(), offgrid)
        for w in Wc.itertuples(index=False):
            v = w.v * 10.0; msz = w.msz
            m = 0
            while w.lo + 60000 * m + 30000 <= w.hi:
                tq = w.lo + 60000 * m
                Bq, Aq, og = state[(w.ci, w.date, m, 0)]
                Bs, As, _ = state[(w.ci, w.date, m, 1)]
                tick = 1 if og else 10
                wq = max(int(min(v, 30.0) // tick) * tick, 2 * tick)
                if w.lab == 0: qb, qa = tick, tick + wq
                else: qa, qb = 1000 - tick, 1000 - tick - wq
                bbq = np.nonzero(Bq > 0)[0]; baq = np.nonzero(Aq > 0)[0]
                bb = int(bbq[-1]) if len(bbq) else -1; ba = int(baq[0]) if len(baq) else N
                plb = qb < ba; pla = qa > bb
                # fills: prints with receive time in (tq, min(tq+60s, hi)]
                e1 = min(tq + 60000, w.hi)
                sel = (p_t > tq) & (p_t <= e1); selh = (p_t > tq) & (p_t <= tq + 30000)
                fb = min(msz, p_sz[sel & p_bid & (p_px <= qb)].sum()) if plb else 0.0
                fa = min(msz, p_sz[sel & ~p_bid & (p_px >= qa)].sum()) if pla else 0.0
                hb = plb and bool((selh & p_bid & (p_px <= qb)).any()); ha = pla and bool((selh & ~p_bid & (p_px >= qa)).any())
                lb = plb and not hb; la = pla and not ha
                # score at the sample book
                bm = np.nonzero(Bs >= msz)[0]; am = np.nonzero(As >= msz)[0]
                rb = int(bm[-1]) if len(bm) else None; ra = int(am[0]) if len(am) else None
                share = 0.0; cadj = np.nan
                if plb and pla:
                    amb = max(rb, qb) if (lb and rb is not None) else (qb if lb else rb)
                    ama = min(ra, qa) if (la and ra is not None) else (qa if la else ra)
                    if amb is not None and ama is not None:
                        mid = (amb + ama) / 2.0
                        Qb = msz * ((v - (mid - qb)) / v) ** 2 if (lb and 0 <= mid - qb < v and qb < ama) else 0.0
                        Qa = msz * ((v - (qa - mid)) / v) ** 2 if (la and 0 <= qa - mid < v and qa > amb) else 0.0
                        cb = score_side(Bs, mid, v, True, msz); ca = score_side(As, mid, v, False, msz)
                        inner = 100 <= mid <= 900
                        Q = max(min(Qb, Qa), max(Qb, Qa) / 3) if inner else min(Qb, Qa)
                        c = (min(cb, ca) + (max(cb, ca) - min(cb, ca)) / 3) if inner else min(cb, ca)
                        cadj = c
                        share = Q / (Q + c) if Q > 0 else 0.0
                out.append((w.ci, w.date, m, tq, w.lab, tick, bb, ba, float(Aq[ba]) if ba < N else 0.0, float(Bq[bb]) if bb >= 0 else 0.0, qb, qa, int(plb), int(pla), share, cadj, w.R / 1440 * share, fb, fa))
                m += 1
        print(ci, len(Wc), flush=True)
    del E, K
cols = ["ci", "date", "k", "tq", "lab", "tick", "bb", "ba", "ba_sz", "bb_sz", "qb", "qa", "pl_b", "pl_a", "share", "c_adj", "rew", "fill_b", "fill_a"]
pd.DataFrame(out, columns=cols).to_csv(HERE + "/a_minutes%s.csv" % ("_sample" if len(sys.argv) > 1 and sys.argv[1] == "sample" else ""), index=False)
print("done", len(out))
