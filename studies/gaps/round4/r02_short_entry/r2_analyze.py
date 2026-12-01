"""R4-02 step 2: deciding numbers, verdict, tables, checks. Imports r1_stays (reruns the stays, 2 s) for its functions and data.
usage: python3 -I r2_analyze.py   -> out/*.csv, out/numbers.json"""
import json, os, sys
import numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import r1_stays as R

HERE = os.path.dirname(os.path.abspath(__file__)); RES = HERE + "/out"; os.makedirs(RES, exist_ok=True)
OUT = R.OUT
S = pd.read_parquet(OUT + "/stays.parquet"); F = pd.read_parquet(OUT + "/fills.parquet"); RQ = pd.read_parquet(OUT + "/rowsq.parquet")
CF = pd.read_csv(OUT + "/configs.csv", index_col="cfg")
young = R.young; facts = R.facts
NUM = {}


def cfg_id(name, model, d):
    return int(CF[(CF.name == name) & (CF.model == model) & (CF.d == d)].index[0])


DS = (0, 1, 2, 5, 15)


def agg(k, cis=None):
    s = S[S.cfg == k]; f = F[F.cfg == k]
    if cis is not None:
        s = s[s.ci.isin(cis)]; f = f[f.ci.isin(cis)]
    rew = float(s.reward.sum()); ch = float(s.ch.sum())
    fa, fb, fc = float(f.pnl_a.sum()), float(f.pnl_b.sum()), float(f.pnl_c.sum())
    return dict(markets=len(s), markets_with_stay=int((s.stand_min > 0).sum()), reward=rew, fills=len(f), fill_a=fa, fill_b=fb, fill_c=fc, ch=ch,
                net_a=rew + fa, net_b=rew + fb, net_c=rew + fc, net_c_per_ch=(rew + fc) / ch if ch > 0 else np.nan,
                stand_minutes=int(s.stand_min.sum()))


def event_nets(k, cis=None, mark="pnl_c"):
    s = S[S.cfg == k]; f = F[F.cfg == k]
    if cis is not None:
        s = s[s.ci.isin(cis)]; f = f[f.ci.isin(cis)]
    allev = sorted({facts[c]["event"] for c in (cis if cis is not None else young)})
    er = s.groupby("event").reward.sum(); ef = f.groupby("event")[mark].sum()
    e = pd.concat([er, ef], axis=1).reindex(allev).fillna(0.0); e.columns = ["reward", "fills"]; e["net"] = e.reward + e.fills
    return e


def boot(e):
    rng = np.random.default_rng(20261201)
    idx = rng.integers(0, len(e), size=(2000, len(e)))
    bs = e.net.values[idx].sum(axis=1)
    return float(np.percentile(bs, 5)), float(np.percentile(bs, 95)), float((bs <= 0).mean())


def concentration(e):
    pos = e.net[e.net > 0]
    if not len(pos):
        return None, None
    top = pos.sort_values(ascending=False)
    return float(pos.max() / pos.sum()), [float(top.iloc[:k].sum() / pos.sum()) for k in (1, 3, 10)]


# ---------------------------------------------------------------- INCONCLUSIVE condition: coverage of age 0-2 h
D = R.D
y02 = D[(D.age >= 0) & (D.age < 120)]
NUM["coverage_valid_minutes_0_2h"] = int(y02.valid_q.sum()); NUM["coverage_den"] = 120 * len(young)
NUM["coverage_share_0_2h"] = NUM["coverage_valid_minutes_0_2h"] / NUM["coverage_den"]
NUM["coverage_rows_in_tables_0_2h"] = int(len(y02)); NUM["coverage_rows_invalid_0_2h"] = int((~y02.valid_q).sum())
NUM["coverage_minutes_not_in_tables_0_2h"] = NUM["coverage_den"] - len(y02)
# ---------------------------------------------------------------- deciding numbers
kS = cfg_id("base", "P", 0); k6 = cfg_id("six", "P", 0); k5 = cfg_id("base", "P", 5)
aS = agg(kS); a6 = agg(k6); a5 = agg(k5)
NUM["NET_S"] = aS["net_c"]; NUM["NET_6"] = a6["net_c"]
NUM["NET_S_reward"] = aS["reward"]; NUM["NET_S_fill_c"] = aS["fill_c"]; NUM["NET_S_fills"] = aS["fills"]; NUM["NET_S_ch"] = aS["ch"]
NUM["NET_6_reward"] = a6["reward"]; NUM["NET_6_fill_c"] = a6["fill_c"]; NUM["NET_6_fills"] = a6["fills"]; NUM["NET_6_ch"] = a6["ch"]
NUM["NET_S_per_ch"] = aS["net_c_per_ch"]; NUM["NET_6_per_ch"] = a6["net_c_per_ch"]
NUM["ratio_per_ch"] = NUM["NET_S_per_ch"] / NUM["NET_6_per_ch"]
NUM["ratio_net"] = NUM["NET_S"] / NUM["NET_6"]
eS = event_nets(kS); eS.to_csv(RES + "/event_net_S_d0_P_c.csv", index_label="event")
e6 = event_nets(k6); e6.to_csv(RES + "/event_net_6h_P_c.csv", index_label="event")
NUM["boot_p5"], NUM["boot_p95"], NUM["boot_share_le0"] = boot(eS)
NUM["boot6_p5"], NUM["boot6_p95"], _ = boot(e6)
NUM["max_event_share_positive"], NUM["top_1_3_10_share"] = concentration(eS)
NUM["max_event"] = str(eS.net.idxmax())
NUM["max_event_share_positive_6h"], NUM["top_1_3_10_share_6h"] = concentration(e6)
NUM["NET_S_d5"] = a5["net_c"]
NUM["KEEP_5"] = a5["net_c"] / aS["net_c"] if aS["net_c"] > 0 else None
NUM["events"] = len(eS)
# ---------------------------------------------------------------- verdict, protocol order
inc = []
if NUM["coverage_share_0_2h"] < 0.5:
    inc.append("valid minutes cover under 50% of age 0-2 h")
kill = []
if NUM["NET_S"] <= 0: kill.append("NET_S <= 0")
if NUM["boot_p5"] <= 0: kill.append("5th percentile <= 0")
if NUM["max_event_share_positive"] is None or NUM["max_event_share_positive"] > 0.5: kill.append("one event > 50% of positive net")
if NUM["KEEP_5"] is None or NUM["KEEP_5"] < 0.40: kill.append("KEEP_5 < 0.40")
short = (not kill) and NUM["NET_S_per_ch"] >= 2 * NUM["NET_6_per_ch"] and NUM["NET_S"] >= 0.8 * NUM["NET_6"]
NUM["conditions"] = dict(
    INCONCLUSIVE_coverage=dict(value=NUM["coverage_share_0_2h"], threshold=0.5, fires=bool(inc)),
    KILL_NET_S_le_0=dict(value=NUM["NET_S"], fires=NUM["NET_S"] <= 0),
    KILL_p5_le_0=dict(value=NUM["boot_p5"], fires=NUM["boot_p5"] <= 0),
    KILL_event_share_gt_50=dict(value=NUM["max_event_share_positive"], fires=(NUM["max_event_share_positive"] or 1) > 0.5),
    KILL_KEEP5_lt_040=dict(value=NUM["KEEP_5"], fires=(NUM["KEEP_5"] is None or NUM["KEEP_5"] < 0.4)),
    SHORT_per_ch_ratio_ge_2=dict(value=NUM["ratio_per_ch"], fires=NUM["ratio_per_ch"] >= 2),
    SHORT_net_ge_080_of_6=dict(value=NUM["ratio_net"], fires=NUM["ratio_net"] >= 0.8))
NUM["verdict_inconclusive"] = inc; NUM["verdict_kill"] = kill
NUM["verdict"] = "INCONCLUSIVE" if inc else ("KILL" if kill else ("SHORT" if short else "SIX"))
print("VERDICT", NUM["verdict"], inc, kill, flush=True)

# ---------------------------------------------------------------- Table 1: every d, P and O
T1 = []
for model in ("P", "O"):
    for d in DS:
        T1.append(dict(model=model, d=d, **agg(cfg_id("base", model, d))))
    T1.append(dict(model=model, d="6h", **agg(cfg_id("six", model, 0))))
T1 = pd.DataFrame(T1); T1.to_csv(RES + "/T1_by_d.csv", index=False)
print(T1.round(3).to_string(), flush=True)
# ---------------------------------------------------------------- Table 2: minutes stayed, d=0 P
s0 = S[S.cfg == kS].copy()
s0.to_csv(RES + "/stays_d0_P.csv", index=False,
          columns=["ci", "event", "first_valid", "entry", "exit_x", "reason", "stand_min", "span_min", "first_quote_age", "reward", "ch", "nfills", "data_end"])
t2 = dict(markets=len(s0), markets_with_stay=int((s0.stand_min > 0).sum()), empty=int((s0.reason == "empty").sum()),
          by_competitor=int((s0.reason == "competitor").sum()), by_age=int((s0.reason == "age").sum()),
          age_stays_where_table_data_ended_first=int(((s0.reason == "age") & s0.data_end).sum()))
q = s0[s0.stand_min > 0].stand_min
t2.update({"stand_min_q%d" % p: float(np.percentile(q, p)) for p in (0, 10, 25, 50, 75, 90, 100)}, stand_min_mean=float(q.mean()), stand_min_total=int(q.sum()))
sp = s0[s0.span_min > 0].span_min
t2.update({"span_min_q%d" % p: float(np.percentile(sp, p)) for p in (0, 25, 50, 75, 100)})
t2["stays_ended_by_competitor_share_of_nonempty"] = t2["by_competitor"] / max(1, t2["markets_with_stay"]); t2["stays_ended_by_age_share_of_nonempty"] = t2["by_age"] / max(1, t2["markets_with_stay"])
bins = [0, 1, 5, 15, 30, 60, 90, 119, 121]
hist = pd.cut(q, bins=bins, right=False).value_counts().sort_index()
t2["hist_standing_minutes"] = {str(k): int(v) for k, v in hist.items()}
NUM["table2"] = t2
# stays by d reasons
rs = []
for model in ("P",):
    for d in DS:
        s = S[S.cfg == cfg_id("base", model, d)]
        rs.append(dict(d=d, empty=int((s.reason == "empty").sum()), competitor=int((s.reason == "competitor").sum()), age=int((s.reason == "age").sum()),
                       median_stand_min=float(s[s.stand_min > 0].stand_min.median()), mean_stand_min=float(s[s.stand_min > 0].stand_min.mean())))
pd.DataFrame(rs).to_csv(RES + "/T2_reasons_by_d.csv", index=False)
print(json.dumps(t2, indent=1), flush=True)
print(pd.DataFrame(rs).to_string(), flush=True)
# ---------------------------------------------------------------- Table 3: sensitivities
T3 = []
for nm in ("base", "theta1", "theta100", "age60", "age180"):
    for d in DS:
        a = agg(cfg_id(nm, "P", d)); T3.append(dict(variant=nm, d=d, **a))
T3 = pd.DataFrame(T3); T3.to_csv(RES + "/T3_sensitivities.csv", index=False)
print(T3[["variant", "d", "markets_with_stay", "reward", "fills", "fill_c", "ch", "net_c", "net_c_per_ch", "net_a", "net_b"]].round(3).to_string(), flush=True)
# sensitivity KEEP_5 and ratios per variant
sens = []
for nm in ("base", "theta1", "theta100", "age60", "age180"):
    a0 = agg(cfg_id(nm, "P", 0)); a5_ = agg(cfg_id(nm, "P", 5))
    sens.append(dict(variant=nm, NET_S=a0["net_c"], per_ch=a0["net_c_per_ch"], ratio_per_ch_vs_6h=a0["net_c_per_ch"] / NUM["NET_6_per_ch"], ratio_net_vs_6h=a0["net_c"] / NUM["NET_6"],
                     KEEP_5=a5_["net_c"] / a0["net_c"] if a0["net_c"] > 0 else None))
pd.DataFrame(sens).to_csv(RES + "/T3_sensitivity_ratios.csv", index=False)
print(pd.DataFrame(sens).round(3).to_string(), flush=True)
# ---------------------------------------------------------------- Table 4: selection row
first = D[D.valid_q].sort_values("minute").groupby("ci").first()
attr = pd.DataFrame(dict(rate=first.R, msz=first.msz)).reindex(young)
attr["created_utc"] = [pd.Timestamp(facts[c]["created"], unit="s") for c in young]
attr["hour"] = [t.hour for t in attr.created_utc]
attr["event"] = [facts[c]["event"] for c in young]
attr["event_young_n"] = attr.groupby("event").event.transform("count")
attr["created_date"] = [str(t.date()) for t in attr.created_utc]
sel = attr[((attr.hour >= 22) | (attr.hour < 10)) & (attr.event_young_n >= 6) & (attr.rate < 60) & (attr.msz == 20)]
SEL = list(sel.index)
NUM["selection_markets"] = len(SEL); NUM["selection_events"] = int(sel.event.nunique())
# alternative reading, count only: event size = markets of the event in the minute-table universe
import pyarrow.parquet as pq
uni = pd.read_parquet(R.IN + "/rows_P.parquet", columns=["ci"]).ci.unique()
ev_u = pd.Series([facts[int(c)]["event"] for c in uni]).value_counts()
attr["event_universe_n"] = attr.event.map(ev_u)
alt = attr[((attr.hour >= 22) | (attr.hour < 10)) & (attr.event_universe_n >= 6) & (attr.rate < 60) & (attr.msz == 20)]
NUM["selection_alt_universe_event_size_markets_count_only"] = len(alt)
T4 = []
for model in ("P", "O"):
    for d in DS:
        T4.append(dict(model=model, d=d, **agg(cfg_id("base", model, d), SEL)))
    T4.append(dict(model=model, d="6h", **agg(cfg_id("six", model, 0), SEL)))
T4 = pd.DataFrame(T4); T4.to_csv(RES + "/T4_selection.csv", index=False)
sel.drop(columns=["created_utc"]).to_csv(RES + "/T4_selection_markets.csv", index_label="ci")
print("SELECTION", len(SEL), "events", NUM["selection_events"], "alt count", len(alt), flush=True)
print(T4.round(3).to_string(), flush=True)
# ---------------------------------------------------------------- Table 5: by creation day and without the burst
T5 = []
for day in ("2026-11-26", "2026-11-27"):
    cis = list(attr[attr.created_date == day].index)
    for d in DS:
        T5.append(dict(scope="created " + day, d=d, **agg(cfg_id("base", "P", d), cis)))
    T5.append(dict(scope="created " + day, d="6h", **agg(cfg_id("six", "P", 0), cis)))
burst_mk = [c for c in young if pd.Timestamp(facts[c]["created"], unit="s").strftime("%Y-%m-%d %H:%M") in ("2026-11-26 00:47", "2026-11-26 02:27")]
burst_ev = sorted({facts[c]["event"] for c in burst_mk})
NUM["burst_markets_created_in_the_two_minutes"] = len(burst_mk); NUM["burst_events"] = burst_ev
burst_all = [c for c in young if facts[c]["event"] in burst_ev]
NUM["burst_events_count"] = len(burst_ev); NUM["burst_all_markets_of_these_events"] = len(burst_all)
rest = [c for c in young if c not in set(burst_all)]
for d in DS:
    T5.append(dict(scope="without the burst events", d=d, **agg(cfg_id("base", "P", d), rest)))
T5.append(dict(scope="without the burst events", d="6h", **agg(cfg_id("six", "P", 0), rest)))
for d in DS:
    T5.append(dict(scope="burst events only", d=d, **agg(cfg_id("base", "P", d), burst_all)))
T5 = pd.DataFrame(T5); T5.to_csv(RES + "/T5_by_day_and_burst.csv", index=False)
print(T5.round(3).to_string(), flush=True)
# without burst: bootstrap p5 and KEEP_5, and the verdict-style numbers (descriptive)
eR = event_nets(kS, rest); a0r = agg(kS, rest); a5r = agg(k5, rest); a6r = agg(k6, rest)
p5r, p95r, _ = boot(eR)
NUM["without_burst"] = dict(markets=len(rest), events=len(eR), NET_S=a0r["net_c"], NET_6=a6r["net_c"], per_ch_S=a0r["net_c_per_ch"], per_ch_6=a6r["net_c_per_ch"],
                            KEEP_5=a5r["net_c"] / a0r["net_c"] if a0r["net_c"] > 0 else None, p5=p5r, p95=p95r, max_event_share=concentration(eR)[0])
# chronological halves = creation days
NUM["halves_by_creation_day"] = {day: dict(NET_S=agg(kS, list(attr[attr.created_date == day].index))["net_c"], NET_6=agg(k6, list(attr[attr.created_date == day].index))["net_c"])
                                 for day in ("2026-11-26", "2026-11-27")}
# ---------------------------------------------------------------- per-fill csv (d=0 P stay), per-event csv already
fc = F[F.cfg == kS].copy()
fc["age"] = fc.age.round(2)
fc[["ci", "event", "minute_idx", "side", "price", "size", "half", "age", "pnl_a", "pnl_b", "pnl_c", "f_missing_c", "f_wide", "f_short"]].to_csv(RES + "/fills_d0_P.csv", index=False)
fc6 = F[F.cfg == k6].copy(); fc6["age"] = fc6.age.round(2)
fc6[["ci", "event", "minute_idx", "side", "price", "size", "half", "age", "pnl_a", "pnl_b", "pnl_c", "f_missing_c", "f_wide"]].to_csv(RES + "/fills_6h_P.csv", index=False)
# per-market all d (compact) for the auditor
S[S.name == "base"][["cfg", "model", "d", "ci", "event", "entry", "exit_x", "reason", "stand_min", "span_min", "reward", "ch", "nfills"]].to_csv(RES + "/stays_all_d_base.csv", index=False)

# ---------------------------------------------------------------- untrustworthiness checks
CHK = {}
# (i) look-ahead: independent exit-minute scan and perturbation
mism = 0; n = 0; changed_when_tm1_removed = 0; unchanged_when_future_wiped = 0; changed_when_future_wiped = 0; n_comp = 0
for ci in young:
    for d in DS:
        rows, fills, info = R.stay(ci, False, d, 10, 120)
        # slow scan
        f0 = R.FIRST[ci]
        if f0 is None:
            continue
        e = f0 + d; dn = R.DENSE[ci]; x2 = None
        t = e
        while t - R.M0 < R.NM:
            v = dn[t - 1 - R.M0]
            if (not np.isnan(v)) and v >= 10:
                x2 = t; break
            t += 1
        n += 1
        if x2 != info["exit_x"]:
            mism += 1
        if info["exit_x"] is not None and info["reason"] == "competitor":
            n_comp += 1; x = info["exit_x"]
            saved = dn.copy()
            dn[x - R.M0:] = 1e9                       # wipe minute x and later: exit must not move
            r2_, f2_, i2 = R.stay(ci, False, d, 10, 120)
            if i2["exit_x"] == x and r2_ == rows and f2_ == fills: unchanged_when_future_wiped += 1
            else: changed_when_future_wiped += 1
            dn[:] = saved
            dn[x - R.M0:] = np.nan                    # and with the later scores missing
            r3_, f3_, i3 = R.stay(ci, False, d, 10, 120)
            if not (i3["exit_x"] == x and r3_ == rows and f3_ == fills): changed_when_future_wiped += 1
            dn[:] = saved
            dn[x - 1 - R.M0] = np.nan                 # remove minute x-1: the exit must move (it depends on t-1)
            r4_, f4_, i4 = R.stay(ci, False, d, 10, 120)
            if i4["exit_x"] != x: changed_when_tm1_removed += 1
            dn[:] = saved
CHK["lookahead"] = dict(stays_checked=n, independent_scan_mismatches=mism, competitor_exit_stays=n_comp, unchanged_when_minutes_ge_x_replaced=unchanged_when_future_wiped,
                        changed_when_minutes_ge_x_replaced=changed_when_future_wiped, exit_moved_when_minute_x_minus_1_removed=changed_when_tm1_removed)
# the trigger score at the exit: comp0 of x-1 and, for information, of x
xs = s0[s0.reason == "competitor"]
CHK["exit_score_at_x_minus_1_min"] = float(np.min([R.DENSE[c][int(x) - 1 - R.M0] for c, x in zip(xs.ci, xs.exit_x)])) if len(xs) else None
CHK["exit_stays_competitor_d0"] = int(len(xs))
# (ii) pool live from the first valid minute: split of reward and net by market age
rq0 = RQ[RQ.cfg == kS]; f0_ = F[F.cfg == kS]
bins_age = [(0, 30), (30, 60), (60, 1e9)]
split = []
for lo, hi in bins_age:
    r = rq0[(rq0.age >= lo) & (rq0.age < hi)]; f = f0_[(f0_.age >= lo) & (f0_.age < hi)]
    split.append(dict(age_from=lo, age_to=hi if hi < 1e8 else None, reward=float(r.inc.sum()), fills=len(f), fill_c=float(f.pnl_c.sum()), net_c=float(r.inc.sum() + f.pnl_c.sum()), ch=float(r.cap.sum() / 60)))
CHK["split_by_market_age_d0"] = split
# reward stay minutes from entry
# without the first 30 and 60 minutes of age (descriptive): reward and fills at c from that age on
for cut in (30, 60):
    r = rq0[rq0.age >= cut]; f = f0_[f0_.age >= cut]
    CHK[f"d0_from_age_{cut}min"] = dict(reward=float(r.inc.sum()), fill_c=float(f.pnl_c.sum()), net_c=float(r.inc.sum() + f.pnl_c.sum()), ch=float(r.cap.sum() / 60))
    r6_ = RQ[(RQ.cfg == k6) & (RQ.age >= cut)]; f6_ = F[(F.cfg == k6) & (F.age >= cut)]
    CHK[f"sixh_from_age_{cut}min"] = dict(reward=float(r6_.inc.sum()), fill_c=float(f6_.pnl_c.sum()), net_c=float(r6_.inc.sum() + f6_.pnl_c.sum()), ch=float(r6_.cap.sum() / 60))
# markets whose first valid minute is on a later UTC date than createdAt (the configuration starts the next day)
late = [c for c in young if pd.Timestamp(R.FIRST[c] * 60, unit="s").date() > pd.Timestamp(facts[c]["created"], unit="s").date()]
CHK["young_markets_first_valid_on_later_date_than_created"] = len(late)
CHK["of_which_with_empty_stay_d0"] = int(s0[s0.ci.isin(late)].reason.eq("empty").sum())
fa_ = (np.array([(R.FIRST[c] - R.created_min[c]) for c in young]))
CHK["first_valid_age_min_quantiles_0_10_25_50_75_90_100"] = [float(np.percentile(fa_, p)) for p in (0, 10, 25, 50, 75, 90, 100)]
CHK["markets_first_valid_age_ge_120min"] = int((fa_ >= 120).sum())
# (v) thin book at mark (c)
fS = F[F.cfg == kS]
CHK["mark_c_d0_fills"] = len(fS); CHK["mark_c_missing_exit_bid_fills"] = int(fS.f_missing_c.sum()); CHK["mark_c_missing_valued_at_price_paid_loss"] = float(fS[fS.f_missing_c].pnl_c.sum())
CHK["NET_S_if_missing_c_valued_at_zero_result"] = NUM["NET_S"] - float(fS[fS.f_missing_c].pnl_c.sum())
CHK["mark_b_wide_book_fills_d0"] = int(fS.f_wide.sum()); CHK["mark_b_short_horizon_fills_d0"] = int(fS.f_short.sum()); CHK["mark_b_nobook_fills_d0"] = int(fS.f_nobook_b.sum())
f6x = F[F.cfg == k6]
CHK["sixh_missing_exit_bid_fills"] = int(f6x.f_missing_c.sum()); CHK["sixh_fills"] = len(f6x)
# exit bid width: fills whose exit bid is a thin or far-away price: result per fill at c
CHK["mark_c_d0_fills_with_c_result_below_minus_0_10_per_share"] = int(((fS.ps_c) < -0.10).sum())
# fills of the stay inside / after exit: share of fills in the first 30 minutes etc
CHK["d0_fills_by_age_bucket"] = {"0-30": int((fS.age < 30).sum()), "30-60": int(((fS.age >= 30) & (fS.age < 60)).sum()), "60-120": int(((fS.age >= 60) & (fS.age < 120)).sum())}
CHK["sixh_fills_by_age_bucket"] = {"0-30": int((f6x.age < 30).sum()), "30-120": int(((f6x.age >= 30) & (f6x.age < 120)).sum()), "120-360": int((f6x.age >= 120).sum())}
CHK["sixh_net_c_split"] = dict(first_120min_reward=float(RQ[(RQ.cfg == k6) & (RQ.age < 120)].inc.sum()), first_120min_fill_c=float(f6x[f6x.age < 120].pnl_c.sum()),
                                 after_120_reward=float(RQ[(RQ.cfg == k6) & (RQ.age >= 120)].inc.sum()), after_120_fill_c=float(f6x[f6x.age >= 120].pnl_c.sum()))
# reward at d0 by market vs the 6h stay in the same 120 minutes (the two should be identical where no competitor exit happened)
CHK["d0_vs_6h_within_120min_reward_diff"] = float(rq0.inc.sum() - RQ[(RQ.cfg == k6) & (RQ.age < 120)].inc.sum())
# markets with positive/negative net at d0
mnet = s0.set_index("ci").reward.copy()
fm = F[F.cfg == kS].groupby("ci").pnl_c.sum()
mn = (mnet + fm.reindex(mnet.index).fillna(0.0))
CHK["d0_markets_positive_net"] = int((mn > 0).sum()); CHK["d0_markets_negative_net"] = int((mn < 0).sum()); CHK["d0_markets_zero_net"] = int((mn == 0).sum())
pd.DataFrame(dict(ci=mn.index, event=[facts[c]["event"] for c in mn.index], net_c=mn.values)).to_csv(RES + "/market_net_d0_P_c.csv", index=False)
# model O verdict-style numbers
kO = cfg_id("base", "O", 0); k6O = cfg_id("six", "O", 0)
eO = event_nets(kO); p5O, p95O, _ = boot(eO)
aO = agg(kO); a6O = agg(k6O); a5O = agg(cfg_id("base", "O", 5))
NUM["model_O"] = dict(NET_S=aO["net_c"], NET_6=a6O["net_c"], per_ch_S=aO["net_c_per_ch"], per_ch_6=a6O["net_c_per_ch"], KEEP_5=a5O["net_c"] / aO["net_c"] if aO["net_c"] > 0 else None,
                      p5=p5O, p95=p95O, max_event_share=concentration(eO)[0])
NUM["checks"] = CHK
json.dump(NUM, open(RES + "/numbers.json", "w"), indent=1, default=str)
print(json.dumps(NUM, indent=1, default=str), flush=True)
