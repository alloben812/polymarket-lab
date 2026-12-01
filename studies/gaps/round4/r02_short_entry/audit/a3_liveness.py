"""Auditor: frozen-recording proxy (round1 COMMON liveness): NET_S and NET_6 without markets whose stay window holds no tape print.
usage: python3 -I a3_liveness.py"""
import json, numpy as np, pandas as pd
D = "/home/user/polymarket-lab/data/round4_r01_new_market_hours"; A = "/home/user/polymarket-lab/studies/gaps/round4/r02_short_entry"
young = json.load(open(f"{D}/young_ci.json")); facts = json.load(open(f"{D}/facts.json"))
R = pd.read_parquet(f"{D}/rows_P.parquet", columns=["ci","minute","nprint","inc"]); R = R[R.ci.isin(young)].copy()
R["age"] = R.minute - R.ci.map(lambda c: facts[str(c)]["created"]/60.0)
F = pd.read_csv(f"{D}/fills_marked_P.csv")
st = pd.read_csv(f"{A}/audit/a_stays_d0.csv").dropna(subset=["entry"])
S = {}; S6 = {}; pr = {}
for _, s in st.iterrows():
    c = int(s.ci); e = s.entry; x = s.exit_comp if pd.notna(s.exit_comp) else np.inf
    g = R[(R.ci==c)&(R.minute>=e)&(R.minute<=x)&(R.age<120)]; f = F[(F.ci==c)&(F.minute>=e)&(F.minute<=x)&(F.age_min<120)]
    g6 = R[(R.ci==c)&(R.minute>=e)&(R.age<360)]; f6 = F[(F.ci==c)&(F.minute>=e)&(F.age_min<360)]
    S[c] = g.inc.sum()+f.pnl_c.sum(); S6[c] = g6.inc.sum()+f6.pnl_c.sum(); pr[c] = (int(g.nprint.sum()), len(g), int(g6.nprint.sum()))
live = [c for c in S if pr[c][1] > 0 and pr[c][0] > 0]; dead = [c for c in S if pr[c][1] > 0 and pr[c][0] == 0]
print("stays with rows", sum(1 for c in S if pr[c][1]>0), "no print in stay", len(dead), "their NET_S", round(sum(S[c] for c in dead),2), "their NET_6", round(sum(S6[c] for c in dead),2))
a = sum(S[c] for c in live); b = sum(S6.values()) - sum(S6[c] for c in dead)
print("without them: NET_S", round(a,2), "NET_6", round(b,2), "ratio", round(a/b,4))
