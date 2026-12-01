"""INFORMATION ONLY (not the rule): what the account gives if the data-API tape were treated as usable
(order end without the coverage end; fills = archive prints inside the coverage + API taker trades with block time > h1),
with the API timestamps used as they are. Events without a tape on disk are counted."""
import glob, gzip, pickle, json, math, heapq, collections, os, sys
import numpy as np, pandas as pd
D = "/home/user/polymarket-lab/data/r02_sports_postgame_bid/"
U = pd.read_parquet(D + "universe_all.parquet", columns=["cid", "op", "tok0"]).set_index("cid")
allev = []; nproc = collections.Counter()
for f in sorted(glob.glob(D + "ev/*.pkl.gz")):
    d = pickle.load(gzip.open(f, "rb")); nproc[d["summary"]["part"]] += 1; allev += d["events"]
best = {}
for e in sorted(allev, key=lambda e: (e["q"], e["cid"])): best.setdefault(e["cid"], e)
alive = [e for e in best.values() if e["alive"]]
SC = {"S": 0.15156715837502915, "F": 0.5822732868280672}  # checked equal to own computation in a2
SIX = 6 * 3600 * 1000
def tape(cid):
    for sub in ("tapes", "tapes_info"):
        fn = D + sub + "/" + cid + ".json"
        if os.path.exists(fn):
            t = json.load(open(fn)); return t if t.get("rows") is not None else None
    return None
def won(e):
    op = json.loads(U.loc[e["cid"], "op"]); return 1 if op[e["side_token"]] == "1" else 0
def end_full(e):
    c = [e["q"] + SIX]
    for k in ("exit_t", "res_rt", "closed_ms"):
        if e[k] is not None: c.append(e[k])
    end = min(c); return end, (1000 if e["exit_t"] is not None and end == e["exit_t"] else 0)
def arch(e, p, end, grace):
    pr = e["prints"]
    if pr.shape[1] == 0: return []
    rt, ts, ro, asset, px, sz, buy = pr; sa = e["side_asset"]; oa = sa ^ 1
    m = (rt > e["t0"]) & (rt <= end + grace) & (((asset == sa) & (buy < .5) & (px <= p)) | ((asset == oa) & (buy > .5) & (10000 - px <= p)))
    return [(rt[j], asset[j], sz[j], px[j] if asset[j] == sa else 10000 - px[j]) for j in np.nonzero(m)[0]]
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
for p in (9900, 9950, 9970, 9990):
    B = 50; shares = math.floor(100 * B * 10000 / p) / 100
    cand = []
    for e in alive:
        tk = e.get("tick_recorded") if e["part"] == "F" else None
        tk = tk if tk is not None else e["tick_inferred"]
        end, grace = end_full(e)
        if p % tk or (e["best_ask_X"] is not None and e["best_ask_X"] <= p) or end <= e["t0"]: continue
        cand.append((e["t0"], e["q"], e["cid"], e, end, grace))
    cand.sort(key=lambda x: x[:3])
    cash = 200.0; heap = []; seq = 0; net = {"S": 0., "F": 0.}; taken = nf = notape = 0; contrib = []; qs = sorted(x["q"] for x in alive); qcut = qs[math.ceil(len(qs) / 2) - 1]
    for t0, q, cid, e, end, grace in cand:
        while heap and heap[0][0] <= t0: cash += heapq.heappop(heap)[2]
        if cash < B - 1e-9: continue
        items = arch(e, p, min(end, e["h1"]), grace if end < e["h1"] else 0)
        if end > e["h1"]:
            t = tape(cid)
            if t is None: notape += 1
            else: items += api(e, t, p, end)
        fs = min(shares, max(0., dedupe(items) - e["ahead"][p]))
        w = won(e); cost = fs * p / 1e4; pay = fs if w else 0.
        taken += 1; nf += fs > 0; cash -= B
        seq += 1; heapq.heappush(heap, (end, seq, B - cost))
        cl = e["closed_ms"] if e["closed_ms"] is not None else e["q"] + SIX
        seq += 1; heapq.heappush(heap, (max(cl, end), seq, pay)); net[e["part"]] += pay - cost; contrib.append((e["q"], (pay - cost) * SC[e["part"]], cid, fs))
    h1_ = sum(c for qq, c, _, _ in contrib if qq <= qcut); h2_ = sum(c for qq, c, _, _ in contrib if qq > qcut); top = sorted((c for _, c, _, f in contrib if f > 0), reverse=True); print("   halves %.3f %.3f top1 %.3f top3 %.3f nfilled" % (h1_, h2_, top[0] if top else 0, sum(top[:3])), len(top)); print(p, "taken", taken, "taken without tape", notape, "filled", nf, "net S %.3f F %.3f" % (net["S"], net["F"]), "D3-like %.3f" % (net["S"] * SC["S"] + net["F"] * SC["F"]))
