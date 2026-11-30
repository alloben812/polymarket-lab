"""Checks on my per-market-day outputs: reward vs daily rate, concentration by market and event, daily vs author."""
import json, glob, pandas as pd, numpy as np
A = "/home/user/polymarket-lab/data/rewards_yield_map"; O = "/home/user/polymarket-lab/studies/gaps/rewards_yield_map/out"
U = pd.read_csv(O + "/universe_market_days.csv", usecols=["ci", "date", "event", "R"])
res = {}
for f in sorted(glob.glob(A + "/audit_add1/md_*_report_*.csv")):
    tag = f.split("md_")[1][:-4]
    d = pd.read_csv(f).merge(U, on=["ci", "date"], how="left")
    d["net"] = d.reward + d.fill_pnl
    ev = d.groupby("event").net.sum().sort_values(ascending=False)
    mk = d.groupby("ci").net.sum().sort_values(ascending=False)
    tot = d.net.sum()
    r = dict(max_raw_over_R=round(float((d.raw / d.R).max()), 4), md_raw_over_R_gt1=int((d.raw > d.R + 1e-6).sum()), missing_R=int(d.R.isna().sum()),
             md_under_1usd=round(float((d.raw < 1).mean()), 3), net_2d=round(tot, 2), top_event=str(ev.index[0])[:40], top_event_share=round(float(ev.iloc[0] / tot), 3),
             top5_event_share=round(float(ev.iloc[:5].sum() / tot), 3), top_market_share=round(float(mk.iloc[0] / tot), 3),
             net_day_without_top_event=round(float((tot - ev.iloc[0]) / 2), 2), net_day_without_top5_events=round(float((tot - ev.iloc[:5].sum()) / 2), 2),
             m_dist=d.m.value_counts().sort_index().to_dict() if "add" in tag else None)
    parts = tag.split("_")
    if parts[3] in ("add", "main") and parts[5] == "none":
        rule = parts[3]; fn = f"{A}/add1/job_{rule}_{parts[0]}_{parts[1]}_report_{parts[2]}_none.json"
        try:
            j = json.load(open(fn)); r["author_daily_net"] = {x["date"]: round(x["net"], 2) for x in j["daily"]}
            r["author_daily_reward"] = {x["date"]: round(x["reward"], 2) for x in j["daily"]}
        except FileNotFoundError:
            pass
    me = json.load(open(f"{A}/audit_add1/acc_{tag}.json")); r["my_daily_net"] = me["daily"]
    res[tag] = r
    print(tag, r)
json.dump(res, open("/home/user/polymarket-lab/studies/gaps/rewards_yield_map/audit_add1/checks.json", "w"), indent=1, default=str)
