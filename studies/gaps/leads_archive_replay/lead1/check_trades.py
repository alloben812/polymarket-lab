"""Attack on fills (protocol: "fills against orders that were not there"): for chosen filled tickets, the archive's own
trade rows (last_trade_price) of the market in [t_fill - 10 s, t_fill + 10 s] on the receive clock, converted to the
favourite's price, and the share of the ticket's shares that traded at or below the ticket's limit in that span.
usage: python3 -I check_trades.py <raw_hour_dir> <tickets_json> <out_json>
tickets_json: list of {tag, cid, t_fill_ms (relative to hour start, receive clock), fav_token (decimal string), limit, avg,
shares}. A trade row on the favourite token counts at p, on the other token at 1 - p.
"""
import sys, os, glob, json
import numpy as np
import pyarrow as pa, pyarrow.parquet as pq, pyarrow.compute as pc
import pandas as pd

hour_dir, tj, out = sys.argv[1:4]
tag = os.path.basename(hour_dir.rstrip("/"))
h0 = int(pd.Timestamp(tag.replace("T", " ") + ":00", tz="UTC").value // 10**6)
T = [t for t in json.load(open(tj)) if t["tag"] == tag]
FAM = set(bytes.fromhex(t["cid"][2:]) for t in T)
rows = []
for f in sorted(glob.glob(f"{hour_dir}/{tag}.crypto*.parquet")):
    if "provenance" in f:
        continue
    pf = pq.ParquetFile(f)
    for g in range(pf.num_row_groups):
        t = pf.read_row_group(g, columns=["event_type", "timestamp", "market", "asset_id", "price", "size", "side", "recv_lag_ms"])
        et = t["event_type"].cast(pa.string()).to_numpy(zero_copy_only=False)
        mk = t["market"].cast(pa.binary()).to_pylist()
        m = np.array([(e == "last_trade_price") and (x in FAM) for e, x in zip(et, mk)])
        if not m.any():
            continue
        u = t.filter(pa.array(m))
        rows.append(pd.DataFrame({"ts": u["timestamp"].cast(pa.int64()).to_numpy() - h0, "lag": u["recv_lag_ms"].to_numpy(),
                                  "m": u["market"].cast(pa.binary()).to_pylist(), "a": u["asset_id"].cast(pa.binary()).to_pylist(),
                                  "p": pc.cast(u["price"], pa.float64()).to_numpy(zero_copy_only=False),
                                  "z": pc.cast(u["size"], pa.float64()).to_numpy(zero_copy_only=False),
                                  "side": u["side"].to_numpy(zero_copy_only=False)}))
R = pd.concat(rows, ignore_index=True) if rows else pd.DataFrame(columns=["ts", "lag", "m", "a", "p", "z", "side"])
res = []
for t in T:
    mb = bytes.fromhex(t["cid"][2:])
    x = R[(R.m == mb)].copy()
    x["rt"] = x.ts + x.lag
    x = x[(x.rt >= t["t_fill_ms"] - 10000) & (x.rt <= t["t_fill_ms"] + 10000)]
    fav = int(t["fav_token"])
    isfav = np.array([int.from_bytes(a, "big") == fav for a in x.a], dtype=bool)
    x["pf"] = np.where(isfav, x.p, 1 - x.p)
    at = x[x.pf <= t["limit"] + 1e-9]
    res.append({**t, "trades_10s": int(len(x)), "trades_at_or_below_limit": int(len(at)),
                "shares_at_or_below_limit": float(at.z.sum()), "min_fav_price": float(x.pf.min()) if len(x) else None,
                "assets_in_trades": int(x.a.nunique()),
                "sample": [[int(a), round(float(b), 4), round(float(c), 2)] for a, b, c in zip(x.rt.head(12), x.pf.head(12), x.z.head(12))]})
json.dump(res, open(out, "w"), indent=1)
for r in res:
    print(r["cid"][:10], "limit", round(r["limit"], 3), "avg", r["avg"], "trades", r["trades_10s"], "at/below limit",
          r["trades_at_or_below_limit"], round(r["shares_at_or_below_limit"], 1), "min", r["min_fav_price"])
