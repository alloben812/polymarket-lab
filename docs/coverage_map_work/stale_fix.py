"""Per-family corrected stale@5 (scale by confirmed / confirmed-with-columns, as audit/fix_estimate.py does per part).
Usage: python3 -I stale_fix.py <repo>"""
import json, sys
from pathlib import Path
G = Path(sys.argv[1]) / "studies/gaps/exchange_sweep_books"
bf = {f["family"]: f for f in json.load(open(G / "out/families.json"))}
fx = {f["family"]: f for f in json.load(open(G / "audit/fix_estimate.json"))["families"]}
rows = []
for k, f in bf.items():
    x = fx.get(k)
    if not x: continue
    cf = x["confirmed_early"] + x["confirmed_late"]; cw = x["conf_with_cols_early"] + x["conf_with_cols_late"]
    fac = cf / cw if cw else 0
    rows.append((k, f["stale_profit_standing_per_week"]["5"], fac, f["stale_profit_standing_per_week"]["5"] * fac,
                 (x["ub50_5_est_early"] + x["ub50_5_est_late"]) / 2, (x["ref60_ub50_5_est_early"] + x["ref60_ub50_5_est_late"]) / 2,
                 f["rt_per_week"]["50usd_5s"], f["rt_per_week"]["20usd_5s"], f["events_per_week"], f["confirmed_per_week"]))
rows.sort(key=lambda r: -r[3])
for r in rows[:30]:
    print("%-32s st5 %10.0f x%.2f = %10.0f | UB50est %7.0f ref60est %6.0f | rt50 %7.0f rt20 %6.0f | ev/wk %6.0f conf/wk %6.0f" % r)
