"""Audit: re-aggregate the author's per-market-day and account tables with my own code."""
import csv, json, math, collections
O = "/home/user/polymarket-lab/studies/gaps/rewards_yield_map/out"
A = "/home/user/polymarket-lab/data/rewards_yield_map"
C = sorted(json.load(open(A + "/candidates.json"))); cands = json.load(open(A + "/candidates.json"))
U = list(csv.DictReader(open(O + "/universe_market_days.csv")))
CH = ("2026-11-26", "2026-11-27"); RP = ("2026-11-28", "2026-11-29")
VAR = [f"{p}{m}" for p in ("k0", "k1", "k2", "half") for m in ("P", "O")]
out = {}


def tstat(rows, key):
    ev = collections.defaultdict(lambda: [0.0, 0])
    for r in rows:
        ev[r["event"]][0] += float(r[key]); ev[r["event"]][1] += 1
    Y = sum(v[0] for v in ev.values()); N = sum(v[1] for v in ev.values()); b = Y / N; G = len(ev)
    se = math.sqrt(G / (G - 1) * sum((v[0] - b * v[1]) ** 2 for v in ev.values())) / N
    return b, se, b / se, N, G


res = {}
for per, days in (("choice", CH), ("report", RP)):
    rows = [r for r in U if r["date"] in days]
    for v in VAR:
        b, se, t, N, G = tstat(rows, f"net__{v}")
        res[f"{v}_{per}"] = dict(mean=round(b, 4), se=round(se, 4), t=round(t, 2), md=N, ev=G,
                                 reward=round(sum(float(r[f"reward__{v}"]) for r in rows) / N, 3),
                                 pnl=round(sum(float(r[f"pnl__{v}"]) for r in rows) / N, 3))
out["variants"] = res
chP = {v: res[f"{v}_choice"]["mean"] for v in VAR if v.endswith("P")}
out["chosen"] = max(chP, key=chP.get); out["choice_net"] = chP
fam = collections.defaultdict(float)
for r in U:
    if r["date"] in CH:
        fam[r["fam"]] += float(r["net__halfP"])
out["excluded_families"] = sorted(f for f, x in fam.items() if x < 0)
# 1-USD rule check: reward == raw if raw >= 1 else 0
bad = 0
for r in U:
    for v in VAR:
        raw = float(r[f"raw__{v}"]); rw = float(r[f"reward__{v}"])
        exp = raw if raw >= 1 else 0.0
        if abs(exp - rw) > 1e-6:
            bad += 1
out["one_usd_rule_violations"] = bad
# net = reward + pnl
out["net_identity_violations"] = sum(1 for r in U for v in VAR if abs(float(r[f"reward__{v}"]) + float(r[f"pnl__{v}"]) - float(r[f"net__{v}"])) > 1e-6)
# concentration in the universe test (report, halfP)
rows = [r for r in U if r["date"] in RP]
tot = sum(float(r["net__halfP"]) for r in rows)
z = [r for r in rows if float(r["comp_med"]) == 0]
out["universe_report_net_total"] = round(tot, 2)
out["universe_report_comp0"] = dict(md=len(z), net=round(sum(float(r["net__halfP"]) for r in z), 2))
nz = [r for r in rows if float(r["comp_med"]) > 0]
out["universe_report_without_comp0"] = dict(zip(("mean", "se", "t", "md", "ev"), [round(x, 3) for x in tstat(nz, "net__halfP")]))
lt10 = [r for r in rows if float(r["comp_med"]) >= 10]
out["universe_report_comp_ge10"] = dict(zip(("mean", "se", "t", "md", "ev"), [round(x, 3) for x in tstat(lt10, "net__halfP")]))
# universe: reward cut entirely (fills only) and fills-only, P
out["universe_report_halfP_fill_only_mean"] = round(sum(float(r["pnl__halfP"]) for r in rows) / len(rows), 3)
# top event share of universe net
ev = collections.defaultdict(float)
for r in rows:
    ev[r["event"]] += float(r["net__halfP"])
top = sorted(ev.items(), key=lambda x: -x[1])[:5]
out["universe_report_top_events"] = [(e, round(x, 2)) for e, x in top]
# drop top event
for k in (1, 3, 5):
    drop = {e for e, _ in sorted(ev.items(), key=lambda x: -x[1])[:k]}
    rr = [r for r in rows if r["event"] not in drop]
    out[f"universe_report_drop_top{k}_events"] = dict(zip(("mean", "se", "t", "md", "ev"), [round(x, 3) for x in tstat(rr, "net__halfP")]))
# choice period: same family exclusion but excluding comp0 market-days from choice -> does half still win?
chrows = [r for r in U if r["date"] in CH and float(r["comp_med"]) > 0]
out["choice_without_comp0"] = {v: round(tstat(chrows, f"net__{v}")[0], 3) for v in VAR if v.endswith("P")}
# account
Uk = {(int(r["ci"]), r["date"]): r for r in U}
acc = {}
for per in ("choice", "report"):
    for m in ("P", "O"):
        rw = list(csv.DictReader(open(f"{O}/account_reward_{per}_{m}.csv")))
        fl = list(csv.DictReader(open(f"{O}/account_fills_{per}_{m}.csv")))
        days = CH if per == "choice" else RP
        R = sum(float(r["reward"]) for r in rw); Raw = sum(float(r["raw"]) for r in rw)
        F = sum(float(r["pnl"]) for r in fl)
        per_m = collections.defaultdict(lambda: [0.0, 0.0])
        for r in rw:
            per_m[int(r["ci"])][0] += float(r["reward"])
        for r in fl:
            per_m[int(r["ci"])][1] += float(r["pnl"])
        per_ev = collections.defaultdict(float)
        for ci, (a, b) in per_m.items():
            e = cands[C[ci]].get("event_id")
            per_ev[e] += a + b
        net = R + F
        topm = sorted(per_m.items(), key=lambda x: -(x[1][0] + x[1][1]))
        tope = sorted(per_ev.items(), key=lambda x: -x[1])
        # rewards by competitors' median
        rc0 = sum(float(r["reward"]) for r in rw if float(Uk[(int(r["ci"]), r["date"])]["comp_med"]) == 0)
        rc10 = sum(float(r["reward"]) for r in rw if float(Uk[(int(r["ci"]), r["date"])]["comp_med"]) < 10)
        # all-adverse: drop positive fill pnl (every fill the adverse one): sum of min(pnl,0)
        adv = sum(min(float(r["pnl"]), 0) for r in fl)
        # settled vs end mark
        src = collections.Counter(r["vf_src"] for r in fl)
        acc[f"{per}_{m}"] = dict(reward_day=round(R / 2, 2), raw_day=round(Raw / 2, 2), fills_day=round(F / 2, 2), net_day=round(net / 2, 2),
                                 n_fills=len(fl), n_md=len(rw), markets=len(per_m),
                                 top_market=(C[topm[0][0]][:12], cands[C[topm[0][0]]]["question"][:70], round(sum(topm[0][1]) / 2, 2)),
                                 net_day_without_top_market=round((net - sum(topm[0][1])) / 2, 2),
                                 net_day_without_top_event=round((net - tope[0][1]) / 2, 2), top_event_net_day=round(tope[0][1] / 2, 2),
                                 reward_day_comp0=round(rc0 / 2, 2), reward_day_comp_lt10=round(rc10 / 2, 2),
                                 net_day_without_comp_lt10_reward=round((net - rc10) / 2, 2),
                                 net_day_all_fills_adverse=round((R + adv) / 2, 2), fill_sources=dict(src),
                                 per_market=[(ci, cands[C[ci]]["question"][:60], round(a, 2), round(b, 2)) for ci, (a, b) in topm])
out["account"] = acc
# account reward per market-day vs universe reward of the same market-day (halfP)
cmp_ = []
for r in csv.DictReader(open(f"{O}/account_reward_report_P.csv")):
    u = Uk[(int(r["ci"]), r["date"])]
    cmp_.append((int(r["ci"]), r["date"], round(float(r["raw"]), 2), round(float(u["raw__halfP"]), 2), float(u["comp_med"]), float(u["R"]), float(u["msz"]), float(u["v"])))
out["account_vs_universe_report_P"] = cmp_
json.dump(out, open("/home/user/polymarket-lab/studies/gaps/rewards_yield_map/audit/reagg.json", "w"), indent=1, default=str)
print(json.dumps(out, indent=1, default=str))
