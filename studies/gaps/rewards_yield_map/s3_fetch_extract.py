"""Step 4/6: one archive hour -> compact per-shard extracts of the candidate markets; raw files deleted.
usage: python3 -I s3_fetch_extract.py <YYYY-MM-DDTHH> [nshards=3]
1) folder listing (HF tree API), 2) x_market_index of the hour -> which data files hold candidate markets,
3) download only those files (+ opening_state for the first hour 2026-11-26T00), one file at a time, UA research-probe/1.0,
   429 -> pause >= 90 s and write data/rewards_yield_map/SLOW (driver drops to one hour in flight), 403 final,
4) extract rows of candidate markets (market column read first), 5) delete the raw hour directory.
Outputs data/rewards_yield_map/ext/<tag>.ev.s<j>.parquet, <tag>.bk.s<j>.parquet, <tag>.done.json (+ opening.parquet)."""
import json, os, sys, time, shutil, subprocess, glob
import numpy as np, pyarrow as pa, pyarrow.parquet as pq, pyarrow.compute as pc

ROOT = "/home/user/polymarket-lab/data/rewards_yield_map"
TAG = sys.argv[1]; NSH = int(sys.argv[2]) if len(sys.argv) > 2 else 3
DAY, HH = TAG[:10], TAG[11:13]
RAW = f"{ROOT}/raw/{TAG}"; EXT = f"{ROOT}/ext"
os.makedirs(RAW, exist_ok=True); os.makedirs(EXT, exist_ok=True)
UA = "research-probe/1.0"
BASE = f"https://huggingface.co/datasets/chitoyuuri/polymarket-l2-v3-1-archive/resolve/main/v3.1/{DAY}/{HH}"
LIST = f"https://huggingface.co/api/datasets/chitoyuuri/polymarket-l2-v3-1-archive/tree/main/v3.1/{DAY}/{HH}?limit=1000"

cands = json.load(open(f"{ROOT}/candidates.json"))
CIDS = sorted(cands)
CIDX = {bytes.fromhex(c[2:]): i for i, c in enumerate(CIDS)}
ISNO = {}
for c in CIDS:
    tk = cands[c]["tokens"]
    for j, t in enumerate(tk):
        ISNO[int(t).to_bytes(32, "big")] = (j == 1)
log = {"tag": TAG, "files": [], "bytes": 0, "http": [], "t0": time.time()}


def curl(url, dst):
    for a in range(4):
        r = subprocess.run(["curl", "-s", "-L", "-A", UA, "--max-time", "900", "-w", "%{http_code}", "-o", dst + ".part", url],
                           capture_output=True, text=True)
        code = r.stdout.strip()
        if code == "200" and os.path.getsize(dst + ".part") > 0:
            os.replace(dst + ".part", dst); return 200
        if os.path.exists(dst + ".part"):
            os.remove(dst + ".part")
        log["http"].append(code)
        if code == "404":
            return 404
        if code == "403":
            print("403 final", url, file=sys.stderr); sys.exit(3)
        if code == "429":
            open(f"{ROOT}/SLOW", "w").write(TAG); time.sleep(95)
        else:
            time.sleep(10)
    return int(code or 0)


# 1) listing
lst_path = f"{ROOT}/ls/{TAG}.json"
os.makedirs(f"{ROOT}/ls", exist_ok=True)
if not os.path.exists(lst_path):
    if curl(LIST, lst_path) != 200:
        print("listing failed", file=sys.stderr); sys.exit(4)
listing = {x["path"].split("/")[-1]: x.get("size", 0) for x in json.load(open(lst_path)) if x.get("type") == "file"}
xi = [n for n in listing if ".x_market_index." in n]
if not xi:
    print("no x_market_index", file=sys.stderr); sys.exit(5)
xp = f"{RAW}/{xi[0]}"
if curl(f"{BASE}/{xi[0]}", xp) != 200:
    sys.exit(6)
t = pq.read_table(xp, columns=["market", "files"])
need = set(); seen_m = 0
for m, fl in zip(t["market"].to_pylist(), t["files"].to_pylist()):
    if m in CIDX:
        seen_m += 1
        for f in fl or []:
            need.add(f)
os.remove(xp)
need = sorted(n for n in need if n in listing and "provenance" not in n)
want = list(need)
if TAG == "2026-11-26T00":
    want.append(f"{TAG}.opening_state.parquet")
log["index_markets"] = seen_m; log["need"] = need
for n in want:
    if curl(f"{BASE}/{n}", f"{RAW}/{n}") != 200:
        print("download failed", n, file=sys.stderr); sys.exit(7)
    log["files"].append(n); log["bytes"] += listing.get(n, 0)
log["t_dl"] = round(time.time() - log["t0"], 1)

# 2) extract
EVS = pa.schema([("et", pa.int8()), ("ts", pa.int64()), ("rts", pa.int64()), ("ci", pa.int32()), ("isno", pa.bool_()),
                 ("price", pa.float64()), ("size", pa.float64()), ("buy", pa.bool_()), ("best_bid", pa.float64()),
                 ("best_ask", pa.float64()), ("new_tick", pa.float64()), ("ro", pa.int64())])
BKS = pa.schema([("ts", pa.int64()), ("rts", pa.int64()), ("ci", pa.int32()), ("isno", pa.bool_()), ("ro", pa.int64()),
                 ("bid_px", pa.list_(pa.float64())), ("bid_sz", pa.list_(pa.float64())),
                 ("ask_px", pa.list_(pa.float64())), ("ask_sz", pa.list_(pa.float64()))])
ETM = {"price_change": 0, "last_trade_price": 1, "tick_size_change": 2, "best_bid_ask": 3}
COLS = ["event_type", "timestamp", "market", "asset_id", "best_bid", "best_ask", "price", "size", "side", "new_tick_size",
        "recv_lag_ms", "row_ordinal"]


def f64(col):
    return pc.cast(col, pa.float64()).to_numpy(zero_copy_only=False)


def mapcol(col, D, default):
    """dictionary-aware map of a binary column through dict D."""
    outs = []
    for ch in col.chunks:
        if pa.types.is_dictionary(ch.type):
            d = ch.dictionary.to_pylist()
            look = np.array([D.get(x, default) for x in d]) if len(d) else np.array([default])
            idx = ch.indices.to_numpy(zero_copy_only=False)
            outs.append(look[idx] if len(d) else np.full(len(ch), default))
        else:
            outs.append(np.array([D.get(x, default) for x in ch.to_pylist()]))
    return np.concatenate(outs) if outs else np.zeros(0)


def lists(col):
    px, sz = [], []
    for lv in col.to_pylist():
        lv = lv or []
        px.append([float(x["price"]) for x in lv]); sz.append([float(x["size"]) for x in lv])
    return px, sz


ev_parts, bk_parts = [], []
unk_asset = 0
for n in need:
    pf = pq.ParquetFile(f"{RAW}/{n}")
    for g in range(pf.num_row_groups):
        ci = mapcol(pf.read_row_group(g, columns=["market"])["market"], CIDX, -1).astype(np.int32)
        m = ci >= 0
        if not m.any():
            continue
        tb = pf.read_row_group(g, columns=COLS).filter(pa.array(m))
        ci = ci[m]
        et = tb["event_type"].cast(pa.string()).to_numpy(zero_copy_only=False)
        isno_i = mapcol(tb["asset_id"], {k: int(v) for k, v in ISNO.items()}, -1)
        unk_asset += int((isno_i < 0).sum())
        ts = tb["timestamp"].cast(pa.int64()).to_numpy()
        lag = tb["recv_lag_ms"].fill_null(0).to_numpy(zero_copy_only=False).astype(np.int64)
        ro = tb["row_ordinal"].to_numpy(zero_copy_only=False).astype(np.int64)
        etc = np.array([ETM.get(x, -1) for x in et], np.int8)
        sel = (etc >= 0) & (isno_i >= 0)
        side = tb["side"].cast(pa.string()).to_numpy(zero_copy_only=False)
        if sel.any():
            ev_parts.append(pa.table({"et": etc[sel], "ts": ts[sel], "rts": ts[sel] + lag[sel], "ci": ci[sel], "isno": isno_i[sel] == 1,
                                      "price": f64(tb["price"])[sel], "size": f64(tb["size"])[sel], "buy": (side == "BUY")[sel],
                                      "best_bid": f64(tb["best_bid"])[sel], "best_ask": f64(tb["best_ask"])[sel],
                                      "new_tick": f64(tb["new_tick_size"])[sel], "ro": ro[sel]}, schema=EVS))
        bsel = (et == "book") & (isno_i >= 0)
        if bsel.any():
            bt = pf.read_row_group(g, columns=["bids", "asks"]).filter(pa.array(m)).filter(pa.array(bsel))
            bp, bz = lists(bt["bids"]); ap, az = lists(bt["asks"])
            bk_parts.append(pa.table({"ts": ts[bsel], "rts": ts[bsel] + lag[bsel], "ci": ci[bsel], "isno": isno_i[bsel] == 1, "ro": ro[bsel],
                                      "bid_px": bp, "bid_sz": bz, "ask_px": ap, "ask_sz": az}, schema=BKS))
EV = pa.concat_tables(ev_parts) if ev_parts else EVS.empty_table()
BK = pa.concat_tables(bk_parts) if bk_parts else BKS.empty_table()
evci = EV["ci"].to_numpy(); bkci = BK["ci"].to_numpy()
for j in range(NSH):
    pq.write_table(EV.filter(pa.array(evci % NSH == j)), f"{EXT}/{TAG}.ev.s{j}.parquet", compression="zstd")
    pq.write_table(BK.filter(pa.array(bkci % NSH == j)), f"{EXT}/{TAG}.bk.s{j}.parquet", compression="zstd")
log.update(ev_rows=EV.num_rows, bk_rows=BK.num_rows, unknown_asset_rows=unk_asset,
           markets_with_rows=int(len(np.unique(np.concatenate([evci, bkci])))) if (len(evci) + len(bkci)) else 0)

# opening state (first hour only)
op_f = f"{RAW}/{TAG}.opening_state.parquet"
if os.path.exists(op_f):
    op = pq.read_table(op_f, columns=["market", "asset_id", "bids", "asks", "book_as_of", "tick_size", "best_bid", "best_ask", "resolved"])
    oci = mapcol(op["market"], CIDX, -1).astype(np.int32)
    op = op.filter(pa.array(oci >= 0)); oci = oci[oci >= 0]
    isno_o = mapcol(op["asset_id"], {k: int(v) for k, v in ISNO.items()}, -1)
    bp, bz = lists(op["bids"]); ap, az = lists(op["asks"])
    OPS = pa.schema([("ci", pa.int32()), ("isno", pa.int8()), ("asof", pa.int64()), ("tick", pa.float64()), ("best_bid", pa.float64()),
                     ("best_ask", pa.float64()), ("resolved", pa.bool_()), ("bid_px", pa.list_(pa.float64())), ("bid_sz", pa.list_(pa.float64())),
                     ("ask_px", pa.list_(pa.float64())), ("ask_sz", pa.list_(pa.float64()))])
    asof = pc.cast(pc.cast(op["book_as_of"], pa.timestamp("ms", tz="UTC")), pa.int64()).fill_null(0).to_numpy(zero_copy_only=False)
    pq.write_table(pa.table({"ci": oci, "isno": isno_o.astype(np.int8), "asof": asof, "tick": f64(op["tick_size"]), "best_bid": f64(op["best_bid"]),
                             "best_ask": f64(op["best_ask"]), "resolved": op["resolved"].fill_null(False), "bid_px": bp, "bid_sz": bz,
                             "ask_px": ap, "ask_sz": az}, schema=OPS), f"{EXT}/opening.parquet")
    log["opening_rows"] = len(oci)
shutil.rmtree(RAW)
log["t_total"] = round(time.time() - log["t0"], 1)
json.dump(log, open(f"{EXT}/{TAG}.done.json", "w"))
print(json.dumps({k: log[k] for k in ("tag", "bytes", "t_dl", "t_total", "ev_rows", "bk_rows", "index_markets", "unknown_asset_rows")}), flush=True)
