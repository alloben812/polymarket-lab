"""Rows of the football match-result markets (the two families) of one archive hour.
usage: python3 -I extract.py <raw_hour_dir> <markets_base.parquet> <out_pkl> <cur|prev|next>
Keeps rows of the assets of the family markets only (market column checked first, other columns only for row groups
that hold family rows). All times are absolute epoch milliseconds. Asset code = 2 * market row + (0 for token0, 1 for token1)
in markets_base.parquet; market code = market row.
mode cur: everything of the hour plus the opening_state. prev: last_trade_price rows of the whole hour, all other types only
for the last 130 s (alive check). next: all rows with timestamp <= hour end + 800 s (exit / fill moments of events of the hour before).
Output: dict of numpy arrays: ltp, pc, bba, res, book (list of tuples), allrt (market code, receive time of every kept row), open.
"""
import sys, os, glob, pickle
import numpy as np
import pyarrow as pa, pyarrow.parquet as pq, pyarrow.compute as pc
import pandas as pd

hour_dir, mpath, out_path, mode = sys.argv[1:5]
tag = os.path.basename(hour_dir.rstrip("/"))
h0 = int(pd.Timestamp(tag.replace("T", " ") + ":00", tz="UTC").value // 10**6)
H = 3600000
G = pd.read_parquet(mpath, columns=["cid", "token0", "token1"])
MK = {bytes.fromhex(c[2:]): i for i, c in enumerate(G.cid)}
AS = {}
for i, (a, b) in enumerate(zip(G.token0, G.token1)):
    AS[int(a).to_bytes(32, "big")] = 2 * i
    AS[int(b).to_bytes(32, "big")] = 2 * i + 1
if mode == "prev":
    ALLFROM, TOTO = h0 + H - 130000, 1 << 60
elif mode == "next":
    ALLFROM, TOTO = -(1 << 60), h0 + 800000
else:
    ALLFROM, TOTO = -(1 << 60), 1 << 60


def lv(lst):
    return {float(x["price"]): float(x["size"]) for x in (lst or []) if float(x["size"]) > 0}


OPEN = {}
if mode == "cur":
    op = pq.read_table(glob.glob(f"{hour_dir}/*.opening_state.parquet")[0],
                       columns=["market", "asset_id", "bids", "asks", "best_bid", "best_ask"])
    op = op.filter(pc.is_in(op["asset_id"].cast(pa.binary()), value_set=pa.array(list(AS), type=pa.binary())))
    for mk, a, bl, al, bb, bk in zip(op["market"].to_pylist(), op["asset_id"].to_pylist(), op["bids"].to_pylist(),
                                     op["asks"].to_pylist(), op["best_bid"].to_pylist(), op["best_ask"].to_pylist()):
        if mk in MK and a in AS:
            OPEN[AS[a]] = (lv(bl), lv(al), float(bb) if bb is not None else 0.0, float(bk) if bk is not None else 1.0)
    del op

COLS = ["event_type", "timestamp", "market", "asset_id", "best_bid", "best_ask", "price", "size", "side",
        "recv_lag_ms", "row_ordinal", "winning_asset_id"]
files = sorted(glob.glob(f"{hour_dir}/{tag}.sports*.parquet"))
files = [f for f in files if "provenance" not in f and "cfb" not in f]
R = {k: [] for k in ("ltp", "pc", "bba", "res", "book", "allrt")}
nrg = 0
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
        # asset codes via the chunk dictionaries
        ac = np.full(len(t), -1, np.int64)
        acol = t["asset_id"]
        pos = 0
        for ch in acol.chunks:
            d = ch.dictionary.to_pylist()
            cm = np.array([AS.get(x, -1) for x in d], dtype=np.int64)
            idx = ch.indices.to_numpy(zero_copy_only=False)
            ac[pos:pos + len(ch)] = np.where(idx >= 0, cm[np.clip(idx, 0, max(len(cm) - 1, 0))], -1) if len(cm) else -1
            pos += len(ch)
        mc = np.full(len(t), -1, np.int64)
        pos = 0
        for ch in t["market"].chunks:
            d = ch.dictionary.to_pylist()
            cm = np.array([MK.get(x, -1) for x in d], dtype=np.int64)
            idx = ch.indices.to_numpy(zero_copy_only=False)
            mc[pos:pos + len(ch)] = cm[idx]
            pos += len(ch)
        rt = ts + lag
        kind_all = np.isin(et, ["book", "price_change", "best_bid_ask", "last_trade_price"])
        keep_all = kind_all & (ts >= ALLFROM) & (ts <= TOTO)
        R["allrt"].append(np.stack([mc[keep_all], rt[keep_all]]))
        price = pc.cast(t["price"], pa.float64()).to_numpy(zero_copy_only=False)
        size = pc.cast(t["size"], pa.float64()).to_numpy(zero_copy_only=False)
        side = t["side"].to_numpy(zero_copy_only=False)
        ro = t["row_ordinal"].to_numpy().astype(np.int64)
        sel = (et == "last_trade_price") & (ac >= 0) & (ts <= TOTO)
        if sel.any():
            R["ltp"].append(np.stack([ts[sel], lag[sel], ac[sel], np.round(price[sel], 4), size[sel], (side[sel] == "BUY").astype(float), ro[sel]]))
        sel = (et == "price_change") & (ac >= 0) & (ts >= ALLFROM) & (ts <= TOTO)
        if sel.any():
            R["pc"].append(np.stack([ts[sel], lag[sel], ac[sel], np.round(price[sel], 4), size[sel], (side[sel] == "BUY").astype(float), ro[sel]]))
        sel = (et == "best_bid_ask") & (ac >= 0) & (ts >= ALLFROM) & (ts <= TOTO)
        if sel.any():
            bb = pc.cast(t["best_bid"], pa.float64()).to_numpy(zero_copy_only=False)
            bk = pc.cast(t["best_ask"], pa.float64()).to_numpy(zero_copy_only=False)
            R["bba"].append(np.stack([ts[sel], lag[sel], ac[sel], np.nan_to_num(bb[sel], nan=0.0), np.nan_to_num(bk[sel], nan=1.0), ro[sel].astype(float)]))
        sel = (et == "market_resolved") & (mc >= 0)
        if sel.any():
            win = t["winning_asset_id"].to_pylist()
            for i in np.nonzero(sel)[0]:
                R["res"].append((int(ts[i]), int(lag[i]), int(mc[i]), AS.get(win[i], -1) if win[i] is not None else -1))
        sel = (et == "book") & (ac >= 0) & (ts >= ALLFROM) & (ts <= TOTO)
        if sel.any():
            bt2 = pf.read_row_group(g, columns=["bids", "asks"]).filter(pa.array(m)).filter(pa.array(sel))
            bl = bt2["bids"].to_pylist(); al = bt2["asks"].to_pylist()
            for j, i in enumerate(np.nonzero(sel)[0]):
                R["book"].append((int(ts[i]), int(lag[i]), int(ro[i]), int(ac[i]), lv(bl[j]), lv(al[j])))
out = {k: (np.concatenate(v, axis=1) if k in ("ltp", "pc", "bba", "allrt") and v else
           (np.zeros((7 if k in ("ltp", "pc") else (6 if k == "bba" else 2), 0)) if k in ("ltp", "pc", "bba", "allrt") else v))
       for k, v in R.items()}
out["open"] = OPEN; out["tag"] = tag; out["mode"] = mode; out["files"] = [os.path.basename(f) for f in files]
tmp = out_path + ".tmp"
with open(tmp, "wb") as fh:
    pickle.dump(out, fh, protocol=4)
os.replace(tmp, out_path)
print(tag, mode, "files", len(files), "row groups", nrg, {k: (len(v) if isinstance(v, list) else v.shape[1]) for k, v in out.items() if k in R}, "open", len(OPEN), flush=True)
