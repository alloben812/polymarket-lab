# R4-01 implementation notes

Written by the executing agent on 2026-12-01 (start 04:47:48 UTC by `date -u`), before any deciding number or table of
R4-01 was computed. protocol.md, round2/COMMON.md and round1/COMMON.md are not edited (sha256 in PROGRESS.md and in
results.md, at the start and at the end). Before writing this file I read the three rules, the yield map's NOTES_IMPL.md,
results.md (head), s4_build.py and the first 330 lines of s5_sim.py, and counted: 347 of the 1,399 candidate markets of the
yield map have a `createdAt` inside the window (181 created 26 Nov, 160 on 27 Nov, 6 on 28 Nov, 0 on 29 Nov); the 12
candidates gamma did not return have none. For these 347 I looked at the first day on which the minute tables hold a market-day
(many created on 26 Nov have their first table day on 27 Nov, because the reward configuration is "in force" only from its
start date). No rate filter, age bucket, reward, fill or net number had been computed.

## Data found (no request is needed; no host is touched)
- `createdAt`: `data/rewards_yield_map/gamma.json` (field `createdAt` of the gamma market record, saved by the yield map's
  `s2_gamma.py`). 1,387 of 1,399 candidates have it; used as given. Markets without it are dropped and counted.
- Minute tables: `data/rewards_yield_map/build/min_<day>.s<j>.parquet`, in-universe market-minutes (reward rate >= 20 USD a
  day by the yield map's snapshot rule and minimum quote <= 200 USD at the first valid minute of the market-day), columns as in
  `s4_build.py` (R, msz, v, bb, ba, valid_q, valid_s, minbid0/1, maxask0/1, qb/qa/in_*/sh_*/sh1_*/comp for placements 0,1,2,h).
  Market-day facts: `build/md_<day>.s<j>.parquet`. Mid grid: `build/mid_<day>.s<j>.npy` (plain best bid / ask midpoint).
- The fill tables of the yield map were not saved for the half placement over all markets (only the account's fills and
  market-day sums), so the fills are REBUILT by running the study's own state machine (`step`, `run_variant`,
  `mark_fills` copied unchanged from `s5_sim.py`) on the half-band columns of the minute tables, models P and O. Gate: the
  rebuild must give 5,565 fills for halfP and 8,674 for halfO and the net per market-day of `out/variants.csv`
  (halfP 26-29: see that file); the result is reported.
- The minute tables hold no adjusted midpoint and no size-thresholded best bid (only plain best prices `bb`, `ba`). Marks (b)
  and (c) need them, so they are REBUILT from the extracted books (`data/rewards_yield_map/ext`, carried states in
  `build/state/*.pkl`) with `s4_build.py`'s own replay code (30-second grid, receive-time clock, quality gate, tick), reduced
  to the output "per minute boundary: validity, best bid / best ask with displayed size >= the market's minimum size"
  (script `r2_replay.py`). This is said in results.md.

## Choices
1. Universe of this test = the markets of the minute tables (the yield map's universe: 1,383 markets). A young market that
   the yield map's universe lacks (no reward configuration >= 20 USD in force, or minimum quote > 200 USD at the first valid
   minute of a market-day) is not in the minute tables; I count how many candidate markets with createdAt in the window
   are not in the tables and report it. Markets that were created in the window but whose reward configuration was not in
   either snapshot (closed before 30 Nov 20:49 UTC, or rate < 20) cannot be seen at all: survivorship, reported as a limit.
2. Young set: `createdAt` in [2026-11-26 00:00, 2026-11-29 18:00) UTC AND the rate R of the market's first valid minute
   (first row of the minute tables with `valid_q` true for that market) >= 50 USD a day. N1 = their number. Event = gamma
   `event_id` (the yield map's `M[ci]["event"]`; condition id where gamma has none).
3. Age of a market-minute = minute (t_m, start of the minute) - `createdAt`. Buckets [0,2h), [2h,6h), [6h,24h), [1d,3d),
   [3d,inf); the lower bound belongs to the bucket. Rows with negative age (minute before `createdAt`) are in no bucket;
   they are counted, and the markets whose first valid minute lies before `createdAt` are counted ("createdAt later than the
   first recorded book").
4. Valid minute = row of the minute tables with `valid_q` true (the yield map's quality gate at the quote instant).
   Coverage (INCONCLUSIVE condition 2) = sum over the young set of valid minutes with age in [0, 6h) divided by
   360 x N1 (all minutes of age 0-6 h, whether or not the market-day is in the tables). Reported also split by "market-day
   not in the tables", "in the tables but invalid".
5. Quote = the yield map's half-band placement `h` (columns qbh/qah/in_both_h/sh_both_h), state machine and models P and O
   unchanged: one state machine per market over the whole record (26-29 Nov), quotes only on in-universe valid minutes;
   after a fill only the other side is quoted. Deciding = model P; O reported.
6. Formula reward of the minimal quote = the study's `inc` per minute: R/1440 x share at the t_m+30 s sample, share under the
   pessimistic bound C (columns sh_*_h), with the sides actually live in that minute. No 1-USD rule in the deciding number
   (the protocol says "formula reward"). Sensitivity: the one-maker bound C' (`incS`), and the 1-USD rule applied per
   market-day on the market-day's full-day raw sum (a market-day with raw < 1 USD pays 0).
7. Collateral of a quote in a minute = the study's `cap` of that minute = size x (YES bid price + NO bid price) of the live
   legs plus the cost of the unpaired inventory held (state[4]); for a complete two-sided quote this is price x minimum
   size, both sides. Collateral-hours = sum of cap / 60 over the quoted minutes (cap > 0).
8. NET6 = R6 + F6 where F6 = sum of pnl of all fills (model P) that occur in a minute of age [0, 6h) of a young-set market
   (fill time = the minute of the row; the half-minute flag is ignored for age), valued at mark (b). Fills carry size x
   (mark - price) for the side bought (YES bought: mark YES-terms; NO bought: (1 - mark) - price), as in the study.
9. Marks. (a) the study's own mark = settlement if gamma closed with outcomePrices exactly 0/1, else the end mark (last valid
   plain YES mid at or before 2026-11-30 05:00; else the fill's 120-minute mark; else 0), exactly `mark_fills` (`ps`).
   (b) the ADJUSTED midpoint 24 hours after the fill: (best YES bid with displayed size >= msz + best YES ask with displayed
   size >= msz) / 2 at the minute boundary j = fill minute + 1 + 1440 (the study's j = minute + 1 + X rule), the last valid
   one of the preceding 10 minutes if that minute is invalid; if j lies after the end of the record (2026-11-30 05:00 UTC,
   hours 00-04 of 30 Nov are the last recorded) the last valid adjusted midpoint at or before the record end; if still none,
   the last valid one after the fill; if none at all, the fill's price (zero result) and it is counted. Fills that used the
   shorter horizon (record ended earlier) are counted. msz = the market's minimum size of the mark's day (params of that
   day, else the nearest known day of that market). (c) exit price = best bid of the bought side with displayed size >=
   msz at j = fill minute + 1 + 120 (YES bought: best YES bid; NO bought: 1 - best YES ask), same invalid / lookback rule;
   missing -> counted and valued at exit price 0 (cannot exit; conservative).
   Midpoint of a book wider than two bands: adjusted-mid book width (ask - bid, adjusted) > 2 x v at the mark (v of the
   market-day, same fallback) - counted, net shown without such fills as sensitivity only.
10. Others' score for tables: `comp0` (the competitors' score at the t_m+30 s sample with our quote at the best bid, the column
    the yield map and RND1-03 used for "comp = 0"), on rows with `valid_s` true and `comp0` not NaN ("scored minutes");
    `comph` (with the half quote) reported next to it. Shares: = 0, and < 10 (the second includes the first).
11. Table 2 (Kaplan-Meier): young set; origin = `createdAt`; event = first scored minute with comp0 >= theta (10, 100);
    time = minute - createdAt (can be an upper bound where the table starts late, said); censoring at the market's last
    scored minute; KM with minute ties, median and quartiles = first time S <= 0.5 / 0.75 / 0.25, else "not reached".
12. Table 3: young set, by UTC date and UTC hour of `createdAt`, count and sum of R at the first valid minute.
13. Table 4 (account): budget 200 USD, no compounding. At every full hour h of 26 Nov 00:00 .. 29 Nov 23:00 UTC (decision
    time h): candidates = young-set markets with 0 <= age(h) < 6 h that have at least one quoted minute in [h-1h, h);
    ranking = reward (`inc`, model P standalone sim) / collateral-hours in [h-1h, h) of that market, descending; markets
    holding unpaired inventory in the account stay first (their cost stays locked, only the opposite side is quoted: "no
    re-entry on a filled side"); then the free budget is filled greedily in rank order with the collateral of the market's
    minimum quote at its first minute of the hour (cap of that row; skipped if it exceeds the budget left). The account holds
    a selected market for the hour, with its own state machine (fills only while held; the state, including inventory, is
    kept between hours while the market stays a candidate). A market aged 6 h leaves the candidates; its unpaired
    inventory stays and its cost stays locked until the end of the period. Reported per day and as a daily mean: reward (no
    1-USD rule; sensitivity with it), fills, net at marks (a), (b), (c). Same marks rules as 9 (fills are
    marked by the same functions).
14. Bootstrap: events of the young set resampled with replacement, 2,000 resamples, numpy `default_rng(20261201)`,
    statistic = sum over the resampled events of the event net (R6 + F6 at (b)); 5th percentile (numpy `percentile`,
    linear). Largest share = max over events of event net / sum of positive event nets (events with positive net only).
15. OLD = (reward + fills at mark (b)) summed over all in-universe market-minutes with age >= 3 d (createdAt known), all
    markets, divided by collateral-hours of those minutes; fills assigned to the age of their minute. Model P.
16. Verdict applied as written: INCONCLUSIVE conditions first (N1 < 30; coverage < 50%; createdAt missing for > 20% of the
    universe = markets of the minute tables without a `createdAt` in gamma / markets of the tables), then KILL (NET6 <= 0 or
    bootstrap 5th percentile <= 0 or largest single event share > 50% of positive net), then CANDIDATE (NET6 per
    collateral-hour >= 3 x OLD) else WEAK. If NET6 per collateral-hour or OLD is not positive the CANDIDATE test fails.
    All numbers are computed even when an INCONCLUSIVE condition fires (reported, not deciding).
17. Liveness (round 1 rule): the yield map's own `valid_q` gate (rebuilt best = feed best) defines valid minutes. A frozen-
    recording diagnostic: a young market's minutes of age 0-6 h in which the market has no print and no book change
    cannot be told apart here; I report the yield map's tape check result (no sampled market-day missed rows by count) as the
    only evidence and add the count of young markets whose `nprint` sum over age 0-6 h is zero.
18. Machine: one process; the replay is done market by market from carried states; large intermediates go to
    `data/round4_r01_new_market_hours/`. Replay priority if time runs short: young-set markets first (days from the creation
    day to 30 Nov), then the (market, day) pairs the other fills need, in the order of a random shuffle with seed 20261201.
    Fills whose marks (b) or (c) were not replayed are listed as "missing" and valued as in 9; OLD is then reported with the
    covered share. Stop computing at 06:12 UTC (85 minutes after the start).

## Addenda written after the freeze (NOTES_IMPL.frozen.md is unchanged)
- 05:10 UTC (after the first full run of `r3_analyze.py` had printed the deciding numbers): the replay of 26 November for markets created inside the record
  started from `ext/opening.parquet`, whose book as-of times are 2026-11-26 22:46 .. 2026-11-27 12:00 UTC and which was rewritten at 21:04:34 UTC on 30 Nov, after
  the yield map's day-26 build. For markets with `createdAt` at or after 2026-11-26 00:00 the replay of day 0 now starts from an empty book. Deciding numbers before and
  after are identical (`out/numbers_first_run.json` against `out/numbers.json`). Older markets keep the opening file; their day-26 marks (c) are exposed, see results.md.
- The formula "collateral" (choice 7) and the minute tables' `cap` are as written; Table 4's reserve for a market with unpaired inventory is half the two-leg collateral of the hour's first minute
  (the inventory cost itself counts as locked); this was fixed in the code before the account was first run.
- Choice 1 asked for a count of young candidates lost to the 200-USD test: 0 of 347 candidates created in the window are outside the minute tables (`out/checks2.json`).
- `r5_extra.py` sensitivities (markets with prints, without top events, NET6 from age 30 / 60 min on) were added after the deciding numbers were known; they are descriptive and decide nothing.
