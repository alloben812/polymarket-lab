"""R4-05 check of the snapshots against R4-04's own minute series: for every stored snapshot (rule F, 60 s entry and 24 h exit), the adjusted midpoint of the canonical token
computed from the full snapshot is compared with the last value of the change-only minute series (`mid.parquet`, written by the unchanged R4-04 code) at or before the
due moment. The series is the state before the last 60 s grid line, so differences are expected where the book moved inside the last minute; reported as a share."""
import glob, json, os
import numpy as np, pandas as pd, pyarrow as pa, pyarrow.parquet as pq, pyarrow.compute as pc
D = "/home/user/polymarket-lab/data/round4_r05_birth_favourite"
meta = json.load(open(f"{D}/stepA.json"))
hours = sorted(os.path.basename(f)[:13] for f in glob.glob(f"{D}/hours/*.done.json"))
SN = pa.concat_tables([pq.read_table(f"{D}/hours/{h}.snap.parquet") for h in hours])
SN = SN.filter(pc.and_(pc.equal(SN["kind"], "F"), pc.equal(SN["delay_ms"], 60000))).to_pandas()
carr = pa.array(SN["cid"].unique())
mids = []
for h in hours:
    t = pq.read_table(f"{D}/hours/{h}.mid.parquet", columns=["cid", "t", "adj"])
    t = t.filter(pc.is_in(t["cid"], value_set=carr))
    if t.num_rows: mids.append(t)
MS = pa.concat_tables(mids).to_pandas().sort_values(["cid", "t"])
MSD = {c: (g["t"].to_numpy(), g["adj"].to_numpy()) for c, g in MS.groupby("cid")}
def adj(bp, bs, ap, as_):
    b = [p for p, s in zip(bp, bs) if s >= 5]; a = [p for p, s in zip(ap, as_) if s >= 5]
    return (max(b) + min(a)) / 2 if b and a else np.nan
n = same = both_nan = 0; diffs = []
for r in SN.itertuples():
    ts, ads = MSD.get(r.cid, (np.array([]), np.array([])))
    j = np.searchsorted(ts, r.due, side="right") - 1
    if j < 0: continue
    a1 = adj(r.bid_p, r.bid_s, r.ask_p, r.ask_s); a2 = ads[j]
    n += 1
    if a1 != a1 and a2 != a2: both_nan += 1; same += 1
    elif a1 == a1 and a2 == a2 and abs(a1 - a2) < 0.0006: same += 1
    elif a1 == a1 and a2 == a2: diffs.append(abs(a1 - a2))
out = {"snapshots_compared": n, "agree_within_0.0006_or_both_undefined": same, "share_agree": same / n if n else None, "both_undefined": both_nan,
       "median_abs_diff_of_the_rest": float(np.median(diffs)) if diffs else None, "disagree": n - same}
print(json.dumps(out)); json.dump(out, open("/home/user/polymarket-lab/studies/gaps/round4/r05_birth_favourite/out/check_midseries.json", "w"))
