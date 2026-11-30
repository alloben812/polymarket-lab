"""Auditor's replay of one raw archive hour (RND1-04), straight from the downloaded parquet (no executor code, no extract).
usage: python3 -I a3_raw_hour.py <raw_hour_dir> <out_csv>
For every classified market whose window overlaps the hour: rows on token0 / token1, then a receive-time arrival-order replay
of token0 from the opening_state, event / guard / order-moment book / 50 USD fill; plus the last recorded best_bid_ask at q."""
import sys, glob, os
import numpy as np, pandas as pd
import pyarrow as pa, pyarrow.parquet as pq, pyarrow.compute as pc

raw, outp = sys.argv[1], sys.argv[2]
tag = os.path.basename(raw.rstrip("/"))
g0 = int(pd.Timestamp(tag.replace("T", " ") + ":00", tz="UTC").value // 10**6); H = 3600000; g1 = g0 + H
M = pd.read_parquet("/home/user/polymarket-lab/data/r04_goal_settled_legs/markets_r04.parquet",
                    columns=["slug", "token0", "token1", "start", "result0", "fee_rate"])
st = (M.start.astype("int64") // 1000).to_numpy()
cand = np.nonzero((st < g1) & (st + 3 * H > g0))[0]
tok = {}
for i in cand:
    tok[int(M.token0.iat[i]).to_bytes(32, "big")] = (int(i), 0)
    tok[int(M.token1.iat[i]).to_bytes(32, "big")] = (int(i), 1)
vs = pa.array(list(tok), type=pa.binary())

op = pq.read_table(glob.glob(raw + "/*.opening_state.parquet")[0], columns=["asset_id", "bids", "asks"])
op = op.filter(pc.is_in(op["asset_id"], value_set=vs)).to_pylist()
OPEN = {r["asset_id"]: ({int(round(float(x["price"]) * 1e4)): float(x["size"]) for x in (r["bids"] or []) if float(x["size"]) > 0},
                        {int(round(float(x["price"]) * 1e4)): float(x["size"]) for x in (r["asks"] or []) if float(x["size"]) > 0}) for r in op}

cols = ["event_type", "timestamp", "asset_id", "best_bid", "best_ask", "bids", "asks", "price", "size", "side", "recv_lag_ms", "row_ordinal"]
parts = []
for f in sorted(glob.glob(raw + "/%s.sports*.parquet" % tag)):
    if "provenance" in f or "cfb" in f:
        continue
    pf = pq.ParquetFile(f)
    for g in range(pf.num_row_groups):
        t = pf.read_row_group(g, columns=cols)
        t = t.filter(pc.is_in(t["asset_id"].cast(pa.binary()), value_set=vs))
        if len(t):
            parts.append(t)
T = pa.concat_tables(parts).to_pandas()
T["asset_id"] = T.asset_id.astype(object)
T["vt"] = T.timestamp.astype("int64") // 10**6 if str(T.timestamp.dtype).endswith("ns, UTC]") else T.timestamp.dt.as_unit("ms").astype("int64")
T["rt"] = T.vt + T.recv_lag_ms
T = T.sort_values(["rt", "vt", "row_ordinal"])
print(tag, "rows kept", len(T), T.event_type.astype(str).value_counts().to_dict(), flush=True)


def lv(lst):
    return {int(round(float(x["price"]) * 1e4)): float(x["size"]) for x in (lst if lst is not None else []) if float(x["size"]) > 0}


rows = []
by = {k: g for k, g in T.groupby("asset_id")}
for i in cand:
    a0 = int(M.token0.iat[i]).to_bytes(32, "big"); a1 = int(M.token1.iat[i]).to_bytes(32, "big")
    g = by.get(a0); n0 = 0 if g is None else len(g); n1 = 0 if by.get(a1) is None else len(by[a1])
    r = dict(m=int(i), slug=M.slug.iat[i], n_tok0=n0, n_tok1=n1)
    o = OPEN.get(a0)
    if g is None and o is None:
        r["status"] = "no_data"; rows.append(r); continue
    msgs = [] if g is None else list(zip(g.rt, g.event_type.astype(str), g.price, g["size"], g.side, g.bids, g.asks, g.best_bid, g.best_ask))
    ws, we = max(int(st[i]), g0), min(int(st[i]) + 3 * H, g1)

    def run(until, inclusive=True, stop_at_cross=False, from_t=None):
        b, a = (dict(o[0]), dict(o[1])) if o else ({}, {})
        rec = None; tb = None
        for (t, et, p, s, sd, bl, al, rb, ra) in msgs:
            if (t > until) if inclusive else (t >= until):
                break
            if et == "book":
                b, a = lv(bl), lv(al)
            elif et == "price_change":
                k = int(round(float(p) * 1e4)); d = b if sd == "BUY" else a
                if float(s) > 0:
                    d[k] = float(s)
                else:
                    d.pop(k, None)
            elif et == "best_bid_ask":
                rec = (float(rb) if rb is not None else 0.0, float(ra) if ra is not None else None)
            if stop_at_cross and t > from_t and b and max(b) >= 9700:
                return t
        if stop_at_cross:
            return None
        return b, a, rec

    b, a, _ = run(ws)
    if b and max(b) >= 9700:
        if st[i] < g0:
            r["status"] = "left_settled"; rows.append(r); continue
        tb = ws
    else:
        tb = run(we, inclusive=False, stop_at_cross=True, from_t=ws)
    if tb is None:
        r["status"] = "no_crossing"; rows.append(r); continue
    q = tb + 181000
    if q > g1:
        r.update(status="right_censored", t_b=tb); rows.append(r); continue
    bg, _, _ = run(tb + 180000)
    b, a, rec = run(q)
    sh = cost = 0.0; fee = 0.0
    for k in sorted(a):
        if k > 9900 or cost >= 50 - 1e-9:
            break
        px = k / 1e4; take = min(a[k], (50 - cost) / px); sh += take; cost += take * px; fee += M.fee_rate.iat[i] * px * (1 - px) * take
    r.update(status="event", t_b=tb, bid_guard=max(bg) / 1e4 if bg else 0.0, guard=bool(bg and max(bg) >= 9700),
             bid_q=max(b) / 1e4 if b else 0.0, ask_q=min(a) / 1e4 if a else None, depth99=sum(k / 1e4 * s for k, s in a.items() if k <= 9900),
             rec_bid=rec[0] if rec else None, rec_ask=rec[1] if rec else None, sh50=sh, net50=(sh * M.result0.iat[i] - cost - fee) if sh > 0 else 0.0)
    rows.append(r)
out = pd.DataFrame(rows); out.to_csv(outp, index=False)
print(out.status.value_counts().to_dict(), "markets with token1 rows", int((out.n_tok1 > 0).sum()), "token0 rows", int((out.n_tok0 > 0).sum()))
