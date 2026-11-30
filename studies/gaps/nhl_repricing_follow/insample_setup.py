"""Planned hours of the in-sample ten days (games with UTC start date 2026-11-20..29), same hour rule and block order.
usage: python3 -I insample_setup.py <data_dir> <insample_dir>"""
import sys, os, json, hashlib, shutil
import pandas as pd
D, I = sys.argv[1:3]
os.makedirs(I, exist_ok=True)
GA = pd.read_parquet(f"{D}/allgames.parquet")
G = GA[(GA.start >= pd.Timestamp("2026-11-20", tz="UTC")) & (GA.start < pd.Timestamp("2026-11-30", tz="UTC"))].sort_values("start").copy()
hl, hours = [], set()
for st in G.start:
    a = (st - pd.Timedelta(hours=1)).floor("h"); b = st + pd.Timedelta(hours=4); hs = []; h = a
    while h < b:
        hs.append(h.strftime("%Y-%m-%dT%H")); h += pd.Timedelta(hours=1)
    hl.append(hs); hours.update(hs)
G["hours"] = [",".join(x) for x in hl]; G["preseason"] = False
H = sorted(hours); blocks = []; cur = [H[0]]
for x in H[1:]:
    if pd.Timestamp(x.replace("T", " ")) - pd.Timestamp(cur[-1].replace("T", " ")) == pd.Timedelta(hours=1):
        cur.append(x)
    else:
        blocks.append(cur); cur = [x]
blocks.append(cur)
order = sorted(blocks, key=lambda b: hashlib.sha1(b[0].encode()).hexdigest())
G.to_parquet(f"{I}/games.parquet", index=False)
GA.to_parquet(f"{I}/allgames.parquet", index=False)
shutil.copy(f"{D}/meta_nhl.parquet", f"{I}/meta_nhl.parquet")
json.dump({"hours": H, "blocks_in_processing_order": order}, open(f"{I}/planned_hours.json", "w"))
print("in-sample games", len(G), "hours", len(H), "blocks", len(blocks))
