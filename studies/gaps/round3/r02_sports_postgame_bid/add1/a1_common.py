"""Addendum 1, common code. Imports the main run's stage-1 loader and event simulation unchanged (sim2, lib); replaces only the tape lookup (both tape folders).
Cash model, peak capital sweep and cell statistics are written here. Prices are integers x 10000, times epoch ms."""
import sys, os, json, math, heapq, collections, hashlib
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
MAIN = os.path.abspath(HERE + "/..")
sys.path.insert(0, MAIN)
import lib, sim2
from sim2 import PS, U
D = lib.D
OUT = HERE + "/out/"
INF = float("inf")
ACCOUNTS = [200, 1000, 5000, 20000, "unlimited"]
BS = (50, 200)
SIX_H = lib.SIX_H

# ---- tapes from both folders (the only change to the main run's code path)
_cache = {}


def get_tape_both(cid):
    if cid in _cache:
        return _cache[cid]
    t = None
    for sub in ("tapes", "tapes_info"):
        fn = D + sub + "/" + cid + ".json"
        if os.path.exists(fn):
            t = json.load(open(fn))
            if t.get("rows") is None:
                t = None
                continue
            t.setdefault("complete", bool(t.get("reached", False)))
            break
    _cache[cid] = t
    return t


sim2.get_tape = get_tape_both


def load():
    evs, summ, dropped = lib.load_events()
    evs.sort(key=lambda e: (e["q"], e["cid"]))
    nproc = collections.Counter(s["part"] for s in summ)
    SC = {pt: sim2.NCAND[pt] / nproc[pt] / sim2.DAYS[pt] for pt in "SF"}
    alive = [e for e in evs if e["alive"]]
    for i, e in enumerate(alive):
        e["idx"] = i
    return evs, alive, nproc, SC


def make_sims(alive, api_usable):
    return {e["cid"]: sim2.event_sim(e, api_usable) for e in alive}


def run_account(orders, B, cap):
    """orders: list of (e, sim, p). cap: number or INF. Same cash model as sim2.run_account.
    returns list of dict per order (in processing order) and peak committed capital."""
    cash = float(cap)
    heap = []
    seq = 0
    res = []
    ev = []  # (time, delta) for committed capital
    for (e, s, p) in sorted(orders, key=lambda o: (o[0]["t0"], o[0]["q"], o[0]["cid"])):
        t0 = e["t0"]
        while heap and heap[0][0] <= t0:
            cash += heapq.heappop(heap)[2]
        if cash + 1e-9 < B:
            res.append(dict(e=e, s=s, p=p, taken=False, f=0.0, net=0.0, cost=0.0, fa=0.0, fp=0.0, end=None, ret=None))
            continue
        sh, f, fa, fp = sim2.fills(e, s, p, B, "q")
        cost = f * p / 10000
        won = e["won"] == 1
        payout = f if won else 0.0
        closed = e["closed_ms"] if e["closed_ms"] is not None else e["q"] + SIX_H
        end = max(s["end"], t0)
        ret = max(closed, end)
        cash -= B
        seq += 1; heapq.heappush(heap, (end, seq, B - cost))
        seq += 1; heapq.heappush(heap, (ret, seq, payout))
        ev.append((t0, B)); ev.append((end, -(B - cost))); ev.append((ret, -cost))
        res.append(dict(e=e, s=s, p=p, taken=True, f=f, net=payout - cost, cost=cost, fa=fa, fp=fp, end=end, ret=ret))
    ev.sort(key=lambda x: (x[0], x[1]))
    cur = peak = 0.0
    for t, dlt in ev:
        cur += dlt
        if cur > peak: peak = cur
    return res, peak


def placed_orders(alive, sims, p):
    return [(e, sims[e["cid"]], p) for e in alive if sims[e["cid"]]["cells"][p]["placed"] and not sims[e["cid"]].get("closed_before_t0")]


def tick_cross_closed(alive, sims, p):
    tick = sum(1 for e in alive if sims[e["cid"]]["cells"][p]["reason"] == "tick")
    cross = sum(1 for e in alive if sims[e["cid"]]["cells"][p]["reason"] == "cross")
    closed = sum(1 for e in alive if sims[e["cid"]].get("closed_before_t0"))
    return tick, cross, closed


def boot_games(vdict, games, seed=7, n=2000):
    v = np.array([vdict.get(g, 0.0) for g in games])
    rng = np.random.default_rng(seed)
    boots = np.array([v[rng.integers(0, len(v), len(v))].sum() for _ in range(n)])
    tot = v.sum()
    order = np.argsort(-np.abs(v))
    out = dict(total=float(tot), boot5=float(np.percentile(boots, 5)), boot95=float(np.percentile(boots, 95)), n_games=len(v))
    for k in (1, 3, 10):
        sel = order[:k]
        out[f"top{k}_net"] = float(v[sel].sum() / tot) if tot else None
        out[f"top{k}_abs"] = float(np.abs(v[sel]).sum() / np.abs(v).sum()) if np.abs(v).sum() else None
    return out


def pct(a, q):
    return float(np.percentile(a, q)) if len(a) else None


def cell_stats(res, peak, alive, sims, SC, p, B, cap, games, half_of, with_boot=True):
    c = dict(p=p, B=B, cap=cap)
    taken = [r for r in res if r["taken"]]
    c["placed"] = len(res); c["taken"] = len(taken); c["skipped_cap"] = len(res) - len(taken)
    c["skip_share"] = (len(res) - len(taken)) / len(res) if res else None
    c["with_fill"] = sum(1 for r in taken if r["f"] > 0)
    c["filled_usd"] = sum(r["cost"] for r in taken)
    c["peak"] = peak
    net = {"S": 0.0, "F": 0.0}; halves = [0.0, 0.0]
    lo = {True: 0.0, False: 0.0}; lo_taken = {True: 0, False: 0}
    fam = collections.defaultdict(float)
    gdict = collections.defaultdict(float)
    lose_n = 0; lose_cost = 0.0; lose_cost_scaled = 0.0
    nlost_filled_all = 0
    for r in taken:
        e = r["e"]; pt = e["part"]
        sc = SC[pt]
        net[pt] += r["net"]
        halves[half_of[e["cid"]]] += r["net"] * sc
        lo[bool(e["left_open"])] += r["net"] * sc
        lo_taken[bool(e["left_open"])] += 1
        fam[e["fam"]] += r["net"] * sc
        gdict[e["game"] or e["cid"]] += r["net"] * sc
        if r["f"] > 0 and e["won"] == 0:
            lose_n += 1; lose_cost += r["cost"]; lose_cost_scaled += r["cost"] * sc
    ch = {"S": 0.0, "F": 0.0}
    for r in taken:
        ch[r["e"]["part"]] += (B * (r["end"] - r["e"]["t0"]) + r["cost"] * (r["ret"] - r["end"])) / 3600000
    c["cap_hours_S"] = ch["S"]; c["cap_hours_F"] = ch["F"]
    c["avg_capital_day_equiv"] = (ch["S"] * SC["S"] + ch["F"] * SC["F"]) / 24
    c["net_S"] = net["S"]; c["net_F"] = net["F"]
    c["D3_S"] = net["S"] * SC["S"]; c["D3_F"] = net["F"] * SC["F"]
    c["D3"] = c["D3_S"] + c["D3_F"]
    c["half1"], c["half2"] = halves
    base = peak if cap == "unlimited" else float(cap)
    c["yield_base"] = base
    c["yield_pct"] = 100 * c["D3"] / base if base else None
    c["lose_fills"] = lose_n; c["lose_cost"] = lose_cost; c["lose_cost_scaled_day"] = lose_cost_scaled
    c["lo_net"] = lo[True]; c["so_net"] = lo[False]; c["lo_taken"] = lo_taken[True]; c["so_taken"] = lo_taken[False]
    c["fam"] = dict(fam)
    # time to first fill, return of capital
    tf = [(r["s"]["cells"][p]["tfirst_q"] - r["e"]["t0"]) / 1000 for r in taken if r["f"] > 0 and r["s"]["cells"][p].get("tfirst_q") is not None]
    c["t_first_med"] = pct(tf, 50); c["t_first_p90"] = pct(tf, 90)
    te = [(r["end"] - r["e"]["t0"]) / 3600000 for r in taken]
    c["t_end_med_h"] = pct(te, 50); c["t_end_p90_h"] = pct(te, 90)
    tr = [(r["ret"] - r["e"]["t0"]) / 3600000 for r in taken if r["f"] > 0]
    c["t_ret_filled_med_h"] = pct(tr, 50); c["t_ret_filled_p90_h"] = pct(tr, 90)
    # T2 diagnostics
    c["no_tape"] = sum(1 for r in taken if r["s"].get("need_tape"))
    c["censored"] = sum(1 for r in taken if r["s"].get("censored"))
    c["partial"] = sum(1 for r in taken if r["s"].get("partial"))
    c["api_fill_orders"] = sum(1 for r in taken if r["fp"] > 1e-9)
    c["api_filled_usd"] = sum(r["fp"] * p / 10000 for r in taken)
    if with_boot:
        c.update({"g_" + k: v for k, v in boot_games(gdict, games).items()})
    return c
