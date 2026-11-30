"""RND1-03 audit: independent recomputation of the deciding numbers (no executor code imported).
usage: python3 -I a1_recompute.py   -> prints JSON, writes audit/a1_numbers.json
Reads the main run's minute tables directly, params.json, reward snapshots, universe csv.
"""
import json, os, datetime as dt
import numpy as np, pandas as pd, pyarrow.parquet as pq

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "../../../../.."))
RYM = REPO + "/data/rewards_yield_map"
MAIN = REPO + "/studies/gaps/rewards_yield_map/out"
DAYS = ["2026-11-26", "2026-11-27", "2026-11-28", "2026-11-29"]
res = {}

def day0min(d):
    return int(dt.datetime.strptime(d, "%Y-%m-%d").replace(tzinfo=dt.timezone.utc).timestamp()) // 60

# ---------------- gate
U = pd.read_csv(MAIN + "/universe_market_days.csv")
r = U[U.date.isin(DAYS[2:])]
res["gate"] = dict(md=len(r), net_all=float(r.net__halfP.sum()), net_comp0=float(r.loc[r.comp_med == 0, "net__halfP"].sum()),
                   md_comp0=int((r.comp_med == 0).sum()))

# ---------------- config start per (ci, day), own implementation
cands = sorted(json.load(open(RYM + "/candidates.json")))
P = json.load(open(RYM + "/params.json"))
def snap(f):
    o = {}
    for x in json.load(open(f)):
        if x["condition_id"] not in o:
            o[x["condition_id"]] = x
    return o
OLD = snap(REPO + "/data/r3/reward_markets_all.json"); NEW = snap(RYM + "/reward_markets_2026-11-30T204919Z.json")
start = {}; nbad = 0
for ci, cid in enumerate(cands):
    for d, p in P.get(cid, {}).items():
        x = (NEW if p["src"] == "new" else OLD)[cid]
        inf = [c for c in x["rewards_config"] if c["start_date"][:10] <= d <= c["end_date"][:10]]
        if len(inf) != 1:
            nbad += 1; continue
        start[(ci, d)] = inf[0]["start_date"][:10]
res["starts_not_exactly_one"] = nbad

# ---------------- minute tables
fr = []
for d in DAYS:
    for j in range(3):
        t = pq.read_table(f"{RYM}/build/min_{d}.s{j}.parquet", columns=["ci", "minute", "R", "valid_s", "comp0", "nprint"]).to_pandas()
        t["d"] = np.int8(DAYS.index(d))
        fr.append(t)
A = pd.concat(fr, ignore_index=True); del fr
A["valid"] = A.valid_s & A.comp0.notna()
md_tab = set(zip(A.ci, A.d.map(lambda i: DAYS[i])))
md_csv = set(zip(U.ci, U.date))
res["md_tables_vs_csv"] = dict(tab=len(md_tab), csv=len(md_csv), sym_diff=len(md_tab ^ md_csv))
keys = pd.Series(list(zip(A.ci.values, [DAYS[i] for i in A.d.values])))
sd = keys.map(start)
res["rows_without_start"] = int(sd.isna().sum())
smin = pd.to_datetime(sd.values).values.astype("datetime64[m]").astype(np.int64)
A["age_h"] = (A.minute.values - smin) / 60.0
A["start"] = sd.values
del keys, sd
V = A[A.valid]
res["valid_by_day"] = V.groupby("d").size().tolist()
res["neg_age"] = int((V.age_h < 0).sum())
emp = (V.comp0 == 0)
young = V.age_h < 24
res["A2"] = dict(young_n=int(young.sum()), young_emp=int((emp & young).sum()), old_n=int((~young).sum()), old_emp=int((emp & ~young).sum()))
res["A2"]["young_share"] = res["A2"]["young_emp"] / res["A2"]["young_n"]
res["A2"]["old_share"] = res["A2"]["old_emp"] / res["A2"]["old_n"]
res["A2"]["ratio"] = res["A2"]["young_share"] / res["A2"]["old_share"]
Rv = V.R.values.astype(float)
ys = (Rv * (emp & young)).sum() / (Rv * young).sum(); os_ = (Rv * (emp & ~young)).sum() / (Rv * ~young).sum()
res["A2"]["ratio_rate"] = ys / os_
# by day and by market concentration of young empty minutes
byd = {}
for i in range(4):
    s = V.d == i
    y = (emp & young & s).sum() / max((young & s).sum(), 1); o = (emp & ~young & s).sum() / max((~young & s).sum(), 1)
    byd[DAYS[i]] = dict(young_n=int((young & s).sum()), y=float(y), o=float(o), ratio=float(y / o) if o else None)
res["A2_by_day"] = byd
ye = V[emp & young]
g = ye.groupby("ci").size().sort_values(ascending=False)
res["A2_young_empty_top_market_share"] = dict(top1=float(g.iloc[0] / g.sum()), top10=float(g.head(10).sum() / g.sum()), markets=len(g))
# leave-one-day-out ratios
lodo = {}
for i in range(4):
    s = V.d != i
    y = (emp & young & s).sum() / (young & s).sum(); o = (emp & ~young & s).sum() / (~young & s).sum()
    lodo[DAYS[i]] = float(y / o)
res["A2_leave_one_day_out"] = lodo
# leave-top-10-young-empty-markets-out
drop = set(g.head(10).index)
s = ~V.ci.isin(drop)
res["A2_drop_top10_markets"] = float(((emp & young & s).sum() / (young & s).sum()) / ((emp & ~young & s).sum() / (~young & s).sum()))

# ---------------- A3: print status of the market-day (all rows of the market-day)
npr = A.groupby(["ci", "d"]).nprint.sum()
pdflag = npr > 0
E = V[emp]
pf = pd.Series(pdflag.reindex(pd.MultiIndex.from_arrays([E.ci.values, E.d.values])).values)
res["A3"] = dict(empty=int(len(E)), noprint=int((~pf.astype(bool)).sum()))
res["A3"]["share"] = res["A3"]["noprint"] / res["A3"]["empty"]
res["A3"]["share_rate"] = float((E.R.values * (~pf.values.astype(bool))).sum() / E.R.values.sum())

# ---------------- T2 own KM
B = V[V.start >= "2026-11-26"][["ci", "d", "minute", "comp0", "start"]]
B = B.assign(o=pd.to_datetime(B.start).values.astype("datetime64[m]").astype(np.int64))
def first_where(x, m):
    return x.where(m).groupby([B.ci, B.start]).min()
grp = B.groupby(["ci", "start"])
C = pd.DataFrame({"fm": grp.minute.min(), "lm": grp.minute.max(), "o": grp.o.first(),
                  "e10": first_where(B.minute, B.comp0 >= 10), "e100": first_where(B.minute, B.comp0 >= 100),
                  "fc": grp.apply(lambda s: s.sort_values("minute").comp0.iloc[0])})
res["T2_configs_with_valid_minute"] = len(C)
Cs = C[(C.fm - C.o) < 1440]
res["T2_configs_observed_on_start_day"] = len(Cs)

def kmed(t, e):
    t = np.asarray(t, float); e = np.asarray(e, bool)
    S = 1.0; med = None; s1 = 1.0
    for u in np.unique(t):
        n = (t >= u).sum(); k = ((t == u) & e).sum()
        if k:
            S *= 1 - k / n
        if u <= 1:
            s1 = S
        if med is None and S <= 0.5:
            med = u
    return med, s1

out = {}
for th in (10, 100):
    ev = Cs[f"e{th}"].notna()
    t = np.where(ev, Cs[f"e{th}"] - Cs.o, Cs.lm - Cs.o) / 60
    med, s1 = kmed(t, ev)
    out[th] = dict(n=len(Cs), events=int(ev.sum()), median_h=med, S1h=s1, contested_first=float((Cs.fc >= th).mean()))
# sensitivity: time origin = first valid minute instead of 00:00
ev = Cs.e10.notna(); t = np.where(ev, Cs.e10 - Cs.fm, Cs.lm - Cs.fm) / 60
out["origin_first_valid_10"] = dict(zip(("median_h", "S1h"), kmed(t, ev)))
# sensitivity: configs whose market had no universe market-day on the previous recorded day (fresh to the record), starts 27-29
prev = set(zip(V.ci, V.d))
Cs2 = Cs.reset_index()
Cs2["sd"] = Cs2.start.map(lambda s: DAYS.index(s) if s in DAYS else -1)
Cs2["had_prev"] = [(c, sdd - 1) in prev for c, sdd in zip(Cs2.ci, Cs2.sd)]
f = Cs2[(Cs2.sd >= 1) & ~Cs2.had_prev]
ev = f.e10.notna(); t = np.where(ev, f.e10 - f.o, f.lm - f.o) / 60
out["start27_29_not_in_universe_day_before_10"] = dict(n=len(f), **dict(zip(("median_h", "S1h"), kmed(t, ev))), contested_first=float((f.fc >= 10).mean()))
f = Cs2[(Cs2.sd >= 1) & Cs2.had_prev]
out["start27_29_in_universe_day_before_n"] = len(f)
res["T2"] = out

# ---------------- T3 k=1, class by median comp0 over valid minutes
M = V.groupby(["ci", "d"]).agg(med=("comp0", "median"), R=("R", "first")).reset_index()
M["cls"] = np.where(M.med == 0, "E", np.where(M.med < 10, "N", "C"))
res["classes"] = M.cls.value_counts().to_dict()
K = M.set_index(["ci", "d"]).cls
per = {}
for k in (1, 2, 3):
    e = M[(M.cls == "E") & (M.d + k <= 3)].copy()
    e["nxt"] = [K.get((c, dd + k)) for c, dd in zip(e.ci, e.d)]
    e = e[e.nxt.notna()]
    st = e.nxt == "E"
    per[k] = dict(base=len(e), still=int(st.sum()), unw=float(st.mean()), w=float((e.R * st).sum() / e.R.sum()))
res["T3"] = per
json.dump(res, open(HERE + "/a1_numbers.json", "w"), indent=1, default=float)
print(json.dumps(res, indent=1, default=float))
