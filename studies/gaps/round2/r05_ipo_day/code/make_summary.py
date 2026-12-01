"""Writes out/deciding_numbers.csv and out/t_halves_clusters.csv from the json outputs of the other scripts. python3 -I make_summary.py"""
import json, csv, os
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "../../../../.."))
O = f"{ROOT}/studies/gaps/round2/r05_ipo_day/out/"
t = json.load(open(O + "tape_numbers.json")); b = json.load(open(O + "book_numbers.json")); bo = json.load(open(O + "book_numbers_O.json"))
rows = [
 ["A_usd_tape_le_0.97_window_a", round(t["A"]["usd"], 2)], ["A_fills", t["A"]["n"]],
 ["B_usd_tape_le_0.50_window_b", round(t["B"]["usd"], 2)], ["B_fills", t["B"]["n"]],
 ["D_usd_A_plus_B", round(t["D_usd"], 2)], ["D_usd_book_supported", round(bo["B_usd_book_supported"], 2)], ["D_usd_live_only", round(bo["B_usd_live"], 2)],
 ["loser_share_usd_pooled", round(t["loser_share_usd"], 6)], ["loser_share_count_pooled", round(t["loser_share_count"], 6)],
 ["loser_usd_lose_pooled", round(t["loser_pooled"]["usd_lose"], 2)], ["loser_usd_all_ge_0.97_pooled", round(t["loser_pooled"]["usd_all"], 2)],
 ["loser_share_usd_part_a", round(t["loser_a"]["usd_lose"] / t["loser_a"]["usd_all"], 6)],
 ["loser_share_usd_part_b", round(t["loser_b"]["usd_lose"] / t["loser_b"]["usd_all"], 6)],
 ["loser_share_count_part_b", round(t["loser_b"]["n_lose"] / t["loser_b"]["n_all"], 6)],
 ["B_gross_profit_if_held_to_resolution_usd", round(t["B"]["gross_profit"], 2)], ["B_fees_usd", round(t["B"]["fees"], 2)], ["B_net_profit_usd", round(t["B"]["net_profit"], 2)],
 ["archive_yes_ask_stock_le_0.97_at_21_00_30_usd", b["stock_at_21_00_30"]["usd_le_cap"]], ["archive_seconds_with_yes_ask_le_0.97_in_window_a", b["seconds_with_ask_le_cap_displayed"]],
 ["archive_recorded_best_ask_rows_le_0.97_window_a", b["recorded_best_ask_rows_in_window"]["rows_with_best_ask_le_0.97"]],
 ["archive_recorded_best_ask_rows_window_a", b["recorded_best_ask_rows_in_window"]["rows"]], ["archive_min_recorded_best_ask_window_a", b["recorded_best_ask_rows_in_window"]["min_best_ask"]],
]
with open(O + "deciding_numbers.csv", "w", newline="") as f:
    w = csv.writer(f); w.writerow(["number", "value"]); w.writerows(rows)
with open(O + "t_halves.csv", "w", newline="") as f:
    w = csv.writer(f); w.writerow(["half", "A_usd", "B_usd", "D_usd", "pooled_loser_share_usd", "loser_denominator_usd"])
    for k in ("first", "second"):
        h = t["halves"][k]; w.writerow([k, round(h["A"], 2), round(h["B"], 2), round(h["D"], 2), round(h["loser_share_usd"], 6), round(h["loser_den_usd"], 2)])
with open(O + "t_clusters.csv", "w", newline="") as f:
    w = csv.writer(f); w.writerow(["measure", "orders", "total_usd", "top1_share", "top3_share", "top10_share"])
    for k in ("A", "B", "D"):
        c = t["clusters"][k]; w.writerow([k, c["orders"], round(c["total"], 2), round(c["top1"], 4), round(c["top3"], 4), round(c["top10"], 4)])
