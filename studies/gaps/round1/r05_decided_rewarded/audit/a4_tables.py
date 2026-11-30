# Auditor: pool of listed-after-decision market-days, value of the 12 unscored takes, cluster shares, sample counts.
import json, csv, datetime as dt, collections
ROOT = "/home/user/polymarket-lab"
c = json.load(open(ROOT + "/data/rewards_yield_map/candidates.json")); CIDS = sorted(c)
g = json.load(open(ROOT + "/data/rewards_yield_map/gamma.json")); P = json.load(open(ROOT + "/data/rewards_yield_map/params.json"))
L = {k: v for k, v in json.load(open(ROOT + "/studies/gaps/round1/r05_decided_rewarded/audit/a1_labels.json")).items() if v}
n_open = 0
for cid in CIDS:
    ct = (g.get(cid) or {}).get("closedTime")
    for D in P.get(cid, {}):
        if "2026-11-26" <= D <= "2026-11-29" and (not ct or D <= ct[:10]): n_open += 1
print("rewarded open md 26-29:", n_open)
import pandas as pd
r = pd.read_csv(ROOT + "/studies/gaps/round1/r05_decided_rewarded/audit/a2_replay.csv")
# recompute windows-days with pool
tot = collections.Counter(); us = collections.Counter(); n = 0; nus = 0; uni = 0
for cid in L:
    ct = (g.get(cid) or {}).get("closedTime"); ctm = None
    if ct:
        s = ct.replace(" ", "T"); s = s + ":00" if s.endswith("+00") else s; ctm = int(dt.datetime.fromisoformat(s).timestamp() * 1000)
    for D, p in P.get(cid, {}).items():
        if not ("2026-11-26" <= D <= "2026-11-29"): continue
        a = int(dt.datetime.fromisoformat(D + "T00:00:00+00:00").timestamp() * 1000); b = a + 86400000
        if ctm: b = min(b, ctm)
        if max(a, L[cid]["T_ms"]) < b:
            n += 1; tot[D] += p["rate"]
            if cid in g: nus += 1; us[D] += p["rate"]
print("listed after decision md", n, "per day", n / 4, "pool/day", sum(tot.values()) / 4, "US md", nus, "pool/day", sum(us.values()) / 4, dict(tot))
t = pd.read_csv(ROOT + "/data/r05_decided_rewarded/takes.csv")
q = t.level_q / 1000; fee = 0.01 * q * (1 - q) * t["size"]
print("12 takes gross", (t["size"] * q).sum(), "net if label right", (t["size"] * (1 - q) - fee).sum(), "per day", (t["size"] * (1 - q) - fee).sum() / 4)
ev = {i: c[cid]["event_id"] for i, cid in enumerate(CIDS)}
t["ev"] = t.ci.map(ev); gg = (t["size"] * q).groupby(t.ev).sum().sort_values(ascending=False)
print("events", len(gg), "top1/3/10", gg.iloc[:1].sum() / gg.sum(), gg.iloc[:3].sum() / gg.sum(), gg.iloc[:10].sum() / gg.sum())
