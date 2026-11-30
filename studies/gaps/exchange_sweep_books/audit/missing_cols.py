"""Find author per-hour event tables whose confirmed events carry no stale / upper-bound columns (treated as zero
downstream by fillna(0)). usage: python3 -I missing_cols.py <author_hours_dir> <meta_markets_parquet> <out_json>
"""
import sys, glob, json, os
import pyarrow.parquet as pq
import pandas as pd

hd, mp, outp = sys.argv[1:4]
M = pd.read_parquet(mp, columns=["cid", "family"]).drop_duplicates("cid").set_index("cid")["family"]
bad = []; tot_conf = 0; bad_conf = 0; famc = {}; famtot = {}; mt = {}
for f in sorted(glob.glob(f"{hd}/2026-11-2*.ev.parquet")):
    names = pq.read_schema(f).names
    d = pd.read_parquet(f, columns=["cid", "conf"])
    c = d[d.conf == True]
    tot_conf += len(c)
    for fam, n in c.cid.map(M).value_counts().items():
        famtot[fam] = famtot.get(fam, 0) + int(n)
    if len(c) and "pg_5" not in names:
        bad.append({"file": os.path.basename(f), "confirmed": int(len(c)), "mtime": os.path.getmtime(f)})
        bad_conf += len(c)
        for fam, n in c.cid.map(M).value_counts().items():
            famc[fam] = famc.get(fam, 0) + int(n)
out = {"files_bad": len(bad), "confirmed_total": tot_conf, "confirmed_without_stale_cols": bad_conf,
       "by_family": {k: {"missing": v, "of": famtot.get(k)} for k, v in sorted(famc.items(), key=lambda x: -x[1])},
       "files": bad}
json.dump(out, open(outp, "w"), indent=1)
print({k: v for k, v in out.items() if k != "files"})
print(sorted(set(b["file"].split(".")[1] for b in bad)), sorted(set(b["file"][:13] for b in bad))[:50])
