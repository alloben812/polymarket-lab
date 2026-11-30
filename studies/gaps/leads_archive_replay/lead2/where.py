"""Which category files of an archive hour hold rows of the lead-2 markets.
usage: python3 -I where.py <markets.json> <raw_hour_dir>"""
import sys, json, glob, os, collections
import numpy as np, pyarrow.parquet as pq

M = json.load(open(sys.argv[1]))
FAM = {bytes.fromhex(m["cid"][2:]) for m in M}
cnt = collections.Counter(); mk = collections.defaultdict(set)
for f in sorted(glob.glob(sys.argv[2] + "/*.parquet")):
    if "opening_state" in f:
        t = pq.read_table(f, columns=["market"])["market"].to_pylist()
        s = {x for x in t if x in FAM}
        print("opening_state markets", len(s), "rows", sum(1 for x in t if x in FAM)); continue
    pf = pq.ParquetFile(f)
    for g in range(pf.num_row_groups):
        col = pf.read_row_group(g, columns=["market"])["market"]
        for ch in col.chunks:
            d = ch.dictionary.to_pylist() if hasattr(ch, "dictionary") else None
            if d is None:
                vals = ch.to_pylist()
            else:
                idx = ch.indices.to_numpy(zero_copy_only=False)
                hit = np.array([x in FAM for x in d], bool)
                vals = [d[i] for i in np.unique(idx[hit[idx]])] if len(d) else []
                cnt[os.path.basename(f)] += int(hit[idx].sum()) if len(d) else 0
                mk[os.path.basename(f)] |= set(vals)
                continue
            for v in vals:
                if v in FAM:
                    cnt[os.path.basename(f)] += 1; mk[os.path.basename(f)].add(v)
for k in cnt:
    print(k, "rows", cnt[k], "markets", len(mk[k]))
