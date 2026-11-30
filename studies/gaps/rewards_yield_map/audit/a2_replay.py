"""Audit: independent per-market replay of the author's extracts. usage: python3 -I a2_replay.py <ci>
Replays 2026-11-26T00 .. 2026-11-30T04 for one market; quoter for placements h and k0 under P and O; writes
data/rewards_yield_map/audit/rep_<ci>.json with per-day facts (cost test, comp median, share median, raw reward, fills)."""
import json, sys, math, glob, datetime as dt
import numpy as np, pyarrow.parquet as pq

ROOT = "/home/user/polymarket-lab/data/rewards_yield_map"
CI = int(sys.argv[1])
cands = json.load(open(ROOT + "/candidates.json")); CIDS = sorted(cands); CID = CIDS[CI]
DAYS = ["2026-11-26", "2026-11-27", "2026-11-28", "2026-11-29"]


def snapshot_params():
    def load(f):
        out = {}
        for x in json.load(open(f)):
            out.setdefault(x["condition_id"], x)
        return out
    old = load("/home/user/polymarket-lab/data/r3/reward_markets_all.json").get(CID)
    new = load(ROOT + "/reward_markets_2026-11-30T204919Z.json").get(CID)
    res = {}
    for d in DAYS:
        for x in (new, old):
            if x is None:
                continue
            act = [r for r in (x.get("rewards_config") or []) if r["start_date"][:10] <= d <= r["end_date"][:10]]
            if act:
                res[d] = (sum(r["rate_per_day"] for r in act), float(x["rewards_min_size"]), float(x["rewards_max_spread"]) * 10)
                break
    return res


PAR = snapshot_params()
J = CI % 3
hours = []
for d in DAYS + ["2026-11-30"]:
    for h in range(24):
        if d == "2026-11-30" and h > 4:
            break
        hours.append(f"{d}T{h:02d}")
ev_cols = ["et", "ts", "rts", "isno", "price", "size", "buy", "best_bid", "best_ask", "new_tick", "ro"]
EV, BK = [], []
for tg in hours:
    f = f"{ROOT}/ext/{tg}.ev.s{J}.parquet"
    t = pq.read_table(f, columns=ev_cols + ["ci"], filters=[("ci", "=", CI)])
    if t.num_rows:
        EV.append(t.to_pandas())
    f = f"{ROOT}/ext/{tg}.bk.s{J}.parquet"
    t = pq.read_table(f, filters=[("ci", "=", CI)])
    if t.num_rows:
        BK.append(t.to_pandas())
import pandas as pd
E = pd.concat(EV) if EV else pd.DataFrame(columns=ev_cols)
B = pd.concat(BK) if BK else None
# event list: (ts, cls, ro, rts, kind, payload)
evs = []
if B is not None:
    for r in B.itertuples(index=False):
        bids, asks = {}, {}
        for p, s in zip(r.bid_px, r.bid_sz):
            l = int(round(p * 1000))
            if s > 0:
                (asks if r.isno else bids)[1000 - l if r.isno else l] = s
        for p, s in zip(r.ask_px, r.ask_sz):
            l = int(round(p * 1000))
            if s > 0:
                (bids if r.isno else asks)[1000 - l if r.isno else l] = s
        evs.append((int(r.ts), 0, int(r.ro), int(r.rts), "B", (bids, asks)))
for r in E.itertuples(index=False):
    if r.et == 0:
        l = int(round(r.price * 1000)); side_bid = (not r.buy) if r.isno else bool(r.buy)
        if r.isno:
            l = 1000 - l
        bb = r.best_bid; ba = r.best_ask
        fb = None if bb != bb else int(round(bb * 1000)); fa = None if ba != ba else int(round(ba * 1000))
        if r.isno:
            fb, fa = (None if fa is None else 1000 - fa), (None if fb is None else 1000 - fb)
        evs.append((int(r.ts), 1, int(r.ro), int(r.rts), "P", (side_bid, l, float(r.size), fb, fa)))
    elif r.et == 3:
        bb = r.best_bid; ba = r.best_ask
        fb = None if bb != bb else int(round(bb * 1000)); fa = None if ba != ba else int(round(ba * 1000))
        if r.isno:
            fb, fa = (None if fa is None else 1000 - fa), (None if fb is None else 1000 - fb)
        evs.append((int(r.ts), 1, int(r.ro), int(r.rts), "F", (fb, fa)))
    elif r.et == 2:
        evs.append((int(r.ts), 1, int(r.ro), int(r.rts), "T", float(r.new_tick)))
prints = []
for r in E[E.et == 1].itertuples(index=False):
    l = int(round(r.price * 1000)); y = 1000 - l if r.isno else l
    bidside = bool(r.buy) if r.isno else (not r.buy)
    prints.append((int(r.ts), y, bidside, float(r.size)))
prints.sort()
pts = np.array([p[0] for p in prints], np.int64)
# opening state
op = pq.read_table(ROOT + "/ext/opening.parquet", filters=[("ci", "=", CI)]).to_pandas()
bids, asks, tick1, known = {}, {}, False, False
if len(op):
    o = op.sort_values("isno").iloc[0]
    for p, s in zip(o.bid_px, o.bid_sz):
        l = int(round(p * 1000))
        if s > 0:
            (asks if o.isno else bids)[1000 - l if o.isno else l] = s
    for p, s in zip(o.ask_px, o.ask_sz):
        l = int(round(p * 1000))
        if s > 0:
            (bids if o.isno else asks)[1000 - l if o.isno else l] = s
    known = True
    tick1 = (o.tick == o.tick and o.tick < 0.005)
# order by receive time bucket then venue order inside: process grid instant by instant
evs.sort(key=lambda e: (e[0], e[1], e[2]))
rts_arr = np.array([e[3] for e in evs], np.int64)
order = np.argsort(rts_arr, kind="stable")  # pending queue by rts
day0 = int(dt.datetime(2026, 11, 26, tzinfo=dt.timezone.utc).timestamp() * 1000)
NI = 2 * 1440 * 4 + 2 * 60 * 5
feed = None; feed_t = -1; snap_t = -1
ptr = 0
res = {d: {} for d in DAYS}


def adj(side, msz):
    if side == "b":
        c = [l for l, s in bids.items() if s >= msz]
        return max(c) if c else None
    c = [l for l, s in asks.items() if s >= msz]
    return min(c) if c else None


def score_c(mid, v, msz):
    q1 = sum(s * ((v - (mid - l)) / v) ** 2 for l, s in bids.items() if s >= msz and 0 <= mid - l < v)
    q2 = sum(s * ((v - (l - mid)) / v) ** 2 for l, s in asks.items() if s >= msz and 0 <= l - mid < v)
    lo, hi = min(q1, q2), max(q1, q2)
    return lo + (hi - lo) / 3 if 100 <= mid <= 900 else lo


def q_u(mid, v, msz, qb, qa):
    q1 = msz * ((v - (mid - qb)) / v) ** 2 if qb is not None and 0 <= mid - qb < v else 0.0
    q2 = msz * ((v - (qa - mid)) / v) ** 2 if qa is not None and 0 <= qa - mid < v else 0.0
    lo, hi = min(q1, q2), max(q1, q2)
    return max(lo, hi / 3) if 100 <= mid <= 900 else lo


# per placement state
PLS = [("h", "P"), ("h", "O"), ("0", "P"), ("0", "O")]
inv = {k: [0.0, 0.0, 0.0, 0.0] for k in PLS}   # yes shares, no shares, yes cost, no cost
live = {k: None for k in PLS}
fills = {k: [] for k in PLS}
inst_state = []  # (i, valid, bb, ba, mid_raw)
uni = {}
mids = {}
for i in range(NI):
    S = day0 + 30000 * i
    while ptr < len(order) and evs[order[ptr]][3] <= S:
        ptr += 1
    # apply events whose rts <= S, in venue order: gather newly visible
    if i == 0:
        newly = order[:ptr]
    else:
        newly = order[last_ptr:ptr]
    last_ptr = ptr
    for idx in sorted(newly, key=lambda j: (evs[j][0], evs[j][1], evs[j][2])):
        e = evs[idx]
        if e[4] == "B":
            bids, asks = dict(e[5][0]), dict(e[5][1]); known = True; snap_t = max(snap_t, e[3])
        elif e[4] == "P":
            sb, l, s, fb, fa = e[5]
            dd = bids if sb else asks
            if s > 0:
                dd[l] = s
            else:
                dd.pop(l, None)
            if e[3] >= feed_t:
                feed = (fb, fa); feed_t = e[3]
        elif e[4] == "F":
            if e[3] >= feed_t:
                feed = e[5]; feed_t = e[3]
        elif e[4] == "T":
            tick1 = e[5] < 0.005
    if any(l % 10 for l in bids) or any(l % 10 for l in asks):
        tick1 = True
    bb = max(bids) if bids else None; ba = min(asks) if asks else None
    valid = known and bb is not None and ba is not None and bb >= 1 and ba <= 999 and bb < ba
    if valid and feed is not None and feed_t > snap_t:
        if feed[0] != bb or feed[1] != ba:
            valid = False
    tick = 1 if tick1 else 10
    di = i // 2880
    if di < 4:
        D = DAYS[di]
    else:
        D = None
    m = (i % 2880) // 2
    if i % 2 == 0 and valid:
        mids[i // 2] = (bb + ba) / 2000
    if D is None:
        continue
    p = PAR.get(D)
    if p is None or p[0] < 20:
        continue
    R, msz, v = p
    r = res[D]
    if i % 2 == 0:
        # quote instant t_m
        if "cost" not in r and valid:
            r["cost"] = msz * (bb + 1000 - ba) / 1000; r["first_valid_min"] = m
        inu = r.get("cost", 1e9) <= 200
        abb, aba = adj("b", msz), adj("a", msz)
        for k in PLS:
            live[k] = None
            if not (inu and valid and abb is not None and aba is not None) and not (k[0] == "0" and inu and valid):
                continue
            if k[0] == "h":
                if abb is None or aba is None:
                    continue
                am = (abb + aba) / 2
                qb = math.floor((am - v / 2) / tick + 1e-9) * tick; qa = math.ceil((am + v / 2) / tick - 1e-9) * tick
                if not (qb < ba and qa > bb):
                    continue
            else:
                qb, qa = bb, ba
            if qb < tick or qa > 1000 - tick:
                continue
            y, n = inv[k][0], inv[k][1]
            ab = max(abb, qb) if abb is not None else qb; aa = min(aba, qa) if aba is not None else qa
            if y == n:
                mid2 = (ab + aa) / 2
                if mid2 - qb < v and qa - mid2 < v:
                    live[k] = [qb, qa, i]
            elif y < n:
                if aba is None:
                    continue
                midb = (max(abb, qb) if abb is not None else qb + aba) / 2 if False else ((max(abb, qb) if abb is not None else qb) + aba) / 2
                if 0 <= midb - qb < v:
                    live[k] = [qb, None, i]
            else:
                if abb is None:
                    continue
                mida = (abb + (min(aba, qa) if aba is not None else qa)) / 2
                if 0 <= qa - mida < v:
                    live[k] = [None, qa, i]
        # fills in (S, S+60s]
        lo = np.searchsorted(pts, S, side="right"); hi = np.searchsorted(pts, S + 60000, side="right")
        for k in PLS:
            q = live[k]
            if q is None:
                continue
            q.append(None); q.append(None)  # fill times bid, ask
            for j in range(lo, hi):
                t, y, bs, sz = prints[j]
                strict = k[1] == "P"
                if q[0] is not None and q[3] is None and bs and (y < q[0] if strict else y <= q[0]):
                    q[3] = t
                if q[1] is not None and q[4] is None and (not bs) and (y > q[1] if strict else y >= q[1]):
                    q[4] = t
            for side in (0, 1):
                if q[3 + side] is not None:
                    px = q[side] / 1000 if side == 0 else 1 - q[side] / 1000
                    inv[k][side] += msz; inv[k][2 + side] += msz * px
                    fills[k].append((D, side, px, msz, q[3 + side]))
                    r[f"fills_{k[0]}{k[1]}"] = r.get(f"fills_{k[0]}{k[1]}", 0) + 1
            pr = min(inv[k][0], inv[k][1])
            if pr > 0:
                inv[k][0] -= pr; inv[k][1] -= pr
                r[f"pairs_{k[0]}{k[1]}"] = r.get(f"pairs_{k[0]}{k[1]}", 0) + pr
    else:
        # sample instant t_m + 30 s
        if r.get("cost", 1e9) > 200 or not valid:
            continue
        abb, aba = adj("b", msz), adj("a", msz)
        if abb is not None and aba is not None:
            am0 = (abb + aba) / 2
            r.setdefault("comp_raw", []).append(score_c(am0, v, msz))
        for k in PLS:
            q = live[k]
            if q is None:
                continue
            qb = q[0] if (q[0] is not None and (q[3] is None or q[3] > S)) else None
            qa = q[1] if (q[1] is not None and (q[4] is None or q[4] > S)) else None
            if qb is None and qa is None:
                continue
            ab = max(abb, qb) if (abb is not None and qb is not None) else (abb if qb is None else qb)
            aa = min(aba, qa) if (aba is not None and qa is not None) else (aba if qa is None else qa)
            if ab is None or aa is None:
                continue
            mid = (ab + aa) / 2
            c = score_c(mid, v, msz); qu = q_u(mid, v, msz, qb, qa)
            sh = qu / (qu + c) if qu > 0 else 0.0
            r[f"raw_{k[0]}{k[1]}"] = r.get(f"raw_{k[0]}{k[1]}", 0.0) + R / 1440 * sh
            if k == ("h", "P"):
                r.setdefault("comp_h", []).append(c); r.setdefault("sh_h", []).append(sh)
                r["mid_shift_h"] = r.get("mid_shift_h", 0) + (1 if abs(mid - (abb + aba) / 2) > 0.5 else 0) if (abb is not None and aba is not None) else r.get("mid_shift_h", 0)
# end mark
endm = None
for mm in sorted(mids):
    if mm <= 4 * 1440 + 5 * 60:
        endm = mids[mm]
out = {"ci": CI, "cid": CID, "params": PAR, "end_mark": endm, "days": {}}
for D in DAYS:
    r = res[D]
    o = {k: v for k, v in r.items() if not isinstance(v, list)}
    for lk in ("comp_raw", "comp_h", "sh_h"):
        if lk in r:
            o[lk + "_med"] = float(np.median(r[lk])); o[lk + "_n"] = len(r[lk])
    out["days"][D] = o
out["fills"] = {f"{k[0]}{k[1]}": fills[k] for k in PLS}
out["inv_end"] = {f"{k[0]}{k[1]}": inv[k] for k in PLS}
json.dump(out, open(f"{ROOT}/audit/rep_{CI}.json", "w"))
print("ok", CI, json.dumps({D: {k: (round(v, 3) if isinstance(v, float) else v) for k, v in out["days"][D].items()} for D in DAYS})[:1500])
