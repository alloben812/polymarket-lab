"""RND1-03 step 0: reward parameters of 30 November by the rule of s1_universe.py (new snapshot config in force, else the 27 Nov snapshot);
adds them to params.json of the main run -> data/r03_empty_band_age/params30.json (input of r2_build30.py)."""
import json, os
REPO = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../../.."))
D = REPO + "/data"
def load(f):
    o = {}
    for x in json.load(open(f)):
        o.setdefault(x["condition_id"], x)
    return o
old = load(D + "/r3/reward_markets_all.json"); new = load(D + "/rewards_yield_map/reward_markets_2026-11-30T204919Z.json")
P = json.load(open(D + "/rewards_yield_map/params.json"))
day = "2026-11-30"
def cfg(x, day):
    act = [r for r in (x.get("rewards_config") or []) if r["start_date"][:10] <= day and r["end_date"][:10] >= day]
    if not act:
        return None
    return {"rate": float(sum(r["rate_per_day"] for r in act)), "msz": float(x["rewards_min_size"] or 0), "v": float(x["rewards_max_spread"] or 0)}
C = json.load(open(D + "/rewards_yield_map/candidates.json"))
n = nb = 0
for cid in C:
    c = None; src = None
    if cid in new: c = cfg(new[cid], day); src = "new"
    if c is None and cid in old: c = cfg(old[cid], day); src = "old"
    if c is not None:
        c["src"] = src; P.setdefault(cid, {})[day] = c; n += 1
        nb += c["rate"] >= 20
os.makedirs(D + "/r03_empty_band_age", exist_ok=True)
json.dump(P, open(D + "/r03_empty_band_age/params30.json", "w"))
print("30 Nov configs", n, "rate>=20", nb)
