"""Independent naive check of a few events (RND1-04): reads the raw hour again with pandas (no use of extract2/extio/compute code),
rebuilds the book of the side token at q and prints best bid, best ask and depth at asks <= 0.99.
usage: python3 -I hand_check.py <raw_hour_dir> <markets_r04.parquet> <slug> <q_ms>"""
import sys, glob, os
import pandas as pd, numpy as np
import pyarrow.parquet as pq
raw, mpath, slug, q = sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4])
tag = os.path.basename(raw.rstrip("/"))
M = pd.read_parquet(mpath); r = M[M.slug == slug].iloc[0]
cid = bytes.fromhex(r.cid[2:]); a0 = int(r.token0).to_bytes(32, "big")
h0 = int(pd.Timestamp(tag.replace("T", " ") + ":00", tz="UTC").value // 10**6)
op = pq.read_table(glob.glob(f"{raw}/*.opening_state.parquet")[0]).to_pandas()
op = op[op.asset_id == a0]
bids = {float(x["price"]): float(x["size"]) for x in op.bids.iloc[0] if float(x["size"]) > 0} if len(op) else {}
asks = {float(x["price"]): float(x["size"]) for x in op.asks.iloc[0] if float(x["size"]) > 0} if len(op) else {}
fr = []
for f in sorted(glob.glob(f"{raw}/{tag}.sports*.parquet")):
    if "provenance" in f or "cfb" in f: continue
    t = pq.read_table(f, filters=[("asset_id", "=", a0)]).to_pandas()
    fr.append(t)
t = pd.concat(fr)
t["ts"] = t.timestamp.astype("int64") // 10**3 if str(t.timestamp.dtype).endswith("[us, UTC]") else t.timestamp.astype("int64") // 10**6
t["ts"] = (t.timestamp.dt.as_unit("ms").astype("int64"))
t["rt"] = t.ts + t.recv_lag_ms
t = t[t.rt <= q]
sn = t[t.event_type == "book"].sort_values(["ts", "row_ordinal"])
sts = h0
if len(sn):
    s = sn.iloc[-1]; sts = int(s.ts)
    bids = {float(x["price"]): float(x["size"]) for x in s.bids if float(x["size"]) > 0}
    asks = {float(x["price"]): float(x["size"]) for x in s.asks if float(x["size"]) > 0}
pcs = t[(t.event_type == "price_change") & (t.ts >= sts)].sort_values(["ts", "row_ordinal"])
for _, x in pcs.iterrows():
    d = bids if x.side == "BUY" else asks
    p, z = float(x.price), float(x["size"])
    if z > 0: d[p] = z
    else: d.pop(p, None)
bb = max(bids) if bids else 0.0; ba = min(asks) if asks else None
dep = sum(p * z for p, z in asks.items() if p <= 0.99 + 1e-9)
bba = t[t.event_type == "best_bid_ask"].sort_values(["rt", "row_ordinal"])
rec = (float(bba.iloc[-1].best_bid), float(bba.iloc[-1].best_ask)) if len(bba) else None
print(slug, "q", q, "snapshots", len(sn), "snap_ts", sts, "price_changes applied", len(pcs), "| best bid", bb, "best ask", ba, "depth<=0.99 USD", round(dep, 2), "| last recorded bba", rec)
