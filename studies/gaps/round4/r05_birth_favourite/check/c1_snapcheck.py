"""R4-05 independent check of the snapshots (look-ahead and replay): for a hash-chosen sample of triggers whose market was born in the same archive hour as the
trigger, the raw hour file is read again (one hour, deleted afterwards), the canonical token's book is replayed by a plain loop (no heap, no batching), and the book at
trigger + 5 s / 60 s / 300 s is compared level by level with the stored snapshot.
usage: python3 -I c1_snapcheck.py <hour tag> <n markets>"""
import os as _os
_REPO = _os.path.abspath(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), *([".."] * 5)))
import hashlib, json, os, re, subprocess, sys
import numpy as np, pyarrow as pa, pyarrow.parquet as pq, pyarrow.compute as pc
D = (_REPO + "/data/round4_r05_birth_favourite")
tag, nmax = sys.argv[1], int(sys.argv[2])
DS = "https://huggingface.co/datasets/chitoyuuri/polymarket-l2-v3-1-archive/resolve/main/v3.1"
API = "https://huggingface.co/api/datasets/chitoyuuri/polymarket-l2-v3-1-archive/tree/main/v3.1"
UA = "research-probe/1.0"
import datetime as dt
day, hh = tag[:10], tag[11:13]
H = 3600000
HEND = int(dt.datetime.strptime(tag, "%Y-%m-%dT%H").replace(tzinfo=dt.timezone.utc).timestamp() * 1000) + H
tg = pq.read_table(f"{D}/hours/{tag}.trig.parquet").to_pandas()
fs = pq.read_table(f"{D}/hours/{tag}.fs.parquet").to_pandas().set_index("cid")["t_first"]
sn = pa.concat_tables([pq.read_table(f"{D}/hours/{h}.snap.parquet") for h in sorted(f[:13] for f in os.listdir(f"{D}/hours") if f.endswith(".snap.parquet"))], promote_options="permissive").to_pandas()
tg = tg[tg["kind"] == "F"]
tg = tg[tg["cid"].isin(fs.index)]                     # market first seen in this very hour
tg["h"] = [hashlib.sha256(("r405check" + c).encode()).hexdigest() for c in tg["cid"]]
tg = tg.sort_values("h").head(nmax)
print("sample triggers", len(tg))
os.makedirs(f"{D}/raw_check", exist_ok=True)
subprocess.run(["curl", "-s", "-L", "--fail", "-A", UA, "-o", f"{D}/raw_check/tree.json", f"{API}/{day}/{hh}?limit=1000"], check=True)
names = [x["path"].split("/")[-1] for x in json.load(open(f"{D}/raw_check/tree.json"))]
cids = set(tg["cid"])
# the category file of each market comes from the candidate table
cands = pq.read_table(f"{D}/cands.parquet", columns=["cid", "cat"]).to_pandas().set_index("cid")["cat"]
cats = sorted({cands[c] for c in cids})
print("categories", cats)
ok = bad = 0; tot = 0
for cat in cats:
    fns = [n for n in names if n.startswith(f"{tag}.{cat}.") or n == f"{tag}.{cat}.parquet"]
    fns = [n for n in fns if re.fullmatch(re.escape(f"{tag}.{cat}") + r"(\.p\d+)?\.parquet", n)]
    paths = []
    for fn in fns:
        p = f"{D}/raw_check/{fn}"
        subprocess.run(["curl", "-s", "-L", "--fail", "-A", UA, "-o", p, f"{DS}/{day}/{hh}/{fn}"], check=True); paths.append(p)
    want = {c for c in cids if cands[c] == cat}
    wb = {bytes.fromhex(c[2:]) for c in want}
    rows = []
    for p in paths:
        pf = pq.ParquetFile(p)
        for g in range(pf.num_row_groups):
            t = pf.read_row_group(g, columns=["event_type", "timestamp", "recv_lag_ms", "market", "asset_id", "price", "size", "side", "row_ordinal", "bids", "asks"])
            t = t.set_column(t.schema.get_field_index("timestamp"), "timestamp", t["timestamp"].cast(pa.int64()))
            mk = t["market"]
            m = np.array([x in wb for x in (mk.to_pylist())], dtype=bool)
            if m.any():
                rows.append(t.filter(pa.array(m)).to_pylist())
    for p in paths: os.remove(p)
    ev = [r for rr in rows for r in rr]
    for c in want:
        cb = bytes.fromhex(c[2:])
        can = sn[(sn["cid"] == c)]["canon"].iloc[0]
        evs = []
        for r in ev:
            if r["market"] != cb or r["asset_id"] is None or r["asset_id"].hex() != can: continue
            if r["event_type"] not in ("book", "price_change"): continue
            evs.append((r["timestamp"] + r["recv_lag_ms"], 0 if r["event_type"] == "book" else 1, r["row_ordinal"], r))
        evs.sort(key=lambda x: x[:3])
        for _, row in sn[(sn["cid"] == c) & (sn["phase"] == 0)].iterrows():
            due = row["due"]
            if due >= HEND: continue          # events after the hour end are not in this file
            bids, asks = {}, {}
            for t_, k_, _, r in evs:
                if t_ > due: break
                if k_ == 0:
                    bids.clear(); asks.clear()
                    for x in (r["bids"] or []):
                        if x["size"] is not None and float(x["size"]) > 0: bids[round(float(x["price"]), 4)] = float(x["size"])
                    for x in (r["asks"] or []):
                        if x["size"] is not None and float(x["size"]) > 0: asks[round(float(x["price"]), 4)] = float(x["size"])
                else:
                    d = bids if r["side"] == "BUY" else asks
                    p_ = round(float(r["price"]), 4); s_ = float(r["size"])
                    if s_ > 0: d[p_] = s_
                    else: d.pop(p_, None)
            sb = {round(p, 4): s for p, s in zip(row["bid_p"], row["bid_s"])}; sa = {round(p, 4): s for p, s in zip(row["ask_p"], row["ask_s"])}
            same = (sb.keys() == bids.keys() and sa.keys() == asks.keys() and all(abs(sb[k] - bids[k]) < 1e-6 for k in sb) and all(abs(sa[k] - asks[k]) < 1e-6 for k in sa))
            tot += 1; ok += same; bad += (not same)
            if not same: print("MISMATCH", c[:12], row["delay_ms"], len(sb), len(bids), len(sa), len(asks))
print(json.dumps({"hour": tag, "markets": len(tg), "snapshots_compared": tot, "identical": ok, "different": bad}))
try:
    for f in os.listdir(f"{D}/raw_check"): os.remove(f"{D}/raw_check/{f}")
    os.rmdir(f"{D}/raw_check")
except Exception: pass
