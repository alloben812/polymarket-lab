"""Rows of the classified goal-line markets (RND1-04) of one archive hour, compact numpy form.
usage: python3 -I extract2.py <raw_hour_dir> <markets_r04.parquet> <out_pkl>
Keeps (receive time = timestamp + recv_lag_ms, epoch ms): price_change rows (pc), best_bid_ask rows (bba), book snapshots (flattened levels),
market_resolved rows (res) and the opening_state of the hour, for both tokens of every market whose match can be in play in the hour
(start <= hour end and start + 3 h >= hour start). Asset code = 2 * row in markets_r04.parquet + token index. No wallet or personal data is in the file."""
import sys, os, glob, pickle
import numpy as np
import pyarrow as pa, pyarrow.parquet as pq, pyarrow.compute as pc
import pandas as pd

hour_dir, mpath, out_path = sys.argv[1:4]
tag = os.path.basename(hour_dir.rstrip("/"))
h0 = int(pd.Timestamp(tag.replace("T", " ") + ":00", tz="UTC").value // 10**6)
H = 3600000
G = pd.read_parquet(mpath, columns=["cid", "token0", "token1", "start"])
st = (G.start.astype("int64") // 10**6).to_numpy() if str(G.start.dtype).startswith("datetime64[ns") else (G.start.dt.as_unit("ns").astype("int64") // 10**6).to_numpy()
rel = np.nonzero((st <= h0 + H) & (st + 3 * H >= h0))[0]
MK, AS = {}, {}
for i in rel:
    MK[bytes.fromhex(G.cid.iat[i][2:])] = int(i)
    AS[int(G.token0.iat[i]).to_bytes(32, "big")] = 2 * int(i)
    AS[int(G.token1.iat[i]).to_bytes(32, "big")] = 2 * int(i) + 1


def lv(lst):
    return {float(x["price"]): float(x["size"]) for x in (lst or []) if float(x["size"]) > 0}


OPEN = {}
op = pq.read_table(glob.glob(f"{hour_dir}/*.opening_state.parquet")[0], columns=["market", "asset_id", "bids", "asks", "best_bid", "best_ask"])
op = op.filter(pc.is_in(op["asset_id"].cast(pa.binary()), value_set=pa.array(list(AS), type=pa.binary())))
for mk, a, bl, al, bb, bk in zip(op["market"].to_pylist(), op["asset_id"].to_pylist(), op["bids"].to_pylist(), op["asks"].to_pylist(),
                                 op["best_bid"].to_pylist(), op["best_ask"].to_pylist()):
    if mk in MK and a in AS:
        OPEN[AS[a]] = (lv(bl), lv(al), float(bb) if bb is not None else 0.0, float(bk) if bk is not None else 1.0)
del op

COLS = ["event_type", "timestamp", "market", "asset_id", "best_bid", "best_ask", "price", "size", "side", "recv_lag_ms", "row_ordinal", "winning_asset_id"]
files = [f for f in sorted(glob.glob(f"{hour_dir}/{tag}.sports*.parquet")) if "provenance" not in f and "cfb" not in f]
R = {"pc": [], "bba": [], "res": [], "sn": []}
SNL = {"bp": [], "bz": [], "bl": [], "ap": [], "az": [], "al": []}
nrg = 0; nrows = 0
for f in files:
    pf = pq.ParquetFile(f)
    for g in range(pf.num_row_groups):
        nrg += 1
        col = pf.read_row_group(g, columns=["market"])["market"]
        masks = []
        for ch in col.chunks:
            d = ch.dictionary.to_pylist()
            hit = np.array([x in MK for x in d], dtype=bool)
            masks.append(hit[ch.indices.to_numpy(zero_copy_only=False)] if len(d) else np.zeros(len(ch), bool))
        m = np.concatenate(masks) if masks else np.zeros(0, bool)
        if not m.any():
            continue
        t = pf.read_row_group(g, columns=COLS).filter(pa.array(m))
        et = t["event_type"].cast(pa.string()).to_numpy(zero_copy_only=False)
        ts = t["timestamp"].cast(pa.int64()).to_numpy()
        lag = t["recv_lag_ms"].to_numpy().astype(np.int64)
        ac = np.full(len(t), -1, np.int64); pos = 0
        for ch in t["asset_id"].chunks:
            d = ch.dictionary.to_pylist()
            cm = np.array([AS.get(x, -1) for x in d], dtype=np.int64)
            idx = ch.indices.to_numpy(zero_copy_only=False)
            ac[pos:pos + len(ch)] = np.where(idx >= 0, cm[np.clip(idx, 0, max(len(cm) - 1, 0))], -1) if len(cm) else -1
            pos += len(ch)
        mc = np.full(len(t), -1, np.int64); pos = 0
        for ch in t["market"].chunks:
            d = ch.dictionary.to_pylist()
            cm = np.array([MK.get(x, -1) for x in d], dtype=np.int64)
            mc[pos:pos + len(ch)] = cm[ch.indices.to_numpy(zero_copy_only=False)]
            pos += len(ch)
        price = pc.cast(t["price"], pa.float64()).to_numpy(zero_copy_only=False)
        size = pc.cast(t["size"], pa.float64()).to_numpy(zero_copy_only=False)
        side = t["side"].to_numpy(zero_copy_only=False)
        ro = t["row_ordinal"].to_numpy().astype(np.int64)
        sel = (et == "price_change") & (ac >= 0)
        if sel.any():
            R["pc"].append(np.stack([ts[sel], lag[sel], ac[sel], np.round(price[sel], 4), size[sel], (side[sel] == "BUY").astype(float), ro[sel]]))
        sel = (et == "best_bid_ask") & (ac >= 0)
        if sel.any():
            bb = pc.cast(t["best_bid"], pa.float64()).to_numpy(zero_copy_only=False)
            bk = pc.cast(t["best_ask"], pa.float64()).to_numpy(zero_copy_only=False)
            R["bba"].append(np.stack([ts[sel], lag[sel], ac[sel], np.nan_to_num(bb[sel], nan=0.0), np.nan_to_num(bk[sel], nan=1.0), ro[sel].astype(float)]))
        sel = (et == "market_resolved") & (mc >= 0)
        if sel.any():
            win = t["winning_asset_id"].to_pylist()
            for i in np.nonzero(sel)[0]:
                R["res"].append((int(ts[i]), int(lag[i]), int(mc[i]), AS.get(win[i], -1) if win[i] is not None else -1))
        sel = (et == "book") & (ac >= 0)
        if sel.any():
            bt2 = pf.read_row_group(g, columns=["bids", "asks"]).filter(pa.array(m)).filter(pa.array(sel))
            R["sn"].append(np.stack([ts[sel], lag[sel], ac[sel], ro[sel]]))
            for k, c in (("b", "bids"), ("a", "asks")):
                arr = bt2[c].combine_chunks()
                vals = arr.values
                p = pc.cast(vals.field("price"), pa.float64()).to_numpy(zero_copy_only=False)
                z = pc.cast(vals.field("size"), pa.float64()).to_numpy(zero_copy_only=False)
                ln = pc.list_value_length(arr).fill_null(0).to_numpy(zero_copy_only=False).astype(np.int64)
                SNL[k + "p"].append(p); SNL[k + "z"].append(z); SNL[k + "l"].append(ln)
        nrows += int(m.sum())
cc = lambda L, r: np.concatenate(L, axis=1) if L else np.zeros((r, 0))
c1 = lambda L, dt: np.concatenate(L) if L else np.zeros(0, dt)
out = {"tag": tag, "h0": h0, "open": OPEN, "res": R["res"], "pc": cc(R["pc"], 7), "bba": cc(R["bba"], 6), "sn": cc(R["sn"], 4),
       "snl": {k: c1(v, np.int64 if k.endswith("l") else np.float64) for k, v in SNL.items()}, "n_markets": len(MK), "files": [os.path.basename(f) for f in files]}
tmp = out_path + ".tmp"
with open(tmp, "wb") as fh:
    pickle.dump(out, fh, protocol=4)
os.replace(tmp, out_path)
print(tag, "markets", len(MK), "kept rows", nrows, "pc", out["pc"].shape[1], "bba", out["bba"].shape[1], "snapshots", out["sn"].shape[1], "open assets", len(OPEN), flush=True)
