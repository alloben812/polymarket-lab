"""Step 2b: reward parameters per market and UTC day by the protocol rule.
For day D: the new snapshot's config if its start_date <= D (and end_date >= D), else the 27 Nov snapshot's if its
start_date <= D (and end_date >= D), else unknown (out). Rate = sum of rate_per_day of the configs of the chosen snapshot
active on D. Minimum size and band are the market-level fields of the chosen snapshot.
Candidates for extraction = markets with rate >= 20 on at least one day 26..29 (the 200-USD cost test is applied in the build).
Writes data/rewards_yield_map/params.json and candidates.json."""
import json, collections
D = "/home/user/polymarket-lab/data"
DAYS = ["2026-11-26", "2026-11-27", "2026-11-28", "2026-11-29"]


def load(f):
    out = {}
    for x in json.load(open(f)):
        out.setdefault(x["condition_id"], x)        # first occurrence of a duplicated row is kept
    return out


old = load(D + "/r3/reward_markets_all.json")
new = load(D + "/rewards_yield_map/reward_markets_new.json")


def cfg(x, day):
    act = [r for r in (x.get("rewards_config") or []) if r["start_date"][:10] <= day and r["end_date"][:10] >= day]
    if not act:
        return None
    return {"rate": float(sum(r["rate_per_day"] for r in act)), "msz": float(x["rewards_min_size"] or 0), "v": float(x["rewards_max_spread"] or 0)}


params, info = {}, {}
for cid in set(old) | set(new):
    per = {}
    for day in DAYS:
        c, src = None, None
        if cid in new:
            c = cfg(new[cid], day); src = "new"
        if c is None and cid in old:
            c = cfg(old[cid], day); src = "old"
        if c is not None:
            c["src"] = src
            per[day] = c
    if any(p["rate"] >= 20 for p in per.values()):
        params[cid] = per
        x = new.get(cid) or old[cid]
        tok = {t["outcome"]: t["token_id"] for t in x["tokens"]}
        info[cid] = {"question": x["question"], "slug": x["market_slug"], "event_id": x.get("event_id"), "event_slug": x.get("event_slug"),
                     "tokens": [t["token_id"] for t in x["tokens"]], "outcomes": [t["outcome"] for t in x["tokens"]],
                     "vol24_old": (old.get(cid) or {}).get("volume_24hr"), "vol24_new": (new.get(cid) or {}).get("volume_24hr"),
                     "in_new": cid in new, "in_old": cid in old}
json.dump(params, open(D + "/rewards_yield_map/params.json", "w"))
json.dump(info, open(D + "/rewards_yield_map/candidates.json", "w"))
s = collections.Counter(); pool = collections.Counter(); oldpool = collections.Counter()
for cid, per in params.items():
    for d, p in per.items():
        if p["rate"] >= 20:
            s[d] += 1; pool[d] += p["rate"]; oldpool[d] += p["rate"] * (p["src"] == "old")
print("candidates", len(params))
for d in DAYS:
    print(d, "market-days rate>=20:", s[d], "pool", round(pool[d]), "on old snapshot", round(oldpool[d]))
