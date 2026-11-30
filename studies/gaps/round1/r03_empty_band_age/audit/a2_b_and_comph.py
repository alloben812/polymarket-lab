"""RND1-03 audit part 2: decision B numbers (like universe, hours 00-04) and T2 under comph. Own code.
usage: python3 -I a2_b_and_comph.py -> prints JSON, writes audit/a2_numbers.json
"""
import json, os, glob
import numpy as np, pandas as pd, pyarrow.parquet as pq

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "../../../../.."))
RYM = REPO + "/data/rewards_yield_map"
DAYS = ["2026-11-26", "2026-11-27", "2026-11-28", "2026-11-29", "2026-11-30"]
res = {}
hrs = [json.load(open(f)).get("hours") for f in sorted(glob.glob(REPO + "/data/r03_empty_band_age/build30/qc_2026-11-30.s*.json"))]
res["qc30_hours"] = hrs
res["ext30_done_hours"] = sorted(os.path.basename(f)[11:13] for f in glob.glob(RYM + "/ext/2026-11-30T*.done.json"))
cols = ["ci", "minute", "R", "valid_s", "comp0", "comph", "in_bothh", "sh_bothh"]
per = {}
for i, d in enumerate(DAYS):
    b = RYM + "/build" if i < 4 else REPO + "/data/r03_empty_band_age/build30"
    t = pd.concat([pq.read_table(f"{b}/min_{d}.s{j}.parquet", columns=cols).to_pandas() for j in range(3)], ignore_index=True)
    t["mod"] = t.minute - t.minute.min() // 1440 * 1440
    t["mod"] = t.minute % 1440
    t = t[t["mod"] < 300] if i == 4 else t
    t["valid"] = t.valid_s & t.comp0.notna()
    per[d] = t
like = None
for d in DAYS[:4]:
    t = per[d]; n = t.groupby("ci").valid.sum(); s = set(n[n >= 600].index)
    like = s if like is None else like & s
t = per[DAYS[4]]; f = t.groupby("ci").valid.mean(); s30 = set(f[f >= 0.6].index)
like5 = like & s30
res["like_26_29"] = len(like); res["like_26_30"] = len(like5)
B = {}
for d in DAYS:
    t = per[d]; t = t[t.ci.isin(like5) & (t["mod"] < 300)]
    v = t[t.valid]
    ok = t[t.valid_s & t.in_bothh & t.sh_bothh.notna()]
    B[d] = dict(rows=len(t), valid=len(v), empty_share=float((v.comp0 == 0).mean()), pool_share=float(ok.sh_bothh.mean()))
res["B"] = B
avg_e = np.mean([B[d]["empty_share"] for d in DAYS[1:4]]); avg_p = np.mean([B[d]["pool_share"] for d in DAYS[1:4]])
res["B_rel"] = dict(avg_e=avg_e, avg_p=avg_p, rel_e=B[DAYS[4]]["empty_share"] / avg_e - 1, rel_p=B[DAYS[4]]["pool_share"] / avg_p - 1)
json.dump(res, open(HERE + "/a2_numbers.json", "w"), indent=1, default=float)
print(json.dumps(res, indent=1, default=float))
