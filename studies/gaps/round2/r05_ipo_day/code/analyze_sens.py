"""Sensitivity table declared in NOTES_IMPL section 2: the other closing market cap ladders, same window and price rule. python3 -I analyze_sens.py"""
import json, csv, sys
sys.path.insert(0, __import__("os").path.dirname(__file__))
from analyze_tape import load, START_A, END_A, hms, D, OUT
import collections
rows_out = []
for name, f in (("closing-cap higher-strikes (primary, winner 1.25-1.5T)", "tape_C.jsonl"), ("closing-cap 979 (winner 1.2-1.5T)", "tape_S_428957.jsonl"),
                ("closing-cap 119 (winner 600B+)", "tape_S_197776.jsonl"), ("closing-cap above (threshold ladder)", "tape_S_912410.jsonl")):
    R = load(f)
    win = [r for r in R if r["side"] == "BUY" and START_A <= r["ts"] <= END_A and r["val"] == 1.0]
    le = [r for r in win if r["p"] <= 0.97 + 1e-12]
    allbuy = [r for r in R if r["side"] == "BUY" and START_A <= r["ts"] <= END_A]
    ge = [r for r in allbuy if r["p"] >= 0.97 - 1e-12]; lo = [r for r in ge if r["val"] == 0.0]
    rows_out.append([name, len(win), round(sum(r["usd"] for r in win), 2), len(le), round(sum(r["usd"] for r in le), 2),
                     round(min([r["p"] for r in win] or [0]), 4), len(ge), round(sum(r["usd"] for r in ge), 2), len(lo), round(sum(r["usd"] for r in lo), 2)])
with open(f"{OUT}/t_sensitivity_other_cap_ladders.csv", "w", newline="") as fo:
    w = csv.writer(fo); w.writerow(["ladder", "winning_side_buys_in_window", "usd", "fills_le_0.97", "usd_le_0.97", "lowest_price_paid", "buys_ge_0.97", "usd_ge_0.97", "losing_buys_ge_0.97", "usd_losing_ge_0.97"])
    w.writerows(rows_out)
for r in rows_out: print(r)
