"""R4-02 step 3: cross-check of the d=0 stay against R4-01's whole-record fills and rewards (independent route), bootstrap of the ratio (descriptive),
and the selection row under the alternative reading (added after the freeze, see NOTES_IMPL.md addendum). usage: python3 -I r3_checks.py"""
import io, json, os, sys, contextlib
import numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
with contextlib.redirect_stdout(io.StringIO()):
    import r1_stays as R
HERE = os.path.dirname(os.path.abspath(__file__)); RES = HERE + "/out"
S = pd.read_parquet(R.OUT + "/stays.parquet"); F = pd.read_parquet(R.OUT + "/fills.parquet"); CF = pd.read_csv(R.OUT + "/configs.csv", index_col="cfg")
kS = int(CF[(CF.name == "base") & (CF.model == "P") & (CF.d == 0)].index[0]); k6 = int(CF[(CF.name == "six") & (CF.model == "P")].index[0])
facts = R.facts; young = R.young
out = {}
# --- cross-check against R4-01 (whole-record state machine, same start at the first valid minute for d = 0)
P = pd.read_parquet(R.IN + "/rows_P.parquet", columns=["ci", "minute", "inc", "cap", "quoted"])
P = P[P.ci.isin(R.YS)]
r1f = pd.read_csv(R.IN.replace("data/round4_r01_new_market_hours", "studies/gaps/round4/r01_new_market_hours/out") + "/young_fills_P.csv")
r1f["minute"] = r1f.minute_idx + R.M0
s = S[S.cfg == kS]; f = F[F.cfg == kS]
bad_r = 0; bad_f = 0; n = 0; dr = 0.0
for _, row in s.iterrows():
    if row.reason == "empty":
        continue
    cm = R.created_min[row.ci]
    aL = int(np.ceil(cm + 120 - 1e-9))
    last = row.exit_x if row.reason == "competitor" else aL - 1
    p = P[(P.ci == row.ci) & (P.minute >= row.entry) & (P.minute <= last)]
    n += 1
    dd = abs(float(p.inc.sum()) - row.reward)
    dr = max(dr, dd)
    if dd > 1e-4 or abs(float(p.cap.sum() / 60.0) - row.ch) > 1e-4: bad_r += 1
    a = r1f[(r1f.ci == row.ci) & (r1f.minute >= row.entry) & (r1f.minute <= last)][["minute", "side", "price", "size", "half"]].sort_values(["minute", "half", "side"]).reset_index(drop=True)
    b = f[f.ci == row.ci][["minute", "side", "price", "size", "half"]].sort_values(["minute", "half", "side"]).reset_index(drop=True)
    if len(a) != len(b) or (len(a) and not np.allclose(a.values.astype(float), b.values.astype(float))): bad_f += 1
out["crosscheck_vs_R4_01_d0"] = dict(stays=n, reward_or_collateral_mismatches=bad_r, fill_list_mismatches=bad_f, max_abs_reward_diff=dr)
# --- the sums of the stay table equal the sums of the row table
RQ = pd.read_parquet(R.OUT + "/rowsq.parquet")
out["stays_vs_rows_reward_diff_d0"] = float(s.reward.sum() - RQ[RQ.cfg == kS].inc.sum())
# --- ratio bootstrap (descriptive): paired by event
def evn(k):
    ss = S[S.cfg == k]; ff = F[F.cfg == k]
    allev = sorted({facts[c]["event"] for c in young})
    e = pd.concat([ss.groupby("event").reward.sum(), ff.groupby("event").pnl_c.sum()], axis=1).reindex(allev).fillna(0.0); e.columns = ["r", "f"]
    return (e.r + e.f).values
a = evn(kS); b = evn(k6)
rng = np.random.default_rng(20261201)
idx = rng.integers(0, len(a), size=(2000, len(a)))
sa = a[idx].sum(1); sb = b[idx].sum(1)
out["bootstrap_descriptive"] = dict(share_resamples_NET_S_ge_0_80_NET_6=float((sa >= 0.8 * sb).mean()), ratio_p5=float(np.percentile(sa / sb, 5)), ratio_p50=float(np.percentile(sa / sb, 50)),
                                    ratio_p95=float(np.percentile(sa / sb, 95)), diff_S_minus_6_p5=float(np.percentile(sa - sb, 5)), diff_p95=float(np.percentile(sa - sb, 95)))
# --- selection row, alternative reading (event size counted in the minute-table universe)
D = R.D
first = D[D.valid_q].sort_values("minute").groupby("ci").first()
att = pd.DataFrame(dict(rate=first.R, msz=first.msz)).reindex(young)
att["hour"] = [pd.Timestamp(facts[c]["created"], unit="s").hour for c in young]
att["event"] = [facts[c]["event"] for c in young]
uni = pd.read_parquet(R.IN + "/rows_P.parquet", columns=["ci"]).ci.unique()
ev_u = pd.Series([facts[int(c)]["event"] for c in uni]).value_counts()
att["event_universe_n"] = att.event.map(ev_u)
alt = att[((att.hour >= 22) | (att.hour < 10)) & (att.event_universe_n >= 6) & (att.rate < 60) & (att.msz == 20)]
att["event_young_n"] = att.groupby("event").event.transform("count")
out["selection_alt_markets"] = len(alt); out["selection_alt_events"] = int(alt.event.nunique())
# stepwise counts for the primary reading
m1 = (att.hour >= 22) | (att.hour < 10); m2 = m1 & (att.event_young_n >= 6); m3 = m2 & (att.rate < 60); m4 = m3 & (att.msz == 20)
out["selection_primary_stepwise"] = dict(young=len(att), night_22_10=int(m1.sum()), plus_event_ge6_in_young_set=int(m2.sum()), plus_rate_lt_60=int(m3.sum()), plus_msz_20=int(m4.sum()))
m1u = m1 & (att.event_universe_n >= 6); m3u = m1u & (att.rate < 60)
out["selection_alt_stepwise"] = dict(night_22_10=int(m1.sum()), plus_event_ge6_in_universe=int(m1u.sum()), plus_rate_lt_60=int(m3u.sum()), plus_msz_20=int(len(alt)))
alt.to_csv(RES + "/T4_selection_alt_markets.csv", index_label="ci")
rows = []
for model in ("P", "O"):
    for d in (0, 1, 2, 5, 15, "6h"):
        k = int(CF[(CF.name == ("six" if d == "6h" else "base")) & (CF.model == model) & (CF.d == (0 if d == "6h" else d))].index[0])
        ss = S[(S.cfg == k) & S.ci.isin(alt.index)]; ff = F[(F.cfg == k) & F.ci.isin(alt.index)]
        rew = float(ss.reward.sum()); ch = float(ss.ch.sum())
        rows.append(dict(model=model, d=d, markets=len(ss), markets_with_stay=int((ss.stand_min > 0).sum()), reward=rew, fills=len(ff), fill_a=float(ff.pnl_a.sum()), fill_b=float(ff.pnl_b.sum()),
                         fill_c=float(ff.pnl_c.sum()), ch=ch, net_a=rew + float(ff.pnl_a.sum()), net_b=rew + float(ff.pnl_b.sum()), net_c=rew + float(ff.pnl_c.sum()),
                         net_c_per_ch=(rew + float(ff.pnl_c.sum())) / ch if ch > 0 else np.nan))
pd.DataFrame(rows).to_csv(RES + "/T4_selection_alt.csv", index=False)
print(pd.DataFrame(rows).round(3).to_string())
json.dump(out, open(RES + "/checks_extra.json", "w"), indent=1, default=str)
print(json.dumps(out, indent=1, default=str))
