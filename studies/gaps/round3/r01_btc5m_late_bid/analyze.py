"""R3-01 analysis: capital pass, deciding numbers, tables (NOTES_IMPL.md items 13-23). Reads data/r01_btc5m_late_bid/dec/*.json,
joins outcomes from lead1 markets.jsonl only here. usage: python3 -I analyze.py <data_dir> <study_dir>"""
import sys, os, json, math, glob, collections, datetime as dt
import numpy as np

D, S = sys.argv[1], sys.argv[2]
OUT = os.path.join(S, "out"); os.makedirs(OUT, exist_ok=True)
REPO = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", ".."))
LEAD = os.path.join(REPO, "data", "leads_archive_replay", "lead1")
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "..")))
from pmlab.stats import wilson

PRICES = [0.990, 0.991, 0.995, 0.999]
USDS = [50, 200]
TL = ["a", "b", "c"]
CELLS = [(t, p, u) for t in TL for p in PRICES for u in USDS]
TLN = {"a": "t1-30s", "b": "t1-10s", "c": "t1+2s"}

# ---------- load
status = {}
for l in open(os.path.join(D, "logs", "status.jsonl")):
    r = json.loads(l); status[r["tag"]] = r
dec = {}
for f in sorted(glob.glob(os.path.join(D, "dec", "*.json"))):
    j = json.load(open(f)); dec[j["tag"]] = j
proc = sorted(t for t, j in dec.items() if j["binance_ok"])
H = len(proc)
DAYS = H / 24.0
h0_of = {t: int(dt.datetime.strptime(t, "%Y-%m-%dT%H").replace(tzinfo=dt.timezone.utc).timestamp()) for t in dec}
outcome = {}; ptb = {}
need = {w["slug"] for t in proc for w in dec[t]["windows"] if w.get("slug")}
for l in open(os.path.join(LEAD, "markets.jsonl")):
    r = json.loads(l)
    if r["slug_asked"] in need:
        oc = r.get("outcomes") or []
        op = r.get("op") or []
        try:
            up_i = oc.index("Up")
            pu = float(op[up_i]); pdn = float(op[1 - up_i])
            outcome[r["slug_asked"]] = 1 if (pu == 1.0 and pdn == 0.0) else (0 if (pu == 0.0 and pdn == 1.0) else None)
        except Exception:
            outcome[r["slug_asked"]] = None
        ptb[r["slug_asked"]] = (r.get("eventMetadata") or {}).get("priceToBeat")

windows = []  # all processed windows
for t in proc:
    for w in dec[t]["windows"]:
        w["abs_t0"] = w["t0"]; windows.append(w)
wkey = {(w["tag"], w["t0"]): i for i, w in enumerate(windows)}

# ---------- statuses
stat_counts = {lab: collections.Counter() for lab in TL}
for w in windows:
    if w.get("status") in ("no_gamma",):
        for lab in TL: stat_counts[lab]["1_no_gamma"] += 1
        continue
    for lab in TL:
        stat_counts[lab][w["stat"].get(lab, "1_other")] += 1
n_pass_b = stat_counts["b"]["pass_1_4"]
# check 1 counts: windows with no rows etc.
pass14_b_windows = n_pass_b

# ---------- replay match and side check
m_all = [x for t in proc for x in dec[t]["match"]]
m_ok = sum(1 for x in m_all if x == 1); m_n = sum(1 for x in m_all if x >= 0); m_norec = sum(1 for x in m_all if x < 0)
match_rate = m_ok / m_n if m_n else float("nan")
m1 = [x for t in proc for x in dec[t]["match_all1"]]
m1_rate = sum(1 for x in m1 if x == 1) / max(1, sum(1 for x in m1 if x >= 0))
side = collections.defaultdict(lambda: collections.Counter())
for t in proc:
    for k, v in dec[t]["side"].items():
        for kk, vv in v.items():
            side[k][kk] += vv
def srate(hyp, key):
    n = sum(side[f"{hyp}_{s}"]["n"] - side[f"{hyp}_{s}"]["empty"] for s in ("BUY", "SELL"))
    k = sum(side[f"{hyp}_{s}"][key] for s in ("BUY", "SELL"))
    return k / n if n else float("nan"), k, n
side_rate, side_k, side_n = srate("taker", "exact")
side_res = srate("resting", "exact")
side_t1 = srate("taker", "tick1")
side_nw = srate("taker", "notwrong")

# ---------- orders
for t in proc:
    for r in dec[t]["orders"]:
        r["abs_T"] = h0_of[t] * 1000 + r["T_ms"]
        r["res"] = outcome.get(r["slug"])
ORDERS = [r for t in proc for r in dec[t]["orders"]]


def order_results(r, fills):
    """sum of results of a filled order's shares; None if outcome unknown"""
    sh = sum(x[1] for x in fills)
    if sh <= 0: return 0.0, 0.0, None
    up_won = r["res"]
    if up_won is None: return None, sh, None
    won = (up_won == 1) if r["side"] == "Up" else (up_won == 0)
    p = r["price"]
    return sh * ((1 - p) if won else -p), sh, won


def variant_rows(name):
    """returns list of dict rows for a variant (before the capital pass)"""
    rows = []
    for r in ORDERS:
        if name in ("main", "inlife", "opt", "cv", "nolive") and r["margin"] != 5.0: continue
        if name == "m2" and r["margin"] != 2.0: continue
        if name == "m10" and r["margin"] != 10.0: continue
        if name != "nolive" and not r["live"]: continue
        if name == "inlife" and r.get("max_gap_ms", 0) > 10000: continue
        rows.append(r)
    return rows


def capital_pass(rows, fills_key, cancel_key):
    """per cell, windows in time order; returns dict cell -> list of (row, status, fills, cancel_ms)"""
    res = collections.defaultdict(list)
    for cell in CELLS:
        lab, pr, usd = cell
        rs = [r for r in rows if r["Tlab"] == lab and r["price"] == pr and r["usd"] == usd]
        rs.sort(key=lambda r: (r["abs_T"], r["slug"]))
        live_orders = []  # (cancel_abs, pay_abs, notional, fillcost)
        for r in rs:
            if not r["tick_ok"]:
                res[cell].append((r, "5_tick", None, None)); continue
            if r["crossed"]:
                res[cell].append((r, "6_cross", None, None)); continue
            committed = 0.0
            for (c_abs, p_abs, notl, fc) in live_orders:
                if r["abs_T"] < c_abs: committed += notl
                elif r["abs_T"] < p_abs: committed += fc
            if 200.0 - committed < r["notional"] - 1e-9:
                res[cell].append((r, "7_capital", None, None)); continue
            if r["edge"]:
                res[cell].append((r, "8_hour_edge", None, None)); continue
            fills = r[fills_key]; canc = r[cancel_key]
            h0ms = (r["abs_T"] - r["T_ms"])
            fc = sum(x[1] for x in fills) * r["price"]
            live_orders.append((h0ms + canc, h0ms + r["pay_ms"], r["notional"], fc))
            res[cell].append((r, "placed", fills, canc))
    return res


VARS = {
    "main": ("fills", "cancel_ms"), "nolive": ("fills", "cancel_ms"), "inlife": ("fills", "cancel_ms"),
    "opt": ("fills_opt", "cancel_opt_ms"), "cv": ("fills_cv", "cancel_cv_ms"), "m2": ("fills", "cancel_ms"), "m10": ("fills", "cancel_ms"),
}
CP = {v: capital_pass(variant_rows(v), *VARS[v]) for v in VARS}


def summarize(placed, nwin=None):
    """placed: list of (row, status, fills, cancel) with status placed -> dict of deciding numbers"""
    pl = [x for x in placed if x[1] == "placed"]
    n = len(pl); filled = 0; lose = 0; tot = 0.0; fsh = 0.0; osh = 0.0; lsh = 0.0; noout = 0
    perwin = collections.defaultdict(float)
    for r, st, fills, canc in pl:
        osh += r["shares"]
        res, sh, won = order_results(r, fills)
        if sh > 0:
            filled += 1; fsh += sh
            if res is None: noout += 1; continue
            tot += res; perwin[(r["tag"], r["t0"])] += res
            if won is False: lose += 1; lsh += sh
    return {"placed": n, "filled": filled, "losing": lose, "total": tot, "fsh": fsh, "osh": osh, "lsh": lsh, "noout": noout,
            "perwin": perwin, "D1": tot / DAYS if DAYS else float("nan"),
            "reach": filled / n if n else float("nan"), "shfill": fsh / osh if osh else float("nan"),
            "lossshare": lsh / fsh if fsh else float("nan")}


# ---------- bootstrap over windows
rs_ = np.random.RandomState(7)
NW = len(windows)
BOOT_IDX = rs_.randint(0, NW, size=(2000, NW))


def boot(perwin):
    v = np.zeros(NW)
    for k, x in perwin.items(): v[wkey[k]] = x
    sums = v[BOOT_IDX].sum(axis=1) / DAYS
    return float(np.percentile(sums, 5)), float(np.percentile(sums, 95))


def table_for(var):
    rows = []
    for cell in CELLS:
        s = summarize(CP[var][cell]); lo, hi = boot(s["perwin"]) if s["placed"] else (0.0, 0.0)
        s["p5"], s["p95"] = lo, hi
        c_losing = (cell[0] == "c" and s["losing"] > 0)
        s["killed"] = (s["D1"] < 1.0) or (s["total"] <= 0) or c_losing
        s["cell"] = cell
        rows.append(s)
    return rows


TAB = {v: table_for(v) for v in VARS}

# ---------- INCONCLUSIVE and verdict
cells090 = [s for s in TAB["main"] if s["cell"][1] == 0.990]
inc = []
if H < 30: inc.append(f"processed hours {H} < 30")
if n_pass_b < 300: inc.append(f"windows passing checks 1-4 at (b) {n_pass_b} < 300")
if not (match_rate >= 0.97): inc.append(f"replay match {match_rate:.4f} < 0.97")
if not (side_rate >= 0.95): inc.append(f"side check {side_rate:.4f} < 0.95")
if all(s["placed"] < 30 for s in cells090): inc.append("placed orders < 30 in every 0.990 cell")
inc_any = any(s["placed"] < 30 for s in cells090)
n_killed = sum(1 for s in TAB["main"] if s["killed"])
if inc: verdict = "INCONCLUSIVE"
elif n_killed == 24: verdict = "KILL"
else: verdict = "CANDIDATE"
best = max((s for s in TAB["main"] if not s["killed"]), key=lambda s: s["p5"], default=None)

# ---------- more tables
def cellname(c): return f"{TLN[c[0]]} @{c[1]:.3f} {c[2]}USD"
main_pl = {cell: [x for x in CP["main"][cell]] for cell in CELLS}

# status per check per cell: of windows passing 1-4 (live & leader) at that T
chk = {}
for cell in CELLS:
    c = collections.Counter()
    for r, st, f_, cc in CP["main"][cell]: c[st] += 1
    chk[cell] = c

# queue ahead
def qstats(lab, pr):
    xs = [r["Q"] for r, st, f_, cc in CP["main"][(lab, pr, 200)] if st == "placed"]
    us = [q * pr for q in xs]
    if not xs: return (0, None, None, None, None)
    return (len(xs), float(np.median(xs)), float(np.percentile(xs, 90)), float(np.median(us)), float(np.percentile(us, 90)))
Q_TAB = {(lab, pr): qstats(lab, pr) for lab in TL for pr in PRICES}
# leader ask 0.999 / cross share (leader windows, live, margin 5, usd 200 rows)
LA = {}
for lab in TL:
    rs = [r for r in ORDERS if r["margin"] == 5.0 and r["live"] and r["Tlab"] == lab and r["usd"] == 200 and r["price"] == 0.990]
    n = len(rs)
    la = [r["lead_ask"] for r in rs]
    LA[lab] = {"n": n, "ask_none": sum(1 for x in la if x is None), "ask_999": sum(1 for x in la if x is not None and x >= 0.999 - 1e-9),
               "ask_ge_99": sum(1 for x in la if x is not None and x >= 0.99 - 1e-9)}
    for pr in PRICES:
        rp = [r for r in ORDERS if r["margin"] == 5.0 and r["live"] and r["Tlab"] == lab and r["usd"] == 200 and r["price"] == pr]
        LA[lab][f"cross_{pr}"] = sum(1 for r in rp if r["crossed"])
# time to first fill
TTF = {}
for cell in CELLS:
    xs = []
    for r, st, f_, cc in CP["main"][cell]:
        if st == "placed" and f_:
            xs.append((min(x[0] for x in f_) - r["T_ms"]) / 1000.0)
    TTF[cell] = xs

# halves, months, top-k
hrs_sorted = sorted(proc, key=lambda t: h0_of[t])
half1 = set(hrs_sorted[: (len(hrs_sorted) + 1) // 2])
def split_stats(cell):
    out = {}
    for name, f in (("half1", lambda r: r["tag"] in half1), ("half2", lambda r: r["tag"] not in half1)):
        sub = [x for x in CP["main"][cell] if f(x[0])]
        s = summarize(sub); out[name] = s
    mon = collections.defaultdict(list)
    for x in CP["main"][cell]:
        mon[x[0]["tag"][:7]].append(x)
    for m, v in mon.items(): out[m] = summarize(v)
    return out
SPL = {cell: split_stats(cell) for cell in CELLS}
def topk(cell):
    pw = TAB["main"][CELLS.index(cell)]["perwin"]
    vals = sorted(pw.values(), key=lambda x: -abs(x))
    tot = sum(pw.values()); ab = sum(abs(x) for x in vals)
    return [(sum(abs(x) for x in vals[:k]) / ab if ab else float("nan"), sum(vals[:k]) / tot if tot else float("nan")) for k in (1, 3, 10)]

# losing fills: K vs priceToBeat
losers = []
for cell in CELLS:
    for r, st, f_, cc in CP["main"][cell]:
        if st == "placed" and f_:
            res, sh, won = order_results(r, f_)
            if won is False:
                w = windows[wkey[(r["tag"], r["t0"])]]
                p0 = ptb.get(r["slug"]); K = w.get("K")
                bp = (K - p0) / p0 * 1e4 if (p0 and K) else None
                losers.append((cell, r["slug"], r["tag"], r["side"], r["price"], sh, res, K, p0, bp))

# descriptive other-token potential: shares that other-token rows would add to placed orders (no P&L)
def other_add(cell):
    add = 0.0; n_ord = 0
    for r, st, f_, cc in CP["main"][cell]:
        if st != "placed": continue
        w = windows[wkey[(r["tag"], r["t0"])]]
        h0ms = r["abs_T"] - r["T_ms"]
        got = sum(x[1] for x in (f_ or [])); left = r["shares"] - got
        Qrem = r["Q"]; qa = Qrem
        # same rule as the main one on the other token's rows only (queue shared: approximate as the same Q, no joint ordering)
        extra = 0.0
        want = "SELL" if r["side"] == "Up" else "BUY"
        lvl = r["price"] if r["side"] == "Up" else round(1 - r["price"], 4)
        for rt, pu, z, sd in sorted(w.get("other_tc", [])):
            if rt <= r["T_ms"] or rt >= cc or sd != want: continue
            at = abs(pu - lvl) < 1e-6; thr = (pu < lvl - 1e-6) if r["side"] == "Up" else (pu > lvl + 1e-6)
            if thr: extra += min(z, left - extra)
            elif at:
                take = min(z, qa); qa -= take; extra += min(z - take, left - extra)
            if extra >= left - 1e-9: break
        add += extra; n_ord += (1 if extra > 0 else 0)
    return add, n_ord
OTH = {cell: other_add(cell) for cell in CELLS}

# ---------- write csv
import csv
def wcsv(name, header, rows):
    with open(os.path.join(OUT, name), "w", newline="") as fh:
        w = csv.writer(fh); w.writerow(header); w.writerows(rows)
    return os.path.getsize(os.path.join(OUT, name))

def r4(x): return None if x is None else round(x, 4)
hdr = ["tag", "slug", "T", "cell_price", "usd", "side", "shares", "notional", "Q_shares", "status", "fills_n", "filled_shares", "first_fill_s",
       "cancel_s_after_T", "cancel_reason", "up_won", "result_usd", "lead_ask", "max_gap_s"]
for u in USDS:
    rows = []
    for cell in CELLS:
        if cell[2] != u: continue
        for r, st, f_, cc in CP["main"][cell]:
            res = sh = None; won = None
            if st == "placed":
                res, sh, won = order_results(r, f_)
            rows.append([r["tag"], r["slug"], TLN[cell[0]], r["price"], u, r["side"], r["shares"], r4(r["notional"]), r4(r["Q"]), st,
                         len(f_) if f_ else 0, r4(sh) if sh else (0 if st == "placed" else None),
                         r4((min(x[0] for x in f_) - r["T_ms"]) / 1000) if f_ else None, r4((cc - r["T_ms"]) / 1000) if cc else None,
                         r["cancel_reason"] if st == "placed" else None, r["res"], r4(res), r["lead_ask"], r4(r.get("max_gap_ms", 0) / 1000)])
    sz = wcsv(f"orders_main_{u}usd.csv", hdr, rows)
    print("csv", u, len(rows), sz)
cellhdr = ["variant", "T", "price", "usd", "placed", "filled_markets", "losing_markets", "filled_shares", "ordered_shares", "reach", "share_filled",
           "total_usd", "D1_usd_per_day", "boot_p5", "boot_p95", "loss_share_of_filled_shares", "killed"]
rows = []
for v in VARS:
    for s in TAB[v]:
        c = s["cell"]
        rows.append([v, TLN[c[0]], c[1], c[2], s["placed"], s["filled"], s["losing"], r4(s["fsh"]), r4(s["osh"]), r4(s["reach"]), r4(s["shfill"]),
                     r4(s["total"]), r4(s["D1"]), r4(s["p5"]), r4(s["p95"]), r4(s["lossshare"]), s["killed"]])
print("csv cells", wcsv("cells_all_variants.csv", cellhdr, rows))
rows = []
for t in proc:
    for w in dec[t]["windows"]:
        for lab in TL:
            rows.append([t, w["slug"], lab, w["stat"].get(lab, w.get("status")), (w.get("lead") or {}).get(lab), r4((w.get("G") or {}).get(lab)),
                         r4((w.get("z") or {}).get(lab)), r4(w.get("K")), outcome.get(w["slug"])])
print("csv windows", wcsv("windows_status.csv", ["tag", "slug", "T", "status", "leader_m5", "G_bp", "z", "K", "up_won"], rows))
rows = [[c[0], c[1], c[2], r4(c[3]), r4(c[4]), r4(c[5]), r4(c[6]), r4(c[7]), r4(c[8]), r4(c[9])] for c in losers]
wcsv("losing_fills.csv", ["T", "slug", "tag", "side", "price", "filled_shares", "result_usd", "K_binance", "priceToBeat", "K_minus_ptb_bp"], [[TLN[c[0][0]]] + [c[0][1], c[0][2]] + list(x[1:]) if False else [TLN[c[0][0]], c[1], c[2], c[3], c[4], r4(c[5]), r4(c[6]), r4(c[7]), r4(c[8]), r4(c[9])] for c in losers])

# ---------- results text pieces (printed as JSON for results writer)
summary = {
    "H": H, "days": DAYS, "proc": proc, "n_windows": NW, "verdict": verdict, "inc": inc, "inc_any_0990": inc_any,
    "n_pass_b": n_pass_b, "match": [m_ok, m_n, m_norec, match_rate], "match_all1": m1_rate,
    "side": {"taker_exact": [side_rate, side_k, side_n], "resting_exact": list(side_res), "taker_tick1": list(side_t1), "taker_notwrong": list(side_nw),
             "by": {k: dict(v) for k, v in side.items()}},
    "n_killed": n_killed, "best": None if best is None else {"cell": best["cell"], "p5": best["p5"], "D1": best["D1"]},
    "stat_counts": {lab: dict(c) for lab, c in stat_counts.items()},
    "not_processed": {t: status[t].get("why") or status[t].get("note") for t in status if t not in proc},
    "outcomes_none": sorted(s for s, v in outcome.items() if v is None),
}
json.dump(summary, open(os.path.join(OUT, "summary.json"), "w"), indent=1, default=str)
import pickle
pickle.dump({"TAB": {v: [{k: x for k, x in s.items() if k != "perwin"} for s in TAB[v]] for v in TAB}, "chk": chk, "Q_TAB": Q_TAB, "LA": LA,
             "TTF": TTF, "SPL": {c: {k: {kk: vv for kk, vv in s.items() if kk != "perwin"} for k, s in v.items()} for c, v in SPL.items()},
             "TOPK": {c: topk(c) for c in CELLS}, "losers": losers, "OTH": OTH, "summary": summary},
            open(os.path.join(D, "analysis.pkl"), "wb"))
print(json.dumps({k: summary[k] for k in ("H", "verdict", "inc", "n_pass_b", "match", "n_killed")}, default=str))
