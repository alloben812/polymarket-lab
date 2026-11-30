# needfiles.py <xmi.parquet> <hours.json> <tag>: data files of the hour that hold the audit markets (from the x_market_index).
import sys, json, pyarrow.parquet as pq
cids = {bytes.fromhex(c[2:]) for c in json.load(open(sys.argv[2]))[sys.argv[3]]}
t = pq.read_table(sys.argv[1], columns=['market', 'files', 'rows'])
fs = set(); found = 0
for m, f, r in zip(t['market'].to_pylist(), t['files'].to_pylist(), t['rows'].to_pylist()):
    if m in cids: found += 1; fs.update(f or [])
print(' '.join(sorted(fs)))
print('markets in index', found, 'of', len(cids), file=sys.stderr)
