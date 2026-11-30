# Auditor's own code: rules text and clock times of the account's loss markets; held market-days.
import json, re, pandas as pd, datetime as dt
LAB = "/home/user/polymarket-lab"; O = LAB + "/studies/gaps/rewards_yield_map/out/"
mm = pd.read_csv(O + "map_market.csv", usecols=["ci", "cid", "question", "fam"])
gx = json.load(open(LAB + "/data/r01_rewards_calendar/gamma_extra.json"))
for m in "PO":
    rw = pd.read_csv(O + f"account_reward_report_{m}.csv").merge(mm, on="ci")
    print(m, "held market-days 28-29:\n", rw[["ci", "date", "reward", "fam", "question"]].to_string())
f = pd.read_csv(O + "account_fills_report_P.csv").merge(mm, on="ci")
for ci in sorted(set(f.ci)):
    r = mm[mm.ci == ci].iloc[0]; g = gx.get(r.cid, {})
    d = g.get("description") or ""
    times = re.findall(r"\d{1,2}:\d{2}\s*[AP]M\s*E[SD]?T", d)
    print(f"\n### ci {ci} {r.question} | fam {r.fam} | endDate {g.get('endDate')} | gst {g.get('gameStartTime')} | src {g.get('resolutionSource')}")
    print("  clock times in rules:", times)
    if ci in (781, 133, 1346): print("  RULES:", d[:900])
    sub = f[f.ci == ci]
    print("  fills UTC:", [(dt.datetime.utcfromtimestamp(int(x) * 60).strftime("%m-%d %H:%M"), round(p, 2)) for x, p in zip(sub.minute, sub.pnl)])
