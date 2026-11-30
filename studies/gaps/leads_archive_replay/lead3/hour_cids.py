"""usage: python3 -I hour_cids.py <markets.parquet> <hours.txt> <cids_dir>: one file per planned hour with the condition
ids whose window [endDate - 3600 s, close) overlaps the hour."""
import sys, os
import pandas as pd
import pyarrow.parquet as pq

M = pq.read_table(sys.argv[1]).to_pandas()
M = M[M.in_archive]
os.makedirs(sys.argv[3], exist_ok=True)
for tag in open(sys.argv[2]).read().split():
    h0 = int(pd.Timestamp(tag.replace("T", " ") + ":00", tz="UTC").value // 10**6)
    s = M[(M.w_start_ms < h0 + 3600000) & (M.w_end_ms > h0)]
    with open(os.path.join(sys.argv[3], tag + ".txt"), "w") as fo:
        fo.write("\n".join(s.cid) + "\n")
