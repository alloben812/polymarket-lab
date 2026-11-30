"""RND1-03 step 2: T1-T5, decision, concentration, halves, sensitivities.
usage: python3 -I r3_tables.py        (needs r1_prep.py output in data/r03_empty_band_age/)
Writes out/*.csv and out/numbers.json.
"""
import glob, json, os
import numpy as np, pandas as pd, pyarrow.parquet as pq
import os as _os
REPO = _os.path.abspath(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "../../../.."))

OUT = REPO + "/data/r03_empty_band_age"
RES = REPO + "/studies/gaps/round1/r03_empty_band_age/out"
MAIN = REPO + "/studies/gaps/rewards_yield_map/out"
RYM = REPO + "/data/rewards_yield_map"
DAYS = ["2026-11-26", "2026-11-27", "2026-11-28", "2026-11-29", "2026-11-30"]
DN = {d: i for i, d in enumerate(DAYS)}
AGE_EDGES = [0, 6, 24, 72, 1e9]
AGE_LAB = ["0-6h", "6-24h", "1-3d", ">3d"]
FR = {}
for d in DAYS:
    f = f"{OUT}/frame_{d}.parquet"
    if os.path.exists(f):
        df = pq.read_table(f).to_pandas()
        df["d"] = np.int8(DN[d])
        FR[d] = df
ST = pd.read_parquet(OUT + "/starts.parquet")
NUM = {}


def spec_frame(name):
    """concatenate frames with columns use / comp for a spec; day 30 kept separate (index 4)."""
    out = []
    for d, f in FR.items():
        g = f[["ci", "minute", "mod", "d", "R", "nprint", "event", "age1_h", "age2_h", "shh", "okh", "live", "valid", "placeable", "validh", "comp0", "comph"]].copy()
        if name == "base":
            g["use"] = g.valid; g["comp"] = g.comp0
        elif name == "live":
            g["use"] = g.valid & g.live; g["comp"] = g.comp0
        elif name == "placeable":
            g["use"] = g.placeable; g["comp"] = g.comp0
        elif name == "comph":
            g["use"] = g.validh; g["comp"] = g.comph
        elif name == "placeable_h":
            g["use"] = g.validh & g.okh; g["comp"] = g.comph
        else:
            raise ValueError(name)
        out.append(g)
    A = pd.concat(out, ignore_index=True)
    A["emp"] = A.use & (A.comp == 0)
    A["near"] = A.use & (A.comp > 0) & (A.comp < 10)
    A["con"] = A.use & (A.comp >= 10)
    return A


def ageclass(a):
    return pd.cut(a, AGE_EDGES, labels=AGE_LAB, right=False)


def km(times, ev):
    t = np.asarray(times, float); e = np.asarray(ev, bool)
    if len(t) == 0:
        return dict(n=0, events=0, median_h=np.nan, S1h=np.nan, S6h=np.nan, S24h=np.nan)
    o = np.argsort(t, kind="stable"); t = t[o]; e = e[o]
    S = 1.0; surv = []
    ut = np.unique(t[e])
    for u in ut:
        nrisk = (t >= u).sum(); dd = ((t == u) & e).sum()
        S *= 1 - dd / nrisk; surv.append((u, S))
    surv = np.array(surv) if surv else np.zeros((0, 2))
    med = np.nan
    if len(surv):
        w = np.flatnonzero(surv[:, 1] <= 0.5)
        if len(w):
            med = surv[w[0], 0]

    def at(h):
        if not len(surv):
            return 1.0
        w = np.flatnonzero(surv[:, 0] <= h)
        return float(surv[w[-1], 1]) if len(w) else 1.0
    return dict(n=int(len(t)), events=int(e.sum()), median_h=float(med), S1h=at(1), S6h=at(6), S24h=at(24))


def top_share(df, col, w=None):
    g = df.groupby(col).size().sort_values(ascending=False) if w is None else df.groupby(col)[w].sum().sort_values(ascending=False)
    tot = g.sum()
    return {f"top{k}": float(g.head(k).sum() / tot) if tot else np.nan for k in (1, 3, 10)} | {"clusters": int(len(g))}


def t1(A, label):
    rows = []
    for clock, col in ((1, "age1_h"), (2, "age2_h")):
        B = A[A.use & ~np.isnan(A[col])].copy()
        B["ac"] = ageclass(B[col])
        B = B[B.ac.notna()]
        for dname, sel in [(d, B.d == DN[d]) for d in DAYS] + [("pooled26-29", B.d <= 3)]:
            S = B[sel]
            for ac in AGE_LAB:
                s = S[S.ac == ac]
                n = len(s)
                if n == 0:
                    rows.append(dict(clock=clock, day=dname, age=ac, valid_min=0)); continue
                Rs = s.R.values.astype(float)
                rows.append(dict(clock=clock, day=dname, age=ac, valid_min=n, empty_min=int(s.emp.sum()), near_min=int(s.near.sum()),
                                 empty_share_min=s.emp.mean(), near_share_min=s.near.mean(),
                                 empty_share_rate=(Rs * s.emp.values).sum() / Rs.sum(), near_share_rate=(Rs * s.near.values).sum() / Rs.sum(),
                                 markets=int(s.ci.nunique())))
    T = pd.DataFrame(rows)
    T.to_csv(f"{RES}/T1_age_shares_{label}.csv", index=False)
    return T


def decision_A2_A3(A, label):
    """minute-weighted pooled numbers on days 26-29 plus rate-weighted and halves"""
    r = {}
    B = A[A.use & (A.d <= 3) & ~np.isnan(A.age1_h)].copy()
    B["young"] = B.age1_h < 24

    def share(S, w=None):
        if len(S) == 0:
            return np.nan
        if w is None:
            return float(S.emp.mean())
        return float((S.R * S.emp).sum() / S.R.sum())
    for nm, sel in (("pooled", B.d <= 3), ("half1_26_27", B.d <= 1), ("half2_28_29", (B.d >= 2) & (B.d <= 3))) + tuple((f"day{26+i}", B.d == i) for i in range(4)):
        S = B[sel]
        y, o = S[S.young], S[~S.young]
        r[nm] = dict(young_valid_min=int(len(y)), old_valid_min=int(len(o)), young_empty_min=int(y.emp.sum()), old_empty_min=int(o.emp.sum()),
                     young_share_min=share(y), old_share_min=share(o), young_share_rate=share(y, 1), old_share_rate=share(o, 1))
        r[nm]["ratio_min"] = r[nm]["young_share_min"] / r[nm]["old_share_min"] if r[nm]["old_share_min"] else np.nan
        r[nm]["ratio_rate"] = r[nm]["young_share_rate"] / r[nm]["old_share_rate"] if r[nm]["old_share_rate"] else np.nan
        r[nm]["young_markets"] = int(y.ci.nunique()); r[nm]["young_events"] = int(y.event.nunique())
    # market-day print status
    pdy = A[A.d <= 3].groupby(["ci", "d"]).nprint.sum().rename("npr").reset_index()
    pdy["print_day"] = pdy.npr > 0
    E = A[A.emp & (A.d <= 3)].merge(pdy[["ci", "d", "print_day"]], on=["ci", "d"], how="left")
    r3 = {}
    for nm, sel in (("pooled", E.d <= 3), ("half1_26_27", E.d <= 1), ("half2_28_29", E.d >= 2)) + tuple((f"day{26+i}", E.d == i) for i in range(4)):
        S = E[sel]
        r3[nm] = dict(empty_min=int(len(S)), empty_min_noprint=int((~S.print_day).sum()), share_min_noprint=float((~S.print_day).mean()) if len(S) else np.nan,
                      share_rate_noprint=float((S.R * (~S.print_day)).sum() / S.R.sum()) if len(S) else np.nan)
    r["A3"] = r3
    r["conc_empty_events"] = top_share(E[E.d <= 3], "event")
    yE = B[B.young & B.emp]
    r["conc_young_empty_events"] = top_share(yE, "event")
    r["conc_empty_markets"] = top_share(E[E.d <= 3], "ci")
    r["conc_young_empty_markets"] = top_share(yE, "ci")
    return r


def mdays(A):
    """class of market-days (median of comp over use minutes)"""
    B = A[A.use & (A.d <= 3)]
    g = B.groupby(["ci", "d"]).agg(med=("comp", "median"), n=("comp", "size"), R=("R", "first"), event=("event", "first")).reset_index()
    g["cls"] = np.where(g.med == 0, "empty", np.where(g.med < 10, "near", "contested"))
    return g


def persistence(M, label):
    r = {}
    K = M.set_index(["ci", "d"])
    rows = []
    out = {}
    for k in (1, 2, 3):
        a = M[M.d + k <= 3][["ci", "d", "cls", "R"]].rename(columns={"cls": "c0", "R": "R0"})
        b = M[["ci", "d", "cls"]].rename(columns={"d": "d2", "cls": "c1"}); a["d2"] = a.d + k
        j = a.merge(b, on=["ci", "d2"], how="inner")
        e = j[j.c0 == "empty"]
        for nm, sel in (("pooled", slice(None)),) + tuple((f"d{26+i}", e.d == i) for i in range(4)):
            s = e if nm == "pooled" else e[sel]
            if len(s):
                out[(k, nm)] = dict(base_md=int(len(s)), still_empty=int((s.c1 == "empty").sum()), share_unw=float((s.c1 == "empty").mean()),
                                    share_w=float(((s.c1 == "empty") * s.R0).sum() / s.R0.sum()))
        # first half / second half for k = 1
        if k == 1:
            for nm, s in (("half1_d26_27", e[e.d <= 1]), ("half2_d28", e[e.d == 2])):
                if len(s):
                    out[(k, nm)] = dict(base_md=int(len(s)), still_empty=int((s.c1 == "empty").sum()), share_unw=float((s.c1 == "empty").mean()),
                                        share_w=float(((s.c1 == "empty") * s.R0).sum() / s.R0.sum()))
        if k == 1:
            for nm, jj in [("pooled", j)] + [(f"d{26+i}->d{27+i}", j[j.d == i]) for i in range(3)]:
                for w in ("unw", "w"):
                    wt = np.ones(len(jj)) if w == "unw" else jj.R0.values.astype(float)
                    P = pd.crosstab(jj.c0, jj.c1, values=wt, aggfunc="sum").reindex(index=["empty", "near", "contested"], columns=["empty", "near", "contested"]).fillna(0)
                    N = pd.crosstab(jj.c0, jj.c1).reindex(index=["empty", "near", "contested"], columns=["empty", "near", "contested"]).fillna(0)
                    for c0 in P.index:
                        tot = P.loc[c0].sum()
                        rows.append(dict(pair=nm, weight=w, from_class=c0, n_md=int(N.loc[c0].sum()), to_empty=P.loc[c0, "empty"] / tot if tot else np.nan,
                                         to_near=P.loc[c0, "near"] / tot if tot else np.nan, to_contested=P.loc[c0, "contested"] / tot if tot else np.nan))
    pd.DataFrame(rows).to_csv(f"{RES}/T3_transition_{label}.csv", index=False)
    pr = pd.DataFrame([dict(k=k, which=nm, **v) for (k, nm), v in out.items()])
    pr.to_csv(f"{RES}/T3_persistence_{label}.csv", index=False)
    return pr


def t2(A, label):
    """configurations with start inside the record"""
    S = ST[ST.day.isin(DAYS[:4])].copy()
    S["d"] = S.day.map(DN).astype(np.int8)
    B = A[A.use & (A.d <= 3)][["ci", "d", "minute", "comp"]].merge(S[["ci", "d", "start", "in_old", "old_start"]], on=["ci", "d"], how="left")
    B = B[B.start >= "2026-11-26"]
    B["o"] = (pd.to_datetime(B.start) - pd.Timestamp("1970-01-01")) // pd.Timedelta("1min")
    B10 = B.minute.where(B.comp >= 10); B100 = B.minute.where(B.comp >= 100)
    B = B.assign(m10=B10, m100=B100)
    g = B.groupby(["ci", "start"]).agg(fm=("minute", "min"), lm=("minute", "max"), e10=("m10", "min"), e100=("m100", "min"), o=("o", "first"),
                                       in_old=("in_old", "first"), old_start=("old_start", "first")).reset_index()
    ntot = len(g)
    g = g[(g.fm - g.o) < 1440]               # observed on the start date
    g["reconfig"] = g.old_start.notna() & (g.old_start < g.start)
    g["startd"] = g.start.str[8:].astype(int)
    res = {"configs_all_with_valid_minute": int(ntot), "configs_used_observed_on_start_date": int(len(g)), "excluded_not_observed_on_start_date": int(ntot - len(g))}
    rows = []
    subs = {"all": g, "fresh_not_reconfig": g[~g.reconfig], "start27_29": g[g.startd >= 27], "start26": g[g.startd == 26], "half1_start26_27": g[g.startd <= 27], "half2_start28_29": g[g.startd >= 28]}
    for nm, s in subs.items():
        for th, col in ((10, "e10"), (100, "e100")):
            ev = s[col].notna().values
            t = np.where(ev, s[col] - s.o, s.lm - s.o) / 60.0
            k = km(t, ev)
            rows.append(dict(subset=nm, theta=th, configs=k["n"], events=k["events"], median_h=k["median_h"], S_1h=k["S1h"], S_6h=k["S6h"], S_24h=k["S24h"],
                             frac_event_at_first_valid_hour=float(((t < 1) & ev).mean()) if len(s) else np.nan))
    T = pd.DataFrame(rows)
    T.to_csv(f"{RES}/T2_km_{label}.csv", index=False)
    g.to_csv(f"{OUT}/t2_configs_{label}.csv", index=False)
    return T, res


def t4(A, label):
    pdy = A.groupby(["ci", "d"]).nprint.sum().rename("npr").reset_index(); pdy["print_day"] = pdy.npr > 0
    E = A[A.emp].merge(pdy[["ci", "d", "print_day"]], on=["ci", "d"], how="left")
    rows = []
    for nm, sel in [(DAYS[i], E.d == i) for i in range(5) if i in set(E.d)] + [("pooled26-29", E.d <= 3)]:
        S = E[sel]
        for pr, s in (("no print that day", S[~S.print_day]), ("print day", S[S.print_day])):
            rows.append(dict(day=nm, status=pr, empty_min=int(len(s)), share_of_empty_min=len(s) / len(S) if len(S) else np.nan,
                             rate_sum=float(s.R.sum()), share_of_empty_rate=float(s.R.sum() / S.R.sum()) if len(S) else np.nan, markets=int(s.ci.nunique())))
    pd.DataFrame(rows).to_csv(f"{RES}/T4_print_{label}.csv", index=False)
    # print-flag cross-check against prints_ files
    chk = {}
    for di, d in enumerate(DAYS[:4]):
        pc = pd.concat([pq.read_table(f"{RYM}/build/prints_{d}.s{j}.parquet", columns=["ci"]).to_pandas() for j in range(3)])
        cnt = pc.groupby("ci").size()
        x = pdy[pdy.d == di].set_index("ci")
        flag_files = x.index.map(lambda c: cnt.get(c, 0) > 0)
        chk[d] = dict(market_days=int(len(x)), flag_mismatch=int((np.asarray(flag_files) != x.print_day.values).sum()))
    return pdy, chk


def account_net(M, pdy, label):
    rows = []
    for mod in ("P", "O"):
        for per in ("report", "choice"):
            rw = pd.read_csv(f"{MAIN}/account_reward_{per}_{mod}.csv")
            fl = pd.read_csv(f"{MAIN}/account_fills_{per}_{mod}.csv")
            n = rw.groupby(["ci", "date"]).reward.sum().rename("reward").to_frame().join(fl.groupby(["ci", "date"]).pnl.sum().rename("pnl"), how="outer").fillna(0).reset_index()
            n["net"] = n.reward + n.pnl
            n["d"] = n.date.map(DN).astype(np.int8)
            n = n.merge(M[["ci", "d", "cls", "med"]], on=["ci", "d"], how="left").merge(pdy[["ci", "d", "print_day"]], on=["ci", "d"], how="left")
            n["empty_cls"] = n.cls == "empty"
            for lab, sel in (("all", np.ones(len(n), bool)), ("empty class", n.empty_cls.values), ("not empty class", ~n.empty_cls.values)):
                s = n[sel]
                for pr, ss in (("no print", s[~s.print_day.fillna(False).astype(bool)]), ("print", s[s.print_day.fillna(False).astype(bool)])):
                    rows.append(dict(model=mod, period=per, md_class=lab, print_status=pr, account_md=int(len(ss)), reward=float(ss.reward.sum()), pnl=float(ss.pnl.sum()), net=float(ss.net.sum())))
    T = pd.DataFrame(rows)
    T.to_csv(f"{RES}/T4_account_net_{label}.csv", index=False)
    return T


def t5(A, label):
    """like universe"""
    nv = A[A.use & (A.d <= 3)].groupby(["ci", "d"]).size().unstack(fill_value=0).reindex(columns=range(4), fill_value=0)
    ok4 = nv[(nv >= 600).all(axis=1)].index
    h30 = A[(A.d == 4) & (A["mod"] < 300)]
    v30 = h30.groupby("ci").use.sum()
    like = set(ok4) & set(v30[v30 >= 180].index) if len(h30) else set()
    like4 = set(ok4)
    rows = []
    for tag, lk in (("like26-30", like), ("like26-29", like4)):
        for hrs in ("00-04h", "full day"):
            for d in range(5):
                if d == 4 and (hrs == "full day" or tag == "like26-29"):
                    continue
                S = A[(A.d == d) & A.ci.isin(lk)]
                if hrs == "00-04h":
                    S = S[S["mod"] < 300]
                if not len(S):
                    continue
                u = S[S.use]; ph = S[S.okh & (S.live if label == "live" else True)]
                rows.append(dict(universe=tag, hours=hrs, day=DAYS[d], markets=int(S.ci.nunique()), market_minutes=int(len(S)), valid_min=int(len(u)),
                                 empty_share_min=float(u.emp.mean()) if len(u) else np.nan,
                                 empty_share_rate=float((u.R * u.emp).sum() / u.R.sum()) if len(u) else np.nan,
                                 pool_share_min=float(ph.shh.mean()) if len(ph) else np.nan, pool_share_rate=float((ph.R * ph.shh).sum() / ph.R.sum()) if len(ph) else np.nan,
                                 pool_n=int(len(ph))))
    T = pd.DataFrame(rows)
    T.to_csv(f"{RES}/T5_day_type_{label}.csv", index=False)
    # decision B numbers (same hours, like26-30)
    b = {}
    X = T[(T.universe == "like26-30") & (T.hours == "00-04h")].set_index("day")
    if len(X) == 5:
        for key in ("empty_share_min", "pool_share_min", "empty_share_rate", "pool_share_rate"):
            avg = float(np.mean([X.loc[d, key] for d in DAYS[1:4]]))
            v = float(X.loc[DAYS[4], key])
            b[key] = dict(nov30=v, avg_27_29=avg, rel_diff=(v - avg) / avg if avg else np.nan)
        b["like_markets"] = int(len(like)); b["hours_30nov_available"] = 5
    return T, b


def main():
    for spec in ("base", "live", "placeable", "placeable_h", "comph"):
        A = spec_frame(spec)
        res = {}
        res["A2_A3"] = decision_A2_A3(A, spec)
        M = mdays(A)
        res["md_counts"] = {"market_days": int(len(M)), **{c: int((M.cls == c).sum()) for c in ("empty", "near", "contested")}}
        M.to_csv(f"{OUT}/mdays_{spec}.csv", index=False)
        pr = persistence(M, spec)
        res["persistence"] = pr.to_dict("records")
        T, r2 = t2(A, spec)
        res["T2"] = T.to_dict("records"); res["T2_counts"] = r2
        if spec in ("base", "live"):
            t1(A, spec)
            pdy, chk = t4(A, spec)
            res["print_flag_check"] = chk
            account_net(M, pdy, spec)
        T5, b = t5(A, spec)
        res["B"] = b
        NUM[spec] = res
        print(spec, "done", flush=True)
        del A
    json.dump(NUM, open(f"{RES}/numbers.json", "w"), indent=1, default=lambda o: None if o != o else (o.item() if hasattr(o, "item") else str(o)))


main()
