"""Add1 auditor: extra checks with own b1 code. (1) live-equivalent average capital (capital-hours x scale / 24 h);
(2) T2 without API trades within 5 s after h1 (double-count guard); (3) the wrong-reading event(s) at every level;
(4) loss-rate arithmetic. usage: python3 -I b3_extra.py"""
import os, json, math, collections, heapq
src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "b1_cells.py")).read()
exec(src.split("INF = float")[0])
INF = float("inf")
def caph(A, B, p, T2):
    cand, info = placed(p, T2); shares = math.floor(100 * B * 10000 / p) / 100
    cash = A; heap = []; seq = 0; ch = {"S": 0., "F": 0.}; peak = 0.; comm = 0.
    for t0, q, cid, e, end, ret, avail, w, nt_ in cand:
        while heap and heap[0][0] <= t0:
            _, _, dc, dcomm = heapq.heappop(heap); cash += dc; comm -= dcomm
        if cash < B - 1e-9: continue
        fs = min(shares, max(0., avail)); cost = fs * p / 1e4; pay = fs if w else 0.
        cash -= B; comm += B; peak = max(peak, comm)
        seq += 1; heapq.heappush(heap, (end, seq, B - cost, B - cost)); seq += 1; heapq.heappush(heap, (ret, seq, pay, cost))
        ch[e["part"]] += (B * (end - t0) + cost * (ret - end)) / 3.6e6
    return round((ch["S"] * SC["S"] + ch["F"] * SC["F"]) / 24, 1), peak
for c in [(1000, 50, 9950), (5000, 50, 9950), (INF, 50, 9950), (20000, 200, 9950), (5000, 200, 9950)]:
    print("live-equiv avg capital", c, caph(*c, True))
# (2) drop API trades with ts <= h1 + 5 s
api_orig = api
def api5(e, t, p, end):
    return [x for x in api_orig(e, t, p, end) if x[0] > e["h1"] + 5000]
api = api5; FILLCACHE.clear()
for c in [(1000, 50, 9950), (5000, 50, 9950), (20000, 200, 9950), (5000, 200, 9950)]:
    r, _, _ = run(*c, True, "CASH"); r.pop("info"); print("no-API-within-5s", json.dumps(r))
api = api_orig; FILLCACHE.clear()
# API-only contribution: T2 fills that come from API at all
for p in (9900, 9950, 9970, 9990):
    cand, _ = placed(p, True)
    wrong = [x for x in cand if x[7] == 0]
    print("level", p, "wrong-side placed", [(x[3]["slug"], x[3]["part"], round(x[6], 2), x[3]["ahead"][p]) for x in wrong])
allw = [e for e in alive if won(e) == 0]; print("wrong alive events", [(e["slug"], e["part"], e["best_ask_X"], e["ahead"]) for e in allw])
print("no 0/1 alive", sum(won(e) is None for e in alive))
# (4) loss-rate arithmetic for 5000/50/0.995 and 1000/50/0.995
for n, g, c in [(103, 0.2001, 4101.52 / 103), (49, 0.1929, 1880.99 / 49)]:
    be = g / (c + g)
    print("fills", n, "mean gain", g, "mean cost", round(c, 2), "break-even loss rate %.4f" % be, "P(0 losses | rate=be) %.3f" % ((1 - be) ** n), "rule-of-3 upper 95%% %.4f" % (3 / n),
          "exact 95%% upper %.4f" % (1 - 0.05 ** (1 / n)))
