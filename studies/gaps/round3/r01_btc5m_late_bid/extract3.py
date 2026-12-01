"""R3-01 copy of lead1 extract.py: additionally keeps last_trade_price rows (tc), tick_size_change rows (tick) and
mirror_dropped. Original docstring follows.
Extract the rows of the lead-1 markets (BTC 5m windows of one archive hour) from the raw hour files.
usage: python3 -I extract.py <raw_hour_dir> <cids_comma_separated_hex> <out_pkl>
Reads every <tag>.crypto*.parquet (split parts as one file) and the opening_state; only the market column is read
first, the other columns only for row groups holding our markets; rows filtered to our markets while reading.
Output pickle: bba, pc, res, book (pandas frames, times in ms relative to the hour start), open (asset -> book).
"""
import sys, os, glob, pickle
import numpy as np
import pyarrow as pa, pyarrow.parquet as pq, pyarrow.compute as pc
import pandas as pd

hour_dir, cids, out_path = sys.argv[1:4]
tag = os.path.basename(hour_dir.rstrip("/"))
h0 = int(pd.Timestamp(tag.replace("T", " ") + ":00", tz="UTC").value // 10**6)
FAM = set(bytes.fromhex(c[2:]) for c in cids.split(",") if c)


def lv(lst):
    return {float(x["price"]): float(x["size"]) for x in (lst or []) if float(x["size"]) > 0}


op = pq.read_table(glob.glob(f"{hour_dir}/*.opening_state.parquet")[0],
                   columns=["market", "asset_id", "bids", "asks", "best_bid", "best_ask", "book_as_of", "resolved"])
keep = np.array([m in FAM for m in op["market"].to_pylist()])
op = op.filter(pa.array(keep))
OPEN = {}
for mk, a, bl, al, bb, bk, ba, rs in zip(*[op[c].to_pylist() for c in
                                         ["market", "asset_id", "bids", "asks", "best_bid", "best_ask", "book_as_of", "resolved"]]):
    OPEN[a] = (lv(bl), lv(al), float(bb) if bb is not None else None, float(bk) if bk is not None else None, mk,
               str(ba), bool(rs))
del op

COLS = ["event_type", "timestamp", "market", "asset_id", "best_bid", "best_ask", "price", "size", "side",
        "recv_lag_ms", "row_ordinal", "winning_asset_id", "new_tick_size", "mirror_dropped"]
files = sorted(glob.glob(f"{hour_dir}/{tag}.crypto*.parquet"))
files = [f for f in files if "provenance" not in f]
recs = {"bba": [], "pc": [], "res": [], "book": [], "tc": [], "tick": []}
nrg = 0
for f in files:
    pf = pq.ParquetFile(f)
    for g in range(pf.num_row_groups):
        nrg += 1
        col = pf.read_row_group(g, columns=["market"])["market"]
        masks = []
        for ch in col.chunks:
            if pa.types.is_dictionary(ch.type):
                d = ch.dictionary.to_pylist()
                hit = np.array([x in FAM for x in d], dtype=bool)
                masks.append(hit[ch.indices.to_numpy(zero_copy_only=False)] if len(d) else np.zeros(len(ch), bool))
            else:
                masks.append(np.array([x in FAM for x in ch.to_pylist()], dtype=bool))
        m = np.concatenate(masks) if masks else np.zeros(0, bool)
        if not m.any():
            continue
        t = pf.read_row_group(g, columns=COLS).filter(pa.array(m))
        et = t["event_type"].cast(pa.string()).to_numpy(zero_copy_only=False)
        df = pd.DataFrame({"et": et, "ts": t["timestamp"].cast(pa.int64()).to_numpy() - h0,
                           "m": t["market"].cast(pa.binary()).to_pylist(), "a": t["asset_id"].cast(pa.binary()).to_pylist(),
                           "bb": pc.cast(t["best_bid"], pa.float64()).to_numpy(zero_copy_only=False),
                           "bk": pc.cast(t["best_ask"], pa.float64()).to_numpy(zero_copy_only=False),
                           "p": pc.cast(t["price"], pa.float64()).to_numpy(zero_copy_only=False),
                           "z": pc.cast(t["size"], pa.float64()).to_numpy(zero_copy_only=False),
                           "side": t["side"].to_numpy(zero_copy_only=False),
                           "lag": t["recv_lag_ms"].to_numpy(), "ro": t["row_ordinal"].to_numpy(),
                           "win": t["winning_asset_id"].to_pylist(),
                           "nt": pc.cast(t["new_tick_size"], pa.float64()).to_numpy(zero_copy_only=False),
                           "md": t["mirror_dropped"].to_numpy(zero_copy_only=False)})
        recs["tc"].append(df[df.et == "last_trade_price"][["ts", "lag", "m", "a", "p", "z", "side", "ro", "md"]])
        recs["tick"].append(df[df.et == "tick_size_change"][["ts", "lag", "m", "a", "nt", "ro"]])
        recs["bba"].append(df[df.et == "best_bid_ask"][["ts", "lag", "m", "a", "bb", "bk", "ro"]])
        recs["pc"].append(df[df.et == "price_change"][["ts", "lag", "m", "a", "p", "z", "side", "ro"]])
        recs["res"].append(df[df.et == "market_resolved"][["ts", "lag", "m", "win"]])
        if (et == "book").any():
            sel = pa.array(et == "book")
            bt = t.filter(sel)
            bt2 = pf.read_row_group(g, columns=["bids", "asks"]).filter(pa.array(m)).filter(sel)
            recs["book"].append(pd.DataFrame({"ts": bt["timestamp"].cast(pa.int64()).to_numpy() - h0,
                                              "lag": bt["recv_lag_ms"].to_numpy(), "ro": bt["row_ordinal"].to_numpy(),
                                              "m": bt["market"].cast(pa.binary()).to_pylist(),
                                              "a": bt["asset_id"].cast(pa.binary()).to_pylist(),
                                              "bids": [lv(x) for x in bt2["bids"].to_pylist()],
                                              "asks": [lv(x) for x in bt2["asks"].to_pylist()]}))
R = {k: (pd.concat(v, ignore_index=True) if v else pd.DataFrame()) for k, v in recs.items()}
R["open"] = OPEN
R["tag"] = tag
R["files"] = [os.path.basename(f) for f in files]
R["rows"] = {k: int(len(R[k])) for k in ("bba", "pc", "res", "book", "tc", "tick")}
tmp = out_path + ".tmp"
with open(tmp, "wb") as fh:
    pickle.dump(R, fh, protocol=4)
os.replace(tmp, out_path)
print(tag, "files", len(files), "row groups", nrg, R["rows"], "open assets", len(OPEN), flush=True)
