"""Auditor's own replay of the windows (no executor code imported). Inputs: the executor's extracted hour pickles (raw rows of the
leg assets), markets_extract.csv (asset code map), legs.csv (gamma outcomes, closedTime) and the auditor's own labels (a1_labels.json).
Target token read directly when it has rows in the hour (both tokens are in the archive rows); the mirror is used as a cross-check."""
import pickle, json, csv, glob, os, sys, datetime as dt
import numpy as np
D = "/home/user/polymarket-lab/data/r04_monthly_precipitation/"
A = "/home/user/polymarket-lab/studies/gaps/round2/r04_monthly_precipitation/audit/"
MODE = sys.argv[1] if len(sys.argv) > 1 else "direct"   # direct | mirror
G = list(csv.DictReader(open(D + "markets_extract.csv")))
ROW = {r["mid"]: i for i, r in enumerate(G)}
LEGS = {r["mid"]: r for r in csv.DictReader(open(D + "legs.csv"))}
LAB = json.load(open(A + "a1_labels.json"))
def ts(s): return int(dt.datetime.fromisoformat(s.replace(" ", "T").replace("+00", "+00:00") if s.endswith("+00") else s).timestamp() * 1000)
def iso(ms): return dt.datetime.fromtimestamp(ms / 1000, dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S")
# windows
W = []
for ev, r in LAB.items():
    clm = r["clm"][0] if r["clm"] else None
    for l in r["legs"]:
        close = ts(LEGS[l["mid"]]["closedTime"]) if LEGS[l["mid"]]["closedTime"] else ts("2026-12-01T00:00:00+00:00")
        op = json.loads(LEGS[l["mid"]]["op"]); settled = LEGS[l["mid"]]["closed"] == "True" and op in (["1","0"],["0","1"])
        if l["dead"]:
            t0 = ts(l["dead"][0]) + 600000
            W.append(dict(kind="dead", ev=ev, mid=l["mid"], title=l["title"], t0=t0, close=close, right=(None if not settled else op[0] == "0")))
        if l["clm_winner"] and clm:
            t0 = ts(clm[0]) + 600000
            W.append(dict(kind="winner", ev=ev, mid=l["mid"], title=l["title"], t0=t0, close=close, right=(None if not settled else op[0] == "1")))
HOURS = sorted(os.path.basename(f)[:-4] for f in glob.glob(D + "ex/*.pkl"))
def mil(p): return int(round(p * 1000))
out_takes, out_w = [], []
cache = {}
def hour_events(tag):
    if tag in cache: return cache[tag]
    d = pickle.load(open(D + f"ex/{tag}.pkl", "rb")); cache.clear(); cache[tag] = d; return d
for w in W:
    row = ROW[w["mid"]]
    want = 2 * row + (1 if w["kind"] == "dead" else 0)     # token whose asks are bought
    other = want ^ 1
    takes = []; nevals = 0; first = None; bestasks = []; flags = set()
    for tag in HOURS:
        h0 = int(dt.datetime.fromisoformat(tag + ":00:00+00:00").timestamp() * 1000); h1 = h0 + 3600000
        if h1 <= w["t0"] or h0 >= w["close"]: continue
        evals = [t for t in range(w["t0"] + max(0, -(-(h0 - w["t0"]) // 60000)) * 60000, min(h1, w["close"]), 60000) if t >= h0]
        if not evals: continue
        d = hour_events(tag)
        tok = want if MODE == "direct" else other
        # build event list for tok: (ts, kind, ro, rt, op)
        evs = []
        for (t, lag, ro, a, b, k) in [(x[0], x[1], x[2], x[3], x[4], x[5]) for x in d["book"]]:
            if a == tok: evs.append((t, 0, ro, t + lag, ("snap", b, k)))
        pcs = d["pc"]
        if pcs.shape[1]:
            sel = pcs[2] == tok
            for t, lag, pr, sz, side, ro in zip(pcs[0][sel], pcs[1][sel], pcs[3][sel], pcs[4][sel], pcs[5][sel], pcs[6][sel]):
                evs.append((int(t), 1, int(ro), int(t + lag), ("pc", mil(pr), float(sz), side > 0.5)))
        evs.sort(key=lambda e: (e[0], e[1], e[2]))
        rtmax = 0; seq = []
        for e in evs:
            rtmax = max(rtmax, e[3]); seq.append((rtmax, e[4]))
        if tok not in d["open"] and not seq:
            continue  # book missing
        ob = d["open"].get(tok, ({}, {}, 0, 1))
        bids = {mil(p): s for p, s in ob[0].items()}; asks = {mil(p): s for p, s in ob[1].items()}
        def side_levels():  # asks of the wanted token in thousandths
            if MODE == "direct": return dict(asks)
            return {1000 - p: s for p, s in bids.items()}
        hist = []  # hist of (rt, levels dict) after each change; taken-level flags carried across hours
        cur = side_levels(); hist.append((h0, cur))
        for f in list(flags):
            if f not in cur: flags.discard(f)
        i = 0
        for te in evals:
            while i < len(seq) and seq[i][0] <= te:
                rt, op = seq[i]; i += 1
                if op[0] == "snap":
                    bids = {mil(p): s for p, s in op[1].items() if s > 0}; asks = {mil(p): s for p, s in op[2].items() if s > 0}
                else:
                    _, p, s, buy = op
                    book = bids if buy else asks
                    if s > 0: book[p] = s
                    else: book.pop(p, None)
                cur = side_levels(); hist.append((rt, cur))
                for f in list(flags):
                    if f not in cur: flags.discard(f)
            nevals += 1
            # levels over [te-5s, te]
            lo = te - 5000
            j = len(hist) - 1
            while j > 0 and hist[j][0] > lo: j -= 1
            span = [hist[j][1]] + [h[1] for h in hist[j+1:]]
            ba = min(cur) if cur else None
            if first is None: first = dict(t=iso(te), best_ask=(ba / 1000 if ba is not None else None), n_asks=len(cur))
            bestasks.append(ba)
            for p, s in cur.items():
                if p > 985 or p in flags: continue
                if all(p in lv for lv in span):
                    dep = min(lv[p] for lv in span)
                    q = p / 1000; fee = 0.01 * q * (1 - q) * dep
                    net = (dep * (1 - q) - fee) if w["right"] else (-dep * q - fee) if w["right"] is False else None
                    takes.append(dict(ev=w["ev"], kind=w["kind"], title=w["title"], t=iso(te), q=q, size=dep, gross=dep * q, fee=fee, net=net, net_at_label=dep * (1 - q) - fee))
                    flags.add(p)
    s_net = sum(t["net"] for t in takes if t["net"] is not None)
    out_takes += takes
    out_w.append(dict(kind=w["kind"], ev=w["ev"], title=w["title"], dec=iso(w["t0"]), close=iso(w["close"]), right=w["right"], evals=nevals, takes=len(takes),
                      net=round(s_net, 2) if w["right"] is not None else None, gross=round(sum(t["gross"] for t in takes), 2), at_label=round(sum(t["net_at_label"] for t in takes), 2),
                      first=first, n_le985=sum(1 for b in bestasks if b is not None and b <= 985), min_ask=(min([b for b in bestasks if b is not None]) / 1000 if any(b is not None for b in bestasks) else None)))
for o in out_w: print(json.dumps(o))
D_ = sum(t["net"] for t in out_takes if t["net"] is not None)
print(MODE, "D", round(D_, 2), "scored takes", sum(1 for t in out_takes if t["net"] is not None), "all takes", len(out_takes),
      "D_at_label_scored", round(sum(t["net_at_label"] for t in out_takes if t["net"] is not None), 2))
with open(A + f"a2_takes_{MODE}.csv", "w", newline="") as f:
    wr = csv.DictWriter(f, fieldnames=list(out_takes[0].keys())); wr.writeheader(); wr.writerows(out_takes)
json.dump(out_w, open(A + f"a2_windows_{MODE}.json", "w"), indent=1)
