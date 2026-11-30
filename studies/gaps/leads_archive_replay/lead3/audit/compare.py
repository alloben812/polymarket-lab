"""Decision-by-decision comparison of the audit replay with the author's tickets (order decisions only).
usage: compare.py <author tickets.csv> <audit out dir> <hours.txt>"""
import sys, glob, pandas as pd, numpy as np
A = pd.read_csv(sys.argv[1]); tags = [l.split()[0] for l in open(sys.argv[3])]
B = pd.concat([pd.read_csv(f"{sys.argv[2]}/{t}.csv") for t in tags], ignore_index=True)
A = A[A.tag.isin(tags) & A.status.isin(["filled", "missed", "below_min"])]
print("author decisions", len(A), A.status.value_counts().to_dict(), "| audit", len(B), B.status.value_counts().to_dict())
fa = A[A.status == "filled"].set_index("cid"); fb = B[B.status == "filled"].set_index("cid")
common = fa.index.intersection(fb.index)
print("filled markets: author", len(fa), "audit", len(fb), "common", len(common))
for c in fa.index.difference(fb.index): r = fa.loc[c]; print("  only author:", r.tag, r.slug, r.t_d, r.ask, round(r.result, 3))
for c in fb.index.difference(fa.index): r = fb.loc[c]; print("  only audit:", r.tag, r.slug, r.t, r.ask, r.result)
j = fa.loc[common].join(fb.loc[common], rsuffix="_b")
same_t = (j.t_d == j.t); same_ask = (abs(j.ask - j.ask_b) < 1e-6); same_sh = abs(j.shares - j.shares_b) < 1e-3
same_cost = abs(j.cost - j.cost_b) < 1e-4; same_fee = abs(j.fee - j.fee_b) < 1e-6; same_won = j.won == j.won_b
same_res = abs(j.result - j.result_b) < 1e-3
print(f"common filled {len(j)}: same t_d {same_t.sum()}, same limit {same_ask.sum()}, same shares {same_sh.sum()}, same cost {same_cost.sum()}, same fee {same_fee.sum()}, same outcome {same_won.sum()}, same result {same_res.sum()}")
for c, r in j[~(same_t & same_ask & same_sh & same_res)].iterrows():
    print("  diff:", r.tag, r.slug[:60], "author", int((r.t_d % 3600000) / 1000), r.ask, r.shares, round(r.result, 3), "| audit", int((r.t % 3600000) / 1000), r.ask_b, r.shares_b, round(r.result_b, 3))
print("totals over common: author", round(j.result.sum(), 2), "audit", round(j.result_b.sum(), 2))
print("totals all filled in these hours: author", round(fa.result.sum(), 2), len(fa), (fa.result < 0).sum(), "| audit", round(fb.result.sum(), 2), len(fb), (fb.result < 0).sum())
