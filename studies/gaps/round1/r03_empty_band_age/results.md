# RND1-03. Does the empty reward band last? Results

Executed 2026-11-30, 23:02-23:17 UTC (`date -u`), rules frozen in `../COMMON.md` and `protocol.md` (sha256 below). Implementation decisions:
`NOTES_IMPL.md` (written before any deciding number). Tables: `out/*.csv`, all numbers: `out/numbers.json`, `out/checks.json`, `out/gate.json`.
Scripts: `r0_params30.py`, `r1_prep.py`, `r2_build30.py`, `r3_tables.py`, `r4_checks.py`.

## Verdict

**KILL** (decision A). Condition (1) fired; conditions (2) and (3) did not. B: **OPEN**. C: **mixed** (unweighted and rate-weighted).

| Kill condition (registry claim "fresh pools are the empty ones") | Value | Fired |
|---|---|---|
| (1) T2: median time until others' score first reaches 10, with at least 30 configurations | **0.0 h** (under 1 h) over **1,220** configurations (1,214 events); S(1 h) = 0.287, i.e. 71.3% reach 10 within the first hour of their start date, 66.2% are already at 10 or more at their first valid minute; for the threshold 100: median 0.0 h, S(1 h) = 0.359 | **YES** |
| (2) empty-minute share at age under 24 h is less than twice the share at age over 24 h (clock = configuration start, minute-weighted, pooled 26-29 Nov) | 14.33% against 6.71%, ratio **2.135** (young 235,234 of 1,641,980 valid minutes, old 321,145 of 4,786,662); rate-weighted 7.91% against 2.84%, ratio 2.78 | no (but fragile, see below) |
| (3) at least 90% of empty minutes are in markets with no print that day | **22.76%** of 556,379 empty minutes (rate-weighted 23.10%) | no |

With the liveness filter (NOTES_IMPL 14) every number above is the same to the second decimal (ratio 2.135, no-print share 22.76%, T2 median 0.0 h over 1,220
configurations); the verdict is the same. The verdict also does not change under `comph` (ratio 2.249, no-print share 23.41%, T2 median 0.0 h) or the half-band
"placeable" reading (`placeable_h`: ratio 2.134, 23.51%, median 0.0 h). One sensitivity moves condition (2): the k = 0 "placeable" reading (ratio 1.31, which
would fire (2)); condition (1) fires there too (median 0.0 h over 1,182 configurations). Details in "What would make this untrustworthy".

**B. Holiday effect: OPEN.** Only hours 00-04 of 30 November exist on disk (5 hours, under the 6 hours the protocol requires), so the protocol says OPEN. The numbers
alone (like universe of 325 markets, same hours 00:00-04:59 on every day): empty-minute share on 30 Nov 0.966% against 2.208% average of 27-29 Nov (relative
-56.2%); pool share of the minimal quote 1.761% against 3.502% (-49.7%). Read on the numbers only, the CONFIRMED test (empty share below 5% or pool share below 3%)
is met and the REJECTED test (both within 10%) is not; but the thresholds do not discriminate (the 27-29 empty share is also below 5%), and the decline is a
continuation of 26 Nov 9.3% -> 27 Nov 3.7% -> 28 Nov 1.2% -> 29 Nov 1.7% -> 30 Nov 1.0%. No rescaling of R01's figures is derived from 5 hours.

**C. Persistence label: mixed.** Of 268 market-days empty on day d (d = 26, 27, 28) and in the universe on d + 1, 116 are empty on d + 1: **43.3%** unweighted,
**36.8%** weighted by rate. Both between 30% and 60%.

## Reproduction gate (done first)

From `studies/gaps/rewards_yield_map/out/universe_market_days.csv`, reporting period 28-29 November, 2,539 market-days: the sum of `net__halfP` over market-days whose
median competitors' score is 0 (185 market-days) is **1,271.33 USD of 1,978.59 USD**. The audit figure is reproduced. Column used: `comp0`; the same market-day medians
recomputed from the minute tables equal `comp_med` of the csv for all 4,637 market-days (largest difference 9.1e-13). The `comph` column does not reproduce it (1,082.59 USD
over 179 market-days), which is why `comp0` is used (deviation 1 below).

## Sample

Days 26-29 November, 24 hours each (qc files). Universe market-days 4,637 (762 / 1,336 / 1,307 / 1,232), 1,383 markets, 448 events (gamma event). Valid minutes
(valid sample and comp0 present): 1,081,976 / 1,838,447 / 1,820,414 / 1,687,805 of 1,097,280 / 1,923,840 / 1,882,080 / 1,774,080 minute rows. Classes of market-days
(median of comp0): 364 empty, 210 near-empty, 4,063 contested; none without a class. T2: 1,222 configurations start inside the record (26-29 Nov), 1,220 observed on
their start date and used. 30 November: hours 00-04 only, 634 market-days in the universe (the 1,399 candidate markets), 186,844 valid minutes of 190,200 rows (minute index
under 300; later minutes carry the book forward without data and are dropped). Like universe: 325 markets (26-30 Nov), 730 (26-29 Nov).

Hours not processed: 30 November 05-23 (not extracted; nothing downloaded). Not in any table: 12 candidate markets that gamma does not return are left out of the second
clock only (8 market-days a day).

## T1. Empty and near-empty share by age class (`out/T1_age_shares_base.csv`, `_live.csv`)

Valid minutes, minute-weighted, pooled over 26-29 November. Both clocks; by-day and rate-weighted versions are in the csv.

Clock 1, minute minus `start_date` (00:00 UTC of the date):

| Age | Valid minutes | Empty share | Near-empty share | Empty share, rate-weighted | Near-empty, rate-weighted |
|---|---|---|---|---|---|
| 0-6 h | 368,696 | 12.37% | 3.74% | 7.57% | 2.32% |
| 6-24 h | 1,273,284 | 14.89% | 4.01% | 8.01% | 2.08% |
| 1-3 d | 3,123,699 | 9.08% | 3.93% | 4.02% | 1.93% |
| over 3 d | 1,662,963 | 2.25% | 0.27% | 0.95% | 0.15% |

Clock 2, minute minus gamma `createdAt`:

| Age | Valid minutes | Empty share | Near-empty share | Empty share, rate-weighted | Near-empty, rate-weighted |
|---|---|---|---|---|---|
| 0-6 h | 94,383 | 52.36% | 2.81% | 31.66% | 2.90% |
| 6-24 h | 352,226 | 26.69% | 5.30% | 14.70% | 2.32% |
| 1-3 d | 1,346,514 | 11.76% | 6.76% | 6.36% | 3.65% |
| over 3 d | 4,589,436 | 5.55% | 1.73% | 2.22% | 0.84% |

Clock 2 under 24 h (446,609 valid minutes): empty share 32.12%; over 24 h (5,935,950): 6.96%; ratio 4.6. Clock 1 pooled by day, empty share, minute-weighted
(0-6 h / 6-24 h / 1-3 d / over 3 d): 26 Nov 6.3 / 3.7 / 14.9 / 3.7%; 27 Nov 18.6 / 25.5 / 1.7 / 3.8%; 28 Nov 23.4 / 18.0 / 9.2 / 4.6%; 29 Nov 12.0 / 12.4 / 17.5 / 1.0%;
30 Nov (hours 00-04): 8.5 / no minutes / 10.1 / 7.3%. The age effect is not monotone within a day-by-day view and the young class is dominated by 26 and 27 Nov (1.55 M of
1.64 M young valid minutes).

Decision (2) by split (young under 24 h, minute-weighted; `out/numbers.json`, `base.A2_A3`):

| Sample | Young share | Old share | Ratio | Young markets / events |
|---|---|---|---|---|
| pooled 26-29 | 14.33% | 6.71% | 2.135 | 1,177 / 370 |
| first half 26-27 | 14.29% | 3.65% | 3.91 | 1,138 / 358 |
| second half 28-29 | 14.99% | 7.94% | 1.89 | 76 / 46 |
| 26 Nov | 4.31% | 8.72% | 0.49 | 543 / 76 |
| 27 Nov | 24.08% | 2.14% | 11.27 | 601 / 299 |
| 28 Nov | 19.26% | 8.48% | 2.27 | 31 / 18 |
| 29 Nov | 12.31% | 7.35% | 1.67 | 45 / 31 |

## T2. Configurations that start inside the record (`out/T2_km_base.csv`)

Kaplan-Meier over configurations (market, start date 26-29 Nov) observed on their start date; time from 00:00 UTC of the start date to the first valid minute with others'
score at or above the threshold; censored at the last valid minute of the configuration's in-force market-days.

| Subset | Threshold | Configurations | Events | Median (h) | S(1 h) | S(6 h) | S(24 h) |
|---|---|---|---|---|---|---|---|
| all (decides) | 10 | 1,220 | 1,214 | 0.0 | 0.287 | 0.176 | 0.045 |
| all | 100 | 1,220 | 1,192 | 0.0 | 0.359 | 0.239 | 0.091 |
| not a re-configuration (market not in the 27 Nov snapshot with an older start) | 10 | 1,144 | 1,139 | 0.0 | 0.300 | 0.183 | 0.047 |
| not a re-configuration | 100 | 1,144 | 1,119 | 0.0 | 0.372 | 0.246 | 0.092 |
| start 26 Nov | 10 | 543 | 543 | 0.0 | 0.214 | 0.041 | 0.033 |
| start 27-29 Nov | 10 | 677 | 671 | 0.0 | 0.346 | 0.285 | 0.055 |
| start 27-29 Nov | 100 | 677 | 650 | 0.47 | 0.471 | 0.396 | 0.137 |
| first half (starts 26-27) | 10 | 1,144 | 1,141 | 0.0 | 0.289 | 0.172 | 0.041 |
| second half (starts 28-29) | 10 | 76 | 73 | 0.0 | 0.250 | 0.237 | 0.105 |

Share contested at the first valid minute (threshold 10 / 100): all 66.2% / 56.1%; by start date 26 / 27 / 28 / 29 Nov: 78.5 / 54.7 / 64.5 / 73.3% (threshold 10).
Median offset of the first valid minute from 00:00: 0 minutes (78.2% of configurations have a valid minute within 5 minutes of 00:00).
Post hoc, not deciding: of the 412 configurations not contested at their first valid minute, the median time from that minute to a score of 10 is 1.43 h (406 events);
to 100, 3.10 h among 535 configurations (507 events).

## T3. Persistence (`out/T3_persistence_base.csv`, `T3_transition_base.csv`)

Market-days empty on d and in the universe (class available) on d + k; share still empty on d + k; each k has its own base.

| k | Base (market-days) | Still empty | Unweighted | Weighted by rate of day d |
|---|---|---|---|---|
| 1 (d = 26, 27, 28) | 268 | 116 | 43.3% | 36.8% |
| 2 (d = 26, 27) | 162 | 42 | 25.9% | 21.0% |
| 3 (d = 26) | 26 | 4 | 15.4% | 4.5% |

k = 1 by day of origin: 26 Nov 27.3% (9 of 33), 27 Nov 47.1% (65 of 138), 28 Nov 43.3% (42 of 97); rate-weighted 10.5 / 47.5 / 37.9%.
Halves of the label: d = 26-27: 43.3% (74 of 171); d = 28: 43.3% (42 of 97).

Transition d to d + 1, pooled, row shares (unweighted; rate-weighted in brackets):

| From | to empty | to near-empty | to contested | Market-days |
|---|---|---|---|---|
| empty | 43.3% (36.8%) | 16.4% (15.1%) | 40.3% (48.1%) | 268 |
| near-empty | 28.6% (27.3%) | 20.0% (21.8%) | 51.4% (50.9%) | 105 |
| contested | 1.3% (0.6%) | 2.5% (1.1%) | 96.1% (98.3%) | 2,881 |

## T4. Empty minutes with and without prints (`out/T4_print_base.csv`, `T4_account_net_base.csv`)

Pooled 26-29 Nov, empty valid minutes: no print that day 126,646 (22.76%), print day 429,733 (77.24%); share of reward rate (sum of rate over the minutes) 23.10% against
76.90%. By day, minutes in no-print market-days: 26 Nov 60.6%, 27 Nov 19.0%, 28 Nov 16.2%, 29 Nov 19.0% (30 Nov hours 00-04: 53.5%, partial). Markets with empty minutes
and no print that day: 171 (668 with prints). The print flag equals the flag from the `prints_*` files for all 4,637 market-days.

Main run's account net (reward after the 1-dollar rule + fill result per market-day; account runs only in the reporting period 28-29 Nov for the verdict; choice
period 26-27 Nov for reference), fill model P (model O in the csv, similar):

| Period | Market-days class | No print that day: market-days / net (USD) | Print day: market-days / net (USD) |
|---|---|---|---|
| report 28-29 | all account market-days | 2 / 122.20 | 14 / 205.10 |
| report 28-29 | empty class | 0 / 0.00 | 3 / 52.94 |
| choice 26-27 | all | 5 / 100.00 | 11 / 106.24 |
| choice 26-27 | empty class | 4 / 100.00 | 5 / 94.76 |

The account net of a market-day has no per-minute split, so the net is attributed by the class of the market-day, not by empty minutes. In the reporting period 37.3% of
the account net (122.20 of 327.30) comes from two market-days with no print that day, neither of them an empty-class market-day.

## T5. Day type in the like universe (`out/T5_day_type_base.csv`)

Like universe 26-30 Nov: 325 markets (in the universe on all five days; 600 or more valid minutes on each of 26-29; at least 60% of the 300 minutes of 00:00-04:59 valid
on 30 Nov). Pool share = mean share of the pool of the minimal two-sided quote (chosen placement halfP, bound C), minute-weighted over minutes where the quote sits in the band.

Same hours of day (00:00-04:59 UTC) on every day (decides B):

| Day | Market-minutes | Valid minutes | Empty-minute share | Pool share (minute-weighted) | Empty, rate-weighted | Pool, rate-weighted |
|---|---|---|---|---|---|---|
| 26 Nov | 97,500 | 94,839 | 9.25% | 10.90% | 5.77% | 6.39% |
| 27 Nov | 97,500 | 97,500 | 3.66% | 5.09% | 1.48% | 2.38% |
| 28 Nov | 97,500 | 97,500 | 1.22% | 2.17% | 0.79% | 1.35% |
| 29 Nov | 97,500 | 97,498 | 1.74% | 3.24% | 0.62% | 1.29% |
| 30 Nov | 97,500 | 97,499 | 0.97% | 1.76% | 0.24% | 1.02% |
| average 27-29 | | | 2.21% | 3.50% | 0.96% | 1.68% |

Full day, 26-29 Nov (the same 325 markets): market-minutes 468,000 each; empty share 7.06% / 2.25% / 1.71% / 1.61%; pool share 8.46% / 3.14% / 2.62% / 2.68%.
The 730-market like universe of 26-29 (`like26-29` in the csv) gives full-day empty share 4.05% / 1.60% / 1.41% / 1.24%.

## What would make this untrustworthy

- **Start date has no clock time.** `start_date` is a date; the origin is taken as 00:00 UTC of that date. The kill (1) means that on most start dates the book is already
  contested at 00:00 (66.2% at their first valid minute). Others' score at 00:00 cannot be separated from liquidity that was in the book before the pool began to pay; so
  condition (1) shows that new configurations are not empty at the beginning of their date, and not that others arrive within an hour of the real start. Checked: the first valid
  minute is within 5 minutes of 00:00 for 78.2% of configurations (so the delay to first observation does not make up the zero); the post-hoc median among configurations
  that start uncontested is 1.43 h, which is the only subset where "time until others arrive" has meaning, and it is above 1 hour. This post-hoc number is not part of the rule.
- **`start_date` shows the last re-configuration only**, and 1,144 of 1,220 configurations start on 26 or 27 November (bulk dates, 543 and 601). 76 configurations (6%) are of a
  market that the 27 November snapshot already listed with an older start (a re-configuration); leaving them out gives the same median. The 28-29 starts (76 configurations)
  are too few for a stable half-sample; the halves of T2 agree (median 0.0 h both) but the second half has wide uncertainty.
- **Condition (2) is borderline and not robust**, although it did not fire: pooled ratio 2.135, second half 1.89, 26 Nov 0.49, 29 Nov 1.67; 94% of the young valid minutes are on 26-27
  Nov (events: 370, top 1 / 3 / 10 events hold 9.8 / 15.2 / 28.2% of young empty minutes, and 5.1 / 10.2 / 23.2% of all empty minutes over 324 events; top 1 / 3 / 10 markets: 1.2 / 2.4 / 6.7%).
  Under the k = 0 "placeable" reading it is 1.31 and would fire. The verdict does not rest on it, because (1) fires in every reading.
- **Two clocks disagree.** Since market creation (gamma `createdAt`) the empty share is 52.4% in the first 6 hours and 5.5% after 3 days (ratio under / over 24 h 4.6); since
  configuration start the ratio is 2.1. Fresh markets are emptier; fresh configurations on existing markets are not. The registry claim is stated for configurations, which is
  what the rule tests, and it is what is killed.
- **Choice of column and valid minute.** `comp0` (k = 0 quote) is the column the main run used and the one that reproduces 1,271 USD; the protocol's parenthetical says half-band. With
  `comph` the deciding numbers are the same in direction (ratio 2.249; no-print 23.41%; T2 median 0.0 h; persistence k = 1 44.2% unweighted / 39.1% weighted). Valid minute is the main run's statistic
  filter; the half-band placeable reading (`placeable_h`) gives ratio 2.134, no-print 23.51%, 1,219 configurations, median 0.0 h, persistence k = 1 45.0% unweighted / 40.1% weighted
  (still mixed). The k = 0 placeable reading leaves only 9 empty-class market-days for persistence (not usable) and shrinks empty minutes to 43,289 (from 556,379): most empty minutes are minutes in which the k = 0 quote does not fit the band (wide or
  one-sided book), which matters for what R01's "empty band" means but not for the verdict.
- **Liveness.** The filter of NOTES_IMPL 14 removes 1,340 of 6.43 M valid minutes; it does not test frozen books strongly (a frozen book can still show a print elsewhere in the
  market, and best bid/ask changes in nearly every market within 2 hours). Reported with and without; no difference.
- **30 November.** Only 5 hours; the minute table is built with a copy of `s4_build.py` with three edits (deviation 2); the qc counters of the built hours (rows, valid share 82.1 / 82.5 / 80.9%) match
  the main run's earlier qc for the same hours (rows 6,548,177 on shard 0). The 30 November universe is limited to the 1,399 candidate markets. Early-morning UTC hours of 27-29 are
  compared with early-morning hours of 30 Nov, so day-of-week and time-of-day effects other than the holiday are not separated; the B comparison sits on one Monday.
- **Persistence is a small sample for k >= 2** (162 and 26 market-days). Class uses the median over a market-day; a market that is empty for half a day is contested by the main run's rule.
- Checks done: reproduction of 1,271.33 / 1,978.59; recomputation of 4,637 `comp_med` from the tables (max difference 9.1e-13); print flags against `prints_*` (0 mismatches in 4,637);
  three configurations recomputed independently from the minute frames (all three first-event minutes match); the same deciding numbers under `live`, `placeable`, `placeable_h`, `comph`.
  No independent re-implementation of the KM or of the like universe was done (that is the auditor's job).

## Ideas, not tested

- Use the live recorder (item 5.9) with the exact time a configuration changes (config ids and timestamps in the poll of `/rewards/markets/multi`) to measure the first 24 hours from the true start,
  not from 00:00 of the date; and to separate new configuration from a rate change.
- Fresh markets (age since creation under 6 hours: 52.4% empty minutes) are a different registry claim, "new markets are empty"; it needs its own protocol with creation time, event type and
  sports/weather separation.
- The empty-minute share falls from 26 to 29 November in the like universe (9.3% -> 3.7% -> 1.2% -> 1.7% at hours 00-04): a competitor-learning or holiday decay; a longer record and a weekday
  split would tell them apart.
- Persistence at the level of market-days is mixed (43% / 37%); a market-level feature (event type, price level, rate class) that predicts the empty class the day before could be looked for in
  a new protocol (the C transient route of the protocol was not reached).
- Rate-weighted shares are 2-3 times smaller than minute-weighted ones at every age: empty bands are concentrated in small pools; the main run's account selection by rate x share is not in this test.

## Deviations from the protocol text

1. Column of others' score: `comp0` (k = 0), not `comph`; reason in NOTES_IMPL 1 and the gate.
2. 30 November minute table: not `s4_build.py` unchanged; a copy with the 30-November parameters added, `in_day` forced true, input and output folders changed (NOTES_IMPL 12). Only minutes 0-299.
3. Hours of 30 November available: 5 of 24; B reported OPEN by the protocol's 6-hour rule.
4. T4 account net is split by market-day class and print status, not by minute (the account has no per-minute net).
5. Where the protocol was silent: minute-weighted pooled share decides condition (2); no-print share by minutes decides (3); persistence base per k (NOTES_IMPL 9-10).

## Hashes

At start, 2026-11-30 23:02:19 UTC, and at end, 2026-11-30 23:17:40 UTC (`date -u`), identical:
`COMMON.md` 1751e69326f56dded121a7d6e128a5de1095bfd45fbae09725ff3976b11f1f38; `protocol.md` 5049a6f9489ef6b4e79120f1091290603988c16fd727f649453cc8b08298f55d.
