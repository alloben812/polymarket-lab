"""R4-01 step E: replay-vs-table consistency, sensitivities (reported, none decides)."""
import glob, json, datetime as dt, numpy as np, pandas as pd, pyarrow.parquet as pq
import os as _os
LAB = _os.path.normpath(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "../../../..")); R0 = LAB + "/data/rewards_yield_map"; BLD = R0 + "/build"; OUT = LAB + "/data/round4_r01_new_market_hours"; RES = LAB + "/studies/gaps/round4/r01_new_market_hours/out"
UTC = dt.timezone.utc; M0 = int(dt.datetime(2026, 11, 26, tzinfo=UTC).timestamp()) // 60
facts = {int(k): v for k, v in json.load(open(OUT + "/facts.json")).items()}; young = json.load(open(OUT + "/young_ci.json"))
res = {}
# ---- consistency of the replay with the yield map's tables (in-universe rows of replayed market-days)
rep = pd.concat([pd.read_parquet(f) for f in sorted(glob.glob(OUT + "/replay/*.parquet"))]).drop_duplicates(["ci", "minute_idx"])
parts = []
for d in ["2026-11-26", "2026-11-27", "2026-11-28", "2026-11-29"]:
    for j in range(3):
        parts.append(pq.read_table(f"{BLD}/min_{d}.s{j}.parquet", columns=["ci", "minute", "bb", "ba", "valid_q"]).to_pandas())
T = pd.concat(parts); T["minute_idx"] = (T.minute - M0).astype(np.int32)
m = T.merge(rep, on=["ci", "minute_idx"], how="inner", suffixes=("_t", "_r"))
res["consistency_rows_compared"] = int(len(m)); res["valid_agree_share"] = float((m.valid_q == m.valid).mean())
both = m[m.valid_q & m.valid]
res["bb_agree_share_where_both_valid"] = float((both.bb_t == both.bb_r).mean()); res["ba_agree_share_where_both_valid"] = float((both.ba_t == both.ba_r).mean())
res["valid_table_not_valid_replay"] = int((m.valid_q & ~m.valid).sum()); res["valid_replay_not_valid_table"] = int((~m.valid_q & m.valid).sum())
# ---- sensitivities on NET6 (model P, mark b)
P = pd.read_parquet(OUT + "/rows_P.parquet", columns=["ci", "minute", "inc", "cap", "nprint", "valid_q", "R"])
F = pd.read_csv(OUT + "/fills_marked_P.csv", usecols=["ci", "minute_idx", "age_min", "pnl_a", "pnl_b", "pnl_c", "event"])
cm = {c: facts[c]["created"] / 60.0 for c in young}
P = P[P.ci.isin(young)].copy(); P["age"] = P.minute - P.ci.map(cm); P = P[(P.age >= 0) & (P.age < 360)]
F = F[F.ci.isin(young)].copy(); F["age_min"] = F.age_min; F = F[(F.age_min >= 0) & (F.age_min < 360)]
ev = {c: facts[c]["event"] for c in young}
P["event"] = P.ci.map(ev); F["event"] = F.ci.map(ev)
mk = pd.DataFrame({"R6": P.groupby("ci").inc.sum(), "F6": F.groupby("ci").pnl_b.sum(), "ch": P.groupby("ci").cap.sum() / 60.0, "prints": P.groupby("ci").nprint.sum()}).fillna(0.0)
mk = mk.reindex(young).fillna(0.0); mk["net"] = mk.R6 + mk.F6
res["NET6_all"] = float(mk.net.sum())
res["NET6_markets_with_prints_in_0_6h"] = float(mk[mk.prints > 0].net.sum()); res["n_markets_with_prints"] = int((mk.prints > 0).sum())
res["NET6_per_ch_markets_with_prints"] = float(mk[mk.prints > 0].net.sum() / mk[mk.prints > 0].ch.sum())
en = pd.DataFrame({"R6": P.groupby("event").inc.sum(), "F6": F.groupby("event").pnl_b.sum()}).fillna(0.0); en["net"] = en.R6 + en.F6
top = en.net.idxmax()
res["NET6_without_top_event"] = float(en.net.sum() - en.net.max()); res["top_event_net"] = float(en.net.max())
res["NET6_without_top3_events"] = float(en.net.sum() - en.net.sort_values(ascending=False).iloc[:3].sum())
mkp = mk.sort_values("R6", ascending=False)
res["R6_share_top1_3_10_markets"] = [float(mkp.R6.iloc[:k].sum() / mkp.R6.sum()) for k in (1, 3, 10)]
res["n_markets_with_R6_gt0"] = int((mk.R6 > 0).sum()); res["n_markets_net_negative"] = int((mk.net < 0).sum()); res["n_markets_net_positive"] = int((mk.net > 0).sum())
# R6 by hour of age
P["agebin"] = (P.age // 30).astype(int)
res["R6_by_30min_age_bin"] = {str(int(k)): float(v) for k, v in P.groupby("agebin").inc.sum().items()}
res["R6_first_30min_share"] = float(P[P.age < 30].inc.sum() / P.inc.sum())
res["R6_first_60min_share"] = float(P[P.age < 60].inc.sum() / P.inc.sum())
# NET6 per ch excluding first 30 / 60 min of age (not a variant of the verdict: a description of where the reward sits)
for cut in (30, 60):
    r_ = P[P.age >= cut]; f_ = F[F.age_min >= cut]
    res[f"NET6_age_ge_{cut}min"] = float(r_.inc.sum() + f_.pnl_b.sum()); res[f"NET6_per_ch_age_ge_{cut}min"] = float((r_.inc.sum() + f_.pnl_b.sum()) / (r_.cap.sum() / 60.0))
# createdAt cross-check with snapshot created_at, count of differences > 1 h
new = {r["condition_id"]: r for r in json.load(open(R0 + "/reward_markets_2026-11-30T204919Z.json"))}
cands = json.load(open(R0 + "/candidates.json")); CIDS = sorted(cands)
dif = []
for c in young:
    r = new.get(CIDS[c])
    if r and r.get("created_at"):
        t = dt.datetime.fromisoformat(r["created_at"].replace("Z", "+00:00")).timestamp(); dif.append(t - facts[c]["created"])
dif = np.array(dif); res["snapshot_created_at_compared"] = int(len(dif)); res["snapshot_created_at_diff_gt_60s"] = int((np.abs(dif) > 60).sum()); res["snapshot_created_at_diff_gt_1h"] = int((np.abs(dif) > 3600).sum())
json.dump(res, open(RES + "/extra.json", "w"), indent=1); print(json.dumps(res, indent=1))
mk.reset_index().rename(columns={"index": "ci"}).to_csv(RES + "/young_market_net6.csv", index=False)
