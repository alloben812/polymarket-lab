"""Auditor's own fills + 200 USD account + D1..D4 from the stage-1 event records (data only; own code).
Mode: archive prints, order end censored at the coverage end (API tape unusable).
usage: python3 -I a2_account.py [ahead0]"""
import glob, gzip, pickle, json, hashlib, math, heapq, collections, sys
import numpy as np, pandas as pd
D = "/home/user/polymarket-lab/data/r02_sports_postgame_bid/"
R09 = "ahead0" in sys.argv
U = pd.read_parquet(D + "universe_all.parquet", columns=["cid", "event", "op", "closed"]).set_index("cid")
allev = []
nproc = collections.Counter()
for f in sorted(glob.glob(D + "ev/*.pkl.gz")):
    d = pickle.load(gzip.open(f, "rb")); nproc[d["summary"]["part"]] += 1; allev += d["events"]
best = {}
for e in sorted(allev, key=lambda e: (e["q"], e["cid"])):
    best.setdefault(e["cid"], e)
evs = list(best.values())
def won_of(e):
    op = json.loads(U.loc[e["cid"], "op"])
    if sorted(op) != ["0", "1"]: return None
    return 1 if op[e["side_token"]] == "1" else 0
for e in evs: e["W"] = won_of(e)
alive = [e for e in evs if e["alive"]]
print("events", len(evs), "alive", len(alive), "S/F alive", collections.Counter(e["part"] for e in alive), "games", len({U.loc[e['cid'],'event'] for e in alive}), "nproc", dict(nproc))
print("left_open alive", sum(e["left_open"] for e in alive), "no 0/1 alive", sum(e["W"] is None for e in alive), "state missing", sum(not e["state_at_t0"] for e in alive))
wrong = [e for e in alive if e["W"] == 0]; print("wrong alive", [(e["slug"], e["part"]) for e in wrong])
def wilson(k, n, z=1.959964):
    p = k / n; c = (p + z*z/(2*n)) / (1 + z*z/n); h = z*math.sqrt(p*(1-p)/n + z*z/(4*n*n)) / (1 + z*z/n); return c - h, c + h
print("D2 market", len(wrong) / len(alive), wilson(len(wrong), len(alive)))
gw = collections.defaultdict(int)
for e in alive: gw[U.loc[e["cid"], "event"]] |= (e["W"] == 0)
print("D2 game", sum(gw.values()), len(gw), wilson(sum(gw.values()), len(gw)))
cS = sorted(json.load(open("/home/user/polymarket-lab/data/soccer_follow_books/planned_hours.json"))["candidates"])
cF = sorted(json.load(open(D + "candidate_hours_F.json")))
hrs = lambda a, b: (pd.Timestamp(b + ":00:00", tz="UTC") - pd.Timestamp(a + ":00:00", tz="UTC")).total_seconds() / 86400
SC = {"S": len(cS) / nproc["S"] / hrs(cS[0], cS[-1]), "F": len(cF) / nproc["F"] / hrs(cF[0], cF[-1])}
print("scale", SC)
SIX = 6 * 3600 * 1000
def order_end(e):
    c = [e["q"] + SIX, e["h1"]]
    if e["exit_t"] is not None: c.append(e["exit_t"])
    if e["res_rt"] is not None: c.append(e["res_rt"])
    if e["closed_ms"] is not None: c.append(e["closed_ms"])
    end = min(c)
    grace = 1000 if (e["exit_t"] is not None and end == e["exit_t"]) else 0
    return end, grace
def elig_size(e, p, end, grace):
    pr = e["prints"]
    if pr.shape[1] == 0: return 0.0
    rt, ts, ro, asset, px, sz, buy = pr
    sa = e["side_asset"]; oa = sa + 1 if sa % 2 == 0 else sa - 1
    m = (rt > e["t0"]) & (rt <= end + grace)
    isS = (asset == sa) & (buy < 0.5) & (px <= p)
    isO = (asset == oa) & (buy > 0.5) & (10000 - px <= p)
    idx = np.nonzero(m & (isS | isO))[0]
    idx = idx[np.lexsort((ro[idx], ts[idx], rt[idx]))]
    tot = 0.0; used = []
    for j in idx:
        sidepx = px[j] if asset[j] == sa else 10000 - px[j]
        dup = False
        for (r2, a2, s2, p2) in used:
            if a2 != asset[j] and abs(rt[j] - r2) <= 1000 and abs(s2 - sz[j]) < 1e-6 and p2 == sidepx:
                dup = True; used.remove((r2, a2, s2, p2)); break
        if dup: continue
        used.append((rt[j], asset[j], sz[j], sidepx)); tot += sz[j]
    return tot
def tick_of(e):
    t = e.get("tick_recorded") if e["part"] == "F" else None
    return t if t is not None else e["tick_inferred"]
out = {}
for p in (9900, 9950, 9970, 9990):
    for B in (50, 200):
        shares = math.floor(100 * B * 10000 / p) / 100
        cand = []
        nt = nc = ncl = 0
        for e in alive:
            if e["W"] is None: continue
            end, grace = order_end(e)
            if p % tick_of(e) != 0: nt += 1; continue
            if e["best_ask_X"] is not None and e["best_ask_X"] <= p: nc += 1; continue
            if end <= e["t0"]: ncl += 1; continue
            ah = 0.0 if R09 else e["ahead"][p]
            fs = min(shares, max(0.0, elig_size(e, p, end, grace) - ah))
            cand.append((e["t0"], e["q"], e["cid"], e, end, fs))
        cand.sort(key=lambda x: (x[0], x[1], x[2]))
        cash = 200.0; heap = []; seq = 0; net = {"S": 0.0, "F": 0.0}; taken = nf = 0; contrib = []
        for t0, q, cid, e, end, fs in cand:
            while heap and heap[0][0] <= t0:
                cash += heapq.heappop(heap)[2]
            if cash < B - 1e-9: continue
            taken += 1; cost = fs * p / 10000; pay = fs if e["W"] == 1 else 0.0
            cash -= B; seq += 1; heapq.heappush(heap, (end, seq, B - cost))
            cl = e["closed_ms"] if e["closed_ms"] is not None else e["q"] + SIX
            seq += 1; heapq.heappush(heap, (max(cl, end), seq, pay))
            nr = pay - cost; net[e["part"]] += nr; nf += fs > 0
            contrib.append((e["q"], nr * SC[e["part"]], U.loc[cid, "event"]))
        D3 = net["S"] * SC["S"] + net["F"] * SC["F"]
        contrib.sort(key=lambda x: x[0])
        # halves over ALL alive events sorted by q: first ceil(n/2) alive events
        qs = sorted(e["q"] for e in alive); qcut = qs[math.ceil(len(qs) / 2) - 1]
        h1 = sum(c for qq, c, g in contrib if qq <= qcut); h2 = D3 - h1
        g = collections.defaultdict(float)
        for qq, c, gg in contrib: g[gg] += c
        top = sorted(g.values(), key=lambda v: -abs(v))
        out[(p, B)] = D3
        print(p, B, "tick", nt, "cross", nc, "closed", ncl, "placed", len(cand), "taken", taken, "filled", nf, "net S %.3f F %.3f" % (net["S"], net["F"]), "D3 %.3f" % D3, "halves %.3f %.3f" % (h1, h2), "top1 %.3f top3 %.3f" % (sum(top[:1]) / D3 if D3 else 0, sum(top[:3]) / D3 if D3 else 0))
