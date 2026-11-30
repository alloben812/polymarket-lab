"""Audit step 0: candidate market-days (rate >= 20 by the protocol snapshot rule, my own code), ordered by sha1("cid|day").
Written before any per-market output of the author was opened."""
import json, hashlib, sys
D = "/home/user/polymarket-lab/data"
DAYS = ["2026-11-26", "2026-11-27", "2026-11-28", "2026-11-29"]
def load(f):
    out = {}
    for x in json.load(open(f)):
        out.setdefault(x["condition_id"], x)
    return out
old = load(D + "/r3/reward_markets_all.json")
new = load(D + "/rewards_yield_map/reward_markets_2026-11-30T204919Z.json")
def rate(x, day):
    act = [r for r in (x.get("rewards_config") or []) if r["start_date"][:10] <= day and r["end_date"][:10] >= day]
    return (sum(r["rate_per_day"] for r in act), x) if act else None
rows = []
for cid in set(old) | set(new):
    for day in DAYS:
        r = None
        if cid in new: r = rate(new[cid], day)
        if r is None and cid in old: r = rate(old[cid], day)
        if r and r[0] >= 20:
            x = r[1]
            rows.append({"h": hashlib.sha1(f"{cid}|{day}".encode()).hexdigest(), "cid": cid, "day": day, "rate": r[0],
                         "msz": x["rewards_min_size"], "v_cents": x["rewards_max_spread"], "nconf": len(x["rewards_config"])})
rows.sort(key=lambda r: r["h"])
json.dump(rows[:400], open(D + "/rewards_yield_map/audit/sample_order.json", "w"), indent=0)
print(len(rows)); [print(r) for r in rows[:15]]
