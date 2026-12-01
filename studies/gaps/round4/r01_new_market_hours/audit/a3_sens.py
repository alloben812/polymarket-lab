"""Auditor: strict protocol collateral (price x min size, both sides, no inventory), liveness sensitivity (young markets with
at least one print in age 0-6 h), share of R6 in the two creation-minute clusters. Own code, inputs only.
usage: python3 -I a3_sens.py"""
import datetime as dt, glob, json
import numpy as np, pandas as pd, pyarrow.parquet as pq

LAB = "/home/user/polymarket-lab"; ROOT = LAB + "/data/rewards_yield_map"; BLD = ROOT + "/build"; A = LAB + "/studies/gaps/round4/r01_new_market_hours/audit"
UTC = dt.timezone.utc; M0 = int(dt.datetime(2026, 11, 26, tzinfo=UTC).timestamp()) // 60
cands = json.load(open(ROOT + "/candidates.json")); CIDS = sorted(cands); gam = json.load(open(ROOT + "/gamma.json"))
yc = pd.read_csv(LAB + "/studies/gaps/round4/r01_new_market_hours/out/young_markets.csv")   # only the list of ids (N1 verified in a1)
young = set(yc.ci)
cols = ["ci", "minute", "R", "msz", "valid_q", "qbh", "qah", "in_bothh", "sh_bothh", "nprint"]
D = pd.concat([pq.read_table(f, columns=cols).to_pandas() for f in sorted(glob.glob(f"{BLD}/min_*.parquet"))], ignore_index=True)
D = D[D.ci.isin(young)].copy()


def ts(s):
    s = s.replace(" ", "T").replace("Z", "+00:00")
    return dt.datetime.fromisoformat(s).timestamp()


cr = {c: ts(gam[CIDS[c]]["createdAt"]) for c in young}
D["age"] = D.minute * 60 - D.ci.map(cr)
D = D[(D.age >= 0) & (D.age < 6 * 3600)]
out = {}
# strict protocol collateral on every minute where a two-sided half quote is placeable
q = D.valid_q & D.in_bothh
out["CH6_strict_two_sided_all_placeable"] = float((D.msz * (D.qbh / 1000 + 1 - D.qah / 1000))[q].sum() / 60)
# liveness: markets with any print in age 0-6h
pr = D.groupby("ci").nprint.sum()
out["young_markets_rows_0_6h"] = int(len(pr)); out["young_markets_zero_prints_0_6h"] = int((pr == 0).sum())
F = pd.read_csv(f"{A}/fills_P.csv"); F = F[F.young06]
my = json.load(open(f"{A}/a1_numbers.json"))["P"]
live = set(pr[pr > 0].index)
# reward for live subset: recompute per-minute reward as in a1 is not saved per row; use the executor's per-market R6 table only as a cross-check
ym = yc.set_index("ci")
out["NET6_live_markets_from_exec_market_table"] = float(ym.loc[ym.index.isin(live), "NET6_b"].sum())
out["R6_exec_market_table_sum"] = float(ym.R6.sum())
cm = pd.to_datetime(ym.created_utc)
clus = ym[cm.isin(pd.to_datetime(["2026-11-26 00:47", "2026-11-26 02:27"]))]
out["cluster_two_minutes_markets"] = int(len(clus)); out["cluster_two_minutes_R6"] = float(clus.R6.sum()); out["cluster_two_minutes_NET6"] = float(clus.NET6_b.sum())
json.dump(out, open(f"{A}/a3_sens.json", "w"), indent=1)
print(json.dumps(out, indent=1))
