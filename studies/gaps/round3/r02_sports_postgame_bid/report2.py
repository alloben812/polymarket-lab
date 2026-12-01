"""Stage 3: deciding numbers, verdict and tables from sim2 (data API not usable: archive prints only, order end at the coverage end).
usage: python3 -I report2.py  -> out/numbers.json, out/*.csv, out/tables_generated.md"""
import sys, os, json, math, csv, collections, hashlib, pickle, datetime
import numpy as np
import pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import lib, sim2
from sim2 import PS, BS, U
OUT = HERE + "/out/"
st = pickle.load(open(lib.D + "state2.pkl", "rb"))
API = st["api_usable"]
evs, summ, dropped = lib.load_events()
evs.sort(key=lambda e: (e["q"], e["cid"]))
nproc = collections.Counter(s["part"] for s in summ)
SC = {pt: sim2.NCAND[pt] / nproc[pt] / sim2.DAYS[pt] for pt in "SF"}
iso = lambda ms: None if ms is None else datetime.datetime.fromtimestamp(ms / 1000, datetime.timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
wilson = lambda k, n, z=1.96: (float("nan"), float("nan")) if n == 0 else (((k / n + z * z / (2 * n)) / (1 + z * z / n)) - z * math.sqrt(k / n * (1 - k / n) / n + z * z / (4 * n * n)) / (1 + z * z / n),
                                                                          ((k / n + z * z / (2 * n)) / (1 + z * z / n)) + z * math.sqrt(k / n * (1 - k / n) / n + z * z / (4 * n * n)) / (1 + z * z / n))


def analyse(evs, label, full=True):
    """returns dict of numbers; full=True also builds orders tables"""
    N = {}
    alive = [e for e in evs if e["alive"]]
    N["events"] = len(evs); N["alive"] = len(alive); N["not_alive_share"] = 1 - len(alive) / len(evs) if evs else None
    N["games_alive"] = len(set((e["game"] or e["cid"]) for e in alive)); N["games_all"] = len(set((e["game"] or e["cid"]) for e in evs))
    nores = [e for e in alive if e["won"] is None]
    N["alive_no_result"] = len(nores)
    N["state_missing_alive"] = sum(1 for e in alive if not e["state_at_t0"])
    a01 = [e for e in alive if e["won"] is not None]
    lost = [e for e in a01 if e["won"] == 0]
    N["d2_market_k"] = len(lost); N["d2_market_n"] = len(a01); N["d2_market"] = len(lost) / len(a01) if a01 else None
    N["d2_market_ci"] = wilson(len(lost), len(a01))
    gm = collections.defaultdict(list)
    for e in a01: gm[e["game"] or e["cid"]].append(e["won"] == 0)
    gk = sum(any(v) for v in gm.values())
    N["d2_game_k"] = gk; N["d2_game_n"] = len(gm); N["d2_game"] = gk / len(gm) if gm else None; N["d2_game_ci"] = wilson(gk, len(gm))
    a_all = [e for e in evs if e["won"] is not None]
    N["d2_all_events_k"] = sum(e["won"] == 0 for e in a_all); N["d2_all_events_n"] = len(a_all)
    N["left_open"] = sum(e["left_open"] for e in evs); N["left_open_alive"] = sum(e["left_open"] for e in alive)
    N["frozen_later_events"] = sum(bool(e["frozen_print_rt"]) for e in evs)
    N["seq_mismatch"] = sum(not e["seq_match"] for e in evs)
    N["by_part_alive"] = dict(collections.Counter(e["part"] for e in alive))
    sims = {e["cid"]: sim2.event_sim(e, API) for e in alive}
    N["closed_before_t0"] = sum(1 for e in alive if sims[e["cid"]].get("closed_before_t0"))
    # halves of alive events by q
    k_half = math.ceil(len(alive) / 2)
    half_of = {e["cid"]: (0 if i < k_half else 1) for i, e in enumerate(alive)}
    cells = {}
    for p in PS:
        for B in BS:
            c = dict(p=p, B=B)
            tick = sum(1 for e in alive if sims[e["cid"]]["cells"][p]["reason"] == "tick")
            cross = sum(1 for e in alive if sims[e["cid"]]["cells"][p]["reason"] == "cross")
            ords = [dict(e=e, sim=sims[e["cid"]]) for e in alive if sims[e["cid"]]["cells"][p]["placed"] and not sims[e["cid"]].get("closed_before_t0")]
            c["n_tick"] = tick; c["n_cross"] = cross; c["n_placed"] = len(ords)
            for lab in ("q", "r"):
                res = sim2.run_account(ords, B, p, lab)
                taken = [(o, f, net) for (o, t, f, net) in res if t]
                c["n_taken_" + lab] = len(taken); c["n_skipped_cap_" + lab] = len(res) - len(taken)
                net = {"S": 0.0, "F": 0.0}; nets_h = [0.0, 0.0]
                for o, f, nt in taken:
                    pt = o["e"]["part"]; net[pt] += nt
                    nets_h[half_of[o["e"]["cid"]]] += nt * SC[pt]
                c["net_S_" + lab] = net["S"]; c["net_F_" + lab] = net["F"]
                c["D3_" + lab] = net["S"] * SC["S"] + net["F"] * SC["F"]
                c["D3_S_" + lab] = net["S"] * SC["S"]; c["D3_F_" + lab] = net["F"] * SC["F"]
                c["D4_" + lab] = tuple(nets_h)
                c["res_" + lab] = res
                c["filled_usd_" + lab] = sum(f * p / 10000 for o, f, nt in taken)
                c["filled_sh_" + lab] = sum(f for o, f, nt in taken)
                c["n_filled_orders_" + lab] = sum(1 for o, f, nt in taken if f > 0)
                c["fill_share_" + lab] = (sum(f / sim2.fills(o["e"], o["sim"], p, B, lab)[0] for o, f, nt in taken) / len(taken)) if taken else None
                if lab == "q":
                    # separate accounts per part (information)
                    for pt in "SF":
                        rp = sim2.run_account([o for o in ords if o["e"]["part"] == pt], B, p, "q")
                        c["D3_only_" + pt] = sum(nt for (o, t, f, nt) in rp if t) * SC[pt]
            # fill share on all placed orders, archive prints inside the coverage (no capital limit)
            fs = [sim2.fills(o["e"], o["sim"], p, B, "q") for o in ords]
            c["fill_share_all_placed"] = float(np.mean([f / sh for sh, f, fa, fp in fs])) if fs else None
            c["filled_orders_all_placed"] = sum(1 for sh, f, fa, fp in fs if f > 0)
            fr = [sim2.fills(o["e"], o["sim"], p, B, "r") for o in ords]
            c["fill_share_all_placed_r09"] = float(np.mean([f / sh for sh, f, fa, fp in fr])) if fr else None
            c["filled_orders_all_placed_r09"] = sum(1 for sh, f, fa, fp in fr if f > 0)
            c["ords"] = ords
            cells[(p, B)] = c
    N["cells"] = cells; N["sims"] = sims; N["alive_list"] = alive; N["half_of"] = half_of
    return N


def game_stats(N, p, B=50):
    c = N["cells"][(p, B)]
    g = collections.defaultdict(float)
    allg = set((e["game"] or e["cid"]) for e in N["alive_list"])
    for (o, t, f, net) in c["res_q"]:
        if t:
            g[o["e"]["game"] or o["e"]["cid"]] += net * SC[o["e"]["part"]]
    games = sorted(allg)
    v = np.array([g.get(x, 0.0) for x in games])
    rng = np.random.default_rng(7)
    boots = np.array([v[rng.integers(0, len(v), len(v))].sum() for _ in range(2000)])
    tot = v.sum()
    order = np.argsort(-np.abs(v))
    out = dict(total=float(tot), boot5=float(np.percentile(boots, 5)), boot95=float(np.percentile(boots, 95)), n_games=len(v))
    for k in (1, 3, 10):
        sel = order[:k]
        out[f"top{k}_net_share"] = float(v[sel].sum() / tot) if tot else None
        out[f"top{k}_abs_share"] = float(np.abs(v[sel]).sum() / np.abs(v).sum()) if np.abs(v).sum() else None
    return out


def verdict(N):
    why = []
    inc = []
    if N["alive"] < 150: inc.append(f"alive events {N['alive']} < 150")
    if N["not_alive_share"] > 0.25: inc.append(f"not alive share {N['not_alive_share']:.3f} > 25%")
    if N["state_missing_alive"] / max(N["alive"], 1) > 0.20: inc.append("book state at t0 missing for > 20% of alive events")
    if N["alive_no_result"] / max(N["alive"], 1) > 0.10: inc.append("more than 10% of alive events without a 0/1 result")
    if nproc["F"] < 30: inc.append(f"Part F hours processed {nproc['F']} < 30")
    D3 = {p: N["cells"][(p, 50)]["D3_q"] for p in PS}
    D4 = {p: N["cells"][(p, 50)]["D4_q"] for p in PS}
    k1 = all(D3[p] < 1.0 for p in PS)
    k2 = N["d2_market"] > 0.01
    ok_levels = [p for p in PS if D3[p] >= 1.0]
    k3 = bool(ok_levels) and all(min(D4[p]) <= 0 for p in ok_levels)
    best = max(PS, key=lambda p: D3[p])
    v = "INCONCLUSIVE" if inc else ("KILL" if (k1 or k2 or k3) else "CANDIDATE")
    return dict(verdict=v, inconclusive_reasons=inc, kill_all_D3_below_1=k1, kill_D2_above_1pct=k2, kill_halves=k3, levels_ge_1=ok_levels, p_star=best, D3=D3, D4=D4)


def md_cells(N):
    L = ["| p | B | placed (not tick / not cross / closed first) | taken by account | skipped capital | fill share per taken order | orders with a fill (taken) | filled USD | net S USD | net F USD | D3 USD/day | D3 half 1 | D3 half 2 |", "|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for B in BS:
        for p in PS:
            c = N["cells"][(p, B)]
            L.append(f"| {p/10000:.3f} | {B} | {c['n_placed']} ({c['n_tick']} / {c['n_cross']} / {N['closed_before_t0']}) | {c['n_taken_q']} | {c['n_skipped_cap_q']} | {c['fill_share_q']:.4f} | {c['n_filled_orders_q']} | {c['filled_usd_q']:.2f} | {c['net_S_q']:.3f} | {c['net_F_q']:.3f} | {c['D3_q']:.3f} | {c['D4_q'][0]:.3f} | {c['D4_q'][1]:.3f} |")
    return "\n".join(L)


def main():
    N = analyse(evs, "base")
    V = verdict(N)
    G = {p: game_stats(N, p, 50) for p in PS}
    G200 = {p: game_stats(N, p, 200) for p in PS}
    alive = N["alive_list"]
    # ---- csv: events (alive and not), chunked
    rows = []
    sims_all = {e["cid"]: sim2.event_sim(e, API) for e in evs}
    for e in evs:
        s = sims_all[e["cid"]]
        r = dict(part=e["part"], hour=e["tag"], family=e["fam"], cid=e["cid"], game=e["game"], left_open=int(e["left_open"]), alive=int(e["alive"]), q=iso(e["q"]), side_token=e["side_token"],
                 won="" if e["won"] is None else e["won"], best_bid_x=e["best_bid_X"], best_ask_x="" if e["best_ask_X"] is None else e["best_ask_X"], tick_used=sim2.tick_units(e), end=iso(s["end"]), end_why=s["why"],
                 closed=iso(e["closed_ms"]))
        for p in PS:
            c = s["cells"][p]
            r[f"ahead_sh_{p}"] = round(float(e["ahead"][p]), 2)
            r[f"placed_{p}"] = int(c["placed"]) if c["placed"] else c["reason"]
            r[f"elig_sh_{p}"] = round(c["tot_q"], 2) if c["placed"] else ""
        rows.append(r)
    df = pd.DataFrame(rows)
    nchunk = int(math.ceil(len(df) / 1800))
    for i in range(nchunk):
        df.iloc[i * 1800:(i + 1) * 1800].to_csv(OUT + f"events_{i+1}.csv", index=False)
    # ---- csv: orders taken per B (one row per order)
    for B in BS:
        orows = []
        for p in PS:
            c = N["cells"][(p, B)]
            for (o, t, f, net) in c["res_q"]:
                if not t: continue
                e, s = o["e"], o["sim"]
                sh, ff, fa, fp = sim2.fills(e, s, p, B, "q")
                cr = s["cells"][p]
                orows.append(dict(level=p / 10000, B=B, part=e["part"], family=e["fam"], cid=e["cid"], game=e["game"], q=iso(e["q"]), t0=iso(e["t0"]), left_open=int(e["left_open"]), won=e["won"],
                                  taken=int(t), shares=sh, ahead_sh=cr["ahead"], elig_sh=round(cr["tot_q"], 2), filled_sh=round(f, 2), net_usd=round(net, 4) if t else 0.0,
                                  t_first_fill_s="" if (not t or f <= 0 or cr["tfirst_q"] is None) else round((cr["tfirst_q"] - e["t0"]) / 1000, 1), end=iso(s["end"]), end_why=s["why"], closed=iso(e["closed_ms"])))
        pd.DataFrame(orows).to_csv(OUT + f"orders_B{B}.csv", index=False)
    # ---- tables
    T = {}
    T["cells"] = md_cells(N)
    # ahead USD by level
    A = []
    for p in PS:
        a = np.array([e["ahead"][p] * p / 10000 for e in alive])
        pl = np.array([e["ahead"][p] * p / 10000 for e in alive if N["sims"][e["cid"]]["cells"][p]["placed"]])
        A.append(f"| {p/10000:.3f} | {np.median(a):.0f} | {np.mean(a == 0):.3f} | {np.median(pl):.0f} | {np.mean(pl == 0):.3f} | {len(pl)} |")
    T["ahead"] = "| level | median ahead USD (all alive events) | share with 0 ahead | median ahead USD (placed orders) | share 0 (placed) | placed |\n|---|---|---|---|---|---|\n" + "\n".join(A)
    # timing
    TM = []
    for B in BS:
        for p in PS:
            c = N["cells"][(p, B)]
            tf, lock = [], []
            for (o, t, f, net) in c["res_q"]:
                if t and f > 0:
                    e, s = o["e"], o["sim"]
                    tf.append((s["cells"][p]["tfirst_q"] - e["t0"]) / 1000)
                    cl = e["closed_ms"] if e["closed_ms"] is not None else e["q"] + lib.SIX_H
                    lock.append((cl - e["t0"]) / 3600000)
            TM.append(f"| {p/10000:.3f} | {B} | {len(tf)} | " + (f"{np.median(tf):.0f} | {np.percentile(tf,90):.0f} | {np.median(lock):.2f} | {np.percentile(lock,90):.2f}" if tf else "- | - | - | -") + " |")
    T["timing"] = "| level | B | filled orders (taken) | median s t0 to first fill | p90 s | median h t0 to closedTime | p90 h |\n|---|---|---|---|---|---|---|\n" + "\n".join(TM)
    # r09 reading
    R = ["| level | B | D3 queue rule | D3 R09 reading (ahead = 0) | taken orders with a fill, queue rule | with a fill, R09 | fill share all placed orders, queue rule | fill share all placed, R09 |", "|---|---|---|---|---|---|---|---|"]
    for B in BS:
        for p in PS:
            c = N["cells"][(p, B)]
            R.append(f"| {p/10000:.3f} | {B} | {c['D3_q']:.3f} | {c['D3_r']:.3f} | {c['n_filled_orders_q']} | {c['n_filled_orders_r']} | {c['fill_share_all_placed']:.4f} ({c['filled_orders_all_placed']}/{c['n_placed']}) | {c['fill_share_all_placed_r09']:.4f} ({c['filled_orders_all_placed_r09']}/{c['n_placed']}) |")
    T["r09"] = "\n".join(R)
    # by part / family at B=50
    F = ["| part | family | alive events | wrong readings | level | placed | taken | orders with a fill | net USD (unscaled) | net USD scaled |", "|---|---|---|---|---|---|---|---|---|---|"]
    fams = sorted(set((e["part"], e["fam"]) for e in alive))
    for (pt, fm) in fams:
        al = [e for e in alive if e["part"] == pt and e["fam"] == fm]
        wr = sum(e["won"] == 0 for e in al if e["won"] is not None)
        for p in PS:
            c = N["cells"][(p, 50)]
            pl = [o for o in c["ords"] if o["e"]["part"] == pt and o["e"]["fam"] == fm]
            tk = [(o, f, nt) for (o, t, f, nt) in c["res_q"] if t and o["e"]["part"] == pt and o["e"]["fam"] == fm]
            F.append(f"| {pt} | {fm} | {len(al)} | {wr} | {p/10000:.3f} | {len(pl)} | {len(tk)} | {sum(1 for o,f,nt in tk if f>0)} | {sum(nt for o,f,nt in tk):.3f} | {sum(nt for o,f,nt in tk)*SC[pt]:.3f} |")
    T["family"] = "\n".join(F)
    # left-open vs start-observed at B=50
    LO = ["| level | events left-open (alive) | start-observed (alive) | taken left-open | taken start-observed | net left-open (scaled) | net start-observed (scaled) |", "|---|---|---|---|---|---|---|"]
    for p in PS:
        c = N["cells"][(p, 50)]
        tl = [(o, f, nt) for (o, t, f, nt) in c["res_q"] if t and o["e"]["left_open"]]
        ts_ = [(o, f, nt) for (o, t, f, nt) in c["res_q"] if t and not o["e"]["left_open"]]
        LO.append(f"| {p/10000:.3f} | {sum(e['left_open'] for e in alive)} | {sum(not e['left_open'] for e in alive)} | {len(tl)} | {len(ts_)} | {sum(nt*SC[o['e']['part']] for o,f,nt in tl):.3f} | {sum(nt*SC[o['e']['part']] for o,f,nt in ts_):.3f} |")
    T["leftopen"] = "\n".join(LO)
    # bootstrap and concentration
    GB = ["| level | B | D3 | bootstrap p5 | bootstrap p95 | games | top1 share of net | top3 | top10 | (abs shares top1/3/10) |", "|---|---|---|---|---|---|---|---|---|---|"]
    for B, GG in ((50, G), (200, G200)):
        for p in PS:
            g = GG[p]
            fm = lambda x: "-" if x is None else f"{x:.2f}"
            GB.append(f"| {p/10000:.3f} | {B} | {g['total']:.3f} | {g['boot5']:.3f} | {g['boot95']:.3f} | {g['n_games']} | {fm(g['top1_net_share'])} | {fm(g['top3_net_share'])} | {fm(g['top10_net_share'])} | {fm(g['top1_abs_share'])}/{fm(g['top3_abs_share'])}/{fm(g['top10_abs_share'])} |")
    T["boot"] = "\n".join(GB)
    # events per family and part
    EV = ["| part | family | events | alive | left-open | wrong (alive) | wrong (all events) |", "|---|---|---|---|---|---|---|"]
    for (pt, fm) in sorted(set((e["part"], e["fam"]) for e in evs)):
        al = [e for e in evs if e["part"] == pt and e["fam"] == fm]
        EV.append(f"| {pt} | {fm} | {len(al)} | {sum(e['alive'] for e in al)} | {sum(e['left_open'] for e in al)} | {sum(1 for e in al if e['alive'] and e['won']==0)} | {sum(1 for e in al if e['won']==0)} |")
    T["events"] = "\n".join(EV)
    # hours table
    HR = collections.defaultdict(collections.Counter)
    for s in summ:
        HR[s["part"]]["hours"] += 1; HR[s["part"]]["eligible_markets"] += s["eligible"]
        for k, v in s["reasons"].items(): HR[s["part"]][k] += v
    T["hours"] = json.dumps({k: dict(v) for k, v in HR.items()})
    # numbers json
    num = dict(verdict=V, nproc=dict(nproc), scale=SC, days=sim2.DAYS, ncand=sim2.NCAND, api_usable=API, api_match=dict(share=st["share"], matched=st["vm"], n=st["vt"], matched_with_side=st["vs"]),
               events=N["events"], alive=N["alive"], games_alive=N["games_alive"], games_all=N["games_all"], not_alive_share=N["not_alive_share"], d2=dict(market_k=N["d2_market_k"], market_n=N["d2_market_n"], market=N["d2_market"], market_ci=N["d2_market_ci"],
               game_k=N["d2_game_k"], game_n=N["d2_game_n"], game=N["d2_game"], game_ci=N["d2_game_ci"], all_events_k=N["d2_all_events_k"], all_events_n=N["d2_all_events_n"]),
               left_open=N["left_open"], left_open_alive=N["left_open_alive"], frozen_later=N["frozen_later_events"], seq_mismatch=N["seq_mismatch"], closed_before_t0=N["closed_before_t0"],
               by_part_alive=N["by_part_alive"], alive_no_result=N["alive_no_result"], state_missing_alive=N["state_missing_alive"],
               cells={f"{p}_{B}": {k: v for k, v in c.items() if k not in ("res_q", "res_r", "ords")} for (p, B), c in N["cells"].items()},
               games={str(p): G[p] for p in PS}, games200={str(p): G200[p] for p in PS})
    json.dump(num, open(OUT + "numbers.json", "w"), indent=1, default=str)
    with open(OUT + "tables_generated.md", "w") as f:
        f.write(json.dumps(V, indent=1, default=str) + "\n\n")
        for k, v in T.items(): f.write(f"### {k}\n\n{v}\n\n")
    pickle.dump(dict(V=V), open(lib.D + "report2_state.pkl", "wb"))
    print(json.dumps(V, indent=1, default=str))
    print(T["cells"])


if __name__ == "__main__":
    main()
