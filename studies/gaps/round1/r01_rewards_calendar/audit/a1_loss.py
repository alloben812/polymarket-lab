# Auditor's own code. Fill-loss composition of the main run's account, 28-29 Nov, from the main run's tables only.
import json, pandas as pd
LAB = "/home/user/polymarket-lab"
O = LAB + "/studies/gaps/rewards_yield_map/out/"
mm = pd.read_csv(O + "map_market.csv", usecols=["ci", "question", "fam", "event"])
gx = json.load(open(LAB + "/data/r01_rewards_calendar/gamma_extra.json"))
print("gamma_extra type", type(gx), len(gx))
k0 = next(iter(gx)); print("sample key", k0, str(gx[k0])[:400] if isinstance(gx, dict) else "")
for m in "PO":
    f = pd.read_csv(O + f"account_fills_report_{m}.csv").merge(mm, on="ci", how="left")
    neg = f[f.pnl < 0]
    tot = -neg.pnl.sum()
    print(f"\n== model {m}: fills {len(f)}, neg fills {len(neg)}, fill loss {tot:.2f}, fill result {f.pnl.sum():.2f}")
    g = neg.groupby(["ci", "fam", "question"]).pnl.agg(["sum", "count"]).reset_index().sort_values("sum")
    g["share"] = -g["sum"] / tot
    print(g.to_string())
    ev = neg.groupby("event_x" if "event_x" in neg else "event").pnl.sum().sort_values()
    sh = (-ev / tot).cumsum()
    print("events", len(ev), "top1/3/10", [round(sh.iloc[min(k, len(sh)) - 1], 4) for k in (1, 3, 10)])
    print("by day", neg.groupby("date").pnl.sum().to_dict())
    hk = neg[neg.question.str.contains("Hong Kong", na=False)]
    print("Hong Kong loss", -hk.pnl.sum(), "share", -hk.pnl.sum() / tot)
    print("HK fills minute-of-hour", sorted((hk.minute % 60).tolist()))
