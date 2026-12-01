"""All cells of the addendum under both readings. Writes out/cells_T1.csv, out/cells_T2.csv, out/cells.json, out/events_add1.csv, out/orders_*.csv.
python3 -I a3_cells.py"""
import sys, os, json, csv, collections, math, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
from a1_common import *

evs, alive, nproc, SC = load()
games = sorted(set((e["game"] or e["cid"]) for e in alive))
k_half = math.ceil(len(alive) / 2)
half_of = {e["cid"]: (0 if i < k_half else 1) for i, e in enumerate(alive)}
print("alive", len(alive), time.strftime("%H:%M:%S", time.gmtime()), flush=True)

# events table (index used by the order files)
with open(OUT + "events_add1.csv", "w", newline="") as fh:
    w = csv.writer(fh)
    w.writerow(["idx", "market", "part", "family", "game", "q_ms", "t0_ms", "won", "left_open", "half", "n_archive_prints"])
    for e in alive:
        w.writerow([e["idx"], e["cid"][:14], e["part"], e["fam"], e["game"] or "", e["q"], e["t0"], e["won"], int(e["left_open"]), half_of[e["cid"]] + 1, e["prints"].shape[1]])


def write_orders(reading, acct, B, rows):
    """rows: list of tuples; split to files under 1 MB"""
    head = ["event_idx", "level", "taken", "filled_shares", "net_usd", "first_fill_s"]
    CH = 14000
    n = 0
    for i in range(0, len(rows), CH):
        fn = OUT + f"orders_{reading}_{acct}_B{B}_{n + 1}.csv"
        with open(fn, "w", newline="") as fh:
            w = csv.writer(fh); w.writerow(head); w.writerows(rows[i:i + CH])
        assert os.path.getsize(fn) < 1_000_000, fn
        n += 1


cells_all = {}
for reading, usable in (("T1", False), ("T2", True)):
    sims = make_sims(alive, usable)
    print(reading, "sims", time.strftime("%H:%M:%S", time.gmtime()), flush=True)
    placed_by_p = {p: placed_orders(alive, sims, p) for p in PS}
    nt = {p: tick_cross_closed(alive, sims, p) for p in PS}
    for acct in ACCOUNTS:
        cap = INF if acct == "unlimited" else acct
        for B in BS:
            rows_out = []
            for p in PS:
                res, peak = run_account(placed_by_p[p], B, cap)
                c = cell_stats(res, peak, alive, sims, SC, p, B, acct, games, half_of)
                c["not_tick"], c["not_cross"], c["closed_first"] = nt[p]
                # diagnostic: T2 fills that depend on API trades within 5 s after h1
                dep = 0
                if usable:
                    for r in res:
                        if not r["taken"] or r["fp"] <= 1e-9: continue
                        e, s = r["e"], r["s"]
                        tape = get_tape_both(e["cid"])
                        it_a, _ = sim2.arch_items(e)
                        it_a = [x for x in it_a if x[0] <= s["end"] + (1000 if s["why"] == "book_exit" else 0)]
                        it_p, _ = sim2.api_items(e, tape)
                        it_p = [x for x in it_p if x[0] <= s["end"] and x[0] > e["h1"] + 5000]
                        cum = sum(x[3] for x in it_a if x[5] <= p) + sum(x[3] for x in it_p if x[5] <= p)
                        sh = math.floor(100 * B / (p / 10000)) / 100
                        f2 = min(sh, max(0.0, cum - s["cells"][p]["ahead"]))
                        if f2 < r["f"] - 1e-9: dep += 1
                c["api5_dependent_orders"] = dep
                cells_all[f"{reading}|{acct}|{B}|{p}"] = c
                for r in res:
                    e = r["e"]
                    tf = r["s"]["cells"][p].get("tfirst_q")
                    rows_out.append((e["idx"], p / 10000, int(r["taken"]), round(r["f"], 2), round(r["net"], 4),
                                     ("" if (not r["taken"] or r["f"] <= 0 or tf is None) else int((tf - e["t0"]) / 1000))))
                print(reading, acct, B, p, "D3 %.3f" % c["D3"], "y %.4f" % c["yield_pct"], "taken", c["taken"], "fill", c["with_fill"], "peak %.0f" % c["peak"], "notape", c["no_tape"], time.strftime("%H:%M:%S", time.gmtime()), flush=True)
            write_orders(reading, acct, B, rows_out)
json.dump(cells_all, open(OUT + "cells.json", "w"))
flat = [k for k in next(iter(cells_all.values())).keys() if k != "fam"]
for reading in ("T1", "T2"):
    with open(OUT + f"cells_{reading}.csv", "w", newline="") as fh:
        w = csv.writer(fh); w.writerow(["reading", "account", "size", "level"] + flat)
        for k, c in cells_all.items():
            rd, acct, B, p = k.split("|")
            if rd != reading: continue
            w.writerow([rd, acct, B, int(p) / 10000] + [("%.6g" % c[f] if isinstance(c[f], float) else c[f]) for f in flat])
print("done", time.strftime("%H:%M:%S", time.gmtime()), flush=True)
