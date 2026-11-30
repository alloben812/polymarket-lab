# Implementation notes for addendum 2 (no definition of protocol.md, addendum_1.md or addendum_2.md is touched)

Written by the executing agent on 2026-11-30 (clock from `date -u`: started 22:14:34 UTC; downloads 22:16:53-22:30:48 UTC; compute 22:30:58-22:33:40 UTC;
the hand check, the tables and the text follow, see addendum_2_results.md for the end time). `addendum_2.md` sha256 at the start
e1bdc0a30fee1a37ae8503a71368cf42e47b5f1ce82a503000d80d1ce6d75332 (equal to the frozen value); the value at the end is in addendum_2_results.md.

## Code
`add2_fetch.py` (hour loop: download + extract, extracts KEPT), `add2_driver.py` (compute per hour), `add2_compute.py` (one hour: book replay copied from add1_compute.py / compute.py,
tq, order walks for E0 / E1 / E2), `add2_analyze.py` (tables, bootstrap, `out/addendum2_orders.csv`, `out/addendum2_events.csv`), `add2_hand.py` (naive loops for the hand
check, output `out/add2_hand_check.txt`), `add2_report.py` (assembles `addendum_2_results.md`). Per-hour rows: `data/soccer_follow_books/add2/rows/<hour>.{noprev,prev}.{orders,events}.parquet`
(+ .json with the replay check); extracts: `data/soccer_follow_books/add2/extract/<hour>/`. Python that reads the downloaded files runs as `python3 -I`; scripts live in the study directory;
every hour has its own directory under data/; raw archive files are deleted right after extraction (extract.py output only is kept).

## Premises and downloads
The extracts of addendum 1 were deleted (as the task said), so the 73 hours with at least one D = 5 event among the first 79 hours of `planned_hours.json` were downloaded again by the
archive rules: User-Agent `research-probe/1.0` (set in `fetch_hour.sh`), one download in flight machine-wide (the same `dl.lock` as the main run and the other agents, fcntl lock around
each hour's download), 429 -> pause 90 s (inside `fetch_hour.sh`), 403 final, three attempts per file, no login, no key, no order. Two worker processes (one downloads while the other extracts).
Hour needs: current hour always (full extract with the opening state); the previous hour (full extract) only when an event of the hour has `t0 - 120 s - 60 s - matching delay < hour start`
(the alive test of the 120 s lead reaches into it; the order moment, the book and tq window may too): 13 hours; the next hour (rows up to hour end + 800 s) only when an exit moment
(t0 + 600 s + matching delay) is past the hour end: 42 hours. No hour failed, so no event was dropped.
For events that need the previous hour the replay base is the previous hour (its opening state, then its rows, the hour's rows, the next-hour rows); for the others the hour itself,
as in addendum 1 (`filter prev` / `filter noprev` of `add2_compute.py`; 568 events in total, none computed twice).

## Choices where the addendum leaves room
1. Events, t0, direction: the 568 D = 5 rows of addendum 1's event tables (`add1/events/`, the main event finder is not run again); direction = sign of the most extreme deviation within [t0, t0 + 5 s], as the main protocol.
2. Clock: receive time (timestamp + recv_lag_ms) everywhere, integer milliseconds. Lead X in {120, 60, 30, 10, 3, 1, 0.001} s means the order is MATCHED at q = t0 - X (0.001 s = 1 ms; the book is the replayed book with every row received at or before q);
   it was SENT one matching delay earlier (q - delay; delay = gamma `secondsDelay`, 1 s for every market of the sample). Both moments are in the orders csv.
3. Liveness: at least one row of the market received in [q - 60 s, q] (as in the main protocol); a `market_resolved` row received by q means no order. Counted per lead; none occurred.
4. Orders: fill-and-kill for B in {50, 500, 5000} USD of cost, walking the asks of the bought side from the best ask at q up to best ask + cap, cap in {0.02, 0.10} (inclusive, tolerance 1e-9); E2 also never above 0.97;
   fee rate x p x (1 - p) per share on top of the budget, as in the main run and addendum 1. No order limit other than the cap. An order that finds no ask within the cap is "tried" and not filled.
   Bought side: E0 and E1 the side of the move (outcome 0 for up, outcome 1 through outcome 0's bids at 1 - price for down); E2 the side the official result pays (gamma result0).
5. E1 "knows that it stands": the `real_move` flag of addendum 1 (S1): mid of the recorded best prices at t0 + 600 s, two-sided with spread at most 0.10, is at least L + 0.10 (up) / at most L - 0.10 (down), or the market resolved in that direction by then;
   missing mid = not real (59 events). E1 trades only real moves.
6. Values: exit = sell everything into the replayed book at t0 + 600 s + matching delay (the same moment for every lead), no price limit, fee on each level, unabsorbed shares held to the result; hold = official result x shares. E2 is reported by hold only
   (its exit value is in the parquet rows).
7. tq (the market's own first reaction): the best ask of the bought side of the move (outcome 0 asks for up, 1 - outcome 0 bids for down) replayed at t0 - 120 s and at every receive time in (t0 - 120 s, t0 - 1 ms] of a price change on the stored asset's side that moves
   that ask, and of a book snapshot. State "until t0" = the book as received up to t0 - 1 ms (before the first print: the print itself takes asks away and would make every event look as if the ask moved at t0). The condition at a moment is "ask >= ask(t0 - 120 s) + 0.02
   (tolerance 1e-9) or ask side empty"; tq = start of the longest run of moments ending at t0 - 1 ms that satisfy it; if the last state does not satisfy it, tq = t0 (t0 - tq = 0). If the ask side is empty already at t0 - 120 s the value there is undefined and only
   emptiness satisfies the condition (one event: the ask side of an 0.88 market was empty during the whole window, tq = t0 - 120 s; 7 more events end with an empty ask side before t0). Distribution by family and by phase (minutes since the scheduled start, as addendum 1:
   < 45, 45-75, 75+) in the tables, out-of-sample and in-sample separately.
8. Statistics: unit = match, bootstrap over all processed matches of the sample (family, or the two pooled), matches without events count 0, 2,000 resamples, fixed seed 20261130, one set of resamples per (sample, family) used by every cell; per week = total x (1218 / processed hours) / 13.506 weeks
   (79 processed hours, scale 15.418, as addendum 1). "Result without the five best matches" = total (and per-dollar ratio) after removing the five matches with the highest result in that cell.
9. Precision for E0: share real = real events / events with an order sent; gain = result per USD filled of E0 on real moves (ratio of sums over filled orders); loss = minus that ratio on the other moves; break-even precision = loss / (gain + loss), per lead, size, cap, by exit and by hold.
10. The table "how much of the prize is left": before-part from this run (E0, cap +0.02), after-part from `out/addendum_orders.csv` of addendum 1 (buyer B0, delay 5 / 15 / 30 / 60 / 120 s, cap +0.02), restricted to the 568 events of this run (matched by match slug + t0). The after-part is not recomputed.

## Hand check (all printed in `out/add2_hand_check.txt`)
Naive loops (`add2_hand.py`: prefiltered rows of the asset, own snapshot + price-change replay, own recorded-quote lookup, tq by scanning every receive time (both sides, all rows) of the asset in the window, own fill walk, own exit sale) on the kept extracts, E0 / E1 / E2, all 7 leads, both caps, all 3 sizes, compared
with the rows of `add2_compute.py` (filled, shares, result by exit, result by hold) and with the tq of the events table:
- 2026-09-19T23 `bra-cre-san-2026-09-19` (market 7316): up move 0.20 -> 0.80; the ask of the bought side rises from 0.20 (t0 - 120 s) through 0.50-0.56 (5 s before) to 0.68 (29 ms), 0.77 (17 ms), 0.78 (9 ms); tq = t0 - 8.692 s: the quotes moved before the first print.
- 2026-09-19T23 `arg-riv-cah` (market 7294): up move, ask 0.34 until 755 ms before, 0.48 at 64 ms: tq = t0 - 64 ms (the reaction comes almost with the print).
- 2026-09-19T23 `mls-ner-orl` (market 7268): down move 0.25 -> lower, buys outcome 1; the ask of the bought side 0.77 -> 0.89; tq = t0 - 7.568 s; the exit moment lies in the next hour (next-hour rows used).
- 2026-08-29T16 `bel1-kor-rch` (market 1285): no early reaction, tq = t0 (ask 0.59 at t0 - 120 s, 0.58 just before t0).
- 2026-10-09T20 `` (market 9987): t0 15.7 s after the hour start, the replay base is the previous hour (full extract); tq = t0 - 80.574 s (ask 0.79 -> 0.96).
All compared lines: SAME (630 of 630 order lines, 5 of 5 tq values, 0 DIFFERENT). An earlier try of the hand check on 7268 had printed DIFFERENT because the hand script did not load the next hour for the exit book; fixed in the hand script (the compute was right), and the check was run again from scratch for all five events.
The hand check recomputes the replay, the walks, the exit and tq independently of the numpy code; it shares with it the definitions (rules above) and the extracts.
