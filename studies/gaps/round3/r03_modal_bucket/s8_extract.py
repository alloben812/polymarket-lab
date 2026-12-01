"""Step 8a: book audit extraction. Usage: s8_extract.py <first_n_hours> [categories comma list or 'scan']
For each audit hour tag (out/audit_hours.csv, first_40 == 1, in sha1 order): list the hour on Hugging Face, download opening_state and the named
category files (one file at a time, 2 s between requests), keep only the rows of the markets of the report ladders whose T falls in that
hour (all markets of those ladders), write data/r03_modal_bucket/audit/<tag>.pkl, delete the raw hour. Receive time = timestamp + recv_lag_ms.
The first hour is scanned over the small candidate categories to name the categories that hold these markets (written to audit/categories.json
and into NOTES_IMPL.md)."""
import csv, glob, json, os, pickle, shutil, sys, time, datetime as dt
from pathlib import Path
import numpy as np
import pyarrow as pa, pyarrow.parquet as pq, pyarrow.compute as pc
import pandas as pd
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from net import request, download, DATA

BASE = "https://huggingface.co/datasets/chitoyuuri/polymarket-l2-v3-1-archive"
AUD = DATA / "audit"; RAW = DATA / "audit_raw"
AUD.mkdir(exist_ok=True); RAW.mkdir(exist_ok=True)
SCAN = ["economy", "pop-culture", "politics", "tech", "business", "world", "geopolitics", "science", "uncategorised", "earnings", "ai", "finance", "elections"]
H = 6


def lv(lst):
    return {float(x["price"]): float(x["size"]) for x in (lst or []) if float(x["size"]) > 0}


def hour_cids(tag):
    lad = {r["event"]: r for r in csv.DictReader(open(HERE / "ladders.csv")) if r["status"] == "ladder" and r["period"] == "report" and r["family"] in ("economics", "counters")}
    mk = {}
    for m in csv.DictReader(open(HERE / "markets.csv")):
        mk.setdefault(m["event"], []).append(m)
    out = {}
    for e, r in lad.items():
        T = int(r["P"]) - H * 3600
        if dt.datetime.fromtimestamp(T, dt.timezone.utc).strftime("%Y-%m-%dT%H") == tag:
            for m in mk[e]:
                out[m["cid"]] = m["yes_token"]
    return out


def extract(hdir, tag, cids, cats):
    h0 = int(pd.Timestamp(tag.replace("T", " ") + ":00", tz="UTC").value // 10**6)
    FAM = set(bytes.fromhex(c[2:]) for c in cids)
    res = {"tag": tag, "open": {}, "rows": [], "found_cat": {}}
    f = glob.glob(f"{hdir}/*.opening_state.parquet")
    if f:
        op = pq.read_table(f[0], columns=["market", "asset_id", "bids", "asks", "best_bid", "best_ask", "book_as_of"])
        keep = np.array([m in FAM for m in op["market"].to_pylist()])
        op = op.filter(pa.array(keep))
        for mk, a, bl, al, bb, ba, asof in zip(*[op[c].to_pylist() for c in ["market", "asset_id", "bids", "asks", "best_bid", "best_ask", "book_as_of"]]):
            res["open"][a] = {"market": mk.hex() if isinstance(mk, bytes) else mk, "bb": None if bb is None else float(bb), "ba": None if ba is None else float(ba),
                              "bids": lv(bl), "asks": lv(al), "asof": str(asof)}
    COLS = ["event_type", "timestamp", "market", "asset_id", "best_bid", "best_ask", "price", "size", "side", "recv_lag_ms"]
    for cat in cats:
        for fn in sorted(glob.glob(f"{hdir}/{tag}.{cat}.parquet")):
            pf = pq.ParquetFile(fn)
            n = 0
            for g in range(pf.num_row_groups):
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
                df = pd.DataFrame({"et": t["event_type"].cast(pa.string()).to_numpy(zero_copy_only=False),
                                   "rts": t["timestamp"].cast(pa.int64()).to_numpy() + t["recv_lag_ms"].to_numpy(),
                                   "m": [x.hex() if isinstance(x, bytes) else x for x in t["market"].cast(pa.binary()).to_pylist()],
                                   "a": [x if isinstance(x, str) else (x.hex() if isinstance(x, bytes) else str(x)) for x in t["asset_id"].to_pylist()],
                                   "bb": pc.cast(t["best_bid"], pa.float64()).to_numpy(zero_copy_only=False),
                                   "ba": pc.cast(t["best_ask"], pa.float64()).to_numpy(zero_copy_only=False),
                                   "p": pc.cast(t["price"], pa.float64()).to_numpy(zero_copy_only=False),
                                   "z": pc.cast(t["size"], pa.float64()).to_numpy(zero_copy_only=False),
                                   "side": t["side"].to_numpy(zero_copy_only=False)})
                res["rows"].append(df)
                n += len(df)
            res["found_cat"][cat] = n
    res["rows"] = pd.concat(res["rows"], ignore_index=True) if res["rows"] else pd.DataFrame()
    return res


def main():
    nh = int(sys.argv[1])
    cats = None if len(sys.argv) < 3 or sys.argv[2] == "scan" else sys.argv[2].split(",")
    tags = [r["hour_tag"] for r in csv.DictReader(open(HERE / "out" / "audit_hours.csv")) if r["first_40"] == "1"][:nh]
    cj = AUD / "categories.json"
    if cats is None and cj.exists() and "rescan" not in sys.argv:
        cats = json.load(open(cj))
    for tag in tags:
        out = AUD / f"{tag}.pkl"
        if out.exists():
            continue
        cids = hour_cids(tag)
        day, hh = tag[:10], tag[11:13]
        hdir = RAW / tag
        hdir.mkdir(exist_ok=True)
        t0 = time.time()
        lst = request(f"https://huggingface.co/api/datasets/chitoyuuri/polymarket-l2-v3-1-archive/tree/main/v3.1/{day}/{hh}?limit=1000")
        names = [x["path"].split("/")[-1] for x in lst if isinstance(x, dict) and "path" in x]
        use = cats if cats is not None else SCAN
        want = [f"{tag}.opening_state.parquet"] + [f"{tag}.{c}.parquet" for c in use]
        got, nbytes = [], 0
        for n in want:
            if n not in names:
                continue
            nb = download(f"{BASE}/resolve/main/v3.1/{day}/{hh}/{n}", hdir / n)
            if nb:
                got.append(n); nbytes += nb
        t1 = time.time()
        res = extract(str(hdir), tag, list(cids), use)
        res["files"] = got; res["listed"] = names; res["n_cids"] = len(cids); res["yes_tokens"] = cids
        pickle.dump(res, open(out, "wb"))
        shutil.rmtree(hdir)
        print(tag, "cids", len(cids), "MB", round(nbytes / 1e6), "download s", round(t1 - t0), "extract s", round(time.time() - t1), "rows", len(res["rows"]), res["found_cat"], flush=True)
        if cats is None:
            found = [c for c, n in res["found_cat"].items() if n > 0]
            old = json.load(open(cj)) if cj.exists() else []
            found = sorted(set(found) | set(old))
            json.dump(found, open(cj, "w")); cats = found
            print("categories named from the first hour:", found, flush=True)


if __name__ == "__main__":
    main()
