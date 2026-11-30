"""Coordinator's acceptance check for lead 1: for EVERY filled ticket, how alive was the recorded market around the fill.
For each ticket: archive trade rows within 10 s of the fill, rows of any type in the 60 s and 300 s before the fill,
and the age of the last book-type row at the fill (receive clock). One archive download at a time.
usage: python3 -I liveness.py <tickets.csv> <markets.jsonl> <raw_root> <out.jsonl>
"""
import sys, os, json, glob, subprocess, shutil, time, urllib.request
import numpy as np, pandas as pd, pyarrow as pa, pyarrow.parquet as pq, pyarrow.compute as pc

TK, MKP, RAW, OUT = sys.argv[1:5]
UA = "research-probe/1.0"
API = "https://huggingface.co/api/datasets/chitoyuuri/polymarket-l2-v3-1-archive/tree/main/v3.1/%s/%s?limit=1000"
BASE = "https://huggingface.co/datasets/chitoyuuri/polymarket-l2-v3-1-archive/resolve/main/v3.1/%s/%s/%s"

T = pd.read_csv(TK)
F = T[(T.variant == "main") & (T.status == "filled")].copy()
MK = {}
for l in open(MKP):
    try: r = json.loads(l)
    except ValueError: continue
    MK[r["slug_asked"]] = r
done = set()
if os.path.exists(OUT):
    for l in open(OUT):
        try: done.add(json.loads(l)["cid"])
        except Exception: pass

def http(url, dst=None, tmo=900):
    """returns http code; one request, neutral UA; file via curl so that large bodies go to disk"""
    cmd = ["curl", "-s", "-L", "-A", UA, "--max-time", str(tmo), "-w", "%{http_code}", "-o", dst or "/dev/null", url]
    return subprocess.run(cmd, capture_output=True, text=True).stdout.strip()

def get(url, dst):
    for a in range(3):
        code = http(url, dst + ".part")
        if code == "200" and os.path.getsize(dst + ".part") > 0:
            os.replace(dst + ".part", dst); return True
        print("http", code, url.split("/")[-1], "attempt", a + 1, flush=True)
        if os.path.exists(dst + ".part"): os.remove(dst + ".part")
        if code == "403": return False          # a refusal is final
        time.sleep(90 if code == "429" else 10)  # 429 = back off and continue
    return False

tags = sorted(set(F.tag))
print("filled tickets", len(F), "hours", len(tags), "already done", len(done), flush=True)
for n, tag in enumerate(tags, 1):
    sub = F[F.tag == tag]
    if all(c in done for c in sub.cid): continue
    day, hh = tag[:10], tag[11:13]
    d = os.path.join(RAW, tag); os.makedirs(d, exist_ok=True)
    lst = os.path.join(d, "list.json")
    if not get(API % (day, hh), lst):
        print("SKIP", tag, "no listing", flush=True); shutil.rmtree(d, ignore_errors=True); continue
    names = [x["path"].split("/")[-1] for x in json.load(open(lst)) if isinstance(x, dict) and "path" in x]
    names = [x for x in names if x.startswith(tag + ".crypto.") and x.endswith(".parquet") and "provenance" not in x
             or x == tag + ".crypto.parquet"]
    ok = True
    for nm in names:
        ok = get(BASE % (day, hh, nm), os.path.join(d, nm)) and ok
        time.sleep(1.0)
    if not ok or not names:
        print("SKIP", tag, "download failed", flush=True); shutil.rmtree(d, ignore_errors=True); continue
    h0 = int(pd.Timestamp(tag.replace("T", " ") + ":00", tz="UTC").value // 10**6)
    fam = [bytes.fromhex(c[2:]) for c in sub.cid]
    vs = pa.array(fam, pa.binary())
    parts = []
    for f in sorted(glob.glob(os.path.join(d, tag + ".crypto*.parquet"))):
        pf = pq.ParquetFile(f)
        for g in range(pf.num_row_groups):
            t = pf.read_row_group(g, columns=["event_type", "timestamp", "market", "recv_lag_ms"])
            mk = t["market"].cast(pa.binary())
            m = pc.is_in(mk, value_set=vs)
            if pc.sum(m).as_py() in (0, None): continue
            u = t.filter(m)
            parts.append(pd.DataFrame({"et": u["event_type"].cast(pa.string()).to_numpy(zero_copy_only=False),
                                       "rt": u["timestamp"].cast(pa.int64()).to_numpy() - h0 + pc.cast(u["recv_lag_ms"], pa.float64()).fill_null(0).to_numpy(zero_copy_only=False),
                                       "m": u["market"].cast(pa.binary()).to_pylist()}))
    R = pd.concat(parts, ignore_index=True) if parts else pd.DataFrame(columns=["et", "rt", "m"])
    with open(OUT, "a") as fo:
        for _, r in sub.iterrows():
            x = R[R.m == bytes.fromhex(r.cid[2:])]
            tf = int(r.t_d_ms) + 1000
            tr = x[x.et == "last_trade_price"]
            bk = x[x.et.isin(["book", "price_change", "best_bid_ask"]) & (x.rt <= tf)]
            row = {"tag": tag, "cid": r.cid, "slug": r.slug, "day": r.day, "avg": float(r.avg), "limit": float(r.limit), "won": float(r.won),
                   "result": float(r.result), "t_fill_ms": tf, "sec_to_end": int(r.sec_to_end),
                   "trades_pm10s": int(((tr.rt >= tf - 10000) & (tr.rt <= tf + 10000)).sum()),
                   "trades_last60s": int(((tr.rt >= tf - 60000) & (tr.rt <= tf)).sum()),
                   "rows_last60s": int(((x.rt >= tf - 60000) & (x.rt <= tf)).sum()),
                   "rows_last300s": int(((x.rt >= tf - 300000) & (x.rt <= tf)).sum()),
                   "book_age_s": (None if bk.empty else round(float(tf - bk.rt.max()) / 1000, 3)),
                   "rows_market_in_hour": int(len(x)), "types": {k: int(v) for k, v in x.et.value_counts().items()}}
            fo.write(json.dumps(row) + "\n")
    shutil.rmtree(d, ignore_errors=True)
    print(n, "/", len(tags), tag, "tickets", len(sub), "rows", len(R), flush=True)
print("DONE", flush=True)
