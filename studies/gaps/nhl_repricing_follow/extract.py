"""Extract the NHL match-winner rows of one archive hour (reading as audit/recompute.py does, lines 55-118).
usage: python3 -I extract.py <raw_hour_dir> <meta_parquet cid,slug,smt> <out_pkl>
All data files <tag>.*.parquet of the hour except opening_state/provenance are read as one file (split parts p1, p2).
Only the market column is read first; other columns only for row groups that hold family rows.
Output (pickle of plain pandas frames / dicts built by this script): bba, pc, res, book, open, rows.
"""
import sys, os, re, glob, pickle
import numpy as np
import pyarrow as pa, pyarrow.parquet as pq, pyarrow.compute as pc
import pandas as pd

hour_dir, meta_path, out_path = sys.argv[1:4]
tag = os.path.basename(hour_dir.rstrip("/"))
h0 = int(pd.Timestamp(tag.replace("T", " ") + ":00", tz="UTC").value // 10**6)
M = pd.read_parquet(meta_path, columns=["cid", "slug", "smt"]).drop_duplicates("cid")


def fam_of(slug, smt):
    s = slug if isinstance(slug, str) else ""
    smt = smt if isinstance(smt, str) else None
    if s.startswith("nhl-"):
        if smt == "moneyline" or ((smt is None) and not re.search(r"spread|total|handicap|o-u|pt5", s)):
            return "nhl_ml"
    return None


FAM = set()
for c, s, t in zip(M.cid, M.slug, M.smt):
    if isinstance(c, str) and fam_of(s, t):
        FAM.add(bytes.fromhex(c[2:]))

op = pq.read_table(glob.glob(f"{hour_dir}/*.opening_state.parquet")[0],
                   columns=["market", "asset_id", "bids", "asks", "best_bid", "best_ask"])
keep = np.array([m in FAM for m in op["market"].to_pylist()])
op = op.filter(pa.array(keep))
OPEN = {}
for mk, a, bl, al, bb, bk in zip(op["market"].to_pylist(), op["asset_id"].to_pylist(), op["bids"].to_pylist(),
                                 op["asks"].to_pylist(), op["best_bid"].to_pylist(), op["best_ask"].to_pylist()):
    OPEN[a] = ({float(x["price"]): float(x["size"]) for x in (bl or []) if float(x["size"]) > 0},
               {float(x["price"]): float(x["size"]) for x in (al or []) if float(x["size"]) > 0},
               float(bb) if bb is not None else 0.0, float(bk) if bk is not None else 1.0, mk)
del op

COLS = ["event_type", "timestamp", "market", "asset_id", "best_bid", "best_ask", "price", "size", "side",
        "recv_lag_ms", "row_ordinal", "winning_asset_id"]
files = sorted(glob.glob(f"{hour_dir}/{tag}.*.parquet"))
files = [f for f in files if "opening_state" not in f and "provenance" not in f]
recs = {"bba": [], "pc": [], "res": [], "book": []}
nrg = 0
for f in files:
    pf = pq.ParquetFile(f)
    for g in range(pf.num_row_groups):
        nrg += 1
        col = pf.read_row_group(g, columns=["market"])["market"]
        masks = []
        for ch in col.chunks:
            d = ch.dictionary.to_pylist()
            hit = np.array([x in FAM for x in d], dtype=bool)
            masks.append(hit[ch.indices.to_numpy(zero_copy_only=False)] if len(d) else np.zeros(len(ch), bool))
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
                           "win": t["winning_asset_id"].to_pylist()})
        recs["bba"].append(df[df.et == "best_bid_ask"][["ts", "lag", "m", "a", "bb", "bk", "ro"]])
        recs["pc"].append(df[df.et == "price_change"][["ts", "lag", "a", "p", "z", "side", "ro"]])
        recs["res"].append(df[df.et == "market_resolved"][["ts", "m", "win"]])
        if (et == "book").any():
            bt = t.filter(pa.array(et == "book"))
            bt2 = pf.read_row_group(g, columns=["bids", "asks"]).filter(pa.array(m)).filter(pa.array(et == "book"))
            recs["book"].append(pd.DataFrame({"ts": bt["timestamp"].cast(pa.int64()).to_numpy() - h0,
                                              "lag": bt["recv_lag_ms"].to_numpy(), "ro": bt["row_ordinal"].to_numpy(),
                                              "a": bt["asset_id"].cast(pa.binary()).to_pylist(),
                                              "bids": [{float(x["price"]): float(x["size"]) for x in (bl or []) if float(x["size"]) > 0}
                                                       for bl in bt2["bids"].to_pylist()],
                                              "asks": [{float(x["price"]): float(x["size"]) for x in (al or []) if float(x["size"]) > 0}
                                                       for al in bt2["asks"].to_pylist()]}))
R = {k: (pd.concat(v, ignore_index=True) if v else pd.DataFrame()) for k, v in recs.items()}
R["open"] = OPEN
R["tag"] = tag
R["files"] = [os.path.basename(f) for f in files]
R["rows"] = {k: int(len(R[k])) for k in ("bba", "pc", "res", "book")}
tmp = out_path + ".tmp"
with open(tmp, "wb") as fh:
    pickle.dump(R, fh, protocol=4)
os.replace(tmp, out_path)
print(tag, "files", len(files), "row groups", nrg, R["rows"], "open assets", len(OPEN), flush=True)
