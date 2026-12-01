"""Candidate births from the new_market rows of the exchange sweep hour tables (derived, on disk). Writes cands.parquet."""
import glob, re, sys
import pyarrow as pa, pyarrow.parquet as pq
H = "/home/user/polymarket-lab/data/exchange_sweep_books/hours"
OUT = "/home/user/polymarket-lab/data/round4_r04_first_takers"
rows = {}
for f in sorted(glob.glob(f"{H}/*.nm.parquet")):
    b = f.split("/")[-1]; hour = b[:13]; cat = b[14:].replace(".nm.parquet", "")
    t = pq.read_table(f, columns=["cid", "slug", "question"]).to_pydict()
    for c, s, q in zip(t["cid"], t["slug"], t["question"]):
        if c not in rows:
            rows[c] = (hour, cat, s or "", q or "")
def klass(cat, slug):
    if cat.startswith("sports"): return "sports"
    if cat == "esports": return "esports"
    if cat.startswith("crypto"):
        if re.search(r"updown-(5m|15m|1h|4h)-", slug): return "short_crypto_slug"
    return "other"
cids = list(rows)
tab = pa.table({"cid": cids, "nm_hour": [rows[c][0] for c in cids], "cat": [rows[c][1] for c in cids], "slug": [rows[c][2] for c in cids],
                "question": [rows[c][3] for c in cids], "klass": [klass(rows[c][1], rows[c][2]) for c in cids]})
pq.write_table(tab, f"{OUT}/cands.parquet")
import collections
print(len(cids), collections.Counter(klass(rows[c][1], rows[c][2]) for c in cids))
