"""Auditor: best bid/ask of a YES token at one time (own replay, direct token), for the hindsight quote check."""
import pickle, csv, sys, datetime as dt
D = "/home/user/polymarket-lab/data/r04_monthly_precipitation/"
G = list(csv.DictReader(open(D + "markets_extract.csv"))); ROW = {r["mid"]: i for i, r in enumerate(G)}
tag, when = sys.argv[1], sys.argv[2]
te = int(dt.datetime.fromisoformat(when + "+00:00").timestamp() * 1000)
d = pickle.load(open(D + f"ex/{tag}.pkl", "rb"))
for mid in sys.argv[3:]:
    a = 2 * ROW[mid]
    ob = d["open"].get(a, ({}, {}, 0, 1)); bids = dict(ob[0]); asks = dict(ob[1])
    ev = [(x[0], 0, x[2], x[0] + x[1], ("s", x[4], x[5])) for x in d["book"] if x[3] == a]
    pc = d["pc"]; s = pc[2] == a
    ev += [(int(t), 1, int(ro), int(t + l), ("p", round(p, 3), z, b > .5)) for t, l, p, z, b, ro in zip(pc[0][s], pc[1][s], pc[3][s], pc[4][s], pc[5][s], pc[6][s])]
    ev.sort(key=lambda e: (e[0], e[1], e[2])); m = 0
    for e in ev:
        m = max(m, e[3])
        if m > te: break
        o = e[4]
        if o[0] == "s": bids = {k: v for k, v in o[1].items() if v > 0}; asks = {k: v for k, v in o[2].items() if v > 0}
        else:
            bk = bids if o[3] else asks
            if o[2] > 0: bk[o[1]] = o[2]
            else: bk.pop(o[1], None)
    print(mid, G[ROW[mid]]["title"], "bid", max(bids) if bids else None, "ask", min(asks) if asks else None)
