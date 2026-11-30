"""Auditor's deciding numbers for RND1-05M from audit/a_minutes.csv (own replay) and comparison with the executor's minutes.csv.
usage: python3 -I a2_numbers.py"""
import os, json
import numpy as np, pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "../../../../.."))
A = pd.read_csv(HERE + "/a_minutes.csv")
X = pd.read_csv(ROOT + "/data/r05m_decided_maker/minutes.csv")
X = X[X.tag == "T60"]
lvs = pd.read_csv(ROOT + "/studies/gaps/round1/r05_decided_rewarded/out/label_vs_settlement.csv")
labels = json.load(open(ROOT + "/data/r05_decided_rewarded/labels.json"))
byci = {v["ci"]: v for v in labels.values()}
md = pd.read_csv(ROOT + "/data/r05_decided_rewarded/mdays.csv")

print("minutes own", len(A), "exec", len(X))
m = A.merge(X, on=["ci", "date", "k"], suffixes=("", "_x"), how="outer", indicator=True)
print(m._merge.value_counts().to_dict())
m = m[m._merge == "both"]
for a, b in [("tq", "tq"), ("bb", "bb"), ("ba", "ba"), ("qb", "qb"), ("qa", "qa"), ("pl_b", "placed_b"), ("pl_a", "placed_a"), ("tick", "tick"), ("lab", "label_yes")]:
    print(f"agree {a}: {(m[a] == m[b if b in m else b + '_x']).mean():.5f}")
print("share abs diff max", np.nanmax(np.abs(m.share - m.share_x)), "reward sum own", A.rew.sum(), "exec", X.reward_raw.sum())
print("fill_b own", A.fill_b.sum(), "exec", X.fill_b.sum(), "fill_a own", A.fill_a.sum(), "exec", X.fill_a.sum())

# label check vs parent and settlement
lab_ok = all(int(byci[c]["label_yes"]) == int(l) for c, l in A.groupby("ci").lab.first().items())
st = lvs.dropna(subset=["agree"]).set_index("ci")
print("labels from parent labels.json:", lab_ok, "; label != settlement in scored markets:", int((st.label_yes != st.settle_yes).sum()), "of", len(st))

# crossing
for lab, g in A.groupby("lab"):
    print("bucket", "dead" if lab == 0 else "certain", "markets", g.ci.nunique(), "minutes", len(g), "bid placed", round(g.pl_b.mean(), 4), "ask placed", round(g.pl_a.mean(), 4),
          "best ask==1", round((g.ba == 1).mean(), 4), "best bid==999", round((g.bb == 999).mean(), 4), "tick1", round((g.tick == 1).mean(), 4))
print("cross any side share", round(1 - (A.pl_b & A.pl_a).mean(), 4), "both placed minutes", int((A.pl_b & A.pl_a).sum()))

# D1
mdr = A.groupby(["ci", "date"]).rew.sum().rename("raw").reset_index()
mdr["rule"] = np.where(mdr.raw >= 1.0, mdr.raw, 0.0)
D1 = mdr.rule.sum() / 3; D1raw = mdr.raw.sum() / 3
print("market-days", len(mdr), "markets", mdr.ci.nunique(), "D1", round(D1, 4), "raw", round(D1raw, 4))
print(mdr[mdr.raw > 0].sort_values("raw", ascending=False).to_string(index=False))
# D2a: window share = sum reward / sum pool
R = md.set_index(["ci", "date"]).rate
A["pool"] = [R[(c, d)] / 1440 for c, d in zip(A.ci, A.date)]
ws = A.groupby(["ci", "date"]).apply(lambda g: g.rew.sum() / g.pool.sum())
print("D2a median", ws.median(), "mean", ws.mean(), "windows with share>=5%", int((ws >= 0.05).sum()), "of", len(ws))
# D2b on own c_adj where defined (both placed); else note
both = A[(A.pl_b == 1) & (A.pl_a == 1)]
print("D2b own c_adj==0 among both-placed minutes", (both.c_adj == 0).mean() if len(both) else None, len(both))
print("D2b exec c_raw==0 all minutes", (X.c_raw == 0).mean())
# D3 peak collateral (msz USD per open window)
ev = []
W = pd.read_csv(ROOT + "/data/r05m_decided_maker/windows.csv"); W = W[W.tag == "T60"]
for r in W.itertuples(index=False):
    ev += [(r.lo, r.msz), (r.hi, -r.msz)]
ev.sort(key=lambda x: (x[0], x[1]))
cur = peak = 0
for t, d in ev:
    cur += d; peak = max(peak, cur)
print("peak collateral", peak, "D3", D1 / peak, "sum collateral by market", W.groupby("ci").msz.first().sum())
# D4 at settlement and at label
S = st.settle_yes
A["set"] = A.ci.map(S)
A["v_set"] = A.fill_b * (A.set - A.qb / 1000) + A.fill_a * (A.qa / 1000 - A.set)
A["v_lab"] = A.fill_b * (A.lab - A.qb / 1000) + A.fill_a * (A.qa / 1000 - A.lab)
D4 = A.v_set.sum() / 3
print("fills b", int((A.fill_b > 0).sum()), "a", int((A.fill_a > 0).sum()), "shares", A.fill_b.sum() + A.fill_a.sum(), "D4", D4, "D4 label", A.v_lab.sum() / 3)
print("fill events:", A[(A.fill_b > 0) | (A.fill_a > 0)][["ci", "date", "k", "lab", "qb", "qa", "fill_b", "fill_a"]].to_string(index=False))
print("D1 + D4", D1 + D4)
print("KILL D1<5", D1 < 5, "D2a<5%", ws.median() < 0.05, "D3<0.02", D1 / peak < 0.02, "D1+D4<=0", D1 + D4 <= 0)
# robustness: by day, by event, leave-one-out
mdr["event"] = [byci[c]["event_id"] for c in mdr.ci]
print("by date", mdr.groupby("date").rule.sum().round(3).to_dict())
print("by event share", (mdr.groupby("event").rule.sum() / mdr.rule.sum()).sort_values(ascending=False).head(3).round(3).to_dict())
# upper bound: if crossing were ignored (both sides always placed), what share would our quote get at extreme mids?
# reported only as a sensitivity number, computed from own c_adj where both placed.
pool_day = A.pool.sum() / 3
print("pool in windows USD/day", round(pool_day, 2), "D1/pool", round(D1 / pool_day, 4))
