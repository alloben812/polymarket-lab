"""RND1-03 step 3: diagnostics for the 'untrustworthy' section (not deciding)."""
import glob, json
import numpy as np, pandas as pd, pyarrow.parquet as pq
import os as _os
REPO = _os.path.abspath(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "../../../.."))
OUT = REPO + "/data/r03_empty_band_age"; RES = REPO + "/studies/gaps/round1/r03_empty_band_age/out"
RYM = REPO + "/data/rewards_yield_map"
g = pd.read_csv(f"{OUT}/t2_configs_base.csv")
r = {}
g["off_first_valid_min"] = g.fm - g.o
r["configs"] = int(len(g))
r["first_valid_offset_min_pctiles"] = {p: float(np.percentile(g.off_first_valid_min, p)) for p in (10, 25, 50, 75, 90)}
r["share_first_valid_within_5min_of_00:00"] = float((g.off_first_valid_min <= 5).mean())
r["share_contested10_at_first_valid_minute"] = float((g.e10 == g.fm).mean())
r["share_contested100_at_first_valid_minute"] = float((g.e100 == g.fm).mean())
for sd in (26, 27, 28, 29):
    s = g[g.startd == sd]
    r[f"start{sd}"] = dict(configs=int(len(s)), share_contested10_at_first_valid=float((s.e10 == s.fm).mean()), share_contested100_at_first_valid=float((s.e100 == s.fm).mean()))
# among those not contested at the first valid minute: time to reach 10 from first valid minute (post-hoc, not deciding)
def km(t, e):
    o = np.argsort(t, kind="stable"); t = np.asarray(t)[o]; e = np.asarray(e)[o]; S = 1.0; med = np.nan
    for u in np.unique(t[e]):
        S *= 1 - ((t == u) & e).sum() / (t >= u).sum()
        if S <= 0.5 and np.isnan(med): med = u
    return med
for th, col in ((10, "e10"), (100, "e100")):
    s = g[~(g[col] == g.fm)]
    ev = s[col].notna().values
    t = np.where(ev, s[col] - s.fm, s.lm - s.fm) / 60.0
    r[f"posthoc_not_contested_at_first_valid_theta{th}"] = dict(configs=int(len(s)), events=int(ev.sum()), median_h_from_first_valid=float(km(t, ev)))
# spot check: three configs recomputed from the frames directly
fr = {d: pq.read_table(f"{OUT}/frame_{d}.parquet", columns=["ci", "minute", "comp0", "valid"]).to_pandas() for d in ("2026-11-26", "2026-11-27", "2026-11-28", "2026-11-29")}
rng = np.random.default_rng(7)
spot = []
for i in rng.choice(len(g), 3, replace=False):
    row = g.iloc[i]
    allm = pd.concat([f[(f.ci == row.ci) & f.valid] for f in fr.values()])
    allm = allm[allm.minute >= row.o]
    e = allm[allm.comp0 >= 10].minute.min()
    spot.append(dict(match_e10=bool((e == row.e10) or (np.isnan(e) and np.isnan(row.e10))), n_valid_rows=int(len(allm))))
r["spot_check_e10"] = spot
# hours present per day
q = {}
for d in ("2026-11-26", "2026-11-27", "2026-11-28", "2026-11-29"):
    q[d] = sorted({json.load(open(f))["hours"] for f in glob.glob(f"{RYM}/build/qc_{d}.s*.json")})
r["qc_hours_per_day_main"] = q
r["qc_hours_30nov"] = sorted({json.load(open(f))["hours"] for f in glob.glob(f"{OUT}/build30/qc_2026-11-30.s*.json")})
r["valid_pct_30nov"] = [json.load(open(f))["valid_pct"] for f in sorted(glob.glob(f"{OUT}/build30/qc_2026-11-30.s*.json"))]
# sample sizes
M = pd.read_csv(f"{OUT}/mdays_base.csv")
r["market_days_26_29"] = int(len(M)); r["markets"] = int(M.ci.nunique()); r["events"] = int(M.event.nunique()); r["calendar_days"] = 4
r["market_days_by_day"] = M.groupby("d").size().to_dict()
md30 = pd.concat([pq.read_table(f"{OUT}/build30/min_2026-11-30.s{j}.parquet", columns=["ci", "minute"]).to_pandas() for j in range(3)])
r["nov30_universe_markets"] = int(md30.ci.nunique())
# the universe of markets with no valid minute on a day (left out)
U = pd.read_csv(REPO + "/studies/gaps/rewards_yield_map/out/universe_market_days.csv")
r["universe_md_main"] = int(len(U))
# comp score distribution check: share of valid minutes with comp0 exactly 0 by day
json.dump(r, open(f"{RES}/checks.json", "w"), indent=1, default=lambda o: o.item() if hasattr(o, "item") else str(o))
print(json.dumps(r, indent=1, default=lambda o: o.item() if hasattr(o, "item") else str(o)))
