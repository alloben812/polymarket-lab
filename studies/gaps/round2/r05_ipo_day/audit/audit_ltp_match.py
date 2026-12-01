"""RND2-05 audit: match each part (b) tape fill to an archive last_trade_price row of the winner market (either token, mirrored price for the other token).
usage: python3 -I audit_ltp_match.py"""
import json, os, pickle, glob, datetime as dt, collections
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "../../../../.."))
D = os.path.join(ROOT, "data", "r05_ipo_day")
ev = json.load(open(os.path.join(D, "ev_closed.json")))
m = [m for e in ev if e["slug"] == "anthropic-opening-share-price-on-ipo-day" for m in e["markets"] if json.loads(m["outcomePrices"])[0] == "1"][0]
cid = m["conditionId"]; yes, no = json.loads(m["clobTokenIds"])
hx = lambda t: format(int(t), "064x")
U = lambda s: int(dt.datetime.strptime("2026-11-19 " + s, "%Y-%m-%d %H:%M:%S").replace(tzinfo=dt.timezone.utc).timestamp())
B0, B1 = U("08:35:21"), U("18:52:44")
ltp = []; assets = collections.Counter()
for f in sorted(glob.glob(os.path.join(D, "ladderO_2026-11-19T*.pkl"))):
    P = pickle.load(open(f, "rb"))
    for r in P["rows"]:
        if r["market"] == cid and r["et"] == "last_trade_price":
            yp = float(r["p"]) if r["a"] == hx(yes) else 1 - float(r["p"])
            assets["yes" if r["a"] == hx(yes) else ("no" if r["a"] == hx(no) else "other")] += 1
            ltp.append((r["ts"] / 1000.0, round(yp, 4), round(float(r["z"]), 2)))
    del P
print("ltp assets", dict(assets), "in window", sum(1 for t in ltp if B0 <= t[0] <= B1))
T = [json.loads(l) for l in open(os.path.join(D, "tape_O.jsonl"))]
print("tape rows winner market in window", sum(1 for r in T if r["cid"] == cid and B0 <= r["ts"] <= B1))
B = [r for r in T if r["side"] == "BUY" and r["token"] == yes and r["p"] <= 0.5 and B0 <= r["ts"] <= B1]
idx = collections.defaultdict(list)
for t, p, z in ltp: idx[(p, z)].append(t)
un = []; lags = []
for r in B:
    c = [t for t in idx.get((round(r["p"], 4), round(r["z"], 2)), []) if r["ts"] - 30 <= t <= r["ts"] + 5]
    if c: lags.append(r["ts"] - min(c, key=lambda t: abs(t - r["ts"])))
    else: un.append(r)
print("matched", len(B) - len(un), "of", len(B), "unmatched usd", round(sum(r["p"] * r["z"] for r in un), 2))
lags.sort(); print("tape minus archive venue ts (s): min/median/max", round(lags[0], 2), round(lags[len(lags)//2], 2), round(lags[-1], 2))
for r in un[:8]:
    near = sorted((abs(t - r["ts"]), t, p, z) for t, p, z in ltp if abs(t - r["ts"]) < 20)[:3]
    print(dt.datetime.fromtimestamp(r["ts"], dt.timezone.utc).strftime("%H:%M:%S"), r["p"], r["z"], [(round(a, 1), p, z) for a, t, p, z in near])
