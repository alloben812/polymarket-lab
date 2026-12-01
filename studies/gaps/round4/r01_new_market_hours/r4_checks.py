"""R4-01 step D: extra trust checks (reward config start vs createdAt, universe leakage of young candidates, createdAt cross-check)."""
import json, glob, datetime as dt, numpy as np, pandas as pd
import os as _os
LAB = _os.path.normpath(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "../../../..")); R0 = LAB + "/data/rewards_yield_map"; OUT = LAB + "/data/round4_r01_new_market_hours"; RES = LAB + "/studies/gaps/round4/r01_new_market_hours/out"
UTC = dt.timezone.utc
facts = {int(k): v for k, v in json.load(open(OUT + "/facts.json")).items()}
params = json.load(open(R0 + "/params.json")); cands = json.load(open(R0 + "/candidates.json")); CIDS = sorted(cands)
young = set(json.load(open(OUT + "/young_ci.json")))
lo = dt.datetime(2026, 11, 26, tzinfo=UTC).timestamp(); hi = dt.datetime(2026, 11, 29, 18, tzinfo=UTC).timestamp()
win = [ci for ci, f in facts.items() if f["created"] and lo <= f["created"] < hi]
md = pd.concat([pd.read_parquet(f) for f in sorted(glob.glob(R0 + "/build/md_2026-11-2[6-9].s*.parquet"))])
md = md.sort_values(["ci", "date"])
R = pd.read_parquet(OUT + "/rows_P.parquet", columns=["ci", "minute", "R", "valid_q"])
inT = set(R.ci.unique().tolist())
fv = R[R.valid_q].sort_values("minute").groupby("ci").R.first()
out = dict(window_created_candidates=len(win), in_minute_tables=len([c for c in win if c in inT]), young=len(young))
cat = {"in_tables_rate_ge50": 0, "in_tables_rate_lt50": 0, "not_in_tables_md_rate_ge50_cost_gt200": 0, "not_in_tables_md_rate_ge50_no_valid_minute": 0, "not_in_tables_rate_lt50": 0}
for c in win:
    g = md[md.ci == c]
    if c in inT:
        if c in fv.index and fv[c] >= 50: cat["in_tables_rate_ge50"] += 1
        else: cat["in_tables_rate_lt50"] += 1
    else:
        g0 = g.iloc[0] if len(g) else None
        if g0 is None or g0.R < 50: cat["not_in_tables_rate_lt50"] += 1
        elif g0.cost == g0.cost and g0.cost > 200: cat["not_in_tables_md_rate_ge50_cost_gt200"] += 1
        else: cat["not_in_tables_md_rate_ge50_no_valid_minute"] += 1
out["window_candidates_by_status"] = cat
# first table day vs creation day for the 347
cd = lambda c: dt.datetime.fromtimestamp(facts[c]["created"], UTC).strftime("%Y-%m-%d")
fd = md.groupby("ci").date.min()
lag = collections = None
same = sum(1 for c in win if c in fd.index and fd[c] == cd(c)); later = sum(1 for c in win if c in fd.index and fd[c] > cd(c))
out["window_candidates_first_md_day_equals_created_day"] = same; out["window_candidates_first_md_day_after_created_day"] = later
out["young_first_md_day_equals_created_day"] = sum(1 for c in young if fd[c] == cd(c)); out["young_first_md_day_after_created_day"] = sum(1 for c in young if fd[c] > cd(c))
# snapshot config start_date and created_at cross-check
new = {r["condition_id"]: r for r in json.load(open(R0 + "/reward_markets_2026-11-30T204919Z.json"))}
oldp = LAB + "/data/r3/reward_markets_all.json"
old = {}
try:
    d = json.load(open(oldp)); d = d if isinstance(d, list) else d.get("data", d)
    old = {r["condition_id"]: r for r in d}
except Exception as e:
    out["old_snapshot_error"] = str(e)[:100]
diff = []; st_rel = collections_c = {"start_lt_created_day": 0, "start_eq_created_day": 0, "start_gt_created_day": 0, "no_config_info": 0}
src_new = 0
for c in young:
    cid = CIDS[c]; p = params[cid]; d0 = sorted(p)[0]; src = p[d0]["src"]
    r = (new if src == "new" else old).get(cid) or new.get(cid) or old.get(cid)
    if r is None: st_rel["no_config_info"] += 1; continue
    if src == "new": src_new += 1
    cfg = [x for x in r.get("rewards_config", []) if x["start_date"] <= d0 <= x["end_date"]]
    if not cfg: st_rel["no_config_info"] += 1; continue
    s = max(x["start_date"] for x in cfg)
    k = "start_lt_created_day" if s < cd(c) else "start_eq_created_day" if s == cd(c) else "start_gt_created_day"
    st_rel[k] += 1
    ca = r.get("created_at")
    if ca:
        t = dt.datetime.fromisoformat(ca.replace("Z", "+00:00")).timestamp()
        diff.append(t - facts[c]["created"])
out["young_config_start_vs_created_day"] = st_rel; out["young_first_day_rate_from_new_snapshot"] = src_new
if diff:
    a = np.array(diff); out["createdAt_gamma_vs_snapshot_created_at_seconds"] = dict(n=len(a), max_abs=float(np.abs(a).max()), median=float(np.median(a)))
# markets of window with created in snapshots but no table rows because config starts later
out["young_rate_distribution"] = {str(k): int(v) for k, v in pd.Series([fv[c] for c in young]).value_counts().sort_index().items()}
json.dump(out, open(RES + "/checks2.json", "w"), indent=1)
print(json.dumps(out, indent=1))
