"""Audit: download raw archive files of one hour that hold the 12 sample markets (1 download in flight), count rows per
market and event type for those markets, compare with the author's extract; delete raw files after.
usage: python3 -I a1_rawcheck.py <YYYY-MM-DDTHH>"""
import json, os, sys, subprocess, time, shutil, collections
import pyarrow.parquet as pq, pyarrow as pa, pyarrow.compute as pc
TAG = sys.argv[1]; DAY, HH = TAG[:10], TAG[11:13]
A = "/home/user/polymarket-lab/data/rewards_yield_map/audit"
RAW = f"{A}/raw/{TAG}"; os.makedirs(RAW, exist_ok=True)
BASE = f"https://huggingface.co/datasets/chitoyuuri/polymarket-l2-v3-1-archive/resolve/main/v3.1/{DAY}/{HH}"
LIST = f"https://huggingface.co/api/datasets/chitoyuuri/polymarket-l2-v3-1-archive/tree/main/v3.1/{DAY}/{HH}?limit=1000"
S = json.load(open(f"{A}/sample12.json"))["selected"]
cids = sorted({r["cid"] for r in S}); CB = {bytes.fromhex(c[2:]): c for c in cids}
http = []
def get(url, dst):
    for a in range(3):
        r = subprocess.run(["curl", "-s", "-L", "-A", "research-probe/1.0", "--max-time", "900", "-w", "%{http_code}", "-o", dst, url], capture_output=True, text=True)
        c = r.stdout.strip(); http.append(c)
        if c == "200": return True
        if c == "403": sys.exit("403 final")
        if c == "429": time.sleep(95)
        else: time.sleep(10)
    return False
assert get(LIST, f"{RAW}/ls.json")
L = [x["path"].split("/")[-1] for x in json.load(open(f"{RAW}/ls.json")) if x.get("type") == "file"]
xi = [n for n in L if ".x_market_index." in n][0]
assert get(f"{BASE}/{xi}", f"{RAW}/xi.parquet")
t = pq.read_table(f"{RAW}/xi.parquet", columns=["market", "files"])
need = set()
for m, fl in zip(t["market"].to_pylist(), t["files"].to_pylist()):
    if m in CB: need |= set(fl or [])
need = sorted(n for n in need if n in L and "provenance" not in n)
cnt = collections.Counter(); asset = {}
for n in need:
    assert get(f"{BASE}/{n}", f"{RAW}/f.parquet")
    pf = pq.ParquetFile(f"{RAW}/f.parquet")
    for g in range(pf.num_row_groups):
        tb = pf.read_row_group(g, columns=["market", "event_type"])
        mk = tb["market"].to_pylist(); et = tb["event_type"].cast(pa.string()).to_pylist()
        for m, e in zip(mk, et):
            if m in CB: cnt[(CB[m], e)] += 1
    os.remove(f"{RAW}/f.parquet")
shutil.rmtree(RAW)
json.dump({"tag": TAG, "files": need, "http": http, "counts": {f"{k[0]}|{k[1]}": v for k, v in cnt.items()}}, open(f"{A}/rawcheck_{TAG}.json", "w"), indent=1)
print("done", TAG, len(need), dict(collections.Counter(http)))
