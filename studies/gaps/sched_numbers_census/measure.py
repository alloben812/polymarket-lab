"""Measures of protocol.md on the frozen sample and, with the same code, on the econ study's mechanical markets.
Output: out/measure.json (per event and per family), printed tables."""
import gzip, json, os, sys, random, statistics, calendar, collections
import numpy as np

D = "/home/user/polymarket-lab/data/gaps_sched_census"
OUT = "/home/user/polymarket-lab/studies/gaps/sched_numbers_census/out"
SPLIT = calendar.timegm((2026, 10, 15, 0, 0, 0))
DAYS = 121.0
WINS = [1, 5, 30, 120]
CAP_USD = 20.0
NBOOT = 2000


def load_rows(cond, outcomes, winner):
    path = f"{D}/tapes/{cond}.json.gz"
    if not os.path.exists(path):
        return None, None
    d = json.load(gzip.open(path))
    rows = []
    for ts, side, oi, o, p, z, w in d["rows"]:
        if o is None and oi is not None and oi < len(outcomes):
            o = outcomes[oi]
        is_w = (o == winner)
        wp = p if is_w else 1.0 - p
        wb = (side == "BUY" and is_w) or (side == "SELL" and not is_w)
        rows.append((ts, wp, z, w or "?", wb))
    rows.sort(key=lambda r: r[0])
    return rows, d["status"]


def find_D(tapes, lo=None, hi=None):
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


def fee(rate, p, q):
    return rate * p * (1 - p) * q


def event_measures(ev_markets, T, Dt, rate_default=0.01):
    """ev_markets: list of (rows, rate). T exact second or None; Dt decisive block or None."""
    res = {"pool": {w: 0.0 for w in WINS}, "stale_usd_120": 0.0, "wallets": collections.Counter(), "leak_usd": 0.0,
           "slow_profit": 0.0, "first_lag": None, "offsets": [], "cell": {1: 0.0, 3: 0.0}, "cell_cost": {1: 0.0, 3: 0.0},
           "cell_orders": {1: 0, 3: 0}}
    if T is not None:
        A_block, Ap = T, T            # post-T prints: block >= T; match = block - 3
        def win_ok(b, w): return T <= b <= T + w + 3
        def slow(b): return b - 3 > Ap + 5
        def off(b): return b - 3 - Ap
    elif Dt is not None:
        A_block, Ap = Dt, Dt - 3
        def win_ok(b, w): return Dt <= b <= Dt + w
        def slow(b): return b - 3 > Ap + 5
        def off(b): return b - 3 - Ap
    else:
        return res
    for rows, rate in ev_markets:
        rate = rate_default if rate is None else rate
        for (b, wp, z, w, wb) in rows:
            if A_block - 60 <= b < A_block and wb and wp < 0.95:
                res["leak_usd"] += z * wp
            if not (wb and wp < 0.95 and b >= A_block):
                continue
            prof = z * (1 - wp) - fee(rate, wp, z)
            for W in WINS:
                if win_ok(b, W):
                    res["pool"][W] += prof
            if win_ok(b, 120):
                res["stale_usd_120"] += z * wp
                res["wallets"][w] += prof
                res["offsets"].append((off(b), prof))
                if slow(b):
                    res["slow_profit"] += prof
                if T is not None and (res["first_lag"] is None or b - T < res["first_lag"]):
                    res["first_lag"] = b - T
        # cells: match window [Ap + r, Ap + r + 5] -> block [Ap + r + 3, Ap + r + 8]
        for r in (1, 3):
            lo, hi = Ap + r + 3, Ap + r + 8
            pr = [x for x in rows if x[4] and x[1] < 0.95 and lo <= x[0] <= hi]
            if not pr:
                continue
            k = len({x[3] for x in pr})
            budget, net, cost = CAP_USD, 0.0, 0.0
            for (b, wp, z, w, wb) in sorted(pr, key=lambda x: x[1]):
                q = min(z / (k + 1), budget / wp)
                if q <= 0:
                    break
                net += q * (1 - wp) - fee(rate, wp, q); cost += q * wp; budget -= q * wp
                if budget <= 1e-9:
                    break
            res["cell"][r] += net; res["cell_cost"][r] += cost; res["cell_orders"][r] += 1
    return res


def boot(vals, scale, n=NBOOT, seed=7):
    if not vals:
        return (0.0, 0.0, 0.0)
    rng = random.Random(seed)
    m = len(vals)
    bs = sorted(sum(rng.choice(vals) for _ in range(m)) / m * scale for _ in range(n))
    return (sum(vals) / m * scale, bs[int(0.025 * n)], bs[int(0.975 * n) - 1])


def tstat(vals):
    if len(vals) < 2:
        return None
    sd = statistics.stdev(vals)
    return (statistics.mean(vals) / (sd / len(vals) ** 0.5)) if sd > 0 else None


def summarize(name, evs, n_ge1k, days=DAYS, per_month_mode="scale"):
    """evs: list of dicts with part, res. Scale: mean per event x events per month."""
    out = {"family": name, "n_events": len(evs), "n_events_with_anchor": sum(1 for e in evs if e["anchor_ok"]),
           "n_markets": sum(e["n_markets"] for e in evs)}
    epm = n_ge1k / (days / 30.44)
    out["events_per_month"] = epm
    for part in ("all", "early", "late"):
        sel = [e for e in evs if part == "all" or e["part"] == part]
        if not sel:
            continue
        o = {"n": len(sel)}
        for W in WINS:
            o[f"pool{W}_pm"] = boot([e["res"]["pool"][W] for e in sel], epm)
        o["cellP_pm"] = boot([e["res"]["cell"][3] for e in sel], epm)
        o["cellF_pm"] = boot([e["res"]["cell"][1] for e in sel], epm)
        o["cellP_t"] = tstat([e["res"]["cell"][3] for e in sel])
        o["cellP_orders"] = sum(e["res"]["cell_orders"][3] for e in sel)
        o["cellF_orders"] = sum(e["res"]["cell_orders"][1] for e in sel)
        o["cellP_net"] = sum(e["res"]["cell"][3] for e in sel)
        o["cellF_net"] = sum(e["res"]["cell"][1] for e in sel)
        o["events_with_cellP_fill"] = sum(1 for e in sel if e["res"]["cell_orders"][3])
        out[part] = o
    wal = collections.Counter()
    for e in evs:
        wal.update(e["res"]["wallets"])
    tot = sum(v for v in wal.values() if v > 0)
    top = sorted(wal.values(), reverse=True)
    p120 = sum(e["res"]["pool"][120] for e in evs)
    out["wallets_120"] = len(wal)
    out["top3_share_120"] = (sum(top[:3]) / tot) if tot > 0 else None
    out["slow_share"] = (sum(e["res"]["slow_profit"] for e in evs) / p120) if p120 > 0 else None
    offs = sorted(x for e in evs for x in e["res"]["offsets"])
    if offs and sum(p for _, p in offs) > 0:
        half, acc = sum(p for _, p in offs) / 2, 0.0
        for o_, p in offs:
            acc += p
            if acc >= half:
                out["median_offset_s"] = o_; break
    lags = [e["res"]["first_lag"] for e in evs if e["res"]["first_lag"] is not None]
    out["first_stale_lag_blocks"] = sorted(lags)
    out["D_minus_T"] = sorted(e["D_minus_T"] for e in evs if e.get("D_minus_T") is not None)
    out["leak_usd_total"] = sum(e["res"]["leak_usd"] for e in evs)
    out["stale_usd_120_total"] = sum(e["res"]["stale_usd_120"] for e in evs)
    out["pool120_total_sample"] = p120
    return out


def run_new():
    S = json.load(open(f"{D}/sample.json"))
    cen = json.load(open(f"{OUT}/census_counts.json"))
    per_fam = collections.defaultdict(list)
    dropped = collections.Counter()
    for e in S["events"]:
        tapes, rates, stat = [], [], []
        for m in e["markets"]:
            if m["winner"] is None:
                dropped["no_winner"] += 1; continue
            rows, st = load_rows(m["cond"], m["outcomes"], m["winner"])
            if rows is None:
                dropped["no_tape"] += 1; continue
            tapes.append(rows); rates.append(m["rate"]); stat.append(st)
        T = e["T"]
        Dt = find_D(tapes) if T is None else None
        DmT = None
        if T is not None:
            d2 = find_D(tapes, lo=T - 60, hi=T + 3600)
            DmT = (d2 - T) if d2 is not None else None
        res = event_measures(list(zip(tapes, rates)), T, Dt)
        A = T if T is not None else Dt
        part = e["part"] if A is None else ("early" if A < SPLIT else "late")
        per_fam[e["family"]].append({"slug": e["slug"], "part": part, "T": T, "D": Dt, "D_minus_T": DmT, "res": res,
                                     "anchor_ok": A is not None, "n_markets": len(tapes),
                                     "tape_status": collections.Counter(s.split(" ")[0] for s in stat)})
    fams = {}
    for f, evs in per_fam.items():
        fams[f] = summarize(f, evs, cen[f]["events_ge1k"])
        fams[f]["events"] = [{"slug": x["slug"], "part": x["part"], "T": x["T"], "D": x["D"], "D_minus_T": x["D_minus_T"],
                              "pool120": round(x["res"]["pool"][120], 2), "pool5": round(x["res"]["pool"][5], 2),
                              "cellP": round(x["res"]["cell"][3], 2), "cellF": round(x["res"]["cell"][1], 2),
                              "wallets": len(x["res"]["wallets"]), "n_markets": x["n_markets"],
                              "tape_status": dict(x["tape_status"])} for x in evs]
    return fams, dict(dropped)


def run_macro():
    E = "/home/user/polymarket-lab/data/gaps_econ"
    st = json.load(open(f"{E}/release_status.json"))
    MK = [m for m in json.load(open(f"{E}/markets.json"))["markets"] if not st[m["release"]].startswith("DROPPED") and not m["flag"]]
    by_T = collections.defaultdict(list)
    for m in MK:
        d = json.load(gzip.open(f"{E}/tapes/{m['cond']}.json.gz"))
        rows = []
        for ts, side, oi, o, p, z, w in d["rows"]:
            if o not in ("Yes", "No"):
                o = "Yes" if oi == 0 else "No"
            is_w = (o == m["winner"])
            wp = p if is_w else 1.0 - p
            rows.append((ts, wp, z, w or "?", (side == "BUY" and is_w) or (side == "SELL" and not is_w)))
        rows.sort(key=lambda r: r[0])
        by_T[m["T"]].append((rows, 0.01, m))
    evs = []
    for T, lst in by_T.items():
        res = event_measures([(r, rt) for r, rt, _ in lst], T, None)
        evs.append({"slug": lst[0][2]["release"], "part": "early" if T < SPLIT else "late", "T": T, "res": res,
                    "anchor_ok": True, "n_markets": len(lst),
                    "us": lst[0][2]["type"] in {"Employment", "CPI", "PPI", "PCE", "GDP", "FOMC", "JOLTS", "ISM", "UMich"}})
    # econ study window: 2026-09-01..2026-11-25 = 87 days, every release second counts (scale = releases per month)
    out = {"macro_all": summarize("macro_all (econ study, mechanical)", evs, len(evs), days=87.0),
           "macro_us": summarize("macro_us", [e for e in evs if e["us"]], sum(1 for e in evs if e["us"]), days=87.0),
           "macro_non_us": summarize("macro_non_us", [e for e in evs if not e["us"]], sum(1 for e in evs if not e["us"]), days=87.0)}
    for k in out:
        sel = evs if k == "macro_all" else [e for e in evs if e["us"] == (k == "macro_us")]
        out[k]["events"] = [{"slug": e["slug"], "part": e["part"], "pool120": round(e["res"]["pool"][120], 2),
                             "cellP": round(e["res"]["cell"][3], 2), "cellF": round(e["res"]["cell"][1], 2)} for e in sel]
    return out


if __name__ == "__main__":
    fams, dropped = run_new()
    macro = run_macro()
    json.dump({"new": fams, "macro": macro, "dropped": dropped}, open(f"{OUT}/measure.json", "w"), indent=1, default=str)
    allf = {**fams, **macro}

    def f3(x):
        return f"{x[0]:.0f} ({x[1]:.0f}..{x[2]:.0f})"
    print("dropped", dropped)
    print(f"{'family':<22}{'ev':>4}{'anch':>5}{'ev/mo':>7}  pool1/mo  pool5/mo  pool30/mo  pool120/mo(CI)   slow  wal top3  cellP all | early | late (orders)  cellF late")
    for f, s in sorted(allf.items(), key=lambda kv: -kv[1]["all"]["pool120_pm"][0]):
        a = s["all"]; la = s.get("late", {}); ea = s.get("early", {})
        print(f"{f:<22}{s['n_events']:>4}{s['n_events_with_anchor']:>5}{s['events_per_month']:>7.1f}  {a['pool1_pm'][0]:>8.0f}  {a['pool5_pm'][0]:>8.0f}  {a['pool30_pm'][0]:>9.0f}  {f3(a['pool120_pm']):>16}  "
              f"{(s['slow_share'] or 0):.2f}  {s['wallets_120']:>3} {(s['top3_share_120'] or 0):.2f}  "
              f"{f3(a['cellP_pm'])} | {f3(ea['cellP_pm']) if ea else '-'} | {f3(la['cellP_pm']) if la else '-'} ({a['cellP_orders']})  {f3(la['cellF_pm']) if la else '-'}")
