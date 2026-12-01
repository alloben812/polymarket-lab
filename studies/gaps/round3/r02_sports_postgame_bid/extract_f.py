"""Rows of the eligible Part F markets of one archive hour (adapted from round2/r03_decided_earthquakes/extract_eq.py).
usage: python3 -I extract_f.py <raw_hour_dir> <eligible.csv (cid,tok0,tok1)> <out.pkl.gz> <category file stems, comma separated: sports,sports.cfb,esports>
Asset code = 2 * market row + (0 token0, 1 token1). Times epoch ms. Kept: book snapshots and price_change rows with level price >= 0.90 or <= 0.10 (zone filter),
all best_bid_ask, last_trade_price, market_resolved, tick_size_change rows; allrt = (market code, receive time) of every book-type or last_trade_price row of the market
(liveness), opening state (zone filter) with tick_size."""
import sys, os, glob, pickle, csv, gzip
import numpy as np
import pyarrow as pa, pyarrow.parquet as pq, pyarrow.compute as pc
import pandas as pd

hour_dir, mpath, out_path, stems = sys.argv[1:5]
stems = stems.split(",")
tag = os.path.basename(hour_dir.rstrip("/"))
h0 = int(pd.Timestamp(tag.replace("T", " ") + ":00", tz="UTC").value // 10**6)
G = list(csv.DictReader(open(mpath)))
MK = {bytes.fromhex(r["cid"][2:]): i for i, r in enumerate(G)}
AS = {}
for i, r in enumerate(G):
    AS[int(r["tok0"]).to_bytes(32, "big")] = 2 * i
    AS[int(r["tok1"]).to_bytes(32, "big")] = 2 * i + 1
ZONE = lambda p: p >= 0.90 - 1e-9 or p <= 0.10 + 1e-9

def lv(lst):
    out = {}
    for x in (lst or []):
        p = float(x["price"]); z = float(x["size"])
        if z > 0 and ZONE(p):
            out[p] = z
    return out

OPEN = {}
op = pq.read_table(glob.glob(f"{hour_dir}/*.opening_state.parquet")[0], columns=["market", "asset_id", "bids", "asks", "best_bid", "best_ask", "tick_size"])
op = op.filter(pc.is_in(op["asset_id"].cast(pa.binary()), value_set=pa.array(list(AS), type=pa.binary())))
for mk, a, bl, al, bb, bk, tk in zip(op["market"].to_pylist(), op["asset_id"].to_pylist(), op["bids"].to_pylist(), op["asks"].to_pylist(), op["best_bid"].to_pylist(), op["best_ask"].to_pylist(), op["tick_size"].to_pylist()):
    if mk in MK and a in AS:
        OPEN[AS[a]] = (lv(bl), lv(al), float(bb) if bb is not None else 0.0, float(bk) if bk is not None else 1.0, float(tk) if tk is not None else 0.0)
del op
COLS = ["event_type", "timestamp", "market", "asset_id", "best_bid", "best_ask", "price", "size", "side", "recv_lag_ms", "row_ordinal", "winning_asset_id", "new_tick_size"]
files = []
for s in stems:
    for f in sorted(glob.glob(f"{hour_dir}/{tag}.{s}.parquet") + glob.glob(f"{hour_dir}/{tag}.{s}.p[0-9]*.parquet")):
        if "provenance" not in f:
            files.append(f)
R = {k: [] for k in ("ltp", "pc", "bba", "res", "book", "allrt", "tick")}
nrg = 0
per_file = {}
for f in files:
    pf = pq.ParquetFile(f)
    nrows = 0
    for g in range(pf.num_row_groups):
        nrg += 1
        col = pf.read_row_group(g, columns=["market"])["market"]
        masks = []
        for ch in col.chunks:
            if isinstance(ch.type, pa.DictionaryType):
                d = ch.dictionary.to_pylist()
                hit = np.array([x in MK for x in d], dtype=bool)
                masks.append(hit[ch.indices.to_numpy(zero_copy_only=False)] if len(d) else np.zeros(len(ch), bool))
            else:
                masks.append(np.array([x in MK for x in ch.to_pylist()], dtype=bool))
        m = np.concatenate(masks) if masks else np.zeros(0, bool)
        if not m.any():
            continue
        t = pf.read_row_group(g, columns=COLS).filter(pa.array(m))
        nrows += len(t)
        et = t["event_type"].cast(pa.string()).to_numpy(zero_copy_only=False)
        ts = t["timestamp"].cast(pa.int64()).to_numpy()
        lag = t["recv_lag_ms"].to_numpy().astype(np.int64)
        def codes(colname, lookup):
            out = np.full(len(t), -1, np.int64); pos = 0
            for ch in t[colname].chunks:
                if isinstance(ch.type, pa.DictionaryType):
                    d = ch.dictionary.to_pylist(); cm = np.array([lookup.get(x, -1) for x in d], dtype=np.int64)
                    idx = ch.indices.to_numpy(zero_copy_only=False)
                    out[pos:pos + len(ch)] = cm[np.clip(idx, 0, max(len(cm) - 1, 0))] if len(cm) else -1
                else:
                    out[pos:pos + len(ch)] = np.array([lookup.get(x, -1) for x in ch.to_pylist()], dtype=np.int64)
                pos += len(ch)
            return out
        ac = codes("asset_id", AS); mc = codes("market", MK)
        rt = ts + lag
        kind_all = np.isin(et, ["book", "price_change", "best_bid_ask", "last_trade_price"])
        R["allrt"].append(np.stack([mc[kind_all], rt[kind_all]]))
        price = pc.cast(t["price"], pa.float64()).to_numpy(zero_copy_only=False)
        size = pc.cast(t["size"], pa.float64()).to_numpy(zero_copy_only=False)
        side = t["side"].to_numpy(zero_copy_only=False)
        ro = t["row_ordinal"].to_numpy().astype(np.int64)
        sel = (et == "last_trade_price") & (ac >= 0)
        if sel.any():
            R["ltp"].append(np.stack([ts[sel], lag[sel], ac[sel], np.round(price[sel], 4), size[sel], (side[sel] == "BUY").astype(float), ro[sel]]))
        sel = (et == "price_change") & (ac >= 0) & ((price >= 0.90 - 1e-9) | (price <= 0.10 + 1e-9))
        if sel.any():
            R["pc"].append(np.stack([ts[sel], lag[sel], ac[sel], np.round(price[sel], 4), size[sel], (side[sel] == "BUY").astype(float), ro[sel]]))
        sel = (et == "best_bid_ask") & (ac >= 0)
        if sel.any():
            bb = pc.cast(t["best_bid"], pa.float64()).to_numpy(zero_copy_only=False); bk = pc.cast(t["best_ask"], pa.float64()).to_numpy(zero_copy_only=False)
            R["bba"].append(np.stack([ts[sel], lag[sel], ac[sel], np.nan_to_num(bb[sel], nan=0.0), np.nan_to_num(bk[sel], nan=1.0), ro[sel].astype(float)]))
        sel = (et == "market_resolved") & (mc >= 0)
        if sel.any():
            win = t["winning_asset_id"].to_pylist()
            for i in np.nonzero(sel)[0]:
                R["res"].append((int(ts[i]), int(lag[i]), int(mc[i]), AS.get(win[i], -1) if win[i] is not None else -1))
        sel = (et == "tick_size_change")
        if sel.any():
            nt = pc.cast(t["new_tick_size"], pa.float64()).to_numpy(zero_copy_only=False)
            for i in np.nonzero(sel)[0]:
                R["tick"].append((int(ts[i]), int(lag[i]), int(ac[i]), int(mc[i]), float(nt[i])))
        sel = (et == "book") & (ac >= 0)
        if sel.any():
            bt2 = pf.read_row_group(g, columns=["bids", "asks"]).filter(pa.array(m)).filter(pa.array(sel))
            bl = bt2["bids"].to_pylist(); al = bt2["asks"].to_pylist()
            for j, i in enumerate(np.nonzero(sel)[0]):
                R["book"].append((int(ts[i]), int(lag[i]), int(ro[i]), int(ac[i]), lv(bl[j]), lv(al[j])))
    per_file[os.path.basename(f)] = nrows
out = {k: (np.concatenate(v, axis=1) if k in ("ltp", "pc", "bba", "allrt") and v else
           (np.zeros((7 if k in ("ltp", "pc") else (6 if k == "bba" else 2), 0)) if k in ("ltp", "pc", "bba", "allrt") else v)) for k, v in R.items()}
out["open"] = OPEN; out["tag"] = tag; out["files"] = per_file
tmp = out_path + ".tmp"
with gzip.open(tmp, "wb", compresslevel=3) as fh:
    pickle.dump(out, fh, protocol=4)
os.replace(tmp, out_path)
print(tag, "files", per_file, "row groups", nrg, {k: (len(v) if isinstance(v, list) else v.shape[1]) for k, v in out.items() if k in R}, "open", len(OPEN), flush=True)
