"""Archive check of part (a): displayed Yes asks <= 0.97 of the winning bucket of Ladder C in window (a). python3 -I analyze_book.py"""
import pickle, json, csv, datetime as dt, bisect
import os
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "../../../../.."))
D = f"{ROOT}/data/r05_ipo_day"; OUT = f"{ROOT}/studies/gaps/round2/r05_ipo_day/out"
L = json.load(open(f"{D}/ladders.json"))
W = "0x67644dafb1cb9f5dda7cc1b5666e93c1ca539da38cafb17b4ebca6493a04e25b"
YES = hex(int(L[W]["yes"]))[2:].zfill(64); NO = hex(int(L[W]["no"]))[2:].zfill(64)
U = lambda y, mo, d, h, mi, s: int(dt.datetime(y, mo, d, h, mi, s, tzinfo=dt.timezone.utc).timestamp() * 1000)
T0 = U(2026, 11, 19, 21, 0, 30); T1 = U(2026, 11, 19, 23, 7, 43) + 999
hms = lambda ms: dt.datetime.fromtimestamp(ms / 1000, dt.timezone.utc).strftime("%H:%M:%S")
CAP = 0.97
res = {"hours": {}}
state_end = {}
events = []  # (recv_ms, stock_usd_le_cap, best_ask, ask_levels_le_cap, hour)
all_msgs = {}
for hh in ("21", "22", "23"):
    P = pickle.load(open(f"{D}/ladderC_2026-11-19T{hh}.pkl", "rb"))
    o = P["open"].get(YES); h0 = P["h0"]
    bids0, asks0 = dict(o["bids"]), dict(o["asks"])
    msgs = []
    for r in P["rows"]:
        if r["market"] != W or r["a"] != YES: continue
        rt = r["ts"] + (r["lag"] or 0)
        if r["et"] == "book": msgs.append((r["ro"], rt, "S", (r["bids"], r["asks"])))
        elif r["et"] == "price_change": msgs.append((r["ro"], rt, "C", (round(float(r["p"]), 4), float(r["z"]), r["side"] == "BUY")))
    msgs.sort(key=lambda x: x[0])
    # continuity check against the previous hour's end state
    if hh in state_end:
        pb, pa_ = state_end[hh]
        res["hours"][hh] = {"boundary_best_bid_replayed": max(pb) if pb else None, "boundary_best_bid_opening_state": max(bids0) if bids0 else None,
                            "boundary_best_ask_replayed": min(pa_) if pa_ else None, "boundary_best_ask_opening_state": min(asks0) if asks0 else None}
    else:
        res["hours"][hh] = {}
    all_msgs[hh] = (msgs, bids0, asks0, h0)
    bids, asks = dict(bids0), dict(asks0)
    # sequential scan in row_ordinal order; time of a state = running max of receive times
    tcur = h0
    events.append((h0, sum(p * s for p, s in asks.items() if p <= CAP), min(asks) if asks else None, sum(1 for p in asks if p <= CAP), hh))
    for ro, rt, k, v in msgs:
        tcur = max(tcur, rt)
        if k == "S": bids, asks = dict(v[0]), dict(v[1])
        else:
            p, z, isb = v; d = bids if isb else asks
            if z > 0: d[p] = z
            else: d.pop(p, None)
        events.append((tcur, sum(p * s for p, s in asks.items() if p <= CAP), min(asks) if asks else None, sum(1 for p in asks if p <= CAP), hh))
    state_end[{"21": "22", "22": "23"}.get(hh, "x")] = (dict(bids), dict(asks))

# time-weighted view inside the window
ev = sorted(events, key=lambda e: e[0])
times = [e[0] for e in ev]
def state_at(q):
    i = bisect.bisect_right(times, q) - 1
    return ev[i] if i >= 0 else None
s0 = state_at(T0)
res["stock_at_21_00_30"] = {"recv_time": hms(s0[0]), "usd_le_cap": s0[1], "best_ask": s0[2], "levels_le_cap": s0[3]}
inside = [e for e in ev if T0 <= e[0] <= T1]
# time with stock>0
tw = 0.0; tot = 0.0; mx = 0.0; mx_t = None
pts = [(T0, s0)] + [(e[0], e) for e in inside] + [(T1, None)]
for (ta, ea), (tb, _) in zip(pts[:-1], pts[1:]):
    dur = (tb - ta) / 1000.0; tot += dur
    if ea[1] > 0: tw += dur
    if ea[1] > mx: mx, mx_t = ea[1], ea[0]
res["window_seconds"] = tot; res["seconds_with_ask_le_cap_displayed"] = tw
res["max_stock_usd_le_cap"] = mx; res["max_stock_time"] = hms(mx_t) if mx_t else None
asks_best = [e[2] for e in inside if e[2] is not None]
res["min_best_ask_in_window"] = min(asks_best) if asks_best else None
res["states_in_window"] = len(inside); res["states_with_stock_gt0"] = sum(1 for e in inside if e[1] > 0)
# sum of increases of displayed ask size at levels <= cap (upper bound of what was shown), sequential
inc = 0.0
for hh in ("21", "22", "23"):
    msgs, b0, a0, h0 = all_msgs[hh]
    asks = dict(a0); prev = dict(a0)
    for ro, rt, k, v in msgs:
        if k == "S": asks = dict(v[1])
        else:
            p, z, isb = v
            if not isb:
                if z > 0: asks[p] = z
                else: asks.pop(p, None)
        if T0 <= rt <= T1:
            for p, s in asks.items():
                if p <= CAP and s > prev.get(p, 0): inc += (s - prev.get(p, 0)) * p
        prev = dict(asks)
res["sum_increases_usd_le_cap"] = inc
# replay check (a): receive-clock replay at random bba rows; (b): sequential in row_ordinal order; (c) recorded best_ask rows directly
import random
cmp_n = 0; match = 0; seq_n = 0; seq_match = 0; rec_min_ask = None; rec_n = 0; rec_ask_le = 0
for hh in ("21", "22", "23"):
    P = pickle.load(open(f"{D}/ladderC_2026-11-19T{hh}.pkl", "rb"))
    msgs, b0, a0, h0 = all_msgs[hh]
    bba = [r for r in P["rows"] if r["et"] == "best_bid_ask" and r["market"] == W and r["a"] == YES]
    fl = lambda x: float(x) if x is not None else None
    for r in bba:
        q = r["ts"] + (r["lag"] or 0)
        if T0 <= q <= T1 and r["bk"] is not None:
            rec_n += 1; v = float(r["bk"]); rec_min_ask = v if rec_min_ask is None else min(rec_min_ask, v)
            if v <= CAP: rec_ask_le += 1
    random.seed(7)
    for r in random.sample(bba, min(300, len(bba))):
        q = r["ts"] + (r["lag"] or 0)
        bids, asks = dict(b0), dict(a0)
        for ro, rt, k, v in msgs:
            if rt > q: continue
            if k == "S": bids, asks = dict(v[0]), dict(v[1])
            else:
                p, z, isb = v; d = bids if isb else asks
                if z > 0: d[p] = z
                else: d.pop(p, None)
        cmp_n += 1
        rb = max(bids) if bids else 0.0; ra = min(asks) if asks else 1.0
        if abs(rb - (fl(r["bb"]) or 0.0)) < 1e-9 and abs(ra - (fl(r["bk"]) if r["bk"] is not None else 1.0)) < 1e-9: match += 1
res["replay_check"] = {"receive_clock_sampled_bba_rows": cmp_n, "receive_clock_best_prices_equal": match, "empty_side_counts_as_0_or_1": True}
res["recorded_best_ask_rows_in_window"] = {"rows": rec_n, "min_best_ask": rec_min_ask, "rows_with_best_ask_le_0.97": rec_ask_le}
# liveness: share of the window within 60 s of a message of the market (any asset)
rts = []
for hh in ("21", "22", "23"):
    P = pickle.load(open(f"{D}/ladderC_2026-11-19T{hh}.pkl", "rb"))
    rts += [r["ts"] + (r["lag"] or 0) for r in P["rows"] if r["market"] == W and r["et"] in ("book", "price_change", "best_bid_ask")]
rts.sort()
gaps = [(a, b) for a, b in zip(rts[:-1], rts[1:]) if b - a > 60000 and b >= T0 and a <= T1]
res["liveness"] = {"messages": len(rts), "max_gap_s_in_window": max([(min(b, T1) - max(a, T0)) / 1000 for a, b in zip(rts[:-1], rts[1:]) if b >= T0 and a <= T1] or [0]),
                   "gaps_over_60s": [(hms(a), hms(b)) for a, b in gaps]}
json.dump(res, open(f"{OUT}/book_numbers.json", "w"), indent=1)
print(json.dumps(res, indent=1))
