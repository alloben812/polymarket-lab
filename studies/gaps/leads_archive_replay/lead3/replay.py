"""Replay of lead 3 (docs/forward-tests.md v1.3.1, Зацепка 3) on extracted archive hours, per
studies/gaps/leads_archive_replay/protocol.md. Hours are processed in time order; per-market state carries over hours.

usage: python3 -I replay.py <markets.parquet> <ext_dir> <hours.txt> <out_dir> [max_hours]
Writes <out_dir>/tickets_off<k>.parquet for grid offsets k = 0 (verdict) and 1..4 s (information), each one row per
decision (filled, missed, below_min, not_by_book, not_by_price), and <out_dir>/hours_done.json.

Book: copy of the replay of studies/gaps/nhl_repricing_follow/compute.py (class Book): opening state of the hour, then
book snapshots and price changes of the stored token on the receive clock (timestamp + recv_lag_ms), applied when
received by the query time, in row_ordinal order. Implemented incrementally: messages are sorted by
(receive time, row_ordinal) and applied while receive time <= q (identical to compute.py whenever row_ordinal order
and receive order agree; the share of disagreeing pairs is printed per hour).
"""
import sys, os, json, pickle, math
import numpy as np
import pandas as pd
import pyarrow as pa, pyarrow.parquet as pq

MK_P, EXT, HOURS_P, OUT = sys.argv[1:5]
MAXH = int(sys.argv[5]) if len(sys.argv) > 5 else 10**9
OFFS_ARG = sys.argv[6] if len(sys.argv) > 6 else "0,1,2,3,4"
FOLLOW = len(sys.argv) > 7 and sys.argv[7] == "follow"   # wait for each hour's extract (or its .fail marker)
HOUR = 3600000
TICKET = 10.0
RATE = 0.01
ASK_MIN, ASK_MAX, MAX_SPREAD, MIN_USD = 0.95, 0.98, 0.03, 10.0
DELTA = 2000
OFFSETS = tuple(int(x) * 1000 for x in OFFS_ARG.split(','))

M = pq.read_table(MK_P).to_pandas()
M = M[M.in_archive].reset_index(drop=True)
MK = {bytes.fromhex(r.cid[2:]): r for r in M.itertuples(index=False)}
hours = [h.strip() for h in open(HOURS_P) if h.strip()][:MAXH]


def r4(x):
    return round(float(x), 4)


def tokint(a):
    return int.from_bytes(a, "big")


class Book:
    def __init__(self, init, msgs):
        self.bids, self.asks = dict(init[0]), dict(init[1])
        self.msgs = msgs          # sorted list of (rt, ro, kind, payload)
        self.i = 0

    def advance(self, q):
        ms = self.msgs
        while self.i < len(ms) and ms[self.i][0] <= q:
            rt, ro, k, v = ms[self.i]
            if k == "S":
                self.bids, self.asks = dict(v[0]), dict(v[1])
            else:
                p, z, isb = v
                d = self.bids if isb else self.asks
                if z > 0:
                    d[p] = z
                else:
                    d.pop(p, None)
            self.i += 1

    def snapshot(self):
        return dict(self.bids), dict(self.asks)


def best(bids, asks):
    bb = max(bids) if bids else None
    ba = min(asks) if asks else None
    return bb, ba


def fav_view(bids, asks, stored_is_fav):
    """(asks ascending [(p, z)], best bid) of the favourite token from the stored token's book (mirror at 1 - p)"""
    if stored_is_fav:
        return sorted(asks.items()), (max(bids) if bids else None)
    a = sorted(((r4(1 - p), z) for p, z in bids.items()), key=lambda x: x[0])
    b = max((r4(1 - p) for p in asks), default=None)
    return a, b


def walk(levels, limit, min_size, rate=RATE):
    left, sh, cost, fee = TICKET, 0.0, 0.0, 0.0
    for p, z in levels:
        if p > limit + 1e-9 or left <= 1e-9:
            break
        take = min(z, math.floor(left / p * 10000) / 10000)
        if take <= 0:
            break
        sh += take; cost += take * p; fee += rate * p * (1 - p) * take; left -= take * p
    return sh, cost, fee


def load(tag):
    p = os.path.join(EXT, tag + ".pkl")
    if FOLLOW:
        import time
        while not os.path.exists(p) and not os.path.exists(os.path.join(EXT, tag + ".fail")):
            if os.path.exists(os.path.join(OUT, "STOP")):
                return "STOP"
            time.sleep(2)
    if not os.path.exists(p):
        return None
    with open(p, "rb") as fh:
        gz = fh.read(2) == b"\x1f\x8b"
    import gzip
    with (gzip.open(p, "rb") if gz else open(p, "rb")) as fh:
        return pickle.load(fh)


SCH = pa.schema([("off", pa.int64()), ("tag", pa.string()), ("cid", pa.string()), ("slug", pa.string()), ("type", pa.string()),
                 ("asset", pa.string()), ("asset_day", pa.string()), ("end_ms", pa.int64()), ("close_ms", pa.int64()),
                 ("t_d", pa.int64()), ("fav_token", pa.string()), ("fav_is_stored", pa.bool_()), ("ask", pa.float64()),
                 ("ask_size", pa.float64()), ("bid", pa.float64()), ("stored_bb", pa.float64()), ("stored_ba", pa.float64()),
                 ("rec_bb", pa.float64()), ("rec_ba", pa.float64()), ("match", pa.int64()), ("status", pa.string()),
                 ("limit", pa.float64()), ("shares", pa.float64()), ("avg_price", pa.float64()), ("fee", pa.float64()),
                 ("cost", pa.float64()), ("fill_ask", pa.float64()), ("fill_ask_size", pa.float64()), ("won", pa.float64()),
                 ("result", pa.float64()), ("assumed_result", pa.float64()), ("min_size", pa.float64()), ("retry", pa.bool_()),
                 ("res_t", pa.int64()), ("top_asks", pa.string()), ("gamma_fee_rate", pa.float64()),
                 ("result_alt_rate", pa.float64())])


def write_all():
    os.makedirs(OUT, exist_ok=True)
    for off in OFFSETS:
        rows = ROWS[off]
        T = pa.table({f.name: pa.array([x.get(f.name) for x in rows], type=f.type) for f in SCH}, schema=SCH)
        pq.write_table(T, os.path.join(OUT, f"tickets_off{off // 1000}.parquet.tmp"))
        os.replace(os.path.join(OUT, f"tickets_off{off // 1000}.parquet.tmp"), os.path.join(OUT, f"tickets_off{off // 1000}.parquet"))
    json.dump({"hours": HSTAT, "done": done_tags, "offsets": list(OFFSETS)}, open(os.path.join(OUT, "hours_done.json"), "w"))


# state per offset: cid -> dict(state in {'watch','retry','done','dropped'}, last_near)
STATE = {o: {} for o in OFFSETS}
RESG = {}   # market -> venue time (abs ms) of its market_resolved row, carried over hours
ROWS = {o: [] for o in OFFSETS}
HSTAT = []
done_tags = []
for tag in hours:
    E = load(tag)
    if isinstance(E, str):
        break
    h0 = int(pd.Timestamp(tag.replace("T", " ") + ":00", tz="UTC").value // 10**6)
    if E is None:
        HSTAT.append({"tag": tag, "status": "missing"})
        continue
    bba, PC, RES, BK, OPEN = E["bba"], E["pc"], E["res"], E["book"], E["open"]
    act = M[(M.w_start_ms < h0 + HOUR) & (M.w_end_ms > h0)]
    # stored token per market: most best_bid_ask + price_change rows in the hour; else the opening-state token
    cnt = {}
    if len(bba):
        for (m, a), n in bba.groupby(["m", "a"]).size().items():
            cnt[(m, a)] = cnt.get((m, a), 0) + n
    resm = {}
    if len(RES):
        for ts, m, w in zip(RES.ts, RES.m, RES.win):
            if w is not None and m not in RESG:
                RESG[m] = int(ts) + h0
    nonmono = 0; npairs = 0
    PCG = PC.groupby("a").indices if len(PC) else {}
    BKG = BK.groupby("a").indices if len(BK) else {}
    BBG = bba.groupby(["m", "a"]).indices if len(bba) else {}
    for r in act.itertuples(index=False):
        mb = bytes.fromhex(r.cid[2:])
        t0b, t1b = int(r.token0).to_bytes(32, "big"), int(r.token1).to_bytes(32, "big")
        c0, c1 = cnt.get((mb, t0b), 0), cnt.get((mb, t1b), 0)
        if c0 == 0 and c1 == 0:
            stored = t0b if t0b in OPEN else (t1b if t1b in OPEN else None)
        else:
            stored = t0b if c0 >= c1 else t1b
        if stored is None:
            HSTAT.append({"tag": tag, "status": "market_no_data", "cid": r.cid})
            continue
        o = OPEN.get(stored)
        init = (o[0], o[1]) if o else ({}, {})
        msgs = []
        if stored in BKG:
            for ts, lag, ro, bl, al in BK.iloc[BKG[stored]][["ts", "lag", "ro", "bids", "asks"]].itertuples(index=False):
                msgs.append((int(ts + lag) + h0, int(ro), "S", ({r4(p): z for p, z in bl.items()}, {r4(p): z for p, z in al.items()})))
        if stored in PCG:
            sub = PC.iloc[PCG[stored]]
            rt_ = (sub.ts.to_numpy(np.int64) + sub.lag.to_numpy(np.int64) + h0).tolist()
            ro_ = sub.ro.to_numpy(np.int64).tolist()
            p_ = np.round(sub.p.to_numpy(np.float64), 4).tolist()
            z_ = sub.z.to_numpy(np.float64).tolist()
            b_ = (sub.side.to_numpy() == "BUY").tolist()
            msgs.extend((x0, x1, "C", (x2, x3, x4)) for x0, x1, x2, x3, x4 in zip(rt_, ro_, p_, z_, b_))
        byro = sorted(msgs, key=lambda x: x[1])
        rts = np.array([x[0] for x in byro], dtype=np.int64)
        if len(rts) > 1:
            npairs += len(rts) - 1
            nonmono += int((np.diff(rts) < 0).sum())
        msgs.sort(key=lambda x: (x[0], x[1]))
        # recorded best_bid_ask of the stored token on the receive clock (for the replay check)
        if (mb, stored) in BBG:
            sb = bba.iloc[BBG[(mb, stored)]]
            rec_t = (sb.ts + sb.lag).to_numpy(np.int64) + h0
            order = np.lexsort((sb.ro.to_numpy(), rec_t))
            rec_t = rec_t[order]; rec_bb = sb.bb.to_numpy()[order]; rec_bk = sb.bk.to_numpy()[order]
        else:
            rec_t = np.zeros(0, np.int64); rec_bb = rec_bk = np.zeros(0)
        stored_tok = tokint(stored)
        other_tok = int(r.token1) if stored_tok == int(r.token0) else int(r.token0)
        res_stored = r.result0 if stored_tok == int(r.token0) else r.result1
        res_t = RESG.get(mb)
        lo = max(r.w_start_ms, h0); hi = min(r.w_end_ms, h0 + HOUR)
        for off in OFFSETS:
            st = STATE[off].setdefault(r.cid, {"s": "watch", "near": -10**18})
            if st["s"] in ("done", "dropped"):
                continue
            B = Book(init, msgs)
            Bf = Book(init, msgs)
            q = (lo - off + 4999) // 5000 * 5000 + off
            while q < hi:
                if st["s"] in ("done", "dropped"):
                    break
                if res_t is not None and q >= res_t:
                    break
                B.advance(q)
                bids, asks = B.bids, B.asks
                bb, ba = best(bids, asks)
                if bb is None or ba is None:
                    q += 5000; continue
                mid = (bb + ba) / 2
                if abs(mid - 0.5) < 1e-12:
                    q += 5000; continue
                sfav = mid > 0.5
                lv, fbid = fav_view(bids, asks, sfav)
                if not lv:
                    q += 5000; continue
                a, z = lv[0]
                inrange = ASK_MIN - 1e-9 <= a < ASK_MAX - 1e-9
                usd_ok = a * z >= MIN_USD - 1e-9
                narrow = fbid is not None and round(fbid, 4) >= round(a - MAX_SPREAD, 4)
                status = None
                if st["s"] == "retry" and not inrange:
                    st["s"] = "dropped"
                    break
                if inrange and usd_ok and narrow:
                    status = "order"
                elif inrange and usd_ok:
                    status = "not_by_book"
                elif (0.92 <= a < 0.995) and (not inrange or not usd_ok):
                    if q - st["near"] >= 60000:
                        st["near"] = q
                        status = "not_by_price"
                if status is None:
                    q += 5000; continue
                # replay check against the recorded best_bid_ask row received by q
                j = np.searchsorted(rec_t, q, side="right") - 1
                if j >= 0:
                    rbb = None if (rec_bb[j] is None or (isinstance(rec_bb[j], float) and np.isnan(rec_bb[j]))) else r4(rec_bb[j])
                    rbk = None if (rec_bk[j] is None or (isinstance(rec_bk[j], float) and np.isnan(rec_bk[j]))) else r4(rec_bk[j])
                    match = int(rbb == bb and rbk == ba)
                else:
                    rbb = rbk = None; match = -1
                row = dict(off=off, tag=tag, cid=r.cid, slug=r.slug, type=r.type, asset=r.asset, asset_day=r.asset_day,
                           end_ms=int(r.end_ms), close_ms=int(r.close_ms) if r.close_ms is not None and not pd.isna(r.close_ms) else None,
                           t_d=int(q), fav_token=str(stored_tok if sfav else other_tok), fav_is_stored=bool(sfav),
                           ask=a, ask_size=float(z), bid=fbid, stored_bb=bb, stored_ba=ba, rec_bb=rbb, rec_ba=rbk,
                           match=match, status=status, limit=None, shares=0.0, avg_price=None, fee=0.0, cost=0.0,
                           fill_ask=None, fill_ask_size=None, won=None, result=None, assumed_result=None,
                           min_size=float(r.min_size), retry=st["s"] == "retry", res_t=res_t,
                           top_asks=json.dumps(lv[:10]), gamma_fee_rate=r.gamma_fee_rate, result_alt_rate=None)
                if status == "order":
                    limit = a
                    tf = q + DELTA
                    if (res_t is not None and tf >= res_t) or tf >= r.w_end_ms:
                        sh = cost = fee = 0.0; flv = []
                    else:
                        Bf.advance(min(tf, h0 + HOUR - 1))
                        flv, _ = fav_view(Bf.bids, Bf.asks, sfav)
                        sh, cost, fee = walk(flv, limit, r.min_size)
                    won = None
                    if res_stored is not None and not pd.isna(res_stored):
                        won = float(res_stored) if sfav else 1.0 - float(res_stored)
                    row.update(limit=limit, fill_ask=flv[0][0] if flv else None, fill_ask_size=flv[0][1] if flv else None,
                               won=won)
                    if won is not None:
                        ash = TICKET / limit
                        row["assumed_result"] = ash * won - (TICKET + RATE * limit * (1 - limit) * ash)
                    if sh <= 0:
                        row["status"] = "missed"; st["s"] = "retry"
                    elif sh < r.min_size - 1e-9:
                        row["status"] = "below_min"; st["s"] = "retry"
                        row.update(shares=sh, avg_price=cost / sh, fee=fee, cost=cost + fee)
                    else:
                        row["status"] = "filled"; st["s"] = "done"
                        row.update(shares=sh, avg_price=cost / sh, fee=fee, cost=cost + fee)
                        if won is not None:
                            row["result"] = sh * won - (cost + fee)
                            if r.gamma_fee_rate is not None and not pd.isna(r.gamma_fee_rate) and abs(r.gamma_fee_rate - RATE) > 1e-9:
                                s2, c2, f2 = walk(flv, limit, r.min_size, rate=float(r.gamma_fee_rate))
                                row["result_alt_rate"] = s2 * won - (c2 + f2)
                ROWS[off].append(row)
                q += 5000
    HSTAT.append({"tag": tag, "status": "done", "markets": int(len(act)), "nonmono_pairs": nonmono, "pairs": npairs})
    done_tags.append(tag)
    print(tag, "markets", len(act), "rows", len(ROWS[0]), "filled", sum(1 for x in ROWS[0] if x["status"] == "filled"),
          "nonmono", nonmono, "/", npairs, flush=True)
    if len(done_tags) % 20 == 0:
        write_all()

write_all()
print("written", {o: len(ROWS[o]) for o in OFFSETS})
