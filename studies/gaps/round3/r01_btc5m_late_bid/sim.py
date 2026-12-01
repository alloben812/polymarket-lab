"""R3-01, one archive hour: checks, replay, resting orders, queue and fills (NOTES_IMPL.md items 1-22).
usage: python3 -I sim.py <ext_pkl> <markets_hour_json (no outcomes)> <btc1s_npz,btc1s_1130_npz> <out_json>
No outcome (op, priceToBeat, finalPrice, winning_asset_id) is read here. Times are ms on the receive clock, relative to
the hour start."""
import sys, os, json, pickle, math
import numpy as np
import pandas as pd

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "..")))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from pmlab import fair
from pmlab.px import Px
from book import Book

ext_p, mk_p, npz_p, out_p = sys.argv[1:5]
TS = [("a", -30.0), ("b", -10.0), ("c", 2.0)]
PRICES = [0.990, 0.991, 0.995, 0.999]
USDS = [50, 200]
MARGINS = [5.0, 2.0, 10.0]
ZMIN = 3.0
EPS = 1e-6

E = pickle.load(open(ext_p, "rb"))
tag = E["tag"]
h0 = int(pd.Timestamp(tag.replace("T", " ") + ":00", tz="UTC").value // 10**9)
H_MS = 3600 * 1000
MK = json.load(open(mk_p))

_ts, _ps = [], []
for _f in npz_p.split(","):
    try:
        _Z = np.load(_f); _ts.append(_Z["t"]); _ps.append(_Z["p"])
    except FileNotFoundError:
        pass
t_all, p_all = np.concatenate(_ts), np.concatenate(_ps)
day0 = h0 - h0 % 86400
sel = (t_all >= day0 - 86400) & (t_all < day0 + 86400)
PX = Px(t_all[sel], p_all[sel]) if sel.any() else None
BIN_OK = PX is not None and PX.t_max >= h0 + 3600 + 130  # closes cover the hour and the cancel scan


def expected_avg(px, t, t0, dur=300, lookback=60):
    s = px.price(t)
    t_avg0, t_end = t0 + dur - lookback, t0 + dur
    if t <= t_avg0:
        return s
    e, r = t - t_avg0, t_end - t
    so_far = px.mean_between(t_avg0, t)
    if so_far != so_far:
        so_far = s
    return (e / lookback) * so_far + (r / lookback) * s


def nonmult(x):
    v = np.asarray(x, float) * 100.0
    return np.abs(v - np.round(v)) > 1e-6


def f(x):
    return None if x is None else float(x)


res_at = {}
if len(E["res"]):
    for m, ts, lag in zip(E["res"].m, E["res"].ts, E["res"].lag):
        res_at[m] = min(res_at.get(m, 1 << 62), int(ts + lag))

out = {"tag": tag, "rows": E["rows"], "binance_ok": bool(BIN_OK), "windows": [], "orders": [], "match": [], "match_all1": [],
       "side": {}, "files": E["files"]}
side_cnt = {}

for mk in MK:
    t0 = mk["t0"]; t1 = t0 + 300
    W = {"tag": tag, "t0": t0, "slug": mk["slug_asked"], "cid": mk.get("cid"), "stat": {}, "lead": {}}
    out["windows"].append(W)
    if not mk.get("cid"):
        W["status"] = "no_gamma"; continue
    mb = bytes.fromhex(mk["cid"][2:])
    toks = [int(x) for x in mk["tokens"]]
    up_i = mk["outcomes"].index("Up") if "Up" in mk["outcomes"] else 0
    up_tok = toks[up_i]
    # check (1) rows exist
    nrows = 0
    cand = {}
    for fr in ("pc", "bba", "tc", "book", "res"):
        d = E[fr]
        if len(d):
            sub = d[d.m == mb]
            nrows += len(sub)
            if fr in ("pc", "bba") and len(sub):
                for a_, n_ in sub.a.value_counts().items():
                    cand.setdefault(fr, {})[a_] = n_
    src = cand.get("pc") or cand.get("bba")
    W["nrows"] = int(nrows)
    if nrows == 0 or not src:
        W["status"] = "no_rows"
        for lab, _ in TS:
            W["stat"][lab] = "1_no_rows"
        continue
    a = max(src, key=src.get)
    ai = int.from_bytes(a, "big")
    W["stored"] = "Up" if ai == up_tok else ("Down" if ai in toks else "other")
    if ai != up_tok:
        W["status"] = "stored_not_up"
        for lab, _ in TS:
            W["stat"][lab] = "1_stored_not_up"
        continue
    W["status"] = "ok"
    minsize = float(mk.get("orderMinSize") or 5)
    B = Book(E, a)
    Bs = Book(E, a)  # separate instance for the trade side check

    pcd = E["pc"]; pcm = pcd[(pcd.m == mb) & (pcd.a == a)]
    bkd = E["book"]; bkm = bkd[(bkd.m == mb) & (bkd.a == a)] if len(bkd) else bkd
    tcd = E["tc"]; tcm_all = tcd[tcd.m == mb] if len(tcd) else tcd
    tcm = tcm_all[tcm_all.a == a].copy()
    tcm["rt"] = tcm.ts + tcm.lag
    tcm = tcm.sort_values(["rt", "ts", "ro"])
    pc_rt = np.sort((pcm.ts + pcm.lag).to_numpy(np.int64)) if len(pcm) else np.zeros(0, np.int64)
    bk_rt = np.sort((bkm.ts + bkm.lag).to_numpy(np.int64)) if len(bkm) else np.zeros(0, np.int64)
    pcb_rt = np.sort(np.concatenate([pc_rt, bk_rt]))
    tc_rt = tcm.rt.to_numpy(np.int64)
    tc_ts = tcm.ts.to_numpy(np.int64); tc_ro = tcm.ro.to_numpy(np.int64)
    tc_p = np.round(tcm.p.to_numpy(float), 4); tc_z = tcm.z.to_numpy(float); tc_side = tcm.side.to_numpy()
    ba_d = E["bba"]; bam = ba_d[(ba_d.m == mb)] if len(ba_d) else ba_d
    allrt = np.sort(np.concatenate([
        (pcd[pcd.m == mb].ts + pcd[pcd.m == mb].lag).to_numpy(np.int64) if len(pcd) else np.zeros(0, np.int64),
        (bam.ts + bam.lag).to_numpy(np.int64) if len(bam) else np.zeros(0, np.int64),
        (bkd[bkd.m == mb].ts + bkd[bkd.m == mb].lag).to_numpy(np.int64) if len(bkd) else np.zeros(0, np.int64),
        (tcm_all.ts + tcm_all.lag).to_numpy(np.int64) if len(tcm_all) else np.zeros(0, np.int64)]))
    # tick proof time (earliest receive time of any proof; opening state counts as received before the hour)
    proofs = []
    o = E["open"].get(a)
    if o and (nonmult(list(o[0].keys())).any() or nonmult(list(o[1].keys())).any()):
        proofs.append(-(1 << 40))
    if len(pcm):
        mm = nonmult(pcm.p.to_numpy(float))
        if mm.any():
            proofs.append(int((pcm.ts + pcm.lag).to_numpy(np.int64)[mm].min()))
    for r_ts, r_lag, r_b, r_a in (zip(bkm.ts, bkm.lag, bkm.bids, bkm.asks) if len(bkm) else []):
        ks = list(r_b.keys()) + list(r_a.keys())
        if ks and nonmult(ks).any():
            proofs.append(int(r_ts + r_lag))
    if len(tcm_all):
        mm = nonmult(tcm_all.p.to_numpy(float))
        if mm.any():
            proofs.append(int((tcm_all.ts + tcm_all.lag).to_numpy(np.int64)[mm].min()))
    tk = E["tick"]
    if len(tk):
        tkm = tk[(tk.m == mb) & (tk.nt < 0.0015) & (tk.nt > 0)]
        if len(tkm):
            proofs.append(int((tkm.ts + tkm.lag).min()))
    tick_proof = min(proofs) if proofs else None
    W["tick_proof_ms"] = tick_proof

    rq = res_at.get(mb)
    W["resolved_ms"] = rq
    pay_ms = (rq + 60000) if rq is not None else (t1 + 600 - h0) * 1000
    W["pay_ms"] = pay_ms

    # side check on all stored-token trades of the market (After the restart: also the info-only counters "zone_*": trades received
    # in [t1 - 30 s, t1 + 120 s] at price >= 0.98 or <= 0.02; nothing decided uses them)
    for rt, p, z, sd in zip(tc_rt, tc_p, tc_z, tc_side):
        bids, asks = Bs.at_inc(int(rt) - 1)
        bb = max(bids) if bids else None; bk = min(asks) if asks else None
        inzone = ((t1 - 30 - h0) * 1000 <= rt <= (t1 + 120 - h0) * 1000) and (p >= 0.98 - EPS or p <= 0.02 + EPS)
        for hyp in ("taker", "resting"):
            if hyp == "taker":
                ref = bb if sd == "SELL" else bk
            else:
                ref = bk if sd == "SELL" else bb
            for key in ([f"{hyp}_{sd}", f"zone_{hyp}_{sd}"] if inzone else [f"{hyp}_{sd}"]):
                c = side_cnt.setdefault(key, {"n": 0, "empty": 0, "exact": 0, "tick1": 0, "notwrong": 0})
                c["n"] += 1
                if ref is None:
                    c["empty"] += 1; continue
                if abs(p - ref) < EPS:
                    c["exact"] += 1
                if abs(p - ref) < 0.0105 + EPS:
                    c["tick1"] += 1
                if hyp == "taker":
                    other = bk if sd == "SELL" else bb
                    if other is None or (p <= other + EPS if sd == "SELL" else p >= other - EPS):
                        c["notwrong"] += 1

    # descriptive only (no decision uses it): rows of the OTHER token near the decided prices in the order window, in Up terms
    oth = tcm_all[tcm_all.a != a]
    if len(oth):
        ort = (oth.ts + oth.lag).to_numpy(np.int64)
        opu = np.round(1.0 - oth.p.to_numpy(float), 4)
        osd = np.where(oth.side.to_numpy() == "BUY", "SELL", "BUY")  # taker side in Up terms
        keep = (ort >= (t1 - 31 - h0) * 1000) & (ort <= (t1 + 125 - h0) * 1000) & ((opu >= 0.98) | (opu <= 0.02))
        W["other_tc"] = [[int(x), float(y), float(z_), str(s_)] for x, y, z_, s_ in
                         zip(ort[keep], opu[keep], oth.z.to_numpy(float)[keep], osd[keep])]
    # model values (cached per second)
    K = PX.twap(t0, 60) if PX is not None else float("nan")
    W["K"] = None if K != K else float(K)
    mc = {}

    def model(s):
        v = mc.get(s)
        if v is None:
            if s < t1:
                Ea = expected_avg(PX, s, t0)
            else:
                Ea = PX.twap(t1, 60)
            z = fair.gap_in_sigmas(PX, s, t0)
            G = (Ea - K) / K * 1e4 if (Ea == Ea and K == K and K != 0) else float("nan")
            v = (G, z)
            mc[s] = v
        return v

    def leader(s, m, zmin=ZMIN):
        G, z = model(s)
        if not (G == G and z == z):
            return None
        if G >= m and z >= zmin:
            return "Up"
        if G <= -m and z <= -zmin:
            return "Down"
        return None

    for lab, off in TS:
        T_ms = int(round((t1 + off - h0) * 1000))
        W.setdefault("T_ms", {})[lab] = T_ms
        sstar = math.floor(t1 + off - 1.15)
        # check 0
        if T_ms > H_MS:
            W["stat"][lab] = "0_beyond_hour"; continue
        if rq is not None and rq <= T_ms:
            W["stat"][lab] = "2_resolved"; continue
        live = bool(((pcb_rt >= T_ms - 10000) & (pcb_rt <= T_ms)).any() and ((tc_rt >= T_ms - 60000) & (tc_rt <= T_ms)).any())
        # replay match at T (checks 0-3 pass)
        bids, asks = B.at_inc(T_ms)
        bb = max(bids) if bids else None; bk = min(asks) if asks else None
        rec = B.recorded(T_ms)
        mval = -1 if rec is None else int(abs((bb if bb is not None else 0.0) - (rec[0] if rec[0] == rec[0] else 0.0)) < EPS and
                                          abs((bk if bk is not None else 1.0) - (rec[1] if rec[1] == rec[1] else 1.0)) < EPS)
        out["match_all1"].append(mval)
        if live:
            out["match"].append(mval)
        Gm, zm = model(sstar) if (PX is not None and BIN_OK) else (float("nan"), float("nan"))
        W.setdefault("G", {})[lab] = None if Gm != Gm else float(Gm)
        W.setdefault("z", {})[lab] = None if zm != zm else float(zm)
        if not BIN_OK:
            lead5 = None
        else:
            lead5 = leader(sstar, 5.0)
        W["lead"][lab] = lead5
        if not live:
            W["stat"][lab] = "3_not_live"
        elif lead5 is None:
            W["stat"][lab] = "4_close_call"
        else:
            W["stat"][lab] = "pass_1_4"
        # orders for every margin whose leader is defined (checks 3 and 4 are recorded, not applied: no-liveness variant)
        if not BIN_OK:
            continue
        for mg in MARGINS:
            side = leader(sstar, mg)
            if side is None:
                continue
            # leader's best ask in leader terms
            lead_ask = (bk if side == "Up" else (None if bb is None else round(1 - bb, 4)))
            for pr in PRICES:
                for usd in USDS:
                    shares = math.floor(100 * usd / pr + 1e-9) / 100.0
                    notional = shares * pr
                    row = {"tag": tag, "t0": t0, "slug": mk["slug_asked"], "cid": mk["cid"], "Tlab": lab, "T_ms": T_ms,
                           "margin": mg, "side": side, "price": pr, "usd": usd, "shares": shares, "notional": notional,
                           "live": live, "lead_ask": f(lead_ask), "t1_ms": (t1 - h0) * 1000, "resolved_ms": rq, "pay_ms": pay_ms}
                    tick_ok = True if pr == 0.990 else (tick_proof is not None and tick_proof <= T_ms)
                    if side == "Up":
                        crossed = (bk is not None and bk <= pr + EPS)
                        lvl = round(pr, 4)
                        Q = float(bids.get(lvl, 0.0))
                    else:
                        lvl = round(1 - pr, 4)
                        crossed = (bb is not None and bb >= lvl - EPS)
                        Q = float(asks.get(lvl, 0.0))
                    row.update(tick_ok=bool(tick_ok), crossed=bool(crossed), Q=Q, Q_usd=Q * pr,
                               edge=bool(t1 + 120 > h0 + 3600))
                    placeable = tick_ok and (not crossed) and (not row["edge"])
                    if placeable:
                        # --- fills ---
                        cancel_t = (t1 + 120 - h0) * 1000
                        reason_t = "timeout"
                        if rq is not None and rq < cancel_t:
                            cancel_t = rq; reason_t = "resolved"
                        want_side = "SELL" if side == "Up" else "BUY"

                        def run(opt, cancel_limit):
                            # displayed-size decreases at our level (price_change rows of the stored token)
                            qa = Q
                            applied = 0.0
                            S_dec = 0.0; S_tr = 0.0
                            fills = []
                            got = 0.0
                            # price_change rows at our level after T, receive order
                            dec_ev = []
                            if opt:
                                pm = pcm[(np.abs(pcm.p.to_numpy(float) - lvl) < EPS) &
                                         ((pcm.side.to_numpy() == "BUY") if side == "Up" else (pcm.side.to_numpy() == "SELL"))]
                                prev = Q
                                if len(pm):
                                    pr_rt = (pm.ts + pm.lag).to_numpy(np.int64)
                                    o_ = np.lexsort((pm.ro.to_numpy(np.int64), pm.ts.to_numpy(np.int64), pr_rt))
                                    sz_ = pm.z.to_numpy(float)
                                    # prev size at T: Q (replayed); later rows set absolute sizes
                                    for k in o_:
                                        if pr_rt[k] <= T_ms:
                                            prev = float(sz_[k]); continue
                                        if sz_[k] < prev:
                                            dec_ev.append((int(pr_rt[k]), prev - float(sz_[k])))
                                        prev = float(sz_[k])
                            di = 0
                            lo = int(np.searchsorted(tc_rt, T_ms, side="right"))
                            for i in range(lo, len(tc_rt)):
                                if tc_rt[i] >= cancel_limit:
                                    break
                                if tc_side[i] != want_side:
                                    continue
                                tp = tc_p[i]; z = float(tc_z[i])
                                if side == "Up":
                                    at = abs(tp - pr) < EPS; thr = tp < pr - EPS
                                else:
                                    at = abs(tp - lvl) < EPS; thr = tp > lvl + EPS
                                if not (at or thr):
                                    continue
                                while di < len(dec_ev) and dec_ev[di][0] <= tc_rt[i]:
                                    S_dec += dec_ev[di][1]; di += 1
                                if thr:
                                    qa = 0.0
                                    fz = min(z, shares - got)
                                else:
                                    S_tr += z
                                    if opt:
                                        extra = max(0.0, S_dec - S_tr)
                                        d_ = max(0.0, extra - applied)
                                        applied += d_
                                        qa = max(0.0, qa - d_)
                                    take = min(z, qa); qa -= take
                                    fz = min(z - take, shares - got)
                                if fz > 1e-9:
                                    got += fz
                                    fills.append([int(tc_rt[i]), float(fz)])
                                    if got >= shares - 1e-9:
                                        return fills, int(tc_rt[i]), "full"
                            return fills, None, None

                        fl, tfull, rf = run(False, cancel_t)
                        if tfull is not None:
                            row.update(fills=fl, cancel_ms=tfull, cancel_reason="full")
                        else:
                            row.update(fills=fl, cancel_ms=int(cancel_t), cancel_reason=reason_t)
                        # After the restart, info only: taker-side volume at or through our price in [T, planned cancel)
                        _lo = int(np.searchsorted(tc_rt, T_ms, side="right")); _hi = int(np.searchsorted(tc_rt, cancel_t, side="left"))
                        _pp = tc_p[_lo:_hi]
                        _lv = pr if side == "Up" else lvl
                        _hit = (tc_side[_lo:_hi] == want_side) & ((np.abs(_pp - _lv) < EPS) | ((_pp < pr - EPS) if side == "Up" else (_pp > lvl + EPS)))
                        row["hit_vol"] = float(tc_z[_lo:_hi][_hit].sum())
                        if mg == 5.0:
                            fo, tfo, _ = run(True, cancel_t)
                            row["fills_opt"] = fo
                            row["cancel_opt_ms"] = tfo if tfo is not None else int(cancel_t)
                            # cancel variant: half margin at later Binance seconds
                            cv_t = None
                            s2 = sstar + 1
                            while (s2 + 1.65) * 1000 <= (row["cancel_ms"] + h0 * 1000):
                                G2, z2 = model(s2)
                                ok = (G2 == G2 and z2 == z2 and ((side == "Up" and G2 >= mg / 2 and z2 >= ZMIN / 2) or
                                                                  (side == "Down" and G2 <= -mg / 2 and z2 <= -ZMIN / 2)))
                                if not ok:
                                    cv_t = int(round((s2 + 1.65 - h0) * 1000)); break
                                s2 += 1
                            if cv_t is None:
                                row["fills_cv"] = fl; row["cancel_cv_ms"] = row["cancel_ms"]
                            else:
                                fc = [x for x in fl if x[0] < cv_t]
                                row["fills_cv"] = fc; row["cancel_cv_ms"] = cv_t
                        # in-life gap between T and cancel
                        endm = row["cancel_ms"]
                        i0 = int(np.searchsorted(allrt, T_ms, side="left")); i1 = int(np.searchsorted(allrt, endm, side="right"))
                        pts = np.concatenate([[T_ms], allrt[i0:i1], [endm]])
                        row["max_gap_ms"] = int(np.diff(pts).max()) if len(pts) > 1 else 0
                    out["orders"].append(row)

for k, v in side_cnt.items():
    out["side"][k] = v

with open(out_p + ".tmp", "w") as fh:
    json.dump(out, fh)
os.replace(out_p + ".tmp", out_p)
st = {}
for w in out["windows"]:
    for lab, s in w["stat"].items():
        st[s] = st.get(s, 0) + 1
no = out["orders"]
print(tag, "windows", len(out["windows"]), "orders", len(no), "filled", sum(1 for r in no if r.get("fills") and r["margin"] == 5.0 and r["live"]),
      "stat", st, "match", sum(x == 1 for x in out["match"]), "/", sum(x >= 0 for x in out["match"]), flush=True)
