"""Part 1 of protocol.md: pools, timing, wallets, the 13 cells, per-series ranking, attacks.
Inputs: data/gaps_econ (S1, non-US only), data/gaps_macro_nonus (S2). Output: out/measure.json (small)."""
import calendar, collections, gzip, json, random, sys, time
import numpy as np

E = "/home/user/polymarket-lab/data/gaps_econ"
N2 = "/home/user/polymarket-lab/data/gaps_macro_nonus"
OUT = "/home/user/polymarket-lab/studies/gaps/macro_nonus_race/out"
FEE = 0.01
SPLIT = calendar.timegm(time.strptime("2026-10-15", "%Y-%m-%d"))
DAYS = {"whole": 122, "early": 75, "late": 47}

SER = {"BOC": "Bank of Canada", "RBNZ": "RBNZ", "BOI": "Bank of Israel", "ECB": "ECB", "CBR": "Bank of Russia",
       "BOE": "Bank of England", "SNB": "SNB", "BANXICO": "Banxico", "RBA": "RBA", "BCCH": "Chile CB",
       "AR-CPI": "Argentina CPI", "UK-CPI": "UK CPI", "UK-GDP": "UK GDP", "BR-GDP": "Brazil GDP", "CA-GDP": "Canada GDP",
       "DE-GDP": "Germany GDP", "EZ-GDP": "Eurozone GDP", "MX-GDP": "Mexico GDP", "KR-GDP": "Korea GDP",
       "JP-GDP": "Japan GDP"}


def series_of(rid):
    for k in sorted(SER, key=len, reverse=True):
        if rid.startswith(k + "-"):
            return SER[k]
    raise KeyError(rid)


def load_tape(path, winner):
    d = json.load(gzip.open(path))
    rows = []
    for ts, side, oi, o, p, z, w in d["rows"]:
        if o not in ("Yes", "No"):
            o = "Yes" if oi == 0 else "No"
        is_w = (o == winner)
        wp = p if is_w else 1.0 - p
        wb = (side == "BUY" and is_w) or (side == "SELL" and not is_w)
        rows.append((ts, wp, z, w or "?", wb))
    rows.sort(key=lambda r: r[0])
    return rows, d.get("status")


def find_D(tapes, lo=None, hi=None):  # census definition (sched_numbers_census/measure.py), copied unchanged
    best = None
    for rows in tapes:
        if not rows:
            continue
        t = np.array([r[0] for r in rows], dtype=np.int64)
        wp = np.array([r[1] for r in rows])
        for i in np.nonzero(wp >= 0.90)[0]:
            ti = t[i]
            if lo is not None and ti < lo:
                continue
            if hi is not None and ti > hi:
                break
            if best is not None and ti >= best:
                break
            a = np.searchsorted(t, ti - 1800, "left"); b = np.searchsorted(t, ti, "left")
            if b > a:
                med = float(np.median(wp[a:b]))
            elif b > 0:
                med = float(wp[b - 1])
            else:
                continue
            if med > 0.75:
                continue
            c = np.searchsorted(t, ti + 60, "left"); e = np.searchsorted(t, ti + 600, "right")
            if e > c and float(wp[c:e].min()) < 0.85:
                continue
            best = int(ti)
            break
    return best


# ---------------------------------------------------------------- load
MK = []
st = json.load(open(f"{E}/release_status.json"))
for m in json.load(open(f"{E}/markets.json"))["markets"]:
    if m["group"] != "non-US":
        continue
    rows, status = load_tape(f"{E}/tapes/{m['cond']}.json.gz", m["winner"])
    MK.append({"src": "S1", "release": m["release"], "series": series_of(m["release"]), "cls": "F", "T": m["T"],
               "cond": m["cond"], "slug": m["slug"], "vol": m["vol"], "winner": m["winner"], "rows": rows,
               "status": status, "s1_status": st[m["release"]]})
for m in json.load(open(f"{N2}/markets_s2.json")):
    rows, status = load_tape(f"{N2}/tapes/{m['cond']}.json.gz", m["winner"])
    MK.append({"src": "S2", "release": m["release"], "series": m["series"], "cls": m["cls"], "T": m["T"],
               "cond": m["cond"], "slug": m["slug"], "vol": m["vol"], "winner": m["winner"], "rows": rows,
               "status": status, "closed_ts": m["closed_ts"]})

by_rel = collections.defaultdict(list)
for m in MK:
    by_rel[m["release"]].append(m)

REL = {}
for rid, ms in by_rel.items():
    cls = ms[0]["cls"]
    if cls == "F":
        T = ms[0]["T"]
        Dm = find_D([m["rows"] for m in ms], lo=T - 60, hi=T + 3600)
        REL[rid] = {"series": ms[0]["series"], "cls": "F", "A": T, "D_minus_T": (Dm - T) if Dm else None,
                    "markets": len(ms), "src": ms[0]["src"], "s1_status": ms[0].get("s1_status")}
    else:
        lo = min(m["closed_ts"] for m in ms) - 43200
        hi = max(m["closed_ts"] for m in ms)
        Dm = find_D([m["rows"] for m in ms], lo=lo, hi=hi)
        REL[rid] = {"series": ms[0]["series"], "cls": "N", "A": Dm, "D_minus_T": None, "markets": len(ms),
                    "src": "S2"}
for m in MK:
    A = REL[m["release"]]["A"]
    m["A"] = A
    m["b"] = [(ts - A, wp, z, w, wb) for ts, wp, z, w, wb in m["rows"]] if A is not None else []


def fee(p, q):
    return FEE * p * (1 - p) * q


def stale(m):
    return [r for r in m["b"] if r[0] >= 0 and r[4] and r[1] < 0.95 - 1e-9]


def part_of(A):
    return "early" if A < SPLIT else "late"


# ---------------------------------------------------------------- pools
WIN = [("first block", None), ("m<=1s", 4), ("m<=3s", 6), ("m<=5s", 8), ("m<=10s", 13), ("m<=30s", 33),
       ("m<=120s", 123), ("all after", 10 ** 9)]


def pools(markets):
    res = {}
    rels = collections.defaultdict(list)
    for m in markets:
        if m["A"] is not None:
            rels[m["release"]].append(m)
    for name, bmax in WIN:
        dol = prof = 0.0; wal = collections.defaultdict(float); nrel = 0
        for rid, ms in rels.items():
            sr = [r for m in ms for r in stale(m)]
            if not sr:
                continue
            if bmax is None:
                b0 = min(r[0] for r in sr); sel = [r for r in sr if r[0] == b0]
            else:
                sel = [r for r in sr if r[0] <= bmax]
            p = sum(r[2] * (1 - r[1]) - fee(r[1], r[2]) for r in sel)
            dol += sum(r[2] * r[1] for r in sel); prof += p; nrel += (p > 0)
            for r in sel:
                wal[r[3]] += r[2] * (1 - r[1]) - fee(r[1], r[2])
        top = sorted(wal.values(), reverse=True)
        res[name] = {"stale_usd": round(dol, 1), "profit": round(prof, 1), "wallets": len(wal),
                     "top3": round(sum(top[:3]) / sum(top), 3) if top and sum(top) > 0 else None,
                     "releases_with_any": nrel}
    return res


def by_block(markets, bmax=20):
    out = collections.defaultdict(float)
    for m in markets:
        for r in stale(m):
            if r[0] <= bmax:
                out[r[0]] += r[2] * (1 - r[1]) - fee(r[1], r[2])
    return {int(k): round(v, 1) for k, v in sorted(out.items())}


def first_blocks(markets):
    rels = collections.defaultdict(list)
    for m in markets:
        rels[m["release"]].append(m)
    out = []
    for rid, ms in sorted(rels.items(), key=lambda kv: kv[1][0]["A"] or 0):
        sr = [r for m in ms for r in stale(m)]
        if not sr:
            out.append({"rel": rid, "b0": None}); continue
        b0 = min(r[0] for r in sr); sel = [r for r in sr if r[0] == b0]
        out.append({"rel": rid, "b0": b0, "first_block_profit": round(sum(r[2] * (1 - r[1]) for r in sel), 1),
                    "wallets_first": sorted({r[3][:10] for r in sel}),
                    "profit_120s": round(sum(r[2] * (1 - r[1]) - fee(r[1], r[2]) for r in sr if r[0] <= 123), 1),
                    "profit_all": round(sum(r[2] * (1 - r[1]) - fee(r[1], r[2]) for r in sr), 1)})
    return out


def wallets(markets, bmax=123, n=12):
    agg = collections.defaultdict(lambda: {"profit": 0.0, "usd": 0.0, "bs": [], "rels": set(), "series": set()})
    for m in markets:
        for r in stale(m):
            if r[0] <= bmax:
                a = agg[r[3]]; a["profit"] += r[2] * (1 - r[1]) - fee(r[1], r[2]); a["usd"] += r[2] * r[1]
                a["bs"].append(r[0]); a["rels"].add(m["release"]); a["series"].add(m["series"])
    top = sorted(agg.items(), key=lambda kv: -kv[1]["profit"])[:n]
    return [{"wallet": w, "profit": round(a["profit"], 1), "usd": round(a["usd"], 1), "prints": len(a["bs"]),
             "median_b": float(np.median(a["bs"])), "min_b": int(min(a["bs"])), "releases": len(a["rels"]),
             "series": sorted(a["series"])} for w, a in top]


# ---------------------------------------------------------------- cells
def sim_market(m, a, B, scen, lag=3, order="cheap"):
    rows = m["b"]
    lo, hi = a + lag, a + lag + 2
    win = [r for r in rows if lo <= r[0] <= hi and r[4] and r[1] <= 0.95 + 1e-9]
    if scen == "BI":
        sr = stale(m)
        if sr:
            b0 = min(r[0] for r in sr)
            win = [r for r in win if r[0] > b0]
    if not win:
        return 0.0, 0.0
    k = len({r[3] for r in win})
    win.sort(key=lambda r: r[1], reverse=(order == "dear"))
    budget = B; sh = cost = fe = 0.0
    for r in win:
        avail = r[2] if scen == "U" else r[2] / (k + 1)
        q = min(avail, budget / r[1])
        if q <= 1e-12:
            break
        sh += q; cost += q * r[1]; fe += fee(r[1], q); budget -= q * r[1]
    return sh - cost - fe, cost


def run_cell(markets, a, B, scen, **kw):
    per_cl = collections.defaultdict(float); permk = {}; nfill = 0; cost = 0.0
    for m in markets:
        if m["A"] is None:
            continue
        n, c = sim_market(m, a, B, scen, **kw)
        per_cl[m["A"]] += n; permk[m["cond"]] = n; nfill += (c > 0); cost += c
    return per_cl, permk, nfill, cost


def summ(per_cl, clusters, days):
    v = [per_cl.get(A, 0.0) for A in clusters]
    n = len(v); tot = sum(v)
    if n == 0:
        return {"clusters": 0, "total": 0.0, "per_month": 0.0}
    mean = tot / n
    se = (sum((x - mean) ** 2 for x in v) / (n - 1) / n) ** 0.5 if n > 1 else 0.0
    rnd = random.Random(1)
    bs = sorted(sum(v[rnd.randrange(n)] for _ in range(n)) for _ in range(10000))
    k = 30.4 / days
    return {"clusters": n, "with_fills": sum(1 for x in v if x > 1e-9), "total": round(tot, 1),
            "per_month": round(tot * k, 1), "ci_month": (round(bs[250] * k, 1), round(bs[9750] * k, 1)),
            "t": round(mean / se, 2) if se > 0 else None}


def cell_report(markets, a, B, scen, **kw):
    per_cl, permk, nfill, cost = run_cell(markets, a, B, scen, **kw)
    cl = sorted({m["A"] for m in markets if m["A"] is not None})
    out = {"orders_filled": nfill, "cost": round(cost, 1),
           "net_per_filled": round(sum(permk.values()) / nfill, 2) if nfill else None}
    for part in ("whole", "early", "late"):
        c = cl if part == "whole" else [A for A in cl if part_of(A) == part]
        out[part] = summ(per_cl, c, DAYS[part])
    return out, per_cl, permk


F = [m for m in MK if m["cls"] == "F"]
N = [m for m in MK if m["cls"] == "N" and m["A"] is not None]
res = {"n": {"markets": len(MK), "F_markets": len(F), "N_markets_all": sum(1 for m in MK if m["cls"] == "N"),
             "N_markets_with_D": len(N), "releases": len(REL),
             "F_releases": sum(1 for r in REL.values() if r["cls"] == "F"),
             "F_clusters": len({m["A"] for m in F}),
             "N_releases": sum(1 for r in REL.values() if r["cls"] == "N"),
             "N_with_D": sum(1 for r in REL.values() if r["cls"] == "N" and r["A"] is not None),
             "tape_status": dict(collections.Counter(m["status"] for m in MK))},
       "releases": REL}

CELLS = [(a, B, "S") for a in (1, 3, 10) for B in (20, 50, 200)] + [(1, 20, "U"), (3, 20, "U"), (1, 20, "BI"), (3, 20, "BI")]
res["cells"] = {}
keep = {}
for cls, ms in (("F", F), ("N", N)):
    for a, B, sc in CELLS:
        key = f"{cls} a={a} B={B} {sc}"
        r, per_cl, permk = cell_report(ms, a, B, sc)
        res["cells"][key] = r
        keep[key] = (per_cl, permk)
res["n_variants"] = len(CELLS)

res["pools"] = {"F": pools(F), "N": pools(N)}
res["by_block"] = {"F": by_block(F), "N": by_block(N)}
res["first_blocks"] = first_blocks(F) + first_blocks(N)
res["wallets"] = {"F": wallets(F), "N": wallets(N)}

# ---------------------------------------------------------------- per series
ser = collections.defaultdict(list)
for m in MK:
    ser[m["series"]].append(m)
rows = []
for s, ms in ser.items():
    msA = [m for m in ms if m["A"] is not None]
    rels = sorted({m["release"] for m in ms})
    d = {"series": s, "cls": ms[0]["cls"], "releases": len(rels), "releases_anchored": len({m["release"] for m in msA}),
         "markets": len(ms), "vol": round(sum(m["vol"] for m in ms))}
    p = pools(msA)
    d["pool_m<=1s"] = p["m<=1s"]["profit"]; d["pool_m<=3s"] = p["m<=3s"]["profit"]; d["pool_m<=10s"] = p["m<=10s"]["profit"]
    d["pool_120s"] = p["m<=120s"]["profit"]; d["pool_all"] = p["all after"]["profit"]; d["first_block"] = p["first block"]["profit"]
    d["wallets_120s"] = p["m<=120s"]["wallets"]
    for a, B, sc in ((1, 20, "S"), (3, 20, "S"), (10, 20, "S"), (1, 50, "S"), (3, 50, "S"), (1, 20, "BI"), (3, 20, "BI")):
        tot = 0.0; fills = 0; relf = set()
        for m in msA:
            n_, c_ = sim_market(m, a, B, sc)
            tot += n_; fills += (c_ > 0)
            if c_ > 0:
                relf.add(m["release"])
        d[f"a{a}B{B}{sc}_total"] = round(tot, 1)
        d[f"a{a}B{B}{sc}_month"] = round(tot / DAYS["whole"] * 30.4, 1)
        d[f"a{a}B{B}{sc}_fills"] = fills
        d[f"a{a}B{B}{sc}_relfills"] = len(relf)
    rows.append(d)
rows.sort(key=lambda d: -d["a1B20S_total"])
res["series"] = rows

# ---------------------------------------------------------------- attacks on the ranking cells (class F)
att = {}
for a in (1, 3):
    key = f"F a={a} B=20 S"
    per_cl, permk = keep[key]
    cl = sorted({m["A"] for m in F})
    best_cl = max(cl, key=lambda A: per_cl.get(A, 0))
    att[f"{key} without best cluster"] = summ({A: v for A, v in per_cl.items() if A != best_cl}, [A for A in cl if A != best_cl], DAYS["whole"])
    att[f"{key} best cluster"] = [r for r, v in REL.items() if v["A"] == best_cl]
    best5 = sorted(permk, key=lambda c: -permk[c])[:5]
    pc2 = collections.defaultdict(float)
    for m in F:
        if m["cond"] not in best5:
            pc2[m["A"]] += permk.get(m["cond"], 0.0)
    att[f"{key} without best 5 markets"] = summ(pc2, cl, DAYS["whole"])
    att[f"{key} best 5 markets"] = [(next(m["slug"] for m in F if m["cond"] == c)[:70], round(permk[c], 2)) for c in best5]
    for lag in (2, 4):
        r, _, _ = cell_report(F, a, 20, "S", lag=lag)
        att[f"{key} lag {lag}"] = {"whole": r["whole"], "late": r["late"]}
    r, _, _ = cell_report(F, a, 20, "S", order="dear")
    att[f"{key} dearest first"] = {"whole": r["whole"], "late": r["late"]}
res["attacks"] = att
res["pre_T_moves"] = {rid: v["D_minus_T"] for rid, v in REL.items() if v["cls"] == "F"}

json.dump(res, open(f"{OUT}/measure.json", "w"), indent=1, default=str)
print(json.dumps(res["n"], indent=1))
