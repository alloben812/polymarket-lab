"""Auditor's re-aggregation of the author's tickets table and the protocol's decision rule for lead 1.
usage: python3 -I reagg.py <tickets_csv> <n_processed_hours> <auditor_gamma_jsonl>
Own code: exact Poisson bound by bisection, cluster-robust ratio estimate written out (one ticket per market)."""
import sys, csv, json, math, datetime as dt
from collections import defaultdict

tk_p, nh, gam_p = sys.argv[1], int(sys.argv[2]), sys.argv[3]
R = [r for r in csv.DictReader(open(tk_p)) if r["variant"] == "main"]
F = [r for r in R if r["status"] == "filled"]
F.sort(key=lambda r: float(r["t_abs"]))
print("decisions", len(R), "by status", {s: sum(r["status"] == s for r in R) for s in set(r["status"] for r in R)})
print("filled", len(F), "markets", len(set(r["slug"] for r in F)), "days", len(set(r["day"] for r in F)))


def recompute(r):
    sh = float(r["shares"]); avg = float(r["avg"]); won = float(r["won"])
    fee = 0.05 * avg * (1 - avg) * sh  # one level for most tickets; compare with the author's fee
    return sh * won - sh * avg - float(r["fee"]), fee


bad = 0
for r in F:
    res, fee1 = recompute(r)
    if abs(res - float(r["result"])) > 1e-6:
        bad += 1
    if int(r["levels"]) == 1 and abs(fee1 - float(r["fee"])) > 1e-6:
        bad += 1
    if abs(float(r["notional"]) - 10.0) > 1e-6 and float(r["shares"]) * float(r["avg"]) < 9.999:
        pass  # partial fill allowed
print("arithmetic mismatches", bad)

# outcomes against the auditor's own gamma pull
G = {}
for ln in open(gam_p):
    x = json.loads(ln)
    if x["m"]:
        G[x["slug_asked"]] = x["m"]
om = 0; checked = 0
for r in F:
    m = G.get(r["slug"])
    if not m:
        continue
    outs = json.loads(m["outcomes"]); op = [float(v) for v in json.loads(m["outcomePrices"])]
    won = op[outs.index(r["fav"])]
    checked += 1
    if won != float(r["won"]):
        om += 1; print("OUTCOME MISMATCH", r["slug"], r["fav"], won, r["won"])
print("outcomes checked", checked, "mismatches", om)

losses = [i for i, r in enumerate(F) if float(r["result"]) < 0]
print("losing tickets (1-based index in time order):", [(i + 1, F[i]["slug"], F[i]["day"], F[i]["fav"], round(float(F[i]["avg"]), 3), round(float(F[i]["result"]), 2)) for i in losses])


def ratio(rows):
    n = len(rows); x = [float(r["result"]) for r in rows]; m = sum(x) / n
    var = n / (n - 1) * sum((v - m) ** 2 for v in x) / n ** 2
    se = math.sqrt(var); return n, sum(x), m, se, m - 1.2816 * se


def pois_upper(n, alpha=0.10):
    lo, hi = 0.0, 10.0 * n + 50
    for _ in range(200):
        mid = (lo + hi) / 2
        # P(X <= n | mid)
        term = math.exp(-mid); cdf = term
        for k in range(1, n + 1):
            term *= mid / k; cdf += term
        if cdf > alpha:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


stop_i = losses[2] if len(losses) >= 3 else None
if stop_i is not None:
    print("STOP A at ticket", stop_i + 1, "of", len(F), F[stop_i]["slug"], F[stop_i]["day"])
    print("verdict sample (to stop): n, total, mean, se, lower90 =", [round(v, 3) for v in ratio(F[:stop_i + 1])])
print("all filled: n, total, mean, se, lower90 =", [round(v, 3) for v in ratio(F)])
L = pois_upper(len(F))
print("Poisson upper 90%:", round(L, 2), "tickets; per day", round(L * 24 / nh, 3), "(stop B fires if < 1.0 and hours >= 150)")


def band(r):
    a = float(r["avg"]); return "0.50-0.80" if a < 0.8 else "0.80-0.90" if a < 0.9 else "0.90-0.95" if a < 0.95 else "0.95-1.00"


agg = defaultdict(lambda: [0, 0, 0.0])
for r in F:
    b = band(r); agg[b][0] += 1; agg[b][1] += float(r["result"]) < 0; agg[b][2] += float(r["result"])
print("by entry band", {k: [v[0], v[1], round(v[2], 2)] for k, v in sorted(agg.items())})
day = defaultdict(float)
for r in F:
    day[r["day"]] += float(r["result"])
top = sorted(day.items(), key=lambda x: -x[1])[:3]
print("top days", [(d, round(v, 2)) for d, v in top], "rest", round(sum(day.values()) - sum(v for _, v in top), 2))
late = [r for r in F if r["day"] >= "2026-09-04"]
print("from 2026-09-04:", [round(v, 3) for v in ratio(late)], "losses", sum(float(r["result"]) < 0 for r in late))
normal = [r for r in F if float(r["avg"]) >= 0.9]
print("entry >= 0.90:", [round(v, 3) for v in ratio(normal)], "losses", sum(float(r["result"]) < 0 for r in normal))
# break-even loss share at the observed normal-price wins
w = [float(r["result"]) for r in normal if float(r["result"]) > 0]
print("normal-price mean win", round(sum(w) / len(w), 3), "loss ~ -10.03; break-even loss share", round((sum(w) / len(w)) / (sum(w) / len(w) + 10.03), 4))
# months
mon = defaultdict(lambda: [0, 0, 0.0])
for r in F:
    k = r["day"][:7]; mon[k][0] += 1; mon[k][1] += float(r["result"]) < 0; mon[k][2] += float(r["result"])
print("by month", {k: [v[0], v[1], round(v[2], 2)] for k, v in sorted(mon.items())})
# missed tickets at an assumed fill at the limit
M = [r for r in R if r["status"] != "filled"]
fm = set(r["slug"] for r in F)
first = {}
for r in sorted(M, key=lambda r: float(r["t_abs"])):
    if r["slug"] not in fm and r["slug"] not in first:
        first[r["slug"]] = r
tot = 0.0; lost = 0
for s, r in first.items():
    m = G.get(s)
    if not m:
        continue
    outs = json.loads(m["outcomes"]); op = [float(v) for v in json.loads(m["outcomePrices"])]
    won = op[outs.index(r["fav"])]; p = float(r["limit"]); sh = 10 / p
    res = sh * won - 10 - 0.05 * p * (1 - p) * sh
    tot += res; lost += won == 0
print("missed markets", len(first), "assumed fill at limit total", round(tot, 2), "losing", lost)
