"""R4-05: merge of the main pass (hours/) and the repair pass (hours_fix/) into hours_final/ (market level).
Markets in the repair set (cands_fix.parquet: nm_hour >= 2026-11-28T12) take every table row from the repair pass; all other markets keep the main pass.
Hours before 2026-11-28T12 are linked unchanged. Also writes out/check_repair_overlap.json: for the repair-set markets, the snapshots and triggers of the two passes
before the hole (due < 2026-11-29T19:00 UTC) must be identical (determinism check)."""
import os as _os
_REPO = _os.path.abspath(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), *([".."] * 4)))
import glob, json, os, sys
import pyarrow as pa, pyarrow.parquet as pq, pyarrow.compute as pc
D = (_REPO + "/data/round4_r05_birth_favourite")
OUT = (_REPO + "/studies/gaps/round4/r05_birth_favourite/out")
HRF = f"{D}/hours_final"; os.makedirs(HRF, exist_ok=True)
fixset = pa.array(pq.read_table(f"{D}/cands_fix.parquet", columns=["cid"]).to_pydict()["cid"])
KINDS = ("tr", "mid", "dep", "late", "res", "fs", "snap", "trig")
tags_main = sorted(os.path.basename(f)[:13] for f in glob.glob(f"{D}/hours/*.done.json"))
tags_fix = sorted(os.path.basename(f)[:13] for f in glob.glob(f"{D}/hours_fix/*.done.json"))
tags = sorted(set(tags_main) | set(tags_fix))
rows_swapped = 0
for tag in tags:
    for k in KINDS + ("done",):
        ext = "json" if k == "done" else "parquet"
        src_m = f"{D}/hours/{tag}.{k}.{ext}"; src_f = f"{D}/hours_fix/{tag}.{k}.{ext}"; dst = f"{HRF}/{tag}.{k}.{ext}"
        if os.path.lexists(dst): os.remove(dst)
        if tag < "2026-11-28T12" or k == "done":
            os.symlink(src_f if (k == "done" and not os.path.exists(src_m)) else src_m, dst); continue
        parts = []
        if os.path.exists(src_m):
            t = pq.read_table(src_m)
            parts.append(t if t.num_rows == 0 else t.filter(pc.invert(pc.is_in(t["cid"], value_set=fixset))))
        if os.path.exists(src_f):
            t = pq.read_table(src_f)
            parts.append(t if t.num_rows == 0 else t.filter(pc.is_in(t["cid"], value_set=fixset))); rows_swapped += t.num_rows
        pq.write_table(pa.concat_tables(parts, promote_options="permissive") if len(parts) > 1 else parts[0], dst)
print("hours", len(tags), "rows taken from the repair pass", rows_swapped)
# ---- determinism check on the overlap
fixpy = set(fixset.to_pylist())
HOLE = 1795978800000      # 2026-11-29T19:00:00Z
res = {"hole_start": "2026-11-29T19:00:00Z"}
for kind in ("snap", "trig"):
    a, b = {}, {}
    for tag in tags_fix:
        tf = pq.read_table(f"{D}/hours_fix/{tag}.{kind}.parquet").to_pylist()
        for r in tf: b[(r["cid"], r["kind"], r.get("delay_ms"), r.get("phase"), r.get("t"))] = r
        if os.path.exists(f"{D}/hours/{tag}.{kind}.parquet"):
            tm = [r for r in pq.read_table(f"{D}/hours/{tag}.{kind}.parquet").to_pylist() if r["cid"] in fixpy]
            for r in tm: a[(r["cid"], r["kind"], r.get("delay_ms"), r.get("phase"), r.get("t"))] = r
    n = same = 0; only_a = only_b = 0
    for k, r in a.items():
        if kind == "snap" and r["due"] >= HOLE: continue
        if kind == "trig" and r["t"] >= HOLE: continue
        n += 1
        q = b.get(k)
        if q is None: only_a += 1; continue
        same += (r == q)
    for k, r in b.items():
        if (kind == "snap" and r["due"] >= HOLE) or (kind == "trig" and r["t"] >= HOLE): continue
        if k not in a: only_b += 1
    res[kind] = {"rows_main_before_hole": n, "identical_in_repair": same, "missing_in_repair": only_a, "extra_in_repair": only_b}
print(json.dumps(res)); json.dump(res, open(f"{OUT}/check_repair_overlap.json", "w"), indent=1)
