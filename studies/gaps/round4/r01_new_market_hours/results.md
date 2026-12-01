# R4-01 First hours of new rewarded markets, recorded books of 26-29 November 2026: results

Protocol `protocol.md` (sha256 a3f1638a29576737268ffb3fe70c34e34a08ebecae0f36f6ab3da065a35226a8 at the start, a3f1638a29576737268ffb3fe70c34e34a08ebecae0f36f6ab3da065a35226a8 at the end), `../../round2/COMMON.md` (sha256 127c04a62d3a02612e1f2a469841832defd7fe1bbc3c6842a8d13c495071bbe8 at the start, 127c04a62d3a02612e1f2a469841832defd7fe1bbc3c6842a8d13c495071bbe8 at the end),
`../../round1/COMMON.md` (applied, sha256 1751e69326f56dded121a7d6e128a5de1095bfd45fbae09725ff3976b11f1f38 at the start).
Start 2026-12-01 04:47:48 UTC, end 2026-12-01 05:16:13 UTC (both from `date -u`). Implementation decisions: `NOTES_IMPL.md` (frozen copy written before any
number: `NOTES_IMPL.frozen.md`). No host was contacted: `createdAt` was already on disk (gamma records saved by the yield map) and
all books and tables are local files.

## Verdict: CANDIDATE

The decision rule of the protocol, applied in its order (INCONCLUSIVE conditions first):

| step | condition | value | fires |
|---|---|---|---|
| INCONCLUSIVE 1 | N1 under 30 | N1 = 91 markets (50 events) | no |
| INCONCLUSIVE 2 | valid minutes cover under 50% of the minutes of age 0-6 h of the young set | 22,834 valid minutes of 32,760 = 69.7% (see below how it splits) | no |
| INCONCLUSIVE 3 | `createdAt` missing for over 20% of the universe | 8 of 1,383 universe markets = 0.58% | no |
| KILL 1 | NET6 zero or negative | NET6 = +520.82 USD (R6 567.17, F6 at mark (b) -46.35) | no |
| KILL 2 | 5th percentile of the bootstrap of NET6 over events zero or negative | p5 = +336.84 USD (p95 +743.13; 2,000 resamples of 50 events, seed 20261201; 0.0% of draws at or below 0) | no |
| KILL 3 | one event carries over 50% of the positive net | largest event 14.0% of the sum of positive event nets (event 1461523) | no |
| CANDIDATE | NET6 per collateral-hour at least 3 x OLD | NET6 per collateral-hour 0.05638 USD; OLD 0.000310 USD; ratio 181.8 | yes |

Result: **CANDIDATE**. A CANDIDATE here permits nothing with money; it supports the live measurement of plan item 6.4, whose rules are in
`studies/gaps/rewards_live/protocol.md`.

What the verdict rests on, in plain words (all from the tables below):

- The young set is 91 markets of 50 events, all created on two days (26 Nov: 47, 27 Nov: 44; none on 28 or 29 Nov reached a rate of 50 USD a day
  inside the record). The second chronological half (28-29 Nov) therefore holds no young market: the result is two creation days, not four,
  and cannot be split out of sample.
- The reward is concentrated at the very start: the 0-2 h bucket holds 35.3% of the young set's reward of all ages and 79.5% of R6; the first 30 minutes of age 40.6% of R6.
  Reward in those minutes assumes the pool was live from creation: the reward configuration carries only a start date (see untrustworthy section).
- Fills cost little at mark (b): 67 fills (model P) with a result of -46.35 USD against 567.17 USD of formula reward.

## Deciding numbers (model P, the yield map's half-band placement, minimum size, both sides)

| number | value |
|---|---|
| N1 (young set) | 91 markets, 50 events |
| R6 formula reward, age 0-6 h (bound C, no 1-USD rule) | 567.17 USD |
| F6 fills of those quotes at mark (b) (adjusted midpoint +24 h) | -46.35 USD (67 fills) |
| F6 at mark (a) (study's own: settlement or end mark) | -185.46 USD |
| F6 at mark (c) (exit bid for the fill size at +120 min) | -113.92 USD |
| NET6 = R6 + F6 at (b) | **+520.82 USD** |
| NET6 at (a) / at (c) (reported) | +381.71 / +453.25 USD |
| collateral-hours of those quotes | 9238.2 USD-hours |
| NET6 per collateral-hour | 0.05638 |
| OLD (age over 3 d, whole universe, same definitions): reward 4758.88, fills at (b) -2252.02 (2223 fills), collateral-hours 8,083,875 | net +2506.86; per collateral-hour 0.000310 |
| ratio NET6 per collateral-hour / OLD | 181.8 |
| bootstrap of NET6 over events, 5th percentile (95th) | +336.84 (+743.13) |
| largest share of one event in the positive event nets | 14.0% (top 1 / 3 / 10 events: 14.0% / 37.3% / 75.6%) |
| coverage of the minutes of age 0-6 h | 69.7% (22,834 of 32,760); 9,360 of the minutes lie in market-days that are not in the minute tables (the reward configuration starts the next day for 25 young markets, two more start their table later in the creation day), 566 rows are in the tables but invalid |
| share of `createdAt` missing in the universe | 0.58% (8 of 1,383) |

Model O (also a trade exactly at the price), same quantities: R6 560.00, F6 at (b) -47.15 (96 fills), NET6 at (b) +512.85, at (a) +397.14, at (c) +432.08.
Sensitivities of R6 (not deciding): one-maker bound C' 576.63; with the 1-USD rule applied per market-day on the market-day's full-day raw sum 566.92.

Sample sizes. Young set: 91 markets, 50 events, 65 market-days with minutes of age 0-6 h (64 with a quoted minute), 2 creation days. Universe: 1,383 markets,
4,637 market-days, 4 calendar days (26-29 Nov). Fills in the universe: 5,565 (P) and 8,674 (O), reproducing the yield map's counts exactly.

Chronological halves (NET6 by the day of the minute / fill): 26-27 Nov: R6 567.17, F6 -46.35, NET6 +520.82 (67 fills);
28-29 Nov: no young market, nothing to report (0 fills). By day of minute: see `out/young_by_day.csv`:

| date | R6 | F6_b | NET6 | fills | markets |
|---|---|---|---|---|---|
| 2026-11-26 | 282.11 | -3.05 | 279.06 | 13 | 25 |
| 2026-11-27 | 285.06 | -43.30 | 241.76 | 54 | 40 |
| 2026-11-28 | 0.00 | 0.00 | 0.00 | 0 | 0 |
| 2026-11-29 | 0.00 | 0.00 | 0.00 | 0 | 0 |

NET6 without the top event +447.81 (top event +73.01); without the top 3 events +325.55. Share of R6 in the top 1 / 3 / 10 markets:
4.9% / 13.0% / 37.1%. Of 64 young markets with a quoted minute in age 0-6 h, 58 have a positive and 6 a negative NET6 (`out/young_market_net6.csv`).

## Table 1. By age bucket (model P)

Valid minutes = rows of the yield map's minute tables with `valid_q`; shares of minutes with the competitors' score (column `comp0`, at the t_m + 30 s sample, our quote at the best
bid) equal to zero and under 10 are over scored minutes (`valid_s`, `comp0` not missing). Fill results are in USD at marks (a), (b), (c); net = formula reward + fill result at (b);
collateral-hours = sum of the quote's capital in use / 60. Whole universe (all markets with a `createdAt`):

| bucket | valid_minutes | share_comp0_zero | share_comp0_lt10 | formula_reward | fills | fill_result_a | fill_result_b | fill_result_c | net_b | collateral_hours | net_b_per_ch | net_a_per_ch | net_c_per_ch |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 0-2h | 30356 | 0.644 | 0.689 | 847.58 | 42 | 9.87 | -0.60 | -47.70 | 846.98 | 16161 | 0.05241 | 0.05306 | 0.04950 |
| 2-6h | 64005 | 0.467 | 0.486 | 846.52 | 99 | -181.57 | -77.37 | -199.96 | 769.16 | 39852 | 0.01930 | 0.01669 | 0.01622 |
| 6-24h | 352219 | 0.267 | 0.320 | 2226.23 | 517 | -178.20 | -141.68 | -699.48 | 2084.55 | 199832 | 0.01043 | 0.01025 | 0.00764 |
| 1-3d | 1346626 | 0.118 | 0.185 | 3438.12 | 2684 | -999.97 | -1049.44 | -6360.05 | 2388.68 | 1200344 | 0.00199 | 0.00203 | -0.00243 |
| >3d | 4589475 | 0.055 | 0.073 | 4758.88 | 2223 | -2198.48 | -2252.02 | -7678.62 | 2506.86 | 8083875 | 0.00031 | 0.00032 | -0.00036 |

Young set only:

| bucket | valid_minutes | share_comp0_zero | share_comp0_lt10 | formula_reward | fills | fill_result_a | fill_result_b | fill_result_c | net_b | collateral_hours | net_b_per_ch | net_a_per_ch | net_c_per_ch |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 0-2h | 7474 | 0.571 | 0.650 | 450.73 | 21 | -4.35 | -9.45 | -26.80 | 441.28 | 2928 | 0.15071 | 0.15246 | 0.14479 |
| 2-6h | 15360 | 0.250 | 0.283 | 116.44 | 46 | -181.11 | -36.90 | -87.12 | 79.54 | 6310 | 0.01260 | -0.01025 | 0.00465 |
| 6-24h | 80607 | 0.081 | 0.113 | 120.48 | 164 | 58.92 | 4.74 | -188.52 | 125.22 | 34476 | 0.00363 | 0.00520 | -0.00197 |
| 1-3d | 204209 | 0.066 | 0.122 | 546.16 | 901 | -368.50 | -382.42 | -1770.18 | 163.74 | 92682 | 0.00177 | 0.00192 | -0.01321 |
| >3d | 36991 | 0.008 | 0.024 | 42.19 | 11 | -0.31 | -0.29 | -1.56 | 41.90 | 23501 | 0.00178 | 0.00178 | 0.00173 |

Model O (fills also at the price), young set only:

| bucket | valid_minutes | share_comp0_zero | share_comp0_lt10 | formula_reward | fills | fill_result_a | fill_result_b | fill_result_c | net_b | collateral_hours | net_b_per_ch | net_a_per_ch | net_c_per_ch |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 0-2h | 7474 | 0.571 | 0.650 | 448.37 | 29 | -46.90 | -8.95 | -33.30 | 439.42 | 2927 | 0.15015 | 0.13718 | 0.14183 |
| 2-6h | 15360 | 0.250 | 0.283 | 111.62 | 67 | -115.96 | -38.20 | -94.62 | 73.42 | 6266 | 0.01172 | -0.00069 | 0.00271 |
| 6-24h | 80607 | 0.081 | 0.113 | 138.84 | 284 | 116.12 | 25.72 | -244.20 | 164.56 | 34397 | 0.00478 | 0.00741 | -0.00306 |
| 1-3d | 204209 | 0.066 | 0.122 | 562.56 | 1490 | -242.46 | -285.34 | -2193.00 | 277.22 | 91714 | 0.00302 | 0.00349 | -0.01778 |
| >3d | 36991 | 0.008 | 0.024 | 41.91 | 24 | -0.06 | -0.04 | -8.06 | 41.87 | 22900 | 0.00183 | 0.00183 | 0.00148 |

Model O, whole universe:

| bucket | valid_minutes | share_comp0_zero | share_comp0_lt10 | formula_reward | fills | fill_result_a | fill_result_b | fill_result_c | net_b | collateral_hours | net_b_per_ch | net_a_per_ch | net_c_per_ch |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 0-2h | 30356 | 0.644 | 0.689 | 844.23 | 62 | -9.95 | 6.75 | -64.00 | 850.98 | 16149 | 0.05270 | 0.05166 | 0.04832 |
| 2-6h | 64005 | 0.467 | 0.486 | 828.54 | 133 | -106.77 | -74.30 | -201.16 | 754.25 | 39593 | 0.01905 | 0.01823 | 0.01585 |
| 6-24h | 352219 | 0.267 | 0.320 | 2222.72 | 853 | 7.65 | -65.86 | -881.40 | 2156.87 | 199424 | 0.01082 | 0.01118 | 0.00673 |
| 1-3d | 1346626 | 0.118 | 0.185 | 3377.85 | 4429 | -890.93 | -897.87 | -8075.49 | 2479.98 | 1200291 | 0.00207 | 0.00207 | -0.00391 |
| >3d | 4589475 | 0.055 | 0.073 | 4470.60 | 3197 | -1561.17 | -1817.59 | -8414.47 | 2653.01 | 8080168 | 0.00033 | 0.00036 | -0.00049 |

(`out/T1_by_age_bucket.csv` also has the rows in tables, the share of `comph` zero and the same for both models.)

## Table 2. Time from creation to the first scored minute with the competitors' score at least 10 and at least 100 (Kaplan-Meier, young set)

Origin = `createdAt`. Time = minute - `createdAt`; for the 25 markets whose table starts a day later it is an upper bound. Every market reached both thresholds inside the record, so nothing is censored. q25 / median / q75 = the first time
the survival curve is at or below 0.75 / 0.5 / 0.25, in hours.

| theta | markets | events | censored | q25_h_time_S_le_0_75 | median_h | q75_h_time_S_le_0_25 |
|---|---|---|---|---|---|---|
| 10.00 | 91.00 | 91.00 | 0.00 | 0.63 | 2.36 | 9.92 |
| 100.00 | 91.00 | 91.00 | 0.00 | 1.51 | 3.02 | 11.74 |

## Table 3. Young markets created per day and per UTC hour (rate at least 50 USD a day at the first valid minute), sum of their rates

By day:

| date | markets | rate_sum |
|---|---|---|
| 2026-11-26 | 47 | 15029 |
| 2026-11-27 | 44 | 4962 |

By UTC hour of creation (`out/T3_by_day_hour.csv` has day x hour):

| hour | markets | rate_sum |
|---|---|---|
| 0.00 | 12.00 | 2700 |
| 2.00 | 14.00 | 9240 |
| 5.00 | 35.00 | 5059 |
| 7.00 | 5.00 | 266 |
| 9.00 | 9.00 | 772 |
| 10.00 | 6.00 | 1008 |
| 14.00 | 1.00 | 120 |
| 15.00 | 4.00 | 507 |
| 16.00 | 2.00 | 155 |
| 19.00 | 2.00 | 114 |
| 21.00 | 1.00 | 50 |

## Table 4. A 200 USD account that re-picks young markets every full hour (no look-ahead)

Rules in NOTES_IMPL.md choice 13: at each full hour the candidates are young markets of age 0-6 h with a quoted minute in the previous hour, ranked by that hour's formula reward per
collateral-hour, minimum quotes, markets with unpaired inventory first and no re-entry on a filled side, budget 200 USD, no compounding. The account held markets only on 26 and 27 Nov (no young market of age under 6 h afterwards), so the
daily mean over 4 days halves what a day with young markets gives. Model P:

| model | date | reward | reward_after_1usd_rule | fills | fill_a | fill_b | fill_c | collateral_hours | net_a | net_b | net_c |
|---|---|---|---|---|---|---|---|---|---|---|---|
| P | 2026-11-26 | 63.19 | 62.47 | 7 | -11.10 | -10.80 | -13.10 | 1397 | 52.09 | 52.39 | 50.09 |
| P | 2026-11-27 | 134.68 | 131.00 | 18 | -77.96 | -19.09 | -36.82 | 1260 | 56.72 | 115.59 | 97.86 |
| P | 2026-11-28 | 0.00 | 0.00 | 0 | 0.00 | 0.00 | 0.00 | 0 | 0.00 | 0.00 | 0.00 |
| P | 2026-11-29 | 0.00 | 0.00 | 0 | 0.00 | 0.00 | 0.00 | 0 | 0.00 | 0.00 | 0.00 |

Model O:

| model | date | reward | reward_after_1usd_rule | fills | fill_a | fill_b | fill_c | collateral_hours | net_a | net_b | net_c |
|---|---|---|---|---|---|---|---|---|---|---|---|
| O | 2026-11-26 | 61.45 | 60.81 | 10 | -4.70 | -1.15 | -7.30 | 1298 | 56.75 | 60.30 | 54.15 |
| O | 2026-11-27 | 145.58 | 143.98 | 25 | -47.26 | -16.29 | -36.82 | 1087 | 98.32 | 129.29 | 108.76 |
| O | 2026-11-28 | 0.00 | 0.00 | 0 | 0.00 | 0.00 | 0.00 | 0 | 0.00 | 0.00 | 0.00 |
| O | 2026-11-29 | 0.00 | 0.00 | 0 | 0.00 | 0.00 | 0.00 | 0 | 0.00 | 0.00 | 0.00 |

Mean per day over the 4 days (P): reward 49.47, fills at (a) / (b) / (c) -22.26 / -7.47 / -12.48, net at (a) / (b) / (c) +27.20 / +41.99 / +36.99 USD
(23 hours with at least one market held, 126 market-hours, mean budget used while holding 183 USD).
Model O: reward 51.76, net at (a) / (b) / (c) +38.77 / +47.40 / +40.73 USD. Reward after the 1-USD rule (per market-day) 48.37 (P).
No verdict is attached. Fills of the account: `data/round4_r01_new_market_hours/account_fills_*.csv` (git-ignored).

## Table 5. Share of the total formula reward of the minimal quote by age bucket (model P)

| scope | bucket | formula_reward | share_of_scope_total |
|---|---|---|---|
| universe | 0-2h | 847.58 | 0.070 |
| universe | 2-6h | 846.52 | 0.070 |
| universe | 6-24h | 2226.23 | 0.184 |
| universe | 1-3d | 3438.12 | 0.284 |
| universe | >3d | 4758.88 | 0.393 |
| young set | 0-2h | 450.73 | 0.353 |
| young set | 2-6h | 116.44 | 0.091 |
| young set | 6-24h | 120.48 | 0.094 |
| young set | 1-3d | 546.16 | 0.428 |
| young set | >3d | 42.19 | 0.033 |

The paper night of the other window put 95% of its reward in markets created less than six hours before the window; here, in the recorded days, the markets of age under 6 h hold
14.0% of the universe's formula reward (the universe reward is dominated by the very many older market-minutes) and
44.4% of the young set's reward over all of its ages.

## Table 6. What a visible quote would change and the record cannot show

The books are recorded without our quote, so the competitors' score of the formula is a bound taken from other people's resting orders; a quote that is visible changes what others do
(a market maker arriving in the first minutes may join or stay away, and at the start of a market a resting quote may be picked off by informed or fast takers more often than the
through-trade rule of models P and O lets it be), the queue position is not recorded, and the first minutes of a market are exactly when the recorded book is thinnest, so the share
under bound C is closest to 1 where it is least testable. The record also cannot show whether the quote could have been placed within minutes of creation (the model quotes at the first valid
minute, median 0.05 h after `createdAt`), whether the reward pool was actually live in the first hours of the day of its start date, and whether a small new account is paid as configured. Only a
funded live measurement can read those; this test provides no number for them.

## What would make this untrustworthy (checks done)

1. Look-ahead in the choice of markets or sides. Sides and prices at minute t use the book at t (the yield map's code, reproduced to the fill: 5,565 fills for halfP and 8,674 for halfO, same totals of reward and fill result as `variants.csv`).
   Table 4 ranks by the previous hour only. The young set itself is chosen with reward rates read from the snapshots of 27 Nov 15:40 and 30 Nov 20:49 UTC, i.e. after the window: a market that never got a reward, got one under 50 USD, or
   closed before 30 Nov 20:49 is not in the set. A live quoter would see the pool of a market at creation through the API, so the rate is not hindsight, but which markets kept a pool is, and markets whose pool was removed early are invisible (survivorship).
2. `createdAt` later than the first recorded book: 0 young markets and 0 universe markets have a valid minute before `createdAt`; 101,421 table rows have a negative age (all invalid and unquoted: valid 0, quoted 0).
   Median first valid minute of a young market is 0.05 h after `createdAt`; 64 of 91 young markets have their first valid minute inside age 6 h (the other 27 have a later first valid minute, 25 of them because the table starts the next day).
   The snapshot's own `created_at` was compared for 40 young markets (the others are not in the 30 Nov snapshot): 5 differ by more than a minute, all by more than an hour; median difference -1.9 s. Those markets are used as given.
3. Frozen recordings (liveness rule of the yield map = the quality gate `valid_q`: rebuilt best prices equal the feed's). 566 of 23,400 young rows of age 0-6 h are invalid (no quote, no reward there). The gate cannot tell a frozen book from a quiet one: 15 of the 65 young markets with rows in age 0-6 h have no print at all in those hours.
   NET6 over the 50 young markets with at least one print in age 0-6 h: +384.62 USD, 0.06290 per collateral-hour (still 203 x OLD). The yield map's own tape check found no sampled market-day with fewer archive prints than API trades.
4. One day or one event carrying the total. Two creation days: NET6 +279.06 (26 Nov) and +241.76 (27 Nov), the larger day is 53.6% of NET6. The top event is 14.0% of the positive net; NET6 stays positive without the top 3 events (+325.55).
   Twenty of the 91 young markets, the ones with the largest pools (rates 360, 400 and 960 USD a day), were created in two minutes of 26 Nov (00:47: 6 markets at 400; 02:27: 7 at 360 and 7 at 960, in two events), so the set is clustered in time and in kind; the event bootstrap treats events, not those minutes, as independent.
5. Fills marked at a midpoint of a book wider than two bands: 2 of 67 young fills in age 0-6 h at mark (b); net without them +520.01 (the two fills together +0.81); sensitivity only. In the whole universe 725 of 5,565 fills (P) are marked at such a book.
   Marks that could not be computed: young fills at (b) not replayed 0, without any valid book 0, at (c) without a valid exit book 0, short horizon (0 young; 1,158 of 5,565 universe fills used the last recorded midpoint because the record ends at 30 Nov 05:00); universe: (b) no valid book 4, (c) missing 275 (valued at the loss of the price paid).
6. The reward configuration has a date, not a time. For 66 of 91 young markets the configuration's `start_date` equals the creation day (the pool is taken as live from 00:00 of that day by the yield map's rule), for 25 it is a later day (they have no minutes of age 0-6 h in the tables), none earlier.
   Whether the pool was really live in the first minutes cannot be read from the record. A descriptive check, not a variant of the verdict: NET6 from age 30 min on +286.30 (0.0333 per collateral-hour), from age 60 min on +180.28 (0.0230); both would still exceed 3 x OLD (0.00093).
   Also: of the 347 candidate markets created in the window, 91 have a rate of at least 50 at the first valid minute, 256 are below 50; none was lost to the 200-USD cost test.
7. Replay of the books for marks (b) and (c). The minute tables hold no adjusted midpoint, so it was rebuilt with `s4_build.py`'s replay code (`r2_replay.py`). Agreement with the yield map's tables on 3,470,400 compared rows: valid flag 98.16%, best bid 99.90%, best ask 99.88% where both are valid.
   The disagreements (63,696 rows, valid in the table and not in the replay) are all on 26 Nov in markets that existed before the record: the file `ext/opening.parquet` has book as-of times from 2026-11-26 22:46 to 2026-11-27 12:00 UTC (not the start of 26 Nov) and was rewritten at 21:04:34 UTC on 30 Nov, after the day-26 build; the day-26 table was therefore built from an
   earlier version that is not on disk. For markets created inside the record I start the 26 Nov replay from an empty book (a market cannot have a book before it exists); then the young markets agree with the table on 100% of their day-26 valid flags. For older markets the current opening file is used and day-26 marks (c) of 317 fills are exposed (valued -1049 USD of the -14,986 USD total (c) result of the universe; 28 of them are young-market fills, which are not affected after the empty start).
   Mark (b) of day-26 fills falls on 27 Nov or later and is not affected. The deciding numbers were identical before and after this fix (`out/numbers_first_run.json` against `out/numbers.json`).
8. Fill model. Models P and O bracket the queue; with 67 / 96 young fills the fill result is noisy. The reward share uses the pessimistic bound C (no competitor orders that I cannot see).

## Ideas, not tested

- Detect the new market through the market-creation feed and quote inside the first minute; the record starts our quote at the first valid minute after creation (median 3 minutes), the first 30 minutes hold 41% of R6.
- A rule that only quotes where the competitors' score is zero at the sample and leaves when it passes 10 (the Kaplan-Meier median for 10 is 2.4 h, for 100 3.0 h).
- Whether the rate of a market at creation predicts the time to the first competitor (rates of 960 versus 50).
- Re-run the test once markets created on 28 Nov - 6 Dec are in the record (the present record has none above 50 USD a day after 27 Nov), and once the reward configuration times are read live.
- Read the reward configuration's creation time from the API at creation in the paper quoter, to close the date-only start gap.

## Files

Scripts (order): `r1_fills.py` (fills and per-minute reward rebuilt with the yield map's state machine), `r2a_worklist.py`, `r2_replay.py` (books for marks), `r3_analyze.py` (marks, deciding numbers, Tables 1-5), `r4_checks.py`, `r5_extra.py`,
`r5b_diag.py` / `r5c_open.py` (replay versus table), `r6_report.py` (this file). `explore1.py` is the pre-notes counting. Tables in `out/`: `numbers.json`, `T1_by_age_bucket.csv`, `T2_km.csv`, `T3_*.csv`, `T4_*`, `T5_reward_share_by_age.csv`,
`young_markets.csv` (one row per young market), `young_fills_P.csv` and `young_fills_O.csv` (one row per fill of young markets, all ages; `age_min` between 0 and 360 are the age 0-6 h fills), `events_young.csv`, `young_by_day.csv`, `young_market_net6.csv`, `checks*.json`, `extra.json`, `opening_diag.json`.
Large intermediates (fills with all marks, per-row rewards, replayed books): `data/round4_r01_new_market_hours/` (git-ignored).
