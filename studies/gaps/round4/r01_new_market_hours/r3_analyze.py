"""R4-01 step C: marks (b),(c), age buckets, deciding numbers, tables, checks. usage: python3 -I r3_analyze.py
Reads data/round4_r01_new_market_hours/{rows_*,fills_*,facts.json,worklist,young_ci.json,replay/*}; writes out/*.csv, out/numbers.json, out/tables.md"""
import collections, datetime as dt, glob, json, os, sys, time
import numpy as np, pandas as pd, pyarrow.parquet as pq
import os as _os
LAB = _os.path.normpath(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "../../../..")); R0 = LAB + "/data/rewards_yield_map"; BLD = R0 + "/build"
OUT = LAB + "/data/round4_r01_new_market_hours"; RES = LAB + "/studies/gaps/round4/r01_new_market_hours/out"
os.makedirs(RES, exist_ok=True)
UTC = dt.timezone.utc
M0 = int(dt.datetime(2026, 11, 26, tzinfo=UTC).timestamp()) // 60
END = 4 * 1440 + 299            # last recorded minute index: 2026-11-30 04:59 UTC
DAYS = ["2026-11-26", "2026-11-27", "2026-11-28", "2026-11-29", "2026-11-30"]
BN = ["0-2h", "2-6h", "6-24h", "1-3d", ">3d"]
t0 = time.time()
facts = {int(k): v for k, v in json.load(open(OUT + "/facts.json")).items()}
params = json.load(open(R0 + "/params.json")); cands = json.load(open(R0 + "/candidates.json")); CIDS = sorted(cands)
young = json.load(open(OUT + "/young_ci.json")); YS = set(young)
NUM = {}


def eff(ci, di):
    p = params[CIDS[ci]]; di = min(di, 4)
    if di < 4 and DAYS[di] in p:
        return p[DAYS[di]]["msz"], p[DAYS[di]]["v"]
    ks = sorted(p); k = min(ks, key=lambda d: abs(DAYS.index(d) - di))
    return p[k]["msz"], p[k]["v"]


# ------------------------------------------------------------------ replay lookup
NCI = len(CIDS); NM = 5 * 1440
REP = {}
for f in sorted(glob.glob(OUT + "/replay/*.parquet")):
    d = pd.read_parquet(f)
    for ci, g in d.groupby("ci"):
        ci = int(ci)
        if ci not in REP:
            REP[ci] = dict(have=np.zeros(NM, bool), valid=np.zeros(NM, bool), abb=np.full(NM, -1, np.int16), aba=np.full(NM, 1001, np.int16))
        ix = g.minute_idx.values
        REP[ci]["have"][ix] = True; REP[ci]["valid"][ix] = g.valid.values; REP[ci]["abb"][ix] = g.abb.values; REP[ci]["aba"][ix] = g.aba.values
for r in REP.values():
    r["valid"][END + 1:] = False
print("replayed markets", len(REP), round(time.time() - t0), flush=True)


def mark_bc(F):
    """adds ps_b, ps_c, flags to a fills frame (ci, minute_idx, side, price, size)"""
    n = len(F)
    ps_b = np.zeros(n); ps_c = np.zeros(n); fl = {k: np.zeros(n, bool) for k in ("short", "nobook_b", "norep_b", "missing_c", "norep_c", "wide")}
    for n_, (ci, m0, side, price) in enumerate(zip(F.ci.values.tolist(), F.minute_idx.values.tolist(), F.side.values.tolist(), F.price.values.tolist())):
        r = REP.get(ci)
        # --- (b)
        jb = m0 + 1 + 1440; mk = None
        if jb > END:
            jb = END; fl["short"][n_] = True
        if r is None or not r["have"][max(jb, 0)]:
            fl["norep_b"][n_] = True; ps_b[n_] = 0.0
        else:
            ok = r["valid"] & (r["abb"] >= 0) & (r["aba"] <= 1000)
            lo = max(jb - 10, m0 + 1)
            idx = np.flatnonzero(ok[lo:jb + 1])
            if len(idx) == 0 and fl["short"][n_]:       # record ended earlier: the last one recorded
                idx = np.flatnonzero(ok[m0 + 1:jb + 1]); base = m0 + 1
            else:
                base = lo
            if len(idx) == 0:
                idx = np.flatnonzero(ok[m0 + 1:jb + 1]); base = m0 + 1      # last valid after the fill
            if len(idx) == 0:
                fl["nobook_b"][n_] = True; ps_b[n_] = 0.0
            else:
                j = base + int(idx[-1])
                mk = (int(r["abb"][j]) + int(r["aba"][j])) / 2000.0
                ps_b[n_] = (mk - price) if side == 0 else ((1.0 - mk) - price)
                if int(r["aba"][j]) - int(r["abb"][j]) > 20.0 * eff(ci, j // 1440)[1]:
                    fl["wide"][n_] = True
        # --- (c)
        jc = m0 + 1 + 120
        if r is None or jc > END or not r["have"][jc]:
            fl["norep_c"][n_] = True; fl["missing_c"][n_] = True; ps_c[n_] = -price
        else:
            lo = max(jc - 10, m0 + 1)
            okv = r["valid"] & ((r["abb"] >= 0) if side == 0 else (r["aba"] <= 1000))
            idx = np.flatnonzero(okv[lo:jc + 1])
            if len(idx) == 0:
                fl["missing_c"][n_] = True; ps_c[n_] = -price
            else:
                j = lo + int(idx[-1])
                ex = r["abb"][j] / 1000.0 if side == 0 else 1.0 - r["aba"][j] / 1000.0
                ps_c[n_] = ex - price
    F = F.copy(); F["ps_b"] = ps_b; F["ps_c"] = ps_c
    for k, v in fl.items():
        F["f_" + k] = v
    sz = F["size"].values
    F["pnl_b"] = ps_b * sz; F["pnl_c"] = ps_c * sz
    return F


def mark_a(F):
    vf = np.array([facts[i]["vf"] if facts[i]["vf"] is not None else np.nan for i in F.ci.values], float)
    ps = np.where(F.side.values == 0, vf - F.price.values, (1.0 - vf) - F.price.values)
    return np.nan_to_num(ps) * F["size"].values


def bucket(age_min):
    b = np.full(len(age_min), -1, np.int8)
    ok = age_min >= 0
    b[ok & (age_min < 120)] = 0; b[ok & (age_min >= 120) & (age_min < 360)] = 1
    b[ok & (age_min >= 360) & (age_min < 1440)] = 2; b[ok & (age_min >= 1440) & (age_min < 4320)] = 3; b[ok & (age_min >= 4320)] = 4
    return b


created_min = np.array([facts[i]["created"] / 60.0 if facts[i]["created"] else np.nan for i in range(NCI)])
FL = {}
for n in "PO":
    F = pd.read_parquet(f"{OUT}/fills_{n}.parquet")
    F = mark_bc(F)
    F["pnl_a"] = mark_a(F)
    cm = created_min[F.ci.values]
    F["age_min"] = (F.minute.values - cm)
    F["bucket"] = np.where(np.isnan(cm), -2, bucket(np.nan_to_num(F.age_min.values, nan=-1))).astype(int)
    F["young"] = F.ci.isin(YS)
    F["date"] = np.array(DAYS)[np.minimum((F.minute_idx.values // 1440), 4)]
    FL[n] = F
    F.to_csv(f"{OUT}/fills_marked_{n}.csv", index=False)
print("marked fills", round(time.time() - t0), flush=True)
RW = {}
for n in "PO":
    R = pd.read_parquet(f"{OUT}/rows_{n}.parquet")
    cm = created_min[R.ci.values]
    R["age_min"] = R.minute.values - cm
    R["bucket"] = np.where(np.isnan(cm), -2, bucket(np.nan_to_num(R.age_min.values, nan=-1))).astype(int)
    R["young"] = R.ci.isin(YS)
    R["midx"] = R.minute.values - M0
    R["date"] = np.array(DAYS)[R.midx.values // 1440]
    R["event"] = R.ci.map(lambda i: facts[i]["event"]).values
    RW[n] = R
P = RW["P"]; FP = FL["P"]
FP["event"] = FP.ci.map(lambda i: facts[i]["event"]).values

# ------------------------------------------------------------------ INCONCLUSIVE conditions
N1 = len(young)
yrows = P[P.young]
y06 = yrows[(yrows.age_min >= 0) & (yrows.age_min < 360)]
cov_valid = int(y06.valid_q.sum()); cov_rows = len(y06)
NUM["N1"] = N1
NUM["coverage_den_minutes"] = 360 * N1
NUM["coverage_valid_minutes"] = cov_valid
NUM["coverage_share"] = cov_valid / (360 * N1)
NUM["coverage_rows_in_tables_0_6h"] = cov_rows
umk = sorted(P.ci.unique().tolist())
miss_created = [c for c in umk if not facts[c]["created"]]
NUM["universe_markets"] = len(umk); NUM["createdAt_missing_markets"] = len(miss_created); NUM["createdAt_missing_share"] = len(miss_created) / len(umk)
# why not covered
tot_min = 360 * N1; in_tables = cov_rows
NUM["coverage_minutes_not_in_tables"] = tot_min - cov_rows
NUM["coverage_rows_invalid"] = cov_rows - cov_valid

# ------------------------------------------------------------------ deciding numbers
def net_block(R, F, mask_r, mask_f, mark="pnl_b"):
    rr = R[mask_r]; ff = F[mask_f]
    rew = float(rr.inc.sum()); fr = float(ff[mark].sum()); ch = float(rr.cap.sum() / 60.0)
    return rew, fr, rew + fr, ch


m6r = P.young & (P.age_min >= 0) & (P.age_min < 360)
m6f = FP.young & (FP.age_min >= 0) & (FP.age_min < 360)
R6, F6, NET6, CH6 = net_block(P, FP, m6r, m6f)
NUM.update(R6=R6, F6=F6, NET6=NET6, collateral_hours_6=CH6, NET6_per_ch=NET6 / CH6 if CH6 > 0 else float("nan"), fills_6=int(m6f.sum()))
for mk in ("pnl_a", "pnl_c"):
    NUM["F6_" + mk[-1]] = float(FP[m6f][mk].sum()); NUM["NET6_" + mk[-1]] = R6 + NUM["F6_" + mk[-1]]
old_r = (P.age_min >= 4320); old_f = (FP.age_min >= 4320)
Ro, Fo, NETo, CHo = net_block(P, FP, old_r, old_f)
NUM.update(OLD_reward=Ro, OLD_fills_b=Fo, OLD_net=NETo, OLD_collateral_hours=CHo, OLD_per_ch=NETo / CHo if CHo > 0 else float("nan"), OLD_fills=int(old_f.sum()))
NUM["ratio_NET6_ch_over_OLD"] = NUM["NET6_per_ch"] / NUM["OLD_per_ch"] if NUM["OLD_per_ch"] > 0 else float("nan")
# events
ev_r = P[m6r].groupby("event").inc.sum(); ev_f = FP[m6f].groupby("event").pnl_b.sum()
evn = pd.concat([ev_r, ev_f], axis=1).fillna(0.0); evn.columns = ["R6", "F6"]; evn["net"] = evn.R6 + evn.F6
allev = sorted({facts[c]["event"] for c in young})
evn = evn.reindex(allev).fillna(0.0)
evn.to_csv(f"{RES}/events_young.csv")
rng = np.random.default_rng(20261201)
idx = rng.integers(0, len(evn), size=(2000, len(evn)))
bs = evn.net.values[idx].sum(axis=1)
NUM.update(events_young=len(evn), boot_p5=float(np.percentile(bs, 5)), boot_p95=float(np.percentile(bs, 95)), boot_mean=float(bs.mean()),
           boot_share_negative=float((bs <= 0).mean()))
pos = evn.net[evn.net > 0]
NUM["max_event_share_positive"] = float(pos.max() / pos.sum()) if len(pos) else float("nan")
NUM["max_event"] = str(pos.idxmax()) if len(pos) else None
top = pos.sort_values(ascending=False)
NUM["top1_3_10_share_positive"] = [float(top.iloc[:k].sum() / pos.sum()) for k in (1, 3, 10)] if len(pos) else None
# model O sensitivity
RO = RW["O"]; FO = FL["O"]
m6rO = RO.young & (RO.age_min >= 0) & (RO.age_min < 360); m6fO = FO.young & (FO.age_min >= 0) & (FO.age_min < 360)
NUM["O_R6"] = float(RO[m6rO].inc.sum()); NUM["O_F6_b"] = float(FO[m6fO].pnl_b.sum()); NUM["O_NET6_b"] = NUM["O_R6"] + NUM["O_F6_b"]
NUM["O_fills_6"] = int(m6fO.sum()); NUM["O_collateral_hours_6"] = float(RO[m6rO].cap.sum() / 60.0)
NUM["O_NET6_a"] = NUM["O_R6"] + float(FO[m6fO].pnl_a.sum()); NUM["O_NET6_c"] = NUM["O_R6"] + float(FO[m6fO].pnl_c.sum())
# sensitivities for R6: one-maker, 1-USD rule per market-day
NUM["R6_oneMaker_C'"] = float(P[m6r].incS.sum())
md = P.groupby(["ci", "date"]).inc.sum().rename("mdraw")
yy = P[m6r].merge(md.reset_index(), on=["ci", "date"])
NUM["R6_after_1usd_rule_on_fullday_raw"] = float(yy[yy.mdraw >= 1.0].inc.sum())
# fills flags
f6 = FP[m6f]
NUM.update(fills6_short_horizon=int(f6.f_short.sum()), fills6_norep_b=int(f6.f_norep_b.sum()), fills6_nobook_b=int(f6.f_nobook_b.sum()),
           fills6_missing_c=int(f6.f_missing_c.sum()), fills6_wide=int(f6.f_wide.sum()))
NUM["F6_b_without_wide"] = float(f6[~f6.f_wide].pnl_b.sum()); NUM["NET6_b_without_wide"] = R6 + NUM["F6_b_without_wide"]
NUM["F6_b_wide_only"] = float(f6[f6.f_wide].pnl_b.sum())
allf = FP
NUM.update(fills_all=len(allf), fills_all_short=int(allf.f_short.sum()), fills_all_norep_b=int(allf.f_norep_b.sum()), fills_all_nobook_b=int(allf.f_nobook_b.sum()),
           fills_all_missing_c=int(allf.f_missing_c.sum()), fills_all_wide=int(allf.f_wide.sum()))
# halves (rows on 26-27 vs 28-29)
for nm, dd in (("h1_26_27", ["2026-11-26", "2026-11-27"]), ("h2_28_29", ["2026-11-28", "2026-11-29"])):
    r_ = float(P[m6r & P.date.isin(dd)].inc.sum()); f_ = float(FP[m6f & FP.date.isin(dd)].pnl_b.sum())
    NUM["half_" + nm] = dict(R6=r_, F6=f_, NET6=r_ + f_, fills=int((m6f & FP.date.isin(dd)).sum()))
# by day
bd = []
for d in DAYS[:4]:
    r_ = float(P[m6r & (P.date == d)].inc.sum()); f_ = float(FP[m6f & (FP.date == d)].pnl_b.sum())
    bd.append(dict(date=d, R6=r_, F6_b=f_, NET6=r_ + f_, fills=int((m6f & (FP.date == d)).sum()), markets=int(P[m6r & (P.date == d)].ci.nunique())))
pd.DataFrame(bd).to_csv(f"{RES}/young_by_day.csv", index=False)
NUM["max_day_share_of_NET6"] = max(x["NET6"] for x in bd) / NET6 if NET6 > 0 else None

# verdict
inc_reasons = []
if N1 < 30: inc_reasons.append(f"N1 {N1} < 30")
if NUM["coverage_share"] < 0.5: inc_reasons.append(f"coverage {NUM['coverage_share']:.4f} < 0.5")
if NUM["createdAt_missing_share"] > 0.2: inc_reasons.append("createdAt missing > 20%")
kill_reasons = []
if NET6 <= 0: kill_reasons.append("NET6 <= 0")
if NUM["boot_p5"] <= 0: kill_reasons.append("bootstrap p5 <= 0")
if NUM["max_event_share_positive"] > 0.5: kill_reasons.append("one event > 50% of positive net")
cand = (not kill_reasons) and NUM["OLD_per_ch"] > 0 and NUM["NET6_per_ch"] >= 3 * NUM["OLD_per_ch"]
NUM["verdict_inconclusive_reasons"] = inc_reasons; NUM["verdict_kill_reasons"] = kill_reasons
NUM["verdict_if_conditions_ignored_inconclusive"] = "KILL" if kill_reasons else ("CANDIDATE" if cand else "WEAK")
NUM["verdict"] = "INCONCLUSIVE" if inc_reasons else NUM["verdict_if_conditions_ignored_inconclusive"]
json.dump(NUM, open(f"{RES}/numbers.json", "w"), indent=1, default=str)
print(json.dumps(NUM, indent=1, default=str), flush=True)

# ------------------------------------------------------------------ table 1 (by age bucket), universe and young set
def t1(Rm, Fm, scope):
    rows = []
    for b in range(5):
        r = Rm[Rm.bucket == b]; f = Fm[Fm.bucket == b]
        sc = r[r.valid_s & ~r.comp0.isna()]
        ch = r.cap.sum() / 60.0
        rew = r.inc.sum()
        rows.append(dict(scope=scope, bucket=BN[b], rows_in_tables=len(r), valid_minutes=int(r.valid_q.sum()), scored_minutes=len(sc),
                         share_comp0_zero=float((sc.comp0 == 0).mean()) if len(sc) else np.nan, share_comp0_lt10=float((sc.comp0 < 10).mean()) if len(sc) else np.nan,
                         share_comph_zero=float((sc.comph == 0).mean()) if len(sc.comph.dropna()) else np.nan,
                         formula_reward=float(rew), fills=len(f), fill_result_a=float(f.pnl_a.sum()), fill_result_b=float(f.pnl_b.sum()), fill_result_c=float(f.pnl_c.sum()),
                         net_a=float(rew + f.pnl_a.sum()), net_b=float(rew + f.pnl_b.sum()), net_c=float(rew + f.pnl_c.sum()), collateral_hours=float(ch),
                         net_b_per_ch=float((rew + f.pnl_b.sum()) / ch) if ch > 0 else np.nan, net_a_per_ch=float((rew + f.pnl_a.sum()) / ch) if ch > 0 else np.nan,
                         net_c_per_ch=float((rew + f.pnl_c.sum()) / ch) if ch > 0 else np.nan))
    return rows


T1 = []
for n in "PO":
    Rm = RW[n]; Fm = FL[n]
    T1 += [dict(model=n, **x) for x in t1(Rm, Fm, "universe")] + [dict(model=n, **x) for x in t1(Rm[Rm.young], Fm[Fm.young], "young set")]
T1 = pd.DataFrame(T1); T1.to_csv(f"{RES}/T1_by_age_bucket.csv", index=False)
T5 = T1[T1.model == "P"][["scope", "bucket", "formula_reward"]].copy()
T5["share_of_scope_total"] = T5.formula_reward / T5.groupby("scope").formula_reward.transform("sum")
T5.to_csv(f"{RES}/T5_reward_share_by_age.csv", index=False)
print(T1[T1.model == "P"].to_string(), flush=True)
print(T5.to_string(), flush=True)

# negative age / clock checks
chk = {}
chk["rows_negative_age_universe"] = int(((P.age_min < 0)).sum()); chk["rows_negative_age_valid_q"] = int(((P.age_min < 0) & P.valid_q).sum()); chk["rows_negative_age_quoted"] = int(((P.age_min < 0) & P.quoted).sum()); chk["rows_no_clock"] = int((P.bucket == -2).sum())
fv = P[P.valid_q].groupby("ci").minute.min()
cr = pd.Series({c: facts[c]["created"] / 60.0 for c in fv.index if facts[c]["created"]})
chk["markets_first_valid_minute_before_createdAt_universe"] = int((fv.loc[cr.index] < cr).sum())
yfv = fv.loc[[c for c in young if c in fv.index]]; ycr = pd.Series({c: facts[c]["created"] / 60.0 for c in yfv.index})
chk["young_markets_first_valid_minute_before_createdAt"] = int((yfv < ycr).sum())
chk["young_first_valid_age_hours_quantiles"] = [float(x) for x in ((yfv - ycr) / 60.0).quantile([0, .1, .25, .5, .75, .9, 1]).values]
chk["young_first_valid_age_lt_6h"] = int(((yfv - ycr) / 60.0 < 6).sum()); chk["young_first_valid_age_lt_2h"] = int(((yfv - ycr) / 60.0 < 2).sum())
ypr = y06.groupby("ci").nprint.sum()
chk["young_markets_with_zero_prints_in_0_6h_rows"] = int((ypr == 0).sum()); chk["young_markets_with_rows_0_6h"] = int(len(ypr))
chk["young_markets_with_any_quoted_minute_0_6h"] = int(y06[y06.quoted].ci.nunique())
chk["young_markets_with_fill_0_6h"] = int(FP[m6f].ci.nunique())
json.dump(chk, open(f"{RES}/checks.json", "w"), indent=1)
print(json.dumps(chk, indent=1), flush=True)

# per young market and per fill csv
ym = []
for c in young:
    rr = P[(P.ci == c)]
    r6 = rr[(rr.age_min >= 0) & (rr.age_min < 360)]
    ff = FP[(FP.ci == c) & (FP.age_min >= 0) & (FP.age_min < 360)]
    ym.append(dict(ci=c, cid_prefix=CIDS[c][:10], event=facts[c]["event"], created_utc=dt.datetime.fromtimestamp(facts[c]["created"], UTC).strftime("%Y-%m-%d %H:%M"),
                   rate_first_valid=float(rr[rr.valid_q].sort_values("minute").R.iloc[0]) if rr.valid_q.any() else np.nan,
                   first_valid_age_h=float((rr[rr.valid_q].minute.min() - facts[c]["created"] / 60) / 60) if rr.valid_q.any() else np.nan,
                   rows_0_6h=len(r6), valid_0_6h=int(r6.valid_q.sum()), quoted_0_6h=int(r6.quoted.sum()), R6=float(r6.inc.sum()), collateral_hours_0_6h=float(r6.cap.sum() / 60.0),
                   fills_0_6h=len(ff), F6_a=float(ff.pnl_a.sum()), F6_b=float(ff.pnl_b.sum()), F6_c=float(ff.pnl_c.sum()), NET6_b=float(r6.inc.sum() + ff.pnl_b.sum())))
pd.DataFrame(ym).to_csv(f"{RES}/young_markets.csv", index=False)
fo = FP[FP.young][["ci", "event", "minute_idx", "side", "price", "size", "half", "age_min", "bucket", "pnl_a", "pnl_b", "pnl_c", "ps_a", "ps_b", "ps_c", "f_short", "f_wide", "f_nobook_b", "f_missing_c", "date"]].copy()
fo["age_min"] = fo.age_min.round(1)
fo.to_csv(f"{RES}/young_fills_P.csv", index=False)
fo = FL["O"][FL["O"].young][["ci", "event", "minute_idx", "side", "price", "size", "half", "age_min", "bucket", "pnl_a", "pnl_b", "pnl_c", "f_short", "f_wide", "date"]].copy(); fo["age_min"] = fo.age_min.round(1)
fo.to_csv(f"{RES}/young_fills_O.csv", index=False)

# ------------------------------------------------------------------ table 2 (Kaplan-Meier)
def km(times, events):
    t = np.asarray(times, float); e = np.asarray(events, bool)
    ut = np.unique(t[e]); S = 1.0; out = []
    for u in ut:
        n_risk = (t >= u).sum(); d = ((t == u) & e).sum()
        S *= 1 - d / n_risk; out.append((u, S))
    def q(p):
        for u, s in out:
            if s <= p:
                return u / 60.0
        return float("nan")
    return q(0.75), q(0.5), q(0.25)


T2 = []
for th in (10, 100):
    ts, es = [], []
    for c in young:
        r = P[(P.ci == c) & P.valid_s & ~P.comp0.isna()].sort_values("minute")
        if not len(r):
            continue
        hit = r[r.comp0 >= th]
        cm = facts[c]["created"] / 60.0
        if len(hit):
            ts.append(hit.minute.iloc[0] - cm); es.append(True)
        else:
            ts.append(r.minute.iloc[-1] - cm); es.append(False)
    q25, q50, q75 = km(ts, es)
    T2.append(dict(theta=th, markets=len(ts), events=int(sum(es)), censored=int(len(es) - sum(es)), q25_h_time_S_le_0_75=q25, median_h=q50, q75_h_time_S_le_0_25=q75))
pd.DataFrame(T2).to_csv(f"{RES}/T2_km.csv", index=False); print(pd.DataFrame(T2).to_string(), flush=True)

# ------------------------------------------------------------------ table 3 (creations)
rows = []
for c in young:
    rr = P[(P.ci == c) & P.valid_q].sort_values("minute")
    t = dt.datetime.fromtimestamp(facts[c]["created"], UTC)
    rows.append(dict(ci=c, date=t.strftime("%Y-%m-%d"), hour=t.hour, rate=float(rr.R.iloc[0])))
Y3 = pd.DataFrame(rows)
Y3.groupby("date").agg(markets=("ci", "size"), rate_sum=("rate", "sum")).reset_index().to_csv(f"{RES}/T3_by_day.csv", index=False)
Y3.groupby("hour").agg(markets=("ci", "size"), rate_sum=("rate", "sum")).reset_index().to_csv(f"{RES}/T3_by_hour.csv", index=False)
Y3.groupby(["date", "hour"]).agg(markets=("ci", "size"), rate_sum=("rate", "sum")).reset_index().to_csv(f"{RES}/T3_by_day_hour.csv", index=False)
print(Y3.groupby("date").agg(markets=("ci", "size"), rate_sum=("rate", "sum")).to_string(), flush=True)

# ------------------------------------------------------------------ table 4 (account)
YCOLS = ["ci", "minute", "R", "msz", "bb", "ba", "valid_q", "minbid0", "minbid1", "maxask0", "maxask1", "qbh", "qah", "in_bothh", "in_bidh", "in_askh", "sh_bothh", "sh_bidh", "sh_askh"]
parts = []
for d in DAYS[:4]:
    for j in range(3):
        parts.append(pq.read_table(f"{BLD}/min_{d}.s{j}.parquet", columns=YCOLS, filters=[("ci", "in", young)]).to_pandas())
Y = pd.concat(parts, ignore_index=True).sort_values(["ci", "minute"]).reset_index(drop=True); del parts
Y["midx"] = Y.minute.values - M0
Ysel = {c: g for c, g in Y.groupby("ci")}


def step(state, model_o, size, qb, qa, in_both, in_bid, in_ask, sh_both, sh_bid, sh_ask, mb0, mb1, ma0, ma1, R):
    net = state[0] - state[1]
    if net == 0:
        if not in_both: return 0.0, 0.0, ()
        bl = al = True
    elif net > 0:
        if not in_ask: return 0.0, 0.0, ()
        bl, al = False, True
    else:
        if not in_bid: return 0.0, 0.0, ()
        bl, al = True, False
    pb = qb / 1000.0; pn = (1000.0 - qa) / 1000.0
    cap = size * ((pb if bl else 0.0) + (pn if al else 0.0)) + state[4]
    if model_o:
        fb0 = bl and mb0 <= qb; fa0 = al and ma0 >= qa
    else:
        fb0 = bl and mb0 < qb; fa0 = al and ma0 > qa
    lb = bl and not fb0; la = al and not fa0
    sh = sh_both if (lb and la) else sh_bid if lb else sh_ask if la else 0.0
    inc = R / 1440.0 * sh
    if model_o:
        fb1 = lb and mb1 <= qb; fa1 = la and ma1 >= qa
    else:
        fb1 = lb and mb1 < qb; fa1 = la and ma1 > qa
    fills = []
    if fb0: fills.append((0, pb, size, 0))
    if fa0: fills.append((1, pn, size, 0))
    if fb1: fills.append((0, pb, size, 1))
    if fa1: fills.append((1, pn, size, 1))
    for side, p, z, _ in fills:
        state[side] += z
        if state[3] == 0 or state[2] == side:
            state[2] = side; state[3] += z; state[4] += z * p
        else:
            m = min(z, state[3]); state[5] += m
            state[4] -= state[4] * m / state[3]; state[3] -= m
            if z > m:
                state[2] = side; state[3] = z - m; state[4] = (z - m) * p
            elif state[3] <= 1e-9:
                state[3] = 0.0; state[4] = 0.0
    return inc, cap, fills


def account(model_o):
    st = {}; rew = []; fills = []; sel_log = []
    # standalone per-market per-minute inc/cap (same model) for the ranking, known before the hour
    Rm = RW["O" if model_o else "P"]; Rm = Rm[Rm.young & (Rm.quoted)]
    inc_by = {c: g for c, g in Rm.groupby("ci")}
    ageh = lambda c, h: (h * 60 + M0 - facts[c]["created"] / 60.0)
    for h in range(0, 4 * 24):
        h0 = h * 60
        cand = []
        for c in young:
            a = ageh(c, h)
            if not (0 <= a < 360):
                continue
            g = inc_by.get(c)
            if g is None: continue
            gp = g[(g.midx >= h0 - 60) & (g.midx < h0)]
            if not len(gp) or gp.cap.sum() <= 0: continue
            cand.append((float(gp.inc.sum() / (gp.cap.sum() / 60.0)), c))
        cand.sort(reverse=True)
        locked = sum(s[4] for c, s in st.items() if s[3] > 0)          # unpaired inventory, any market (cost stays locked)
        budget = 200.0 - locked
        chosen = []
        order = [x for x in cand if c_has_inv(st, x[1])] + [x for x in cand if not c_has_inv(st, x[1])]
        for rpc, c in order:
            g = Ysel.get(c)
            if g is None: continue
            gh = g[(g.midx >= h0) & (g.midx < h0 + 60)]
            if not len(gh): continue
            r0 = gh.iloc[0]
            if np.isnan(r0.qbh):                       # no placeable quote at the first minute: reserve the plain minimum collateral
                res = r0.msz * ((r0.bb + 1000 - r0.ba) / 1000.0)
            else:
                res = r0.msz * ((r0.qbh + 1000 - r0.qah) / 1000.0)
            s = st.get(c)
            inv_cost = s[4] if s and s[3] > 0 else 0.0
            need = res - (inv_cost if inv_cost > 0 else 0.0) * 0.0
            if c_has_inv(st, c):
                need = res / 2.0                      # one leg left to quote; its inventory cost is already counted in `locked`
            if need <= budget:
                chosen.append((c, gh)); budget -= need
        for c, gh in chosen:
            s = st.setdefault(c, [0.0, 0.0, 0, 0.0, 0.0, 0.0, 0])
            gg = gh[gh.valid_q & (gh.in_bothh | gh.in_bidh | gh.in_askh)]
            for r in gg.itertuples(index=False):
                a, cp, fl = step(s, model_o, float(r.msz), float(r.qbh), float(r.qah), r.in_bothh, r.in_bidh, r.in_askh, float(r.sh_bothh), float(r.sh_bidh), float(r.sh_askh),
                                 r.minbid0, r.minbid1, r.maxask0, r.maxask1, float(r.R))
                if cp > 0:
                    rew.append((c, int(r.midx), a, cp))
                    for side, p, z, half in fl:
                        fills.append((c, int(r.midx), side, p, z, half))
        sel_log.append((h, len(chosen), 200.0 - budget))
    return pd.DataFrame(rew, columns=["ci", "minute_idx", "inc", "cap"]), pd.DataFrame(fills, columns=["ci", "minute_idx", "side", "price", "size", "half"]), sel_log, st


def c_has_inv(st, c):
    s = st.get(c)
    return bool(s and s[3] > 0)


ACC = {}
for n, mo in (("P", False), ("O", True)):
    rw, fl, sl, st = account(mo)
    fl["minute"] = fl.minute_idx + M0
    if len(fl):
        fl = mark_bc(fl); fl["pnl_a"] = mark_a(fl)
    else:
        for k in ("pnl_a", "pnl_b", "pnl_c"): fl[k] = []
    rw["date"] = np.array(DAYS)[rw.minute_idx.values // 1440] if len(rw) else []
    if len(fl): fl["date"] = np.array(DAYS)[fl.minute_idx.values // 1440]
    rw["day_idx"] = rw.minute_idx // 1440
    mdr = rw.groupby(["ci", "date"]).inc.sum().rename("mdraw").reset_index()
    out = []
    for d in DAYS[:4]:
        r_ = rw[rw.date == d]; f_ = fl[fl.date == d] if len(fl) else fl
        m_ = mdr[mdr.date == d]
        r1 = float(m_[m_.mdraw >= 1.0].mdraw.sum())
        out.append(dict(model=n, date=d, reward=float(r_.inc.sum()), reward_after_1usd_rule=r1, fills=len(f_), fill_a=float(f_.pnl_a.sum()) if len(f_) else 0.0,
                        fill_b=float(f_.pnl_b.sum()) if len(f_) else 0.0, fill_c=float(f_.pnl_c.sum()) if len(f_) else 0.0,
                        collateral_hours=float(r_.cap.sum() / 60.0)))
    A = pd.DataFrame(out)
    for k in "abc":
        A["net_" + k] = A.reward + A["fill_" + k]
    ACC[n] = (A, sl, fl)
    A.to_csv(f"{RES}/T4_account_{n}_by_day.csv", index=False)
    fl.to_csv(f"{OUT}/account_fills_{n}.csv", index=False)
    pd.DataFrame(sl, columns=["hour_idx", "markets_held", "budget_used"]).to_csv(f"{OUT}/account_hours_{n}.csv", index=False)
    print(A.to_string(), flush=True)
    print("daily mean", A[["reward", "fill_a", "fill_b", "fill_c", "net_a", "net_b", "net_c"]].mean().round(3).to_dict(), "markets-hours", sum(x[1] for x in sl), flush=True)
accsum = {}
for n in "PO":
    A = ACC[n][0]
    accsum[n] = {c: float(A[c].mean()) for c in ["reward", "reward_after_1usd_rule", "fills", "fill_a", "fill_b", "fill_c", "net_a", "net_b", "net_c"]}
    accsum[n]["hours_with_a_market"] = int(sum(1 for x in ACC[n][1] if x[1] > 0)); accsum[n]["market_hours"] = int(sum(x[1] for x in ACC[n][1]))
    accsum[n]["mean_budget_used_when_held"] = float(np.mean([x[2] for x in ACC[n][1] if x[1] > 0])) if accsum[n]["hours_with_a_market"] else 0.0
json.dump(accsum, open(f"{RES}/T4_account_summary.json", "w"), indent=1)
print(json.dumps(accsum, indent=1), "done", round(time.time() - t0), flush=True)
