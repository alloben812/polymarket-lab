"""Lead 2 on one archive hour: replay the books of the active markets on the receive clock, poll on the grids, decide,
fill at poll + 2 s. Reads only the market column first and other columns only for row groups holding active markets.
usage: python3 -I compute_hour.py <raw_hour_dir> <active.json> <out.json> <carry_in.json|-> <carry_out.json>
Carry: the book of every still-pending market at the end of the previous processed hour (as No-token bids/asks) is
used as the initial book instead of the opening_state; the opening_state is read only for markets without a carry.
active.json: {"h0": hour start ms, "markets": [{cid, yes, no, min_size, grids: {"0": [q_from_ms, q_to_ms] | null,
"30": [...] | null}}]}  (q in ms relative to the hour start; polls are the grid points inside [q_from, q_to]).
"""
import sys, os, glob, json
import numpy as np
import pyarrow as pa, pyarrow.parquet as pq, pyarrow.compute as pc

hour_dir, act_p, out_p, cin_p, cout_p = sys.argv[1:6]
CARRY = json.load(open(cin_p)) if cin_p != "-" else {}
A = json.load(open(act_p))
H0 = int(A["h0"])
LIMIT, TICKET, RATE, DELTA = 0.95, 10.0, 0.01, 2000
MK = {bytes.fromhex(m["cid"][2:]): m for m in A["markets"]}
TOK = {}
for m in A["markets"]:
    TOK[int(m["yes"]).to_bytes(32, "big")] = (m["cid"], "yes")
    TOK[int(m["no"]).to_bytes(32, "big")] = (m["cid"], "no")


def lv(lst):
    return {float(x["price"]): float(x["size"]) for x in (lst or []) if float(x["size"]) > 0}


# opening state: both tokens
OPEN = {}
for cid, c in CARRY.items():
    if cid in [m["cid"] for m in A["markets"]]:
        nb = {float(p): z for p, z in c["no_bids"]}; na = {float(p): z for p, z in c["no_asks"]}
        yb = {round(1 - p, 4): z for p, z in na.items()}; ya = {round(1 - p, 4): z for p, z in nb.items()}
        OPEN[(cid, "no")] = (nb, na, max(nb) if nb else None, min(na) if na else None, False)
        OPEN[(cid, "yes")] = (yb, ya, max(yb) if yb else None, min(ya) if ya else None, False)
NEED = {bytes.fromhex(m["cid"][2:]) for m in A["markets"] if m["cid"] not in CARRY}
osf = glob.glob(f"{hour_dir}/*.opening_state.parquet")
if NEED and osf:
    mcol = pq.read_table(osf[0], columns=["market"])["market"].to_pylist()
    keep = np.array([x in NEED for x in mcol], bool)
    op = pq.read_table(osf[0], columns=["market", "asset_id", "bids", "asks", "best_bid", "best_ask", "resolved"]).filter(pa.array(keep))
else:
    op = None
for a, bl, al, bb, bk, rs in ([] if op is None else zip(op["asset_id"].to_pylist(), op["bids"].to_pylist(), op["asks"].to_pylist(),
                                 op["best_bid"].to_pylist(), op["best_ask"].to_pylist(), op["resolved"].to_pylist())):
    if a in TOK:
        OPEN[TOK[a]] = (lv(bl), lv(al), float(bb) if bb is not None else None, float(bk) if bk is not None else None, rs)
del op

COLS = ["event_type", "timestamp", "market", "asset_id", "best_bid", "best_ask", "price", "size", "side",
        "recv_lag_ms", "row_ordinal"]
files = [f for f in sorted(glob.glob(f"{hour_dir}/*.parquet")) if "opening_state" not in f]
r_open = bool(NEED and osf)
msgs = {}      # (cid, side) -> list of (ro, rt, kind, payload)
bba = {}       # (cid, side) -> list of (rt, ro, bb, bk)
resolved = {}  # cid -> min receive time of market_resolved
cats = {}      # cid -> set of category files
for f in files:
    cat = os.path.basename(f).split(".")[1]
    pf = pq.ParquetFile(f)
    for g in range(pf.num_row_groups):
        col = pf.read_row_group(g, columns=["market"])["market"]
        masks = []
        for ch in col.chunks:
            if hasattr(ch, "dictionary"):
                d = ch.dictionary.to_pylist()
                hit = np.array([x in MK for x in d], dtype=bool)
                masks.append(hit[ch.indices.to_numpy(zero_copy_only=False)] if len(d) else np.zeros(len(ch), bool))
            else:
                masks.append(np.array([x in MK for x in ch.to_pylist()], bool))
        m = np.concatenate(masks) if masks else np.zeros(0, bool)
        if not m.any():
            continue
        t = pf.read_row_group(g, columns=COLS).filter(pa.array(m))
        et = t["event_type"].cast(pa.string()).to_pylist()
        ts = t["timestamp"].cast(pa.int64()).to_numpy() - H0
        lag = t["recv_lag_ms"].cast(pa.int64()).to_numpy()
        ro = t["row_ordinal"].cast(pa.int64()).to_numpy()
        mkt = t["market"].cast(pa.binary()).to_pylist()
        aid = t["asset_id"].cast(pa.binary()).to_pylist()
        bb = pc.cast(t["best_bid"], pa.float64()).to_pylist()
        bk = pc.cast(t["best_ask"], pa.float64()).to_pylist()
        pr = pc.cast(t["price"], pa.float64()).to_pylist()
        sz = pc.cast(t["size"], pa.float64()).to_pylist()
        sd = t["side"].cast(pa.string()).to_pylist()
        isbook = [e == "book" for e in et]
        books = None
        if any(isbook):
            bt = pf.read_row_group(g, columns=["bids", "asks"]).filter(pa.array(m))
            books = (bt["bids"].to_pylist(), bt["asks"].to_pylist())
        for i in range(len(et)):
            cid = MK[mkt[i]]["cid"]
            cats.setdefault(cid, set()).add(cat)
            rt = int(ts[i] + lag[i])
            if et[i] == "market_resolved":
                resolved[cid] = min(resolved.get(cid, 10**15), rt)
                continue
            k = TOK.get(aid[i])
            if k is None:
                continue
            if et[i] == "book":
                msgs.setdefault(k, []).append((int(ro[i]), rt, "S", (lv(books[0][i]), lv(books[1][i]))))
            elif et[i] == "price_change":
                msgs.setdefault(k, []).append((int(ro[i]), rt, "C", (round(pr[i], 4), sz[i], sd[i] == "BUY")))
            elif et[i] == "best_bid_ask":
                bba.setdefault(k, []).append((rt, int(ro[i]), bb[i], bk[i]))


class Book:
    def __init__(self, k):
        o = OPEN.get(k)
        self.init = (dict(o[0]), dict(o[1])) if o else ({}, {})
        self.msgs = sorted(msgs.get(k, []), key=lambda x: x[0])

    def at(self, q):
        bids, asks = dict(self.init[0]), dict(self.init[1])
        for ro, rt, kd, v in self.msgs:
            if rt > q:
                continue
            if kd == "S":
                bids, asks = dict(v[0]), dict(v[1])
            else:
                p, z, isb = v
                d = bids if isb else asks
                if z > 0:
                    d[p] = z
                else:
                    d.pop(p, None)
        return bids, asks


def rec_at(k, q):
    """recorded best bid/ask of token k as received by q (opening state if no row yet)"""
    rows = bba.get(k)
    best = None
    if rows:
        for rt, ro, b, a in rows:
            if rt <= q and (best is None or (rt, ro) > (best[0], best[1])):
                best = (rt, ro, b, a)
    if best is not None:
        return best[2], best[3], "row"
    o = OPEN.get(k)
    return (o[2], o[3], "start_state") if o else (None, None, "none")


def no_side(bids, asks, canon):
    """asks and bids of the No token as dicts, from the canonical token's book"""
    if canon == "no":
        return dict(asks), dict(bids)
    return {round(1 - p, 4): z for p, z in bids.items()}, {round(1 - p, 4): z for p, z in asks.items()}


def walk(no_asks, budget=TICKET, limit=LIMIT, rate=RATE):
    sh = cost_px = fee = 0.0
    lvls = []
    left = budget
    for p in sorted(no_asks):
        if p > limit + 1e-9 or left <= 1e-9:
            break
        take = min(no_asks[p], left / p)
        sh += take; cost_px += take * p; fee += rate * p * (1 - p) * take; left -= take * p
        lvls.append([p, round(take, 6)])
    return sh, cost_px, fee, lvls


def top(d, rev, n=10):
    return [[p, round(d[p], 4)] for p in sorted(d, reverse=rev)[:n]]


out = []
COUT = {}
for m in A["markets"]:
    cid = m["cid"]
    ks = [(cid, "yes"), (cid, "no")]
    nrow = {k: len(msgs.get(k, [])) + len(bba.get(k, [])) for k in ks}
    if max(nrow.values()) > 0:
        canon = max(ks, key=lambda k: nrow[k])[1]
    else:
        canon = "no" if (cid, "no") in OPEN else ("yes" if (cid, "yes") in OPEN else None)
    r = dict(cid=cid, canon=canon, nrows={k[1]: v for k, v in nrow.items()}, cats=sorted(cats.get(cid, [])),
             in_open=[k[1] for k in ks if k in OPEN], resolved_rt=resolved.get(cid), grids={})
    if canon is None:
        r["grids"] = {g: {"status": "no_book_data"} for g, w in m["grids"].items() if w}
        out.append(r); continue
    kc = (cid, canon)
    B = Book(kc)
    for g, w in m["grids"].items():
        if not w:
            continue
        off = int(g) * 1000
        q = ((w[0] - off + 59999) // 60000) * 60000 + off
        res = {"status": "pending", "polls": 0, "first_ask": None, "last_ask": None, "first_q": None}
        while q <= w[1]:
            if resolved.get(cid) is not None and resolved[cid] <= q:
                res["status"] = "resolved_before"; res["q"] = q; break
            bids, asks = B.at(q)
            na, nb = no_side(bids, asks, canon)
            ask = min(na) if na else None
            res["polls"] += 1
            if res["first_q"] is None:
                res["first_q"] = q; res["first_ask"] = ask
            res["last_ask"] = ask
            if ask is not None and 0.50 - 1e-9 <= ask <= 0.95 + 1e-9:
                rb, rk, rsrc = rec_at(kc, q)
                rep_b = max(bids) if bids else None
                rep_k = min(asks) if asks else None
                match = (rb is not None and rep_b is not None and abs(rb - rep_b) < 1e-6 or (rep_b is None and (rb is None or rb == 0))) and \
                        (rk is not None and rep_k is not None and abs(rk - rep_k) < 1e-6 or (rep_k is None and (rk is None or rk >= 1)))
                qf = q + DELTA
                if resolved.get(cid) is not None and resolved[cid] <= qf:
                    fill = (0.0, 0.0, 0.0, [])
                    fb, fa = {}, {}
                else:
                    fb_, fa_ = B.at(qf)
                    fa, fb = no_side(fb_, fa_, canon)
                    fill = walk(fa)
                sh, cpx, fee, lvls = fill
                st = "filled" if sh >= m["min_size"] - 1e-9 else ("missed" if sh <= 1e-12 else "below_min")
                res.update(status=st, q=q, ask=ask, no_bid=max(nb) if nb else None, ask_size=na.get(ask),
                           rep_bb=rep_b, rep_bk=rep_k, rec_bb=rb, rec_bk=rk, rec_src=rsrc, match=bool(match),
                           shares=sh, avg=(cpx / sh if sh else None), notional=cpx, fee=fee, cost=cpx + fee,
                           levels=lvls, fill_ask=(min(fa) if fa else None),
                           fill_ask_size=(fa.get(min(fa)) if fa else None),
                           top_no_asks=top(na, False), top_no_bids=top(nb, True),
                           fill_no_asks=top(fa, False, 5),
                           near_resolved=resolved.get(cid))
                break
            q += 60000
        r["grids"][g] = res
    if any(v.get("status") == "pending" for v in r["grids"].values()):
        bids, asks = B.at(10**12)
        na, nb = no_side(bids, asks, canon)
        COUT[cid] = {"no_bids": [[p, z] for p, z in nb.items()], "no_asks": [[p, z] for p, z in na.items()]}
    out.append(r)
json.dump({"h0": H0, "read_opening": r_open, "files": [os.path.basename(f) for f in files], "markets": out}, open(out_p + ".tmp", "w"))
os.replace(out_p + ".tmp", out_p)
json.dump(COUT, open(cout_p, "w"))
print("ok", len(out), "rows", sum(len(v) for v in msgs.values()), flush=True)
