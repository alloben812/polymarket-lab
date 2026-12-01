"""Auditor checks: per-market stay comparison with executor's out/stays_d0_P.csv (read as data only), reward split by age,
paired event bootstrap of NET_S/NET_6, look-ahead perturbation. usage: python3 -I a2_checks.py"""
import json, numpy as np, pandas as pd
D = "/home/user/polymarket-lab/data/round4_r01_new_market_hours"; A = "/home/user/polymarket-lab/studies/gaps/round4/r02_short_entry"
young = json.load(open(f"{D}/young_ci.json")); facts = json.load(open(f"{D}/facts.json"))
R = pd.read_parquet(f"{D}/rows_P.parquet", columns=["ci","minute","valid_q","valid_s","comp0","inc","cap"]); R = R[R.ci.isin(young)].copy()
R["age"] = R.minute - R.ci.map(lambda c: facts[str(c)]["created"]/60.0); R = R.sort_values(["ci","minute"])
F = pd.read_csv(f"{D}/fills_marked_P.csv"); F = F[F.ci.isin(young)]
mine = pd.read_csv(f"{A}/audit/a_stays_d0.csv"); ex = pd.read_csv(f"{A}/out/stays_d0_P.csv")
m = mine.merge(ex, on="ci", how="outer")
st = m[m.entry_y.notna()]
print("executor rows", len(ex), "with entry", ex.entry.notna().sum())
print("exit mismatch (comp exits):", int(((st.exit_comp.fillna(-1) != st.exit_x.where(st.reason=="competitor").fillna(-1))).sum()))
out = {}
# window minutes per market
win = {}
for c, s in mine.set_index("ci").iterrows():
    if pd.isna(s.entry): continue
    win[c] = (s.entry, s.exit_comp if pd.notna(s.exit_comp) else np.inf)
def stay_rows(c, L, comp=True):
    e, x = win.get(c, (None, None))
    if e is None: return None
    if not comp: x = np.inf
    return e, x, L
ev_of = {c: facts[str(c)]["event"] for c in young}
def per_event(L, comp, amin=0.0):
    en = {}; tot = 0
    for c in young:
        en.setdefault(ev_of[c], 0.0)
        s = stay_rows(c, L, comp)
        if s is None: continue
        e, x, L = s
        g = R[(R.ci==c)&(R.minute>=e)&(R.minute<=x)&(R.age<L)&(R.age>=amin)]
        f = F[(F.ci==c)&(F.minute>=e)&(F.minute<=x)&(F.age_min<L)&(F.age_min>=amin)]
        en[ev_of[c]] += g.inc.sum() + f.pnl_c.sum()
    return en
eS = per_event(120, True); e6 = per_event(360, False)
evs = sorted(eS); vS = np.array([eS[e] for e in evs]); v6 = np.array([e6[e] for e in evs])
print("NET_S", vS.sum(), "NET_6", v6.sum())
rng = np.random.default_rng(20261201); idx = rng.integers(0, len(evs), size=(2000, len(evs)))
rat = vS[idx].sum(1)/v6[idx].sum(1); out["paired_share_ratio_ge_0.80"] = float((rat >= 0.8).mean()); out["paired_ratio_p5_p50_p95"] = list(np.percentile(rat, [5,50,95]))
eS30 = per_event(120, True, 30); e630 = per_event(360, False, 30)
out["from_age30_S"] = sum(eS30.values()); out["from_age30_6"] = sum(e630.values())
# reward-only in age 0-30 of the stay
out["reward_age0_30_S"] = float(sum(R[(R.ci==c)&(R.minute>=win[c][0])&(R.minute<=win[c][1])&(R.age<30)].inc.sum() for c in win))
# look-ahead perturbation: set comp0 of exit minute x and later to 1e9 must not move x; set comp0 to 0 at x and later must not move x
def exit_of(g, e, L=120, th=10):
    sc = dict(zip(g.minute[(g.valid_s)&g.comp0.notna()], g.comp0[(g.valid_s)&g.comp0.notna()]))
    for t in g[(g.minute>=e)&(g.age<L)].minute:
        p = sc.get(t-1)
        if p is not None and p >= th: return t
    return None
bad = 0
for c, (e, x) in win.items():
    if not np.isfinite(x): continue
    g = R[R.ci==c].copy(); g.loc[g.minute>=x, "comp0"] = 0.0
    if exit_of(g, e) != x: bad += 1
out["lookahead_perturb_changed"] = bad
# fills in short stay with missing exit bid at (c)
fs = pd.concat([F[(F.ci==c)&(F.minute>=e)&(F.minute<=x)&(F.age_min<120)] for c,(e,x) in win.items()])
out["short_fills"] = len(fs); out["short_fills_missing_c"] = int(fs.f_missing_c.sum()); out["short_fills_norep_c"] = int(fs.f_norep_c.sum()); out["short_fill_days"] = fs.date.value_counts().to_dict()
print(json.dumps(out, indent=1, default=float))
