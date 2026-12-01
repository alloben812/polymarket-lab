"""Add1 auditor's own recompute (no executor functions imported). Fills code follows the main-run auditor's a2/a5
(own code of the previous auditor). Cells fixed beforehand: the executor's best cell per account size (T2) plus
5000/50/0.999 (sha1 'R3-02-add1-audit:'+cell, see hash_cell.txt), and the same in T1.
Two capital models: CASH (gains reusable, as the executor writes) and LIT (addendum text: free = account - committed).
usage: python3 -I b1_cells.py"""
import glob, gzip, pickle, json, math, heapq, collections, os, sys
import numpy as np, pandas as pd
D = "/home/user/polymarket-lab/data/r02_sports_postgame_bid/"
U = pd.read_parquet(D + "universe_all.parquet", columns=["cid", "op", "tok0", "event"]).set_index("cid")
allev = []; nproc = collections.Counter()
for f in sorted(glob.glob(D + "ev/*.pkl.gz")):
    d = pickle.load(gzip.open(f, "rb")); nproc[d["summary"]["part"]] += 1; allev += d["events"]
best = {}
for e in sorted(allev, key=lambda e: (e["q"], e["cid"])): best.setdefault(e["cid"], e)
alive = [e for e in best.values() if e["alive"]]
cS = sorted(json.load(open("/home/user/polymarket-lab/data/soccer_follow_books/planned_hours.json"))["candidates"])
cF = sorted(json.load(open(D + "candidate_hours_F.json")))
hrs = lambda a, b: (pd.Timestamp(b + ":00:00", tz="UTC") - pd.Timestamp(a + ":00:00", tz="UTC")).total_seconds() / 86400
SC = {"S": len(cS) / nproc["S"] / hrs(cS[0], cS[-1]), "F": len(cF) / nproc["F"] / hrs(cF[0], cF[-1])}
print("alive", len(alive), "nproc", dict(nproc), "candS", len(cS), "candF", len(cF), "scale", SC)
SIX = 6 * 3600 * 1000
qs = sorted(e["q"] for e in alive); qcut = qs[math.ceil(len(qs) / 2) - 1]
TC = collections.Counter()
def tape(cid):
    for sub in ("tapes", "tapes_info"):
        fn = D + sub + "/" + cid + ".json"
        if os.path.exists(fn):
            t = json.load(open(fn))
            if t.get("rows") is not None: return t
    return None
TAPES = {}
def won(e):
    op = json.loads(U.loc[e["cid"], "op"])
    if sorted(op) != ["0", "1"]: return None
    return 1 if op[e["side_token"]] == "1" else 0
def end_of(e, T2):
    c = [e["q"] + SIX]
    if not T2: c.append(e["h1"])
    for k in ("exit_t", "res_rt", "closed_ms"):
        if e[k] is not None: c.append(e[k])
    end = min(c); return end, (1000 if e["exit_t"] is not None and end == e["exit_t"] else 0)
def arch(e, p, end, grace):
    pr = e["prints"]
    if pr.shape[1] == 0: return []
    rt, ts, ro, asset, px, sz, buy = pr; sa = e["side_asset"]; oa = sa ^ 1
    m = (rt > e["t0"]) & (rt <= end + grace) & (((asset == sa) & (buy < .5) & (px <= p)) | ((asset == oa) & (buy > .5) & (10000 - px <= p)))
    return [(rt[j], asset[j] - (sa & ~1), sz[j], px[j] if asset[j] == sa else 10000 - px[j]) for j in np.nonzero(m)[0]]
def api(e, t, p, end):
    out = []; tok0 = U.loc[e["cid"], "tok0"]
    for x in t["rows"]:
        tms = int(x["ts"]) * 1000
        if not (tms > e["h1"] and tms > e["t0"] and tms <= end): continue
        tok = 0 if x["token"] == tok0 else 1; px = int(round(float(x["price"]) * 10000)); sz = float(x["size"])
        if tok == e["side_token"] and x["side"] == "SELL" and px <= p: out.append((tms, tok, sz, px))
        elif tok != e["side_token"] and x["side"] == "BUY" and 10000 - px <= p: out.append((tms, tok, sz, 10000 - px))
    return out
def dedupe(items):
    items.sort(); used = []; tot = 0.0
    for it in items:
        hit = next((u for u in used if u[1] != it[1] and abs(u[0] - it[0]) <= 1000 and abs(u[2] - it[2]) < 1e-6 and u[3] == it[3]), None)
        if hit: used.remove(hit); continue
        used.append(it); tot += it[2]
    return tot
FILLCACHE = {}
def placed(p, T2):
    key = (p, T2)
    if key in FILLCACHE: return FILLCACHE[key]
    cand = []; nt = nc = ncl = nw = 0; notape = 0
    for e in alive:
        w = won(e)
        if w is None: nw += 1; continue
        tk = e.get("tick_recorded") if e["part"] == "F" else None
        tk = tk if tk is not None else e["tick_inferred"]
        end, grace = end_of(e, T2)
        if p % tk: nt += 1; continue
        if e["best_ask_X"] is not None and e["best_ask_X"] <= p: nc += 1; continue
        if end <= e["t0"]: ncl += 1; continue
        items = arch(e, p, min(end, e["h1"]), grace if end < e["h1"] else 0)
        nt_ = False
        if T2 and end > e["h1"]:
            if e["cid"] not in TAPES: TAPES[e["cid"]] = tape(e["cid"])
            t = TAPES[e["cid"]]
            if t is None: nt_ = True
            else: items += api(e, t, p, end)
        avail = dedupe(items) - e["ahead"][p]
        cl = e["closed_ms"] if e["closed_ms"] is not None else e["q"] + SIX
        cand.append((e["t0"], e["q"], e["cid"], e, end, max(cl, end), avail, w, nt_))
    cand.sort(key=lambda x: x[:3])
    FILLCACHE[key] = (cand, dict(not_tick=nt, cross=nc, closed=ncl, no01=nw))
    return FILLCACHE[key]
def run(A, B, p, T2, model):
    cand, info = placed(p, T2)
    shares = math.floor(100 * B * 10000 / p) / 100
    cash = A; comm = 0.0; heap = []; seq = 0; peak = 0.0
    net = {"S": 0., "F": 0.}; taken = nf = lose = 0; lose_cost = 0.; fusd = 0.; notape = 0
    contrib = collections.defaultdict(float); halves = [0., 0.]; fills = []
    for t0, q, cid, e, end, ret, avail, w, nt_ in cand:
        while heap and heap[0][0] <= t0:
            _, _, dc, dcomm = heapq.heappop(heap); cash += dc; comm -= dcomm
        free = (A - comm) if model == "LIT" else cash
        if free < B - 1e-9: continue
        fs = min(shares, max(0., avail)); cost = fs * p / 1e4; pay = fs if w else 0.
        taken += 1; cash -= B; comm += B; peak = max(peak, comm); notape += nt_
        seq += 1; heapq.heappush(heap, (end, seq, B - cost, B - cost))
        seq += 1; heapq.heappush(heap, (ret, seq, pay, cost))
        r = pay - cost; net[e["part"]] += r
        if fs > 0:
            nf += 1; fusd += cost; fills.append((e["part"], r, cid))
            if not w: lose += 1; lose_cost += cost
        c = r * SC[e["part"]]; contrib[U.loc[cid, "event"]] += c; halves[0 if q <= qcut else 1] += c
    D3 = net["S"] * SC["S"] + net["F"] * SC["F"]
    base = A if A != float("inf") else peak
    return dict(cell=f"{A}/{B}/{p/1e4}", reading="T2" if T2 else "T1", model=model, placed=len(cand), taken=taken, skip=(len(cand) - taken) / len(cand),
                filled=nf, filled_usd=round(fusd, 2), peak=round(peak, 2), netS=round(net["S"], 4), netF=round(net["F"], 4), D3=round(D3, 4), yield_pct=round(100 * D3 / base, 4),
                h1=round(halves[0], 3), h2=round(halves[1], 3), lose=lose, lose_cost=round(lose_cost, 2), notape=notape, info=info), contrib, fills
INF = float("inf")
CELLS = [(1000, 50, 9950), (5000, 50, 9950), (20000, 200, 9950), (INF, 50, 9950), (5000, 50, 9990), (1000, 50, 9900), (INF, 200, 9950), (5000, 200, 9950), (20000, 50, 9950)]
games = sorted({U.loc[e["cid"], "event"] for e in alive})
res = []
for T2 in (True, False):
    for A, B, p in CELLS:
        for model in ("CASH", "LIT"):
            if model == "LIT" and A == INF: continue
            r, contrib, fills = run(A, B, p, T2, model)
            if model == "CASH" and T2 and (A, B, p) in [(1000, 50, 9950), (5000, 50, 9950), (5000, 50, 9990)]:
                v = np.array([contrib.get(g, 0.) for g in games]); rng = np.random.default_rng(7)
                bs = np.array([v[rng.integers(0, len(v), len(v))].sum() for _ in range(2000)])
                r["boot5_95_yield"] = [round(100 * x / A, 4) for x in np.percentile(bs, [5, 95])]
                r["boot_share_D3_le0"] = float((bs <= 0).mean())
                nS = sum(1 for f in fills if f[0] == "S"); nF = len(fills) - nS
                r["fills_S_F"] = [nS, nF]; r["mean_gain_per_fill"] = round(float(np.mean([f[1] for f in fills])), 4) if fills else None
                r["D3_if_one_S_loss"] = round(r["D3"] - B * SC["S"] * 0.995, 3); r["D3_if_one_F_loss"] = round(r["D3"] - B * SC["F"] * 0.995, 3)
            res.append(r); print(json.dumps(r), flush=True)
json.dump(res, open(os.path.dirname(os.path.abspath(__file__)) + "/b1_out.json", "w"), indent=1)
