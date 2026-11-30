"""Pilot harness (protocol: pilot hour 2026-11-19T20, outside the sample): run process_file on local pilot files.
usage: python3 -I pilot_run.py <pilot dir> <tag> <cat> [...]
"""
import os, sys, time, json, datetime as dt
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sweep
import pyarrow.parquet as pq

pdir, tag = sys.argv[1], sys.argv[2]
h0 = int(dt.datetime.strptime(tag, "%Y-%m-%dT%H").replace(tzinfo=dt.timezone.utc).timestamp()) * 1000
t0 = time.time()
OS = sweep.OpenState(f"{pdir}/{tag}.opening_state.parquet")
print("opening", len(OS.ix), round(time.time() - t0, 1), flush=True)
meta = sweep.Meta()
for cat in sys.argv[3:]:
    ev, rt, mk, res = sweep.process_file(f"{pdir}/{tag}.{cat}.parquet", cat, h0, OS, meta, None); res.pop("new_markets", None)
    print(cat, json.dumps(res), flush=True)
    os.makedirs(f"{sweep.D}/pilot_out", exist_ok=True)
    if ev:
        import pyarrow as pa
        pq.write_table(pa.Table.from_pylist(ev), f"{sweep.D}/pilot_out/{tag}.{cat}.ev.parquet")
    if rt:
        import pyarrow as pa
        pq.write_table(pa.Table.from_pylist(rt), f"{sweep.D}/pilot_out/{tag}.{cat}.rt.parquet")
