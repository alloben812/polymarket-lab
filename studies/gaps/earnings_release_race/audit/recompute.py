"""Independent recomputation (audit). Raw inputs only: data/gaps_earnings events_closed.json, tapes/*.json, edgar/*.json.
Does NOT import analyze.py. Computes the prepared-order net for late part at EDGAR + 30.9 s and d=5 s anchor, S=50.
Also anchor-sanity diagnostics."""
import json, glob, os, sys, math
from datetime import datetime, timedelta, timezone
D = "/home/user/polymarket-lab/data/gaps_earnings/"
def T(s): return datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp()
tick = {v["ticker"].lower(): v["cik_str"] for v in json.load(open(D+"edgar/company_tickers.json")).values()}
ev = [e for e in json.load(open(D+"events_closed.json")) if "2026-08-01" <= e["endDate"][:10] <= "2026-11-29" and e.get("markets")]
def edgar(slug, end):
    t = slug.split("-")[0].lower(); c = tick.get(t)
    if c is None: return None
    f = D+f"edgar/CIK{c:010d}.json"
    if not os.path.exists(f): return None
    r = json.load(open(f))["filings"]["recent"]
    e = T(end); lo = e-3*86400; hi = e+45*86400
    best = None
    for form, items, acc in zip(r["form"], r["items"], r["acceptanceDateTime"]):
        if form not in ("8-K", "8-K/A") or "2.02" not in (items or ""): continue
        a = T(acc)
        # window on acceptance timestamp instead of filingDate (independent variant); daily granularity tolerance
        if not (lo - 86400 <= a <= hi + 86400): continue
        if best is None or a < best: best = a
    return best
def fee(q, r): return r*q*(1-q)
def prints(m, win_label):
    rows = json.load(open(D+f"tapes/{m['conditionId']}.json"))
    out = []
    for r in rows:
        t = r["timestamp"]-3; p = r["price"]; s = r["size"]
        won = (r["outcome"] == win_label)
        if r["side"] == "BUY" and won: out.append((t, p, s, "o", r["proxy_wallet"]))
        elif r["side"] == "SELL" and not won: out.append((t, 1-p, s, "o", r["proxy_wallet"]))
        else: out.append((t, p if won else 1-p, s, "x", r["proxy_wallet"]))
    return sorted(out)
def sim(pr, start, S, rate, cap=0.97):
    cost = sh = fe = 0.0
    for t, q, s, k, w in pr:
        if k != "o" or t < start or t >= start+600 or q > cap: continue
        room = S-cost
        if room <= 1e-9: break
        n = min(s, room/q); cost += n*q; sh += n; fe += n*fee(q, rate)
    return sh-cost-fe, cost
if __name__ == "__main__":
    L = 28.9
    tot = {"edgar": [0, 0, 0.0], "d5": [0, 0, 0.0]}; n_late = 0; rows = []
    for e in ev:
        m = e["markets"][0]
        pz = [float(x) for x in json.loads(m["outcomePrices"])]
        if max(pz) < 0.99: continue
        outs = json.loads(m["outcomes"]); wl = outs[pz.index(max(pz))]
        rate = (m.get("feeSchedule") or {}).get("rate") or 0.0
        te = edgar(e["slug"], m["endDate"])
        if te is None: continue
        late = m["endDate"][:10] >= "2026-10-01"
        pr = prints(m, wl)
        pre = [x for x in pr if x[0] < te-1800]
        ppre = pre[-1][1] if pre else None
        thr = min(0.95, (ppre if ppre is not None else 0.5)+0.10)
        rc = [x for x in pr if te-1800 <= x[0] <= te+1800 and x[2] > 0 and x[1] >= thr]
        t0 = min(te, rc[0][0]) if rc else te
        for name, st in (("edgar", te+L+2), ("d5", t0+5)):
            net, cost = sim(pr, st, 50, rate)
            if late:
                tot[name][0] += 1; tot[name][1] += cost > 0; tot[name][2] += net
        if late: n_late += 1
    print("late markets with T_edgar:", n_late)
    for k, v in tot.items(): print(k, "markets", v[0], "filled", v[1], "sum net %.2f" % v[2])
