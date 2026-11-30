import csv, json, math, collections
import pandas as pd
O = "/home/user/polymarket-lab/studies/gaps/rewards_yield_map/out"; A = "/home/user/polymarket-lab/data/rewards_yield_map"
C = sorted(json.load(open(A + "/candidates.json")))
def load(f):
    o = {}
    for x in json.load(open(f)):
        o.setdefault(x["condition_id"], x)
    return o
old = load("/home/user/polymarket-lab/data/r3/reward_markets_all.json"); new = load(A + "/reward_markets_2026-11-30T204919Z.json")
U = [r for r in csv.DictReader(open(O + "/universe_market_days.csv")) if r["date"] in ("2026-11-28", "2026-11-29")]
def t(rows, k="net__halfP"):
    ev = collections.defaultdict(lambda: [0.0, 0])
    for r in rows:
        ev[r["event"]][0] += float(r[k]); ev[r["event"]][1] += 1
    Y = sum(v[0] for v in ev.values()); N = sum(v[1] for v in ev.values()); b = Y / N; G = len(ev)
    se = math.sqrt(G / (G - 1) * sum((v[0] - b * v[1]) ** 2 for v in ev.values())) / N
    return dict(mean=round(b, 3), se=round(se, 3), t=round(b / se, 2), md=N, ev=G, net_sum=round(Y, 1))
def endts(cid):
    x = new.get(cid) or old.get(cid); e = x.get("end_date") if x else None
    return pd.Timestamp(e) if e else None
out = {"all": t(U)}
innew = [r for r in U if C[int(r["ci"])] in new]
out["market_in_new_snapshot"] = t(innew)
out["market_absent_from_new_snapshot"] = t([r for r in U if C[int(r["ci"])] not in new])
alive = [r for r in U if (endts(C[int(r["ci"])]) is None or endts(C[int(r["ci"])]) > pd.Timestamp(r["date"] + " 23:59:59+00:00"))]
out["market_end_after_day"] = t(alive)
out["in_new_and_end_after_day_and_comp_ge10"] = t([r for r in alive if C[int(r["ci"])] in new and float(r["comp_med"]) >= 10])
out["in_new_and_end_after_day"] = t([r for r in alive if C[int(r["ci"])] in new])
out["halfO_all"] = t(U, "net__halfO")
out["halfO_comp_ge10"] = t([r for r in U if float(r["comp_med"]) >= 10], "net__halfO")
out["k0O_comp_ge10"] = t([r for r in U if float(r["comp_med"]) >= 10], "net__k0O")
json.dump(out, open("/home/user/polymarket-lab/studies/gaps/rewards_yield_map/audit/universe_attacks.json", "w"), indent=1)
for k, v in out.items():
    print(k, v)
