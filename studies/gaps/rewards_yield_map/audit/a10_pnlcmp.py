import json, csv
A = "/home/user/polymarket-lab/data/rewards_yield_map"; O = "/home/user/polymarket-lab/studies/gaps/rewards_yield_map/out"
C = sorted(json.load(open(A + "/candidates.json"))); gam = json.load(open(A + "/gamma.json"))
S = json.load(open(A + "/audit/sample12.json"))["selected"]
U = {(int(r["ci"]), r["date"]): r for r in csv.DictReader(open(O + "/universe_market_days.csv"))}
KM = {"hP": "halfP", "hO": "halfO", "0P": "k0P", "0O": "k0O"}
tot = {k: [0.0, 0.0] for k in KM}; lines = []
for s in S:
    rep = json.load(open(f"{A}/audit/rep_{s['ci']}.json"))
    g = gam.get(C[s["ci"]]) or {}
    fv, src = rep["end_mark"], "end_mark"
    try:
        op = json.loads(g.get("outcomePrices") or "null")
    except Exception:
        op = None
    if g.get("closed") and op in (["1", "0"], ["0", "1"]):
        fv, src = float(op[0]), "settle"
    for k, kk in KM.items():
        mine = sum(((fv if side == 0 else 1 - fv) - px) * sz for d, side, px, sz, t in rep["fills"][k] if d == s["day"]) if fv is not None else float("nan")
        auth = float(U[(s["ci"], s["day"])][f"pnl__{kk}"])
        tot[k][0] += auth; tot[k][1] += mine
        if abs(auth - mine) > 0.01:
            lines.append((s["ci"], s["day"], k, src, round(auth, 3), round(mine, 3)))
print("differences > 0.01:", lines)
print("totals auth/mine:", {k: (round(a, 2), round(b, 2)) for k, (a, b) in tot.items()})
