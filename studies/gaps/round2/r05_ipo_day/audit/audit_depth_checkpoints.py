"""RND2-05 audit: displayed Yes ask stock at <= 0.50 of the winner of Ladder O at fixed checkpoints (every 30 min from the window start),
own replay (opening_state + book snapshots + price_change on the receive clock). A follower that sweeps at fixed times, no look-ahead
in the timing; impact of the sweep on later states is ignored (indicative only).
usage: python3 -I audit_depth_checkpoints.py"""
import json, os, pickle, glob, datetime as dt
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "../../../../.."))
D = os.path.join(ROOT, "data", "r05_ipo_day")
ev = json.load(open(os.path.join(D, "ev_closed.json")))
m = [m for e in ev if e["slug"] == "anthropic-opening-share-price-on-ipo-day" for m in e["markets"] if json.loads(m["outcomePrices"])[0] == "1"][0]
cid = m["conditionId"]; yes = json.loads(m["clobTokenIds"])[0]; Y = format(int(yes), "064x")
U = lambda s: int(dt.datetime.strptime("2026-11-19 " + s, "%Y-%m-%d %H:%M:%S").replace(tzinfo=dt.timezone.utc).timestamp())
B0, B1 = U("08:35:21"), U("18:52:44")
cps = list(range(B0, U("16:49:00"), 1800))
res = []; asks = None; ci = 0
stock = lambda a: sum(p * z for p, z in a.items() if p <= 0.50 + 1e-9)
for f in sorted(glob.glob(os.path.join(D, "ladderO_2026-11-19T*.pkl"))):
    P = pickle.load(open(f, "rb"))
    asks = dict(P["open"][Y]["asks"]) if Y in P["open"] else (asks or {})
    ev_ = [r for r in P["rows"] if r["market"] == cid and r["a"] == Y and r["et"] in ("book", "price_change")]
    ev_.sort(key=lambda r: r["ro"])
    for r in ev_:
        t = (r["ts"] + (r["lag"] or 0)) / 1000.0
        while ci < len(cps) and cps[ci] < t and cps[ci] >= P["h0"] / 1000:
            res.append((cps[ci], stock(asks), min(asks) if asks else None)); ci += 1
        if r["et"] == "book": asks = dict(r["asks"])
        elif r["side"] == "SELL":
            p, z = round(float(r["p"]), 4), float(r["z"])
            if z > 0: asks[p] = z
            else: asks.pop(p, None)
    while ci < len(cps) and cps[ci] < P["h0"] / 1000 + 3600:
        res.append((cps[ci], stock(asks), min(asks) if asks else None)); ci += 1
    del P
for t, s, b in res: print(dt.datetime.fromtimestamp(t, dt.timezone.utc).strftime("%H:%M:%S"), round(s, 2), b)
print("sum over checkpoints", round(sum(s for t, s, b in res), 2), "n", len(res))
