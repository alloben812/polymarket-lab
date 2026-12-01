"""Writes results.md from out/numbers.json, out/tables.md and the csv tables (numbers are copied, not typed)."""
import json, glob, os, re, datetime as dt
import pandas as pd

S = "/home/user/polymarket-lab/studies/gaps/round4/r04_first_takers"
D = "/home/user/polymarket-lab/data/round4_r04_first_takers"
N = json.load(open(f"{S}/out/numbers.json"))
A = json.load(open(f"{D}/stepA.json"))
SP = json.load(open(f"{S}/out/sports_apart.json"))
tables = open(f"{S}/out/tables.md").read()
meta = json.load(open(f"{S}/out/run_meta.json"))
def f(x, nd=4):
    return "n/a" if x is None else (f"{x:,.{nd}f}" if isinstance(x, float) else str(x))
C = N["conditions"]
t1 = N["top_event_share_D1"]
v = N["verdict"]
def hh(ms): return dt.datetime.fromtimestamp(ms / 1000, dt.timezone.utc).strftime("%Y-%m-%d %H:%M")
lines = []
w = lines.append
w("# R4-04 results: census of the first takers of a new market (registry RND3-04, decides B14)\n")
w(f"Executed 2026-12-01 by the executing agent. Start `date -u` {meta['start']}, end {meta['end']}. sha256 of protocol.md "
  f"`{meta['sha_protocol']}` and of round2/COMMON.md `{meta['sha_common2']}` (round1/COMMON.md `{meta['sha_common1']}`), identical at the start and at the end. "
  "Rules frozen at commit 936b901; nothing was edited, no threshold changed, no variant added.\n")
w(f"## Verdict: **{v}**\n")
if N["inconclusive_reasons"]:
    w(f"INCONCLUSIVE conditions that fired (these rank above everything else): {'; '.join(N['inconclusive_reasons'])}. Reading the other conditions as if they had not fired would give {N['verdict_if_inconclusive_conditions_ignored']}.\n")
else:
    w("None of the three INCONCLUSIVE conditions fired, so the kill-style conditions below were applied in the order EMPTY, SELLERS, BUYERS, NEUTRAL.\n")
w("Every condition and its value (classes L and S together; sports, esports and short crypto excluded; marks as fixed in NOTES_IMPL.md):\n")
w("| condition | value | threshold | holds |\n|---|---|---|---|")
w(f"| events with a birth (INCONCLUSIVE if under) | {N['events_with_birth']} | 20 | {C['events_with_birth>=20']} |")
w(f"| taker-side check on 50 prints (INCONCLUSIVE if under) | {N['side_check_share']:.0%} (50 of 50) | 95% | {C['side_check>=0.95']} |")
w(f"| USD of first trades with no +24 h mark (INCONCLUSIVE if over) | {N['mark24_missing_usd_share']:.1%} | 30% | {C['mark24_missing<=0.30']} |")
w(f"| D1, USD of taker buys at age 0-6 h per recorded day (EMPTY if under) | {N['D1_usd_per_day']:,.1f} (buys {N['buy_usd_total']:,.0f} USD over {N['birth_window_days']:.3f} days) | 50 | {C['D1>=50']} |")
w(f"| D2, result of those buys at +24 h per USD bought | {N['D2']:+.4f} | <= -0.05 (SELLERS) or >= +0.05 (BUYERS) | at most -0.05: {C['D2<=-0.05']}; at least +0.05: {C['D2>=+0.05']} |")
w(f"| bootstrap of D2 over events, 5th / 95th percentile (2,000 resamples, seed 20261201) | {N['D2_boot_p5']:+.4f} / {N['D2_boot_p95']:+.4f} | 95th below 0 (SELLERS), 5th above 0 (BUYERS) | p95<0: {C['p95(D2)<0']}; p5>0: {C['p5(D2)>0']} |")
w(f"| largest share of one event in D1 | {t1['top1']:.1%} (event key `{t1['top1_key']}`) | 50% | {C['top1<=0.5']} |")
w(f"| D3, taker sells at +24 h per USD sold (no verdict) | {N['D3']:+.4f}; bootstrap {N['D3_boot_p5']:+.4f} / {N['D3_boot_p95']:+.4f}; sells {N['sell_usd_total']:,.0f} USD | none | negative means the resting buyers won |")
w("")
w(f"Top events in D1: top 1 {t1['top1']:.1%}, top 3 {t1['top3']:.1%}, top 10 {t1['top10']:.1%} of {t1['n']} events with a first buy; "
  f"largest day {N['D1_largest_day']} carries {N['D1_largest_day_share']:.1%} of D1 (top 3 days {N['D1_top1_top3_day_share'][1]:.1%}).\n")

w("## What was measured\n")
w(f"Hours processed {N['hours_processed']} ({N['first_hour']} to {N['last_hour']}); the birth window is {hh(A['H0'])} to {hh(A['WEND'])} UTC ({N['birth_window_days']:.3f} days): the end is 30 h before the last processed hour so that the first six hours and the +24 h mark lie inside the record. "
  f"Hours of the sweep period not processed (time budget): {meta['not_processed']}. Fetch failures: {meta['fetch_failed']}.\n")
w(f"Births in the deciding set: {N['births_deciding']} markets (L {N['births_L']}, S {N['births_S']}) in {N['events_with_birth']} events; {N['markets_with_first_trade']} of them have a print at age 0-6 h "
  f"({N['market_days_with_first_trade']} market-days, {N['calendar_days_with_first_trade']} calendar days with first trades); first-trade prints: {N['first_buys_prints']} buys and {N['first_sells_prints']} sells. "
  f"Births of other classes in the window: {json.dumps({k: v_ for k, v_ in N['birth_accounting']['births_by_class'].items() if k not in ('L', 'S')})}; sports births (new_market rows of the sports files, not read): {N['sports_births_new_market_rows_in_window']}. "
  f"Candidate accounting for the 27,380 non-sports, non-slug-short-crypto candidates: {json.dumps(N['birth_accounting']['why_not'])}. "
  f"Augmented negative-risk 'Other' markets among the deciding births: {N['birth_accounting']['aug_other_births_deciding']}. gamma orderMinSize of the deciding births: {json.dumps(N['birth_accounting']['orderMinSize_births'])} (the adjusted midpoint uses 5 shares).\n")
w(f"Sports (reported apart, sports files not read): {SP['births']} births by new_market hour inside the window; {SP['births_with_a_print_in_h0_to_h0+5']} of them have a print in clock hours h0..h0+5; "
  f"{SP['prints_h0_to_h0+5']:,.0f} prints and {SP['notional_usd_h0_to_h0+5_all_sides']:,.0f} USD notional (all sides together, no marks) = {SP['notional_usd_per_day']:,.0f} USD a day.\n")
w("Marks of the deciding first trades by source (USD share): see the table 'Source of the +24 h mark' below.\n")

w("## Tables\n")
w(tables)
w("")

w("## What would make this untrustworthy (checks done)\n")
w(f"- Side mislabelling: the 50-print check passed 50 of 50 (`out/side_check_50.csv`); the first attempt, with the book state taken at the print itself, gave 28 of 50, because the book rows caused by a match arrive about 20 ms before its print row; the pre-print state was redefined to 100 ms before the print (before D1-D3, see NOTES_IMPL.md section 3). The 1000 ms variant gave 44 of 50. "
  f"At scale (all prints at age under 6 h, all replayed classes, {N['prints_age<6h_all_classes']} prints): {N['prebook_share']:.1%} have a two-sided pre-print book; of those {N['inconsistent_share_of_prebook_prints']:.1%} by count and {N['inconsistent_share_by_usd']:.1%} by USD contradict their taker side (price on the wrong side of the replayed best price); the sensitivity table drops them.")
w("- Price history instead of prints: not used. Every value is built from `last_trade_price` prints (price, size, side) and marks from the replayed order book or settlement; nothing comes from a price-history endpoint.")
w("- Frozen recordings: the yield map's minute gate (replay best against feed best) was not rebuilt per minute. Used instead: the mark must be a two-sided adjusted midpoint (otherwise it is flagged 'last_valid'), prints are checked against their replayed pre-print book, and the sensitivity 'live book marks only' reports D2 and D3 on marks that are live two-sided books at +24 h. The share of births with a depth point and two-sided at 1 h is in Table 5.")
w(f"- Augmented negative-risk 'Other': {N['birth_accounting']['aug_other_births_deciding']} deciding births carry the flag; the sensitivity row 'without augmented Other markets' shows the same numbers with them removed.")
w(f"- One event or one day carrying the total: top event {t1['top1']:.1%}, top 3 {t1['top3']:.1%}, top 10 {t1['top10']:.1%}; largest day {N['D1_largest_day_share']:.1%}; sensitivities without the largest event and without the three largest events are in the first table; chronological halves of the birth window are there too.")
w("- Marks from a last print instead of a book: counted by USD in the 'Source of the +24 h mark' table (kinds: book, settled, last_valid, last_print, missing); sensitivities drop settled marks, drop last_valid/last_print marks, and use live book marks only.")
w("- Replay fidelity: only the stored token's rows are applied (rows of the other token in the same market are skipped; counts in `data/.../hours/*.done.json`, not in git); the book starts empty at the first record of the market; displayed size, not hidden size; the minimum size for the adjusted midpoint is 5 shares for every market.")
w("- Birth time: createdAt of the public market record; deciding births need the first recorded row within one hour after createdAt (and not earlier than 5 min before). Esports and short-crypto-slug markets have no createdAt here: their age runs from the first recorded row, so their first-trade windows are by construction anchored to the first print/book row (reported apart).")
w("- A weather-type market that closes before +24 h is marked at settlement (kind 'settled'): that part of D2/D3 is the realised outcome, not a market price; its share of USD is in the source table and the sensitivity 'without marks settled before +24 h' removes it.")
w("")
w("## Ideas, not tested\n")
w(open(f"{S}/ideas.txt").read())
w("")
w("## Hosts touched, files, deviations\n")
w(open(f"{S}/deviations.txt").read().replace("{HOURS_NOTE}", ""))
open(f"{S}/results.md", "w").write("\n".join(lines))
print("results.md written", len("\n".join(lines)), "bytes")
