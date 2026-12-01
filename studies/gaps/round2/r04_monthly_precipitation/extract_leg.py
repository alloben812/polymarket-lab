"""Rows of the labelled precipitation markets of one archive hour (adapted from studies/gaps/soccer_follow_books/extract.py: category weather).
usage: python3 -I extract_leg.py <raw_hour_dir> <markets_extract.csv> <out_pkl>
Asset code = 2 * market row + (0 yes token, 1 no token). Times: epoch ms. Output: dict ltp, pc, bba, res, book, allrt (receive times of every kept row),
open (opening state of the hour), tag."""
import sys, os, glob, pickle, csv
import numpy as np
import pyarrow as pa, pyarrow.parquet as pq, pyarrow.compute as pc
import pandas as pd

hour_dir, mpath, out_path = sys.argv[1:4]
tag = os.path.basename(hour_dir.rstrip("/"))
h0 = int(pd.Timestamp(tag.replace("T", " ") + ":00", tz="UTC").value // 10**6)
G = list(csv.DictReader(open(mpath)))
MK = {bytes.fromhex(r["cid"][2:]): i for i, r in enumerate(G)}
AS = {}
for i, r in enumerate(G):
    AS[int(r["tok_yes"]).to_bytes(32, "big")] = 2 * i
    AS[int(r["tok_no"]).to_bytes(32, "big")] = 2 * i + 1

def lv(lst):
    return {float(x["price"]): float(x["size"]) for x in (lst or []) if float(x["size"]) > 0}

OPEN = {}
op = pq.read_table(glob.glob(f"{hour_dir}/*.opening_state.parquet")[0], columns=["market", "asset_id", "bids", "asks", "best_bid", "best_ask"])
op = op.filter(pc.is_in(op["asset_id"].cast(pa.binary()), value_set=pa.array(list(AS), type=pa.binary())))
for mk, a, bl, al, bb, bk in zip(op["market"].to_pylist(), op["asset_id"].to_pylist(), op["bids"].to_pylist(), op["asks"].to_pylist(), op["best_bid"].to_pylist(), op["best_ask"].to_pylist()):
    if mk in MK and a in AS:
        OPEN[AS[a]] = (lv(bl), lv(al), float(bb) if bb is not None else 0.0, float(bk) if bk is not None else 1.0)
del op
COLS = ["event_type", "timestamp", "market", "asset_id", "best_bid", "best_ask", "price", "size", "side", "recv_lag_ms", "row_ordinal", "winning_asset_id"]
files = sorted(f for f in glob.glob(f"{hour_dir}/{tag}.weather*.parquet") if "provenance" not in f)
R = {k: [] for k in ("ltp", "pc", "bba", "res", "book", "allrt")}
nrg = 0
for f in files:
    pf = pq.ParquetFile(f)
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
        for name, typ in (("ltp", "last_trade_price"), ("pc", "price_change")):
            sel = (et == typ) & (ac >= 0)
            if sel.any():
                R[name].append(np.stack([ts[sel], lag[sel], ac[sel], np.round(price[sel], 4), size[sel], (side[sel] == "BUY").astype(float), ro[sel]]))
        sel = (et == "best_bid_ask") & (ac >= 0)
        if sel.any():
            bb = pc.cast(t["best_bid"], pa.float64()).to_numpy(zero_copy_only=False); bk = pc.cast(t["best_ask"], pa.float64()).to_numpy(zero_copy_only=False)
            R["bba"].append(np.stack([ts[sel], lag[sel], ac[sel], np.nan_to_num(bb[sel], nan=0.0), np.nan_to_num(bk[sel], nan=1.0), ro[sel].astype(float)]))
        sel = (et == "market_resolved") & (mc >= 0)
        if sel.any():
            win = t["winning_asset_id"].to_pylist()
            for i in np.nonzero(sel)[0]:
                R["res"].append((int(ts[i]), int(lag[i]), int(mc[i]), AS.get(win[i], -1) if win[i] is not None else -1))
        sel = (et == "book") & (ac >= 0)
        if sel.any():
            bt2 = pf.read_row_group(g, columns=["bids", "asks"]).filter(pa.array(m)).filter(pa.array(sel))
            bl = bt2["bids"].to_pylist(); al = bt2["asks"].to_pylist()
            for j, i in enumerate(np.nonzero(sel)[0]):
                R["book"].append((int(ts[i]), int(lag[i]), int(ro[i]), int(ac[i]), lv(bl[j]), lv(al[j])))
out = {k: (np.concatenate(v, axis=1) if k in ("ltp", "pc", "bba", "allrt") and v else
           (np.zeros((7 if k in ("ltp", "pc") else (6 if k == "bba" else 2), 0)) if k in ("ltp", "pc", "bba", "allrt") else v)) for k, v in R.items()}
out["open"] = OPEN; out["tag"] = tag; out["files"] = [os.path.basename(f) for f in files]
tmp = out_path + ".tmp"
with open(tmp, "wb") as fh:
    pickle.dump(out, fh, protocol=4)
os.replace(tmp, out_path)
print(tag, "files", len(files), "row groups", nrg, {k: (len(v) if isinstance(v, list) else v.shape[1]) for k, v in out.items() if k in R}, "open", len(OPEN), flush=True)
