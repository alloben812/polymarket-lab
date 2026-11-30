"""Audit replay of lead 3 on one archive hour (own code, does not import the author's).
usage: python3 -I replay_audit.py <markets_audit.parquet> <raw_hour_dir> <out.csv> [grid_offset_s=0]
Receive clock = timestamp + recv_lag_ms; events applied in (recv, row_ordinal) order; state at T = all events with recv <= T.
Stored token = the asset of the market with most best_bid_ask rows in the hour, else the one in the opening state.
Poll every 5 s (UTC grid) in [end-3600, close) and before the market_resolved row; favourite = larger mid (other token =
mirror); trigger ask in [0.95,0.98), ask*size >= 10, bid >= ask-0.03; FAK 10 USD at limit = ask on book at t+2 s;
fee 0.01 p(1-p); shares < orderMinSize -> below_min; retry while in range; ask out of range after a miss -> drop."""
import sys, os, glob, csv
import numpy as np, pyarrow as pa, pyarrow.parquet as pq, pyarrow.compute as pc, pandas as pd
mk_path, hd, out = sys.argv[1:4]; off = int(sys.argv[4]) if len(sys.argv) > 4 else 0
tag = os.path.basename(hd.rstrip("/")); H0 = int(pd.Timestamp(tag + ":00:00", tz="UTC").value // 10**6); H1 = H0 + 3600000
M = pq.read_table(mk_path).to_pandas()
M = M[(M.end_ms - 3600000 < H1) & (M.close_ms.fillna(9e15) > H0)]
cid2 = {bytes.fromhex(c[2:]): r for c, r in zip(M.cid, M.itertuples())}
def tokb(s): return int(s).to_bytes(32, "big")
tok2 = {}
for r in M.itertuples(): tok2[tokb(r.tok_yes)] = (r.cid, 1); tok2[tokb(r.tok_no)] = (r.cid, 0)
def lv(l): return {float(x["price"]): float(x["size"]) for x in (l or []) if float(x["size"]) > 0}
op = pq.read_table(glob.glob(f"{hd}/*.opening_state.parquet")[0], columns=["market", "asset_id", "bids", "asks", "book_as_of"])
keep = pc.is_in(op["market"], value_set=pa.array(list(cid2.keys()), pa.binary()))
op = op.filter(keep).to_pylist()
OPEN = {}; OPEN_ASOF = {}
for r in op:
    OPEN[r["asset_id"]] = [lv(r["bids"]), lv(r["asks"])]; OPEN_ASOF[r["asset_id"]] = r["book_as_of"]
files = [f for f in sorted(glob.glob(f"{hd}/{tag}.crypto*.parquet"))]
ev = []
for f in files:
    pf = pq.ParquetFile(f)
    for g in range(pf.num_row_groups):
        t = pf.read_row_group(g, columns=["event_type", "timestamp", "recv_lag_ms", "market", "asset_id", "price", "size",
                                          "side", "best_bid", "best_ask", "row_ordinal", "bids", "asks"])
        mm = pc.is_in(t["market"].cast(pa.binary()), value_set=pa.array(list(cid2.keys()), pa.binary()))
        t = t.filter(mm)
        if len(t) == 0: continue
        etp = t["event_type"].cast(pa.string())
        t = t.filter(pc.is_in(etp, value_set=pa.array(["book", "price_change", "best_bid_ask", "market_resolved", "last_trade_price"])))
        if len(t) == 0: continue
        d = {"et": t["event_type"].cast(pa.string()).to_pylist(),
             "rv": (t["timestamp"].cast(pa.int64()).to_numpy() + t["recv_lag_ms"].to_numpy()).tolist(),
             "ts": t["timestamp"].cast(pa.int64()).to_pylist(), "ro": t["row_ordinal"].to_pylist(),
             "m": t["market"].cast(pa.binary()).to_pylist(), "a": t["asset_id"].cast(pa.binary()).to_pylist(),
             "p": pc.cast(t["price"], pa.float64()).to_pylist(), "z": pc.cast(t["size"], pa.float64()).to_pylist(),
             "sd": t["side"].to_pylist(), "bb": pc.cast(t["best_bid"], pa.float64()).to_pylist(),
             "bk": pc.cast(t["best_ask"], pa.float64()).to_pylist()}
        isb = [e == "book" for e in d["et"]]
        bl = t["bids"].to_pylist() if any(isb) else None; al = t["asks"].to_pylist() if any(isb) else None
        for i in range(len(d["et"])):
            ev.append((d["rv"][i], d["ro"][i], d["et"][i], d["m"][i], d["a"][i], d["p"][i], d["z"][i], d["sd"][i],
                       d["bb"][i], d["bk"][i], (lv(bl[i]), lv(al[i])) if isb[i] else None, d["ts"][i]))
ev.sort(key=lambda x: (x[0], x[1]))
# stored token per market
cnt = {}
for e in ev:
    if e[2] == "best_bid_ask": cnt.setdefault(e[3], {}).setdefault(e[4], 0); cnt[e[3]][e[4]] += 1
stored = {}
for mb in cid2:
    if mb in cnt: stored[mb] = max(cnt[mb].items(), key=lambda kv: kv[1])[0]
    else:
        c = [a for a in OPEN if a in tok2 and tok2[a][0] == cid2[mb].cid]
        if c: stored[mb] = c[0]
resolved = {}
for e in ev:
    if e[2] == "market_resolved" and e[3] not in resolved: resolved[e[3]] = e[11]
book = {a: [dict(OPEN[a][0]), dict(OPEN[a][1])] if a in OPEN else [{}, {}] for a in set(stored.values())}
lastbba = {}; trades = []
st = {mb: "watch" for mb in cid2}   # watch / tried (after a miss) / done / drop
rows = []; i = 0; n = len(ev)
def apply_until(T):
    global i
    while i < n and ev[i][0] <= T:
        e = ev[i]; i += 1; a = e[4]
        if e[2] == "best_bid_ask": lastbba[a] = (e[8], e[9])
        if e[2] == "last_trade_price": trades.append((e[0], e[3], a, e[5], e[6], e[7]))
        if a not in book: continue
        if e[2] == "book": book[a] = [dict(e[10][0]), dict(e[10][1])]
        elif e[2] == "price_change":
            s = 0 if e[7] == "BUY" else 1
            if e[6] and e[6] > 0: book[a][s][e[5]] = e[6]
            else: book[a][s].pop(e[5], None)
def fav_view(mb):
    a = stored.get(mb)
    if a is None: return None
    b, k = book[a]
    if not b or not k: return None
    bb, bk = max(b), min(k); mid = (bb + bk) / 2
    if mid > 0.5: return (a, True, bk, k[bk], bb, sorted(k.items()))
    if mid < 0.5:
        asks = sorted(((round(1 - p, 4), z) for p, z in b.items()))
        return (a, False, round(1 - bb, 4), b[bb], round(1 - bk, 4), asks)
    return None
pending = []
start = H0 + (off * 1000)
for T in range(start, H1, 5000):
    apply_until(T)
    for mb, r in cid2.items():
        if st[mb] in ("done", "drop"): continue
        if not (r.end_ms - 3600000 <= T < (r.close_ms if r.close_ms == r.close_ms else 9e15)): continue
        if mb in resolved and T >= resolved[mb]: continue
        v = fav_view(mb)
        if v is None: continue
        a, isst, ask, sz, bid, _ = v
        inr = 0.95 <= ask < 0.98
        if not inr:
            if st[mb] == "tried": st[mb] = "drop"
            continue
        if ask * sz < 10: continue
        if round(bid, 4) < round(ask - 0.03, 4): rows.append(dict(t=T, cid=r.cid, slug=r.slug, status="not_by_book")); continue
        fav_yes = (tok2[a][1] == 1) == isst
        pending.append((T, mb, r, isst, ask, sz, bid, fav_yes, a))
        st[mb] = "pend"
    # fills for pending whose fill time is <= T+5 handled below with a separate pass
    still = []
    for pd_ in pending:
        Tf = pd_[0] + 2000
        if Tf > T + 4999: still.append(pd_); continue
    # process fills at exact Tf (Tf = T+2000 < next poll): apply events to Tf, fill, then continue
    if pending:
        apply_until(T + 2000)
        for (Td, mb, r, isst, lim, sz, bid, fav_yes, a) in pending:
            v = fav_view(mb)
            blk = []
            if v is not None:
                # asks of the favourite token on the fill book (same token side as at trigger)
                b, k = book[a]
                blk = sorted(k.items()) if isst else sorted(((round(1 - p, 4), z) for p, z in b.items()))
            res = (mb in resolved and Td + 2000 >= resolved[mb]) or (r.close_ms == r.close_ms and Td + 2000 >= r.close_ms)
            budget = 10.0; sh = 0.0; notl = 0.0; fee = 0.0
            if not res:
                for p, z in blk:
                    if p > lim + 1e-9 or budget <= 1e-9: break
                    q = min(z, budget / p); q = np.floor(q * 10000) / 10000
                    sh += q; notl += q * p; fee += 0.01 * p * (1 - p) * q; budget -= q * p
            if sh <= 0: status = "missed"
            elif sh < r.minsize: status = "below_min"
            else: status = "filled"
            won = None if r.won_yes is None or r.won_yes != r.won_yes else int(r.won_yes == (1 if fav_yes else 0))
            result = (sh * won - notl - fee) if (status == "filled" and won is not None) else None
            lb = lastbba.get(a)
            rows.append(dict(t=Td, cid=r.cid, slug=r.slug, status=status, fav_yes=fav_yes, ask=lim, size=sz, bid=bid,
                             fill_ask=(blk[0][0] if blk else None), shares=round(sh, 4), cost=notl + fee, fee=fee,
                             avg=(notl / sh if sh else None), won=won, result=result,
                             rec_bid=(lb[0] if lb else None), rec_ask=(lb[1] if lb else None), stored_is_fav=isst,
                             open_asof=str(OPEN_ASOF.get(a))))
            st[mb] = "done" if status == "filled" else "tried"
        pending = []
cols = ["t", "cid", "slug", "status", "fav_yes", "ask", "size", "bid", "fill_ask", "shares", "cost", "fee", "avg", "won",
        "result", "rec_bid", "rec_ask", "stored_is_fav", "open_asof"]
with open(out, "w", newline="") as fh:
    w = csv.DictWriter(fh, fieldnames=["tag"] + cols); w.writeheader()
    for r in rows:
        if r["status"] == "not_by_book": continue
        w.writerow({"tag": tag, **{c: r.get(c) for c in cols}})
nb = sum(1 for r in rows if r["status"] == "not_by_book")
# trades near fills: for each filled row, prints of that market within [t-5s, t+10s]
print(tag, "markets", len(cid2), "stored", len(stored), "events", n, "decisions", sum(1 for r in rows if r["status"] != "not_by_book"),
      "filled", sum(1 for r in rows if r["status"] == "filled"), "not_by_book", nb, flush=True)
tp = out.replace(".csv", ".trades.csv")
with open(tp, "w") as fh:
    fh.write("recv,market,asset,price,size,side\n")
    fills = [(r["t"], r["cid"]) for r in rows if r["status"] == "filled"]
    fs = {}
    for t_, c in fills: fs.setdefault(c, []).append(t_)
    for (rv, m, a, p, z, sd) in trades:
        c = "0x" + m.hex()
        if c in fs and any(-5000 <= rv - t_ <= 15000 for t_ in fs[c]): fh.write(f"{rv},{c},{int.from_bytes(a,'big')},{p},{z},{sd}\n")
