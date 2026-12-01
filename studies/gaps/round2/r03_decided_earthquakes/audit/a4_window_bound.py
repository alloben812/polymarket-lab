"""Audit RND2-03, part 4: sensitivity of D1 to the 'one sweep at the decision moment' choice. From the tapes of all 203 windows:
liquidity that other takers found at winner prices <= 0.985 after the decision (taker buys of winner exposure) and winner sells at
<= 0.97 (maker fills). Bound per window with at most 200 USD committed in that window (cheapest trades first), ignoring overlap
between windows (so it is generous). Run: python3 -I a4_window_bound.py <data_dir>"""
import sys, json
import pandas as pd
D = sys.argv[1]
G = {}
for e in json.load(open(f"{D}/gamma/events_all.json")):
    for m in e["markets"]: G[m["conditionId"]] = (e["slug"], m)
L = pd.read_csv(f"{D}/labels.csv"); L = L[L.late == 0]
tot50 = tot200 = mk200 = 0.0; per = []
for r in L.itertuples():
    ev, m = G[r.cid]; oc = json.loads(m["outcomes"]); wt = json.loads(m["clobTokenIds"])[oc.index(r.label)]
    q = pd.Timestamp(r.decision).timestamp(); c = pd.Timestamp(r.closed_time).timestamp(); rate = float(r.fee_rate)
    buys = []; sells = 0.0
    for x in json.load(open(f"{D}/tapes/{r.cid}.json"))["rows"]:
        if not (q < x["ts"] <= c): continue
        win = x["token"] == wt; pw = x["price"] if win else 1 - x["price"]
        if (x["side"] == "BUY") == win and pw <= 0.985 + 1e-9: buys.append((pw, x["size"]))
        if (x["side"] == "SELL") == win and pw <= 0.97 + 1e-9: sells += x["size"]
    def take(cap):
        cost = g = 0.0
        for p, s in sorted(buys):
            if cost >= cap: break
            k = min(s, (cap - cost) / p); cost += k * p; g += k * (1 - p - rate * p * (1 - p))
        return g
    g50, g200 = take(50), take(200); m200 = 0.03 * min(sells, 200 / 0.97)
    per.append((ev, r.cls, g50, g200, m200)); tot50 += g50; tot200 += g200; mk200 += m200
mo = 105 / 30.44
P = pd.DataFrame(per, columns=["event", "cls", "tk50", "tk200", "mk200"])
print(f"taker bound 50 USD/window: {tot50:.2f} USD ({tot50/mo:.2f}/month); 200 USD/window: {tot200:.2f} ({tot200/mo:.2f}/month)")
print(f"maker bound 200 USD bid/window, no queue: {mk200:.2f} ({mk200/mo:.2f}/month)")
print(f"sum 50/50 sizing: {(tot50 + 0.03*0)/1:.2f}; sum 200 sizing taker+maker: {tot200+mk200:.2f} ({(tot200+mk200)/mo:.2f}/month)")
T = P[P.cls.isin(["Tw", "Tc"])]
print(f"T only: taker200 {T.tk200.sum():.2f} maker200 {T.mk200.sum():.2f} -> {(T.tk200.sum()+T.mk200.sum())/mo:.2f}/month")
print(P.sort_values("tk200", ascending=False).head(6).round(2).to_string())
print(f"T only, 50 USD sizing: taker {T.tk50.sum():.2f} -> {T.tk50.sum()/mo:.2f}/month")
top = P.tk50.max(); print(f"all windows 50 USD sizing without the single largest window ({top:.2f}): {(tot50-top)/mo:.2f}/month")
