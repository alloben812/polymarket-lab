"""Lead 1 (docs/forward-tests.md v1.3.1, "Зацепка 1. BTC 5 минут") replayed on one archive hour
(studies/gaps/leads_archive_replay/protocol.md, mapping item 3). One row per decision, one row per window.

usage: python3 -I compute.py <ext_pkl> <markets_hour_json> <btc1s_npz> <out_json>

Clock: second s closes at s + 1.15 s; t_d = s + deliv on the receive clock (timestamp + recv_lag_ms); the decision
sees the book replayed at t_d; the fill walks the book replayed at t_d + fdelay. Main variant deliv 1.15 s, fdelay 1.0 s;
for information (1.15, 0.5), (1.15, 2.0), (1.05, 1.0), (1.30, 1.0).
"""
import sys, json, pickle, math
import numpy as np
import pandas as pd

sys.path.insert(0, "/home/user/polymarket-lab")
from pmlab import fair  # frozen model, sha256 checked by the driver
from pmlab.px import Px

ext_p, mk_p, npz_p, out_p = sys.argv[1:5]
VARIANTS = {"main": (1150, 1000), "fd0.5": (1150, 500), "fd2.0": (1150, 2000), "dl0.05": (1050, 1000),
            "dl0.30": (1300, 1000)}
TICKET = 10.0
RATE = 0.05
BAND = 18.63
EPS = 1e-9

E = pickle.load(open(ext_p, "rb"))
tag = E["tag"]
h0s = int(pd.Timestamp(tag.replace("T", " ") + ":00", tz="UTC").value // 10**9)
MK = json.load(open(mk_p))

_ts, _ps = [], []
for _f in npz_p.split(","):
    try:
        _Z = np.load(_f); _ts.append(_Z["t"]); _ps.append(_Z["p"])
    except FileNotFoundError:
        pass
t_all, p_all = np.concatenate(_ts), np.concatenate(_ps)
day0 = h0s - h0s % 86400
sel = (t_all >= day0 - 86400) & (t_all < day0 + 86400)
PX = Px(t_all[sel], p_all[sel]) if sel.any() else None


def expected_avg(px, t, t0, dur=300, lookback=60):
    """protocol.md point 12 of studies/gaps/btc5m_lockin (copied from its common.py)."""
    s = px.price(t)
    t_avg0, t_end = t0 + dur - lookback, t0 + dur
    if t <= t_avg0:
        return s
    e, r = t - t_avg0, t_end - t
    so_far = px.mean_between(t_avg0, t)
    if so_far != so_far:
        so_far = s
    return (e / lookback) * so_far + (r / lookback) * s


class Book:
    """Receive-clock replay of the stored token. row_ordinal is numbered per event type in this archive (book,
    price_change and best_bid_ask rows have separate ranges), so it cannot order snapshots against changes; the venue
    timestamp does. A message counts once timestamp + recv_lag_ms <= query. State = the eligible snapshot with the
    latest venue timestamp (opening state if none), then every eligible price change with venue timestamp >= that
    snapshot's, in (timestamp, row_ordinal) order. A change sets the absolute size of its level, so re-applying a
    change already contained in the snapshot is harmless."""

    def __init__(self, a, m):
        o = E["open"].get(a)
        self.open = (dict(o[0]), dict(o[1])) if o else ({}, {})
        bk = E["book"]
        b = bk[bk.a == a].sort_values(["ts", "ro"]) if len(bk) else bk
        if len(b):
            self.s_ts = b.ts.to_numpy(np.int64); self.s_rt = (b.ts + b.lag).to_numpy(np.int64)
            self.s_bids = list(b.bids); self.s_asks = list(b.asks)
        else:
            self.s_ts = np.zeros(0, np.int64); self.s_rt = np.zeros(0, np.int64); self.s_bids = []; self.s_asks = []
        pc = E["pc"]
        c = pc[pc.a == a].sort_values(["ts", "ro"]) if len(pc) else pc
        n = len(c)
        self.c_ts = c.ts.to_numpy(np.int64) if n else np.zeros(0, np.int64)
        self.c_rt = (c.ts + c.lag).to_numpy(np.int64) if n else np.zeros(0, np.int64)
        self.c_p = np.round(c.p.to_numpy(float), 4) if n else np.zeros(0)
        self.c_z = c.z.to_numpy(float) if n else np.zeros(0)
        self.c_b = (c.side.to_numpy() == "BUY") if n else np.zeros(0, bool)
        self.c_sufmin = np.minimum.accumulate(self.c_rt[::-1])[::-1] if n else np.zeros(0, np.int64)
        ba = E["bba"]
        r = ba[ba.a == a].sort_values(["ts", "ro"]) if len(ba) else ba
        self.r_ts = r.ts.to_numpy(np.int64) if len(r) else np.zeros(0, np.int64)
        self.r_rt = (r.ts + r.lag).to_numpy(np.int64) if len(r) else np.zeros(0, np.int64)
        self.r_bb = r.bb.to_numpy(float) if len(r) else np.zeros(0)
        self.r_bk = r.bk.to_numpy(float) if len(r) else np.zeros(0)

    def at(self, q):
        el = np.nonzero(self.s_rt <= q)[0]
        if len(el):
            i = el[-1]  # sorted by (ts, ro): the last eligible one has the latest venue timestamp
            sts = self.s_ts[i]; bids = dict(self.s_bids[i]); asks = dict(self.s_asks[i])
        else:
            sts = -(1 << 60); bids, asks = dict(self.open[0]), dict(self.open[1])
        lo = int(np.searchsorted(self.c_ts, sts, side="left"))
        hi = int(np.searchsorted(self.c_sufmin, q, side="right"))
        if hi > lo:
            idx = np.arange(lo, hi)[self.c_rt[lo:hi] <= q]
            for p, z, b in zip(self.c_p[idx], self.c_z[idx], self.c_b[idx]):
                d = bids if b else asks
                if z > 0:
                    d[p] = z
                else:
                    d.pop(p, None)
        return bids, asks

    def recorded(self, q):
        el = np.nonzero(self.r_rt <= q)[0]
        if not len(el):
            return None
        i = el[-1]
        return self.r_bb[i], self.r_bk[i]


def fav_asks(bids, asks, fav_is_stored):
    if fav_is_stored:
        return sorted(asks.items())
    return sorted(((round(1.0 - p, 4), z) for p, z in bids.items()))


def walk(levels, lim, minsize):
    left, sh, cost, fee, used = TICKET, 0.0, 0.0, 0.0, []
    for p, z in levels:
        if p > lim + EPS or left <= 1e-9:
            break
        take = min(z, left / p)
        sh += take; cost += take * p; fee += RATE * p * (1 - p) * take; left -= take * p; used.append((p, take))
    if sh <= 0:
        return "missed", 0.0, None, 0.0, 0.0, used
    st = "filled" if sh + 1e-9 >= minsize else "below_min"
    return st, sh, cost / sh, fee, cost, used


res_at = {}
if len(E["res"]):
    for m, ts, lag in zip(E["res"].m, E["res"].ts, E["res"].lag):
        res_at[m] = min(res_at.get(m, 1 << 62), int(ts + lag))

lags = E["pc"].lag.to_numpy() if len(E["pc"]) else np.zeros(0)
out = {"tag": tag, "rows": E["rows"], "windows": [], "decisions": [], "match": [],
       "lag_q": [float(np.percentile(lags, q)) for q in (50, 90, 99, 100)] if len(lags) else None}

for mk in MK:
    t0 = mk["t0"]; t1 = t0 + 300
    w = {"tag": tag, "t0": t0, "slug": mk["slug_asked"], "cid": mk.get("cid"), "status": None}
    out["windows"].append(w)
    if not mk.get("cid"):
        w["status"] = "no_gamma"; continue
    mb = bytes.fromhex(mk["cid"][2:])
    toks = [int(x) for x in mk["tokens"]]
    up_i = mk["outcomes"].index("Up") if "Up" in mk["outcomes"] else 0
    up_tok, dn_tok = toks[up_i], toks[1 - up_i]
    op = mk.get("op") or []
    try:
        up_res = float(op[up_i]); dn_res = float(op[1 - up_i])
    except Exception:  # noqa
        up_res = dn_res = None
    w["up_res"] = up_res
    w["fee_gamma"] = (mk.get("feeSchedule") or {}).get("rate")
    minsize = float(mk.get("orderMinSize") or 5)
    # stored token: the one with the most price changes in the hour (else most bba rows)
    cand = {}
    for fr in ("pc", "bba"):
        d = E[fr]
        if len(d):
            for a, n in d[d.m == mb].a.value_counts().items():
                cand.setdefault(fr, {})[a] = n
    src = cand.get("pc") or cand.get("bba")
    if not src:
        w["status"] = "no_book"; continue
    a = max(src, key=src.get)
    ai = int.from_bytes(a, "big")
    if ai not in (up_tok, dn_tok):
        w["status"] = "token_mismatch"; continue
    stored_up = ai == up_tok
    w["stored"] = "Up" if stored_up else "Down"
    B = Book(a, mb)
    if PX is None:
        w["status"] = "no_binance"; continue
    K = PX.twap(t0, 60)
    secs = list(range(t1 - 61, t1 - 2))
    mod = {}
    for s in range(t1 - 63, t1 - 2):
        mod[s] = (fair.fair_up(PX, s, t0), expected_avg(PX, s, t0))
    nan = sum(1 for s in secs if not (mod[s][0] == mod[s][0] and mod[s - 2][0] == mod[s - 2][0]))
    w["model_nan"] = nan
    w["K"] = K
    w["status"] = "ok"
    c123 = []
    for s in secs:
        fs, ea1 = mod[s]; fs2, ea2 = mod[s - 2]
        if not (fs == fs and fs2 == fs2 and K == K):
            continue
        fav1 = fs >= 0.5; fav2 = fs2 >= 0.5
        f1 = max(fs, 1 - fs); f2 = max(fs2, 1 - fs2)
        if not (fav1 == fav2 and f1 >= 0.99 and f2 >= 0.99):
            continue
        if not (abs(ea1 - K) >= BAND and abs(ea2 - K) >= BAND):
            continue
        c123.append((s, fav1, fs, fs2, f1, f2, ea1, ea2))
    w["n_c123"] = len(c123)
    rq = res_at.get(mb)
    for vn, (dl, fd) in VARIANTS.items():
        filled = False; nby = 0; ndec = 0
        for (s, fav_up, fs, fs2, f1, f2, ea1, ea2) in c123:
            if filled:
                break
            q = (s - h0s) * 1000 + dl
            bids, asks = B.at(q)
            fis = fav_up == stored_up
            lv = fav_asks(bids, asks, fis)
            ba = lv[0][0] if lv else None
            if vn == "main":
                rec = B.recorded(q)
                rb = max(bids) if bids else None; rk = min(asks) if asks else None
                if rec is None:
                    out["match"].append(-1)
                else:
                    ok = (abs((rb if rb is not None else 0.0) - (rec[0] if rec[0] == rec[0] else 0.0)) < 1e-6 and
                          abs((rk if rk is not None else 1.0) - (rec[1] if rec[1] == rec[1] else 1.0)) < 1e-6)
                    out["match"].append(int(ok))
            lim = min(f1, f2) - 0.02
            if not (ba is not None and ba >= 0.50 - EPS and ba <= lim + EPS):
                nby += 1
                continue
            ndec += 1
            qf = q + fd
            if rq is not None and qf >= rq:
                st, sh, avg, fee, cost, used = "resolved", 0.0, None, 0.0, 0.0, []
            else:
                fb, fa = B.at(qf)
                st, sh, avg, fee, cost, used = walk(fav_asks(fb, fa, fis), lim, minsize)
                if vn == "main":  # diagnostic only (added during the main run; hours before it lack it)
                    rec = B.recorded(qf)
                    if rec is not None:
                        rb = max(fb) if fb else 0.0; rk = min(fa) if fa else 1.0
                        okf = (abs(rb - (rec[0] if rec[0] == rec[0] else 0.0)) < 1e-6 and
                               abs(rk - (rec[1] if rec[1] == rec[1] else 1.0)) < 1e-6)
                        out.setdefault("match_fill", []).append(int(okf))
            won = None
            if up_res is not None and up_res in (0.0, 1.0):
                won = up_res if fav_up else dn_res
            res = (sh * won - cost - fee) if (st == "filled" and won is not None) else None
            out["decisions"].append({
                "variant": vn, "tag": tag, "t0": t0, "slug": mk["slug_asked"], "cid": mk["cid"], "s": s,
                "sec_to_end": t1 - s, "t_d_ms": q, "fav": "Up" if fav_up else "Down", "fav_stored": fis,
                "f_s": fs if fav_up else 1 - fs, "f_s2": fs2 if fav_up else 1 - fs2, "f_up_s": fs, "f_up_s2": fs2,
                "ea_s": ea1, "ea_s2": ea2, "K": K, "ask_td": ba, "limit": lim, "status": st, "shares": sh,
                "avg": avg, "fee": fee, "notional": cost, "cost": cost + fee, "levels": len(used),
                "won": won, "result": res, "minsize": minsize, "fee_gamma": w["fee_gamma"]})
            if st == "filled":
                filled = True
        w[f"{vn}_filled"] = filled; w[f"{vn}_ndec"] = ndec; w[f"{vn}_nby"] = nby
    w["not_by_price"] = bool(len(c123) > 0 and w["main_ndec"] == 0)

with open(out_p + ".tmp", "w") as fh:
    json.dump(out, fh)
import os
os.replace(out_p + ".tmp", out_p)
nd = [d for d in out["decisions"] if d["variant"] == "main"]
print(tag, "windows", len(out["windows"]), "c123", sum(w.get("n_c123", 0) for w in out["windows"]), "decisions", len(nd),
      "filled", sum(d["status"] == "filled" for d in nd), "match", sum(x == 1 for x in out["match"]), "/", sum(x >= 0 for x in out["match"]),
      "norec", sum(x < 0 for x in out["match"]), flush=True)
