"""Diagnostic (own code): cell P (r = 3 s, $20 cap per market, 1/(k+1) share, limit 0.95, 1% fee) with the fill window
widened from 5 s to 30 s / 120 s, chronological fill. Anchors taken from the study's out/measure.json (T or D).
Sums are net $ over the SAMPLED events (not per month). Counts as one more labelled diagnostic."""
import gzip, json, collections
R = "/home/user/polymarket-lab/data/gaps_sched_census"
M = json.load(open("/home/user/polymarket-lab/studies/gaps/sched_numbers_census/out/measure.json"))
S = json.load(open(f"{R}/sample.json"))
anch = {}
for f, s in M["new"].items():
    for e in s["events"]:
        a = e["T"] if e["T"] else e["D"]
        anch[e["slug"]] = (a, e["T"] is not None, e["part"])
def cell(rows_by_mkt, Ap, r, W, rate):
    net = 0.0; orders = 0
    for rows, rt in rows_by_mkt:
        pr = [x for x in rows if x[4] and x[1] < 0.95 and Ap + r + 3 <= x[0] <= Ap + r + 3 + W]
        if not pr: continue
        k = len({x[3] for x in pr}); budget = 20.0; got = False
        for (b, wp, z, w, wb) in sorted(pr, key=lambda x: x[0]):
            q = min(z/(k+1), budget/wp)
            if q <= 0: break
            net += q*(1-wp) - rate*wp*(1-wp)*q; budget -= q*wp; got = True
            if budget <= 1e-9: break
        orders += got
    return net, orders
res = collections.defaultdict(lambda: collections.defaultdict(lambda: [0.0, 0]))
for e in S["events"]:
    a = anch.get(e["slug"])
    if not a or a[0] is None: continue
    T, exact, part = a
    Ap = T if exact else T - 3
    rows_by = []
    for m in e["markets"]:
        if m["winner"] is None: continue
        d = json.load(gzip.open(f"{R}/tapes/{m['cond']}.json.gz"))
        rows = []
        for ts, side, oi, o, p, z, w in d["rows"]:
            is_w = (o == m["winner"]); wp = p if is_w else 1-p
            rows.append((ts, wp, z, w or "?", (side == "BUY" and is_w) or (side == "SELL" and not is_w)))
        rows_by.append((rows, m["rate"] if m["rate"] is not None else 0.01))
    for W in (5, 30, 120):
        n, o = cell(rows_by, Ap, 3, W, 0.01)
        res[e["family"]][W][0] += n; res[e["family"]][W][1] += o
        res[e["family"] + "|" + part][W][0] += n; res[e["family"] + "|" + part][W][1] += o
for f in sorted(res):
    print(f"{f:<36}", "  ".join(f"W={W}s: ${res[f][W][0]:7.1f} ({res[f][W][1]} orders)" for W in (5, 30, 120)))
