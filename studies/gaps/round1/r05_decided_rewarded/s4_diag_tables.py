"""RND1-05 diagnostic (not a deciding number): instantaneous takeable depth of the label winner around the decided time, US markets.
usage: python3 -I s4_diag_tables.py > out/diag.txt ; reads data/r05_decided_rewarded/{evals_diag.csv,labels.json}.
Pre-decision rows use the label with hindsight (named so); the 5 s continuity rule is NOT applied here (instant state)."""
import json
import numpy as np, pandas as pd
ROOT = "/home/user/polymarket-lab"
DAT = ROOT + "/data/r05_decided_rewarded"
OUT = ROOT + "/studies/gaps/round1/r05_decided_rewarded/out"
L = json.load(open(DAT + "/labels.json"))
LAB = {v["ci"]: v for v in L.values()}
e = pd.read_csv(DAT + "/evals_diag.csv")
e["reason"] = [LAB[c]["reason"] for c in e.ci]
e["yes"] = [LAB[c]["label_yes"] for c in e.ci]
bins = [-1801, -901, -301, -61, 0, 6, 61, 301, 601]
labs = ["-30..-15 min", "-15..-5 min", "-5..-1 min", "-1..0 min", "0..+5 s", "+5 s..+1 min", "+1..+5 min", "+5..+10 min"]
e["bin"] = pd.cut(e.t_rel_s, bins, labels=labs)
t = e.groupby(["reason", "bin"], observed=True).agg(markets=("ci", "nunique"), evals=("t", "size"), share_with_instant_depth=("inst_levels", lambda s: float((s > 0).mean())),
                                                     median_shares_when_present=("inst_shares", lambda s: float(s[s > 0].median()) if (s > 0).any() else 0.0)).reset_index()
t.to_csv(OUT + "/diag_depth_around_decision.csv", index=False)
print(t.to_string(index=False))
# per market: last instant with depth before T and first instant after T with depth
rows = []
for ci, g in e.groupby("ci"):
    pre = g[(g.t_rel_s <= 0) & (g.inst_levels > 0)]
    post = g[(g.t_rel_s > 0) & (g.inst_levels > 0)]
    rows.append({"ci": ci, "reason": LAB[ci]["reason"], "label_yes": LAB[ci]["label_yes"], "evals": len(g), "last_depth_before_T_s": float(pre.t_rel_s.max()) if len(pre) else np.nan,
                 "any_depth_after_T": int(len(post) > 0), "max_shares_after_T": float(post.inst_shares.max()) if len(post) else 0.0})
r = pd.DataFrame(rows)
r.to_csv(OUT + "/diag_per_market.csv", index=False)
print(r.groupby("reason").agg(markets=("ci", "size"), with_depth_after_T=("any_depth_after_T", "sum"), median_last_depth_before_T_s=("last_depth_before_T_s", "median"),
                              no_depth_in_window=("last_depth_before_T_s", lambda s: int(s.isna().sum()))).to_string())
print(r.to_string(index=False))
