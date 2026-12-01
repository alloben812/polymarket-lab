"""Independent recomputation of R3-03 (auditor). Does not import executor code.
Inputs: ladders.csv (P, family, period), markets.csv (token/cid per bucket), raw gamma events (titles, outcomes,
closedTime), raw CLOB price points, raw tapes. Own parsing of titles, own print rule, own liveness, own economics.
"""
import csv, gzip, json, re, sys, random, math, os
from collections import defaultdict
from datetime import datetime, timezone

S = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
D = os.path.join(S, "..", "..", "..", "..", "data", "r03_modal_bucket")
D = os.path.normpath(D)

def ts(s):
    if not s: return None
    s = str(s).strip().replace(" ", "T").replace("Z", "+00:00")
    if re.search(r"[+-]\d\d$", s): s += ":00"
    try:
        d = datetime.fromisoformat(s)
    except ValueError:
        return None
    if d.tzinfo is None: d = d.replace(tzinfo=timezone.utc)
    return d.timestamp()

def jl(v):
    return json.loads(v) if isinstance(v, str) else v

NUMRE = re.compile(r"[-−]?\d+(?:,\d{3})*(?:\.\d+)?")
def okey(t):
    t0 = (t or "").strip()
    tl = t0.lower()
    m = NUMRE.search(t0)
    if not m: return None
    x = float(m.group(0).replace(",", "").replace("−", "-"))
    cls = 1
    if tl.startswith(("<", "≤", "under", "below", "less than")) or "or below" in tl or "or less" in tl or "or lower" in tl or "or fewer" in tl:
        cls = 0
    elif tl.startswith((">", "≥", "over", "above", "more than")) or "or above" in tl or "or more" in tl or "or higher" in tl or "+" in tl.split()[-1] if tl.split() else False:
        cls = 2
    return (cls, x)

ladders = list(csv.DictReader(open(os.path.join(S, "ladders.csv"))))
ladders = [l for l in ladders if l["status"] == "ladder"]
mk = defaultdict(list)
for r in csv.DictReader(open(os.path.join(S, "markets.csv"))):
    mk[r["event"]].append(r)

# price points: token -> sorted pts
pts = {}
with open(os.path.join(D, "ph", "points.jsonl")) as f:
    for line in f:
        o = json.loads(line)
        pts[(o["event"], o["tok"])] = sorted((int(a), float(b)) for a, b in o["pts"])

tapecache = {}
def tape(cid):
    if cid in tapecache: return tapecache[cid]
    p = os.path.join(D, "tapes", cid + ".json.gz")
    v = None
    if os.path.exists(p):
        with gzip.open(p, "rt") as f:
            v = sorted(r[0] for r in json.load(f)["rows"])
    tapecache[cid] = v
    return v

def event(slug):
    with gzip.open(os.path.join(D, "events", slug + ".json.gz"), "rt") as f:
        e = json.load(f)
    return e[0] if isinstance(e, list) else e

def outcome_and_close(m):
    op = jl(m.get("outcomePrices")); oc = jl(m.get("outcomes"))
    yi = [o.lower() for o in oc].index("yes")
    try:
        yes = float(op[yi])
    except Exception:
        yes = None
    return yes, ts(m.get("closedTime"))

def print_at(seq, T):
    best = None
    for t, p in seq:
        if T - 10800 <= t <= T - 1800: best = p
        elif t > T - 1800: break
    return best

VAR = [(h, leg, band) for h in (24, 6) for leg in ("A", "B") for band in ((0.40, 0.90), (0.50, 0.70))]

def ladder_state(l, H):
    P = int(l["P"]); T = P - H * 3600
    ev = event(l["event"])
    gm = {m["conditionId"]: m for m in ev["markets"]}
    bks = []
    for r in mk[l["event"]]:
        seq = pts.get((l["event"], r["yes_token"]))
        if seq is None: continue
        # look-ahead guard: any point after T - 1800 seen?
        pr = print_at(seq, T)
        if pr is None: continue
        g = gm[r["cid"]]
        yes, ct = outcome_and_close(g)
        bks.append(dict(cid=r["cid"], title=g.get("groupItemTitle") or r["title"], pr=pr, yes=yes, closed=ct,
                        key=okey(g.get("groupItemTitle") or r["title"])))
    return T, bks

def run(period, fams, vi, c=0.01, rate=0.01, live_on=True, collect=None):
    H, leg, band = VAR[vi]
    rows = []
    for l in ladders:
        if l["period"] != period or l["family"] not in fams: continue
        T, bks = ladder_state(l, H)
        st = dict(event=l["event"], family=l["family"], P=int(l["P"]), T=T, nb=len(bks))
        rows.append(st)
        if len(bks) < 3: st["status"] = "n<3"; continue
        allparse = all(b["key"] is not None for b in bks)
        if allparse:
            order = sorted(bks, key=lambda b: b["key"])
        else:
            order = bks
        # modal: highest print; tie -> lower in numeric order
        idx = {id(b): i for i, b in enumerate(order)}
        mod = max(order, key=lambda b: (b["pr"], -idx[id(b)]))
        st["modal_pr"] = mod["pr"]; st["modal_yes"] = mod["yes"]; st["modal_title"] = mod["title"]
        if not (band[0] <= mod["pr"] <= band[1]): st["status"] = "band"; continue
        if live_on:
            tp = tape(mod["cid"])
            if tp is None: st["status"] = "liveNA"; continue
            if not any(T - 21600 <= t <= T for t in tp): st["status"] = "notlive"; continue
        if leg == "A":
            legs = [(mod, "No", 10.0)]
        else:
            if not allparse: st["status"] = "unparsed"; continue
            i = order.index(mod)
            nb = [order[j] for j in (i - 1, i + 1) if 0 <= j < len(order)]
            legs = [(b, "Yes", 10.0 / len(nb)) for b in nb]
        net = 0.0
        for b, side, stake in legs:
            cost = (1 - b["pr"] + c) if side == "No" else (b["pr"] + c)
            fee = rate * cost * (1 - cost)
            sh = stake / (cost + fee)
            pay = (1 - b["yes"]) if side == "No" else b["yes"]
            net += sh * (pay - cost - fee)
        st["status"] = "placed"; st["net"] = net
        st["release"] = max([b["closed"] or (st["P"] + 172800) for b, _, _ in legs])
    # capital: 200 USD account, ladders in order of T
    placed = sorted([r for r in rows if r["status"] == "placed"], key=lambda r: r["T"])
    open_ = []
    for r in placed:
        open_ = [o for o in open_ if o["release"] > r["T"]]
        if 200 - 10 * len(open_) < 10:
            r["status"] = "capital"; continue
        open_.append(r)
    return rows

def summ(rows, boot=True):
    pl = [r for r in rows if r["status"] == "placed"]
    n = len(pl)
    if n == 0: return dict(n=0)
    cl = defaultdict(list)
    for r in pl:
        cl[r["family"] + "|" + str(r["P"] // 3600)].append(r["net"])
    tot = sum(r["net"] for r in pl)
    out = dict(n=n, clusters=len(cl), D1=tot / n, total=tot)
    fam = defaultdict(float)
    for r in pl: fam[r["family"]] += r["net"]
    fmax = max(fam, key=fam.get)
    out["fam_removed"] = fmax; out["D3a"] = tot - fam[fmax]
    ct = sorted(((sum(v), k) for k, v in cl.items()), reverse=True)
    out["top3"] = [(k, round(v, 2)) for v, k in ct[:3]]
    out["D3b"] = tot - sum(v for v, k in ct[:3])
    if boot:
        keys = list(cl)
        rng = random.Random(7)
        ds = []
        for _ in range(2000):
            s = 0.0; m = 0
            for _ in keys:
                v = cl[keys[rng.randrange(len(keys))]]
                s += sum(v); m += len(v)
            ds.append(s / m)
        ds.sort()
        out["D2_p5"] = ds[int(0.05 * 2000)]  # one convention
        out["D2_p5_interp"] = ds[99] + 0.95 * (ds[100] - ds[99])
        out["D2_p95"] = ds[1899]
    return out

if __name__ == "__main__":
    EC = ("economics", "counters")
    res = {}
    for per in ("tune", "report"):
        for vi in range(8):
            rows = run(per, EC, vi)
            s = summ(rows)
            st = defaultdict(int)
            for r in rows: st[r["status"]] += 1
            s["status"] = dict(st)
            res[f"{per}_v{vi}"] = s
            print(per, vi, {k: (round(v, 3) if isinstance(v, float) else v) for k, v in s.items()}, flush=True)
    json.dump(res, open(os.path.join(S, "audit", "recompute_out.json"), "w"), indent=1, default=str)
