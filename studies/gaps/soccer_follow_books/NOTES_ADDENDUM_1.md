# Implementation notes for addendum 1 (no definition of protocol.md or addendum_1.md is touched)

Written by the executing agent on 2026-11-30 (clock from `date -u`: started 21:38:16 UTC, hand check printed about 21:44 UTC, full run
21:41-22:0x UTC, see addendum_1_results.md for the end time). `addendum_1.md` sha256 at the start
b5c61a2a1856c622025a1296475fdcb4e9c961a9e96f60113a473718999ed3d2 (equal to the frozen value); the value at the end is in addendum_1_results.md.

## Code
`add1_compute.py` (one hour: Book replay, `buy`, `sell`, `canon` copied from `compute.py`; new: order walk, buyers, delays, sizes, S1 condition, S2 side),
`add1_driver.py` (hour loop, download, extract, compute), `add1_analyze.py` (tables, bootstrap, `out/addendum_orders.csv`), `add1_hand.py` (naive loops for the
hand check, output `out/add1_hand_check.txt`). Per-hour rows: `data/soccer_follow_books/add1/rows/<hour>.parquet` (+ .json with the replay check).

## Premise that was not true: the extracts are not on disk
The task text said the per-hour extracts of the main run (648 MB) are kept. They are not: `driver.py` deletes an hour's extract directory right after
`compute.py` (NOTES_IMPL.md point 19, "extracts deleted after compute"); only the per-hour event tables (`ev/`) are kept, and they hold no book. The later
order moments (up to t0 + 121 s) and the S1 mid at t0 + 600 s need the book, so the hours had to be downloaded again. Done by the archive rules: User-Agent
`research-probe/1.0`, one download in flight (the same `dl.lock` file as the main run's driver, so the two jobs never download at once), 429 -> pause
90 s (inside `fetch_hour.sh`), 403 final, no login, no key. Only hours with at least one D = 5 event of the main run are downloaded (73 of the 79 processed
hours; the other 6 have no event and nothing to compute). The previous hour is downloaded only when an alive test (60 s before an order moment) can reach into
it, the next hour only when an order or exit moment can reach into it; the extracts are deleted after compute except the three hours of the hand check
(`data/soccer_follow_books/add1/extract/`). No event was dropped for a missing hour unless the summary says so (hours failed: see results).

## Choices where the addendum leaves room
1. Hours and events. The 79 processed hours of the main results.md are the first 79 hours of `planned_hours.json` (the main driver went on to more hours
   after that file was written; those are not used). Events = the rows with D = 5 of the main run's event tables of those hours: 568 events, the same
   568 as `out/events.csv` (the main event finder, run once; not run again). Nothing known after t0 + 5 s is used to decide the existence or the direction of an event.
2. Order moment q = t0 + signal delay + matching delay (1 s for every market of the sample). The delay set {5, 15, 30, 60, 120} s is the signal delay; the main D = 5
   event decision is unchanged for all of them.
3. Order. Bought side = outcome 0 for an up move or for S2 when outcome 0 is paid, outcome 1 (through outcome 0's bids at 1 - price) otherwise. The walk starts at the best
   ask of the bought side at q (as replayed from the book) and takes levels with price at most best ask + 0.02 (inclusive, tolerance 1e-9); S2 also never above 0.97.
   Budget B USD of cost (shares x price), at most the shown size, entry fee rate x p x (1 - p) per share on top (not part of the budget), as in the main run.
   No other limit: the limit of the main rule (the extreme print of the jump) is not used. An order for which the bought side has no ask at or below the cap is
   "tried" and not filled.
4. Liveness and resolution at q as in the main run: at least one row of the market in [q - 60 s, q]; a `market_resolved` row received by q means no order. Both
   are tested for every signal delay separately (dropped events are counted per delay in the json files and in the summary).
5. Exit for B0 and S1: sell everything into the book at t0 + 600 s + matching delay (the exit moment does not depend on the signal delay), no price limit, fee on each level,
   unabsorbed shares held to the result; a market resolved by then is valued at its result with no exit fee (as V_exit10 of the main run). V_hold = official result
   (gamma outcomePrices) x shares. S2 is valued by V_hold only in the tables (the exit value is computed but not reported for S2).
6. S1 condition ("the move is real"): mid of the recorded best prices of outcome 0 at t0 + 600 s (receive clock; two-sided, spread at most 0.10, the same rule as V_mid10
   of the main run) is at least L + 0.10 for an up move, at most L - 0.10 for a down move; or the market resolved by t0 + 600 s in the direction of the move. When the recorded
   book is not two-sided or the spread is wider than 0.10 the mid is missing and the event is counted as NOT real (conservative for S1; the number of such events is in the
   summary). A market resolved before t0 + 600 s against the move is not real. The flag `real_move` is stored on every row (B0, S1 and S2 rows alike) so that the S1
   section can take gain and loss from B0 at the same delay and size.
7. S2: side = the side the official result pays, for every event, whatever the direction of the move; events without an official result are not traded (none expected).
8. Replay check: at every order moment of every delay the replayed best bid and best ask are compared with the last recorded `best_bid_ask` (as in the main run; result in
   the results file, gate 97%).
9. Statistics. Unit = match; bootstrap over all processed matches of the sample (family, or the two families pooled), matches without events count 0, 2,000 resamples,
   fixed seed, one set of resamples per (sample, family) used by every cell. Per week = total x (1218 / 79) / 13.506 weeks. The interval in the tables is for the weekly
   result; the per-dollar and per-event intervals are in `out/add1_summary.json`. In-sample matches (254, of which a few in the processed hours) are reported separately and
   have no role.
10. "Last event of a market before its resolution": the 79 hours are a random sample, so the later events of a market may lie in hours that were not processed. The first split
    is therefore "last event of the market among the events of the sample" against earlier ones, with that limitation; the second split uses what the recording shows:
    the market was officially resolved within 600 s after t0 (`exit_resolved`).
11. S1 section: share real = real events / events that reached an order moment (B0 orders sent); gain = result per USD filled of B0 on real moves (ratio of sums over filled
    orders); loss = minus that ratio on the other moves; break-even precision = loss / (gain + loss). Done for V_exit10 and for V_hold.

## Hand check of three events (all printed in `out/add1_hand_check.txt`)
Naive loops (`add1_hand.py`, no numpy search, no cache, own snapshot and price-change replay, own recorded-best-price lookup) on the extract of the hour, for B0, S1, S2,
delays 5, 30, 120 s, sizes 50, 500, 5,000: the prints of the market, the pre-window and its median L, the decision-window prints, the direction, the recorded mid at t0 + 600 s
and the S1 condition, the book at each order moment against the recorded best bid and ask, the levels walked (each fill: price, shares), cost, fee, the exit book sold into (proceeds,
fee, unabsorbed), value by exit and by hold, result by exit and by hold, compared with the row of `add1_compute.py`. Events:
- 2026-09-16T23 `lib-lqu-pal-2026-09-16-draw` (market 6433): down move 0.53 -> 0.31, buys outcome 1; real move; the ask moves 0.71 / 0.49 / 0.74 at delays 5 / 30 / 120 s,
  at 500 USD the walk takes three levels (0.71, 0.72, 0.73), at 5,000 USD it stops at 0.73 with 1,207.74 USD filled (the cap best ask + 0.02 binds).
- 2026-10-18T05 `kor-jeo-jej-2026-10-18-jeo` (market 13433): up move 0.47 -> 0.59 (the same event as in the main hand check: 26 shares for 15.34 USD at delay 5 s); the mid
  at t0 + 600 s is 0.495 so the move is NOT real, S1 does not trade; the official result pays outcome 0 so S2 wins.
- 2026-09-19T23 `bra-cre-san-2026-09-19` (market 7316): up move 0.20 -> 0.80 (decision-window prints at 0.51, 0.68, 0.77, 0.78, 0.80); at delay 5 s the best ask is 0.77, the
  50 USD order takes 16 shares at 0.77 and 45 at 0.79 (47.87 USD: only 61 shares are shown up to the cap 0.79); mid at t0 + 600 s 0.87, so real; official result pays outcome 0.
All compared lines: SAME (72 of 72 lines for the orders placed, 0 DIFFERENT; see the output for the counts per event).
