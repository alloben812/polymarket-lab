"""Download one archive hour (ai file + opening_state), extract the rows of Ladder C markets, delete the raw files.
usage: python3 -I fetch_extract_hour.py <HH> [C|O]   (day fixed: 2026-11-19; C = closing cap higher-strikes ladder, default; O = opening price ladder)"""
import json, os, subprocess, sys, time, pickle
import numpy as np
import pyarrow as pa, pyarrow.parquet as pq, pyarrow.compute as pc
HH = sys.argv[1]; DAY = "2026-11-19"; TAG = f"{DAY}T{HH}"
ROOT = __import__("os").path.abspath(__import__("os").path.join(__import__("os").path.dirname(__file__), "../../../../.."))
D = f"{ROOT}/data/r05_ipo_day"; RAW = f"{D}/raw/{TAG}"; os.makedirs(RAW, exist_ok=True)
BASE = f"https://huggingface.co/datasets/chitoyuuri/polymarket-l2-v3-1-archive/resolve/main/v3.1/{DAY}/{HH}"
UA = "research-probe/1.0"
L = json.load(open(f"{D}/ladders.json"))
LAD = sys.argv[2] if len(sys.argv) > 2 else "C"
EV = {"C": "anthropic-ipo-closing-market-cap-higher-strikes", "O": "anthropic-opening-share-price-on-ipo-day"}[LAD]
CIDS = {c for c, v in L.items() if v["event"] == EV}
FAM = {bytes.fromhex(c[2:]) for c in CIDS}
for name in (f"{TAG}.ai.parquet", f"{TAG}.opening_state.parquet"):
    dest = f"{RAW}/{name}"
    for a in range(3):
        r = subprocess.run(["curl", "-s", "-L", "-A", UA, "--max-time", "900", "-w", "%{http_code}", "-o", dest + ".part", f"{BASE}/{name}"], capture_output=True, text=True)
        if r.stdout == "200" and os.path.getsize(dest + ".part") > 0:
            os.replace(dest + ".part", dest); break
        print("get", name, r.stdout, "attempt", a, flush=True)
        if os.path.exists(dest + ".part"): os.remove(dest + ".part")
        if r.stdout == "403": sys.exit(3)
        time.sleep(90 if r.stdout == "429" else 10)
    else:
        sys.exit(4)
    time.sleep(2.5)
h0 = int(__import__("datetime").datetime(2026, 11, 19, int(HH), tzinfo=__import__("datetime").timezone.utc).timestamp() * 1000)
op = pq.read_table(f"{RAW}/{TAG}.opening_state.parquet", columns=["market", "asset_id", "bids", "asks", "best_bid", "best_ask"])
keep = pa.array([m in FAM for m in op["market"].to_pylist()]); op = op.filter(keep)
OPEN = {}
for mk, a, bl, al in zip(op["market"].to_pylist(), op["asset_id"].to_pylist(), op["bids"].to_pylist(), op["asks"].to_pylist()):
    OPEN[a.hex()] = dict(market="0x" + mk.hex(), bids={float(x["price"]): float(x["size"]) for x in (bl or []) if float(x["size"]) > 0},
                         asks={float(x["price"]): float(x["size"]) for x in (al or []) if float(x["size"]) > 0})
f = f"{RAW}/{TAG}.ai.parquet"; pf = pq.ParquetFile(f)
print("schema", pf.schema_arrow.names, "row groups", pf.num_row_groups, flush=True)
COLS = ["event_type", "timestamp", "market", "asset_id", "best_bid", "best_ask", "price", "size", "side", "recv_lag_ms", "row_ordinal", "winning_asset_id"]
rows = []; books = []; total = 0
for g in range(pf.num_row_groups):
    t = pf.read_row_group(g, columns=COLS + ["bids", "asks"]); total += t.num_rows
    mk = t["market"].to_pylist(); m = np.array([x in FAM for x in mk])
    if not m.any(): continue
    t = t.filter(pa.array(m))
    et = t["event_type"].cast(pa.string()).to_pylist()
    ts = t["timestamp"].cast(pa.int64()).to_pylist(); mk = t["market"].to_pylist(); a = t["asset_id"].to_pylist()
    bb = t["best_bid"].to_pylist(); bk = t["best_ask"].to_pylist(); p = t["price"].to_pylist(); z = t["size"].to_pylist(); sd = t["side"].to_pylist()
    lag = t["recv_lag_ms"].to_pylist(); ro = t["row_ordinal"].to_pylist(); bl = t["bids"].to_pylist(); al = t["asks"].to_pylist(); wn = t["winning_asset_id"].to_pylist()
    for i in range(len(et)):
        rec = dict(et=et[i], ts=ts[i], ts_rel=ts[i] - h0, market="0x" + mk[i].hex(), a=a[i].hex() if a[i] else None, bb=bb[i], bk=bk[i], p=p[i], z=z[i],
                   side=sd[i], lag=lag[i], ro=ro[i], win=wn[i].hex() if wn[i] else None)
        if et[i] == "book":
            rec["bids"] = {float(x["price"]): float(x["size"]) for x in (bl[i] or []) if float(x["size"]) > 0}
            rec["asks"] = {float(x["price"]): float(x["size"]) for x in (al[i] or []) if float(x["size"]) > 0}
        rows.append(rec)
pickle.dump(dict(tag=TAG, h0=h0, open=OPEN, rows=rows, total_rows_in_file=total), open(f"{D}/ladder{LAD}_{TAG}.pkl", "wb"))
print(TAG, "total rows", total, "extracted", len(rows), "open assets", len(OPEN), flush=True)
for fn in os.listdir(RAW): os.remove(f"{RAW}/{fn}")
os.rmdir(RAW)
print("raw deleted", flush=True)
