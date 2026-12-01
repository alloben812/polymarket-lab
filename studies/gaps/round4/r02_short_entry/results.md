# R4-02 Short entry into a new rewarded market: leave at the first competitor or at two hours. Results

Protocol `protocol.md` (sha256 0aee7e9fe69ead818043ee6db8dd6ccb393eab0e75c775dfbe38a3f3bd70a833 at the start, 0aee7e9fe69ead818043ee6db8dd6ccb393eab0e75c775dfbe38a3f3bd70a833 at the end), `../../round2/COMMON.md` (sha256 127c04a62d3a02612e1f2a469841832defd7fe1bbc3c6842a8d13c495071bbe8 at the start, 127c04a62d3a02612e1f2a469841832defd7fe1bbc3c6842a8d13c495071bbe8 at the end),
`../../round1/COMMON.md` (applied). Start 2026-12-01 05:41:03 UTC, end 2026-12-01 05:49:06 UTC (both from `date -u`). Implementation decisions: `NOTES_IMPL.md` (frozen copy written before any number, also before the gate: `NOTES_IMPL.frozen.md`;
three addenda after the freeze are listed at the end of NOTES_IMPL.md and in "What would make this untrustworthy"). Hosts touched: none (no request was made; every input is a local file of R4-01, the yield map or the lab's gamma copy).
The frozen files could not be compared with commit 936b901 (the working folder is not a git checkout for this agent); their sha256 are given above and did not change during the run.

## Verdict: SHORT

Decision rule of the protocol applied in its order (INCONCLUSIVE first). Deciding numbers: d = 0, model P, mark (c), 91 young markets (50 events), the young set of R4-01.

| step | condition | value | fires |
|---|---|---|---|
| INCONCLUSIVE | valid minutes cover under 50% of the minutes of age 0-2 h of the young set | 7,474 valid minutes of 10,920 = 68.4% (7,800 rows in the tables, 326 of them invalid, 3,120 minutes in market-days that are not in the tables) | no |
| KILL 1 | NET_S zero or negative | NET_S = +372.99 USD (reward 396.59, 13 fills at (c) -23.60) | no |
| KILL 2 | 5th percentile of the event bootstrap zero or negative | p5 = +219.17 (p95 +563.51; 2,000 resamples of 50 events, seed 20261201; 0.0% of draws at or below 0) | no |
| KILL 3 | one event carries over 50% of the positive net | largest event 1461523: 18.3% (top 1 / 3 / 10 events: 18.3% / 46.3% / 80.9%) | no |
| KILL 4 | KEEP_5 under 0.40 | KEEP_5 = NET_S(d=5) / NET_S(d=0) = 355.89 / 372.99 = 0.954 | no |
| SHORT 1 | NET_S per collateral-hour at least 2 x NET_6 per collateral-hour | 0.25050 against 0.04906: ratio 5.11 | yes |
| SHORT 2 | NET_S at least 0.80 of NET_6 | 372.99 / 453.25 = 0.8229 | yes (margin 0.023) |

Result: **SHORT**. SHORT or SIX permits nothing with money; the result sets the exit rule that is proposed for a later paper or live run.

What the verdict rests on, in plain words (all from the tables below):

- The gate of step 1 passed to the cent with this test's own code: the six-hour stay of the same markets gives R6 567.17, 67 fills (model P), NET6 at mark (c) +453.25 (and (a) +381.71, (b) +520.82; model O 560.00 / 96 fills / +432.08 at (c)), collateral-hours 9,238.2: R4-01's numbers.
- The short stay (d = 0) earns reward 396.59 with 13 fills at (c) -23.60 and uses 1489 collateral-hours, against 567.17, 67 fills, -113.92 and 9238 for six hours. It keeps 82.3% of the six-hour net
  and earns 5.1 times more per collateral-hour. The 54 fewer fills carry the saving: 46 of the 67 six-hour fills fall after minute 120, and the six-hour stay loses -87.12 on fills after 120 minutes against a reward of 116.44 there.
- The margin on SHORT 2 is thin (0.823 against 0.80). In the paired event bootstrap (descriptive, not a rule) NET_S is at least 0.80 of NET_6 in 61.8% of resamples, ratio median 0.824 (5th to 95th percentile 0.679 to 0.965), and NET_S minus NET_6 is negative in the 5th to 95th range (-167.1 to -11.6).
  The verdict is SHORT because the frozen rule says so; two of the four descriptive sensitivities of Table 3 (competitor threshold 1: 0.754; age limit 60: 0.667) would be under 0.80 and so would give SIX. They decide nothing.
- The money is in the first half hour of market age: of the stay's reward 396.59, 226.82 falls in age 0-30 min. If the pool was not live then, the picture changes (see the untrustworthy section: from age 30 min on NET_S is +149.18 against +226.03 for six hours, ratio 0.66).
- Same two creation days as R4-01 (26 Nov: 47 markets, 27 Nov: 44), second half of the record holds no young market: no out-of-sample split exists. 27 of the 91 markets have an empty stay (their first valid minute has age of 120 minutes or more: 26 of them because the reward configuration and the minute table start on the next UTC day); they count as zero in both stays.

## Deciding numbers (model P, mark (c), half-band minimum quote, both sides)

| number | value |
|---|---|
| NET_S (d = 0) | +372.99 USD = reward 396.59 + fills -23.60 (13 fills) |
| NET_6 (six-hour stay, same markets, this test's code) | +453.25 USD = reward 567.17 + fills -113.92 (67 fills); R4-01: +453.25 (gate passed) |
| collateral-hours S / 6 | 1489.0 / 9238.2 USD-hours |
| NET_S per collateral-hour / NET_6 per collateral-hour | 0.25050 / 0.04906 (ratio 5.106) |
| NET_S / NET_6 | 0.8229 |
| bootstrap of NET_S over 50 events, 5th (95th) percentile | +219.17 (+563.51); for NET_6: +265.10 (+680.49) |
| largest share of one event in the positive event nets (stay / six hours) | 18.3% (event 1461523) / 15.2% |
| KEEP_5 | 0.9542 (NET_S at d = 5: +355.89) |
| coverage of age 0-2 h | 68.4% |

Model O (same quantities, not deciding): NET_S +372.99, NET_6 +432.08, per collateral-hour 0.25050 / 0.04700, KEEP_5 0.954, p5 +219.17, largest event 18.3%.
Under O the verdict would also be SHORT (ratio per collateral-hour 5.33, NET_S / NET_6 0.863); at d = 0 to 5 the model O stay has the same 13 fills as model P (a trade exactly at the price changes nothing inside the short stay), at d = 15 it has 12 against 11.
Halves (the record holds two creation days): created 26 Nov NET_S +243.55 against NET_6 +261.01; created 27 Nov +129.44 against +192.24.
Without the six events of the 26 Nov burst (71 markets, 44 events): NET_S +145.61, NET_6 +205.08 (ratio 0.710), per collateral-hour 0.1388 / 0.0441, KEEP_5 0.928, p5 +77.72.
Sample sizes: 91 young markets, 50 events, 2 creation days (26 and 27 Nov), 64 markets with a stay at d = 0, 27 with an empty stay. Per unit tables in `out/`: `stays_d0_P.csv` (one row per market stay), `fills_d0_P.csv` and `fills_6h_P.csv` (one row per fill), `event_net_S_d0_P_c.csv`, `event_net_6h_P_c.csv` (one row per event), `market_net_d0_P_c.csv`, `stays_all_d_base.csv` (every d and model).

## Table 1. Every d, models P and O (marks (a), (b), (c); net = reward + fill result; collateral-hours of the standing quotes)

`d = 6h` is the six-hour stay of R4-01 recomputed. Model P:

| model | d | markets_with_stay | reward | fills | fill_a | fill_b | fill_c | ch | net_a | net_b | net_c | net_c_per_ch |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| P | 0 | 64 | 396.59 | 13 | -23.55 | -7.65 | -23.60 | 1489.01 | 373.04 | 388.94 | 372.99 | 0.2505 |
| P | 1 | 64 | 394.89 | 13 | -23.55 | -7.65 | -23.60 | 1480.82 | 371.34 | 387.24 | 371.29 | 0.2507 |
| P | 2 | 64 | 392.12 | 13 | -12.75 | -14.45 | -29.00 | 1471.81 | 379.37 | 377.67 | 363.12 | 0.2467 |
| P | 5 | 63 | 383.89 | 13 | -10.75 | -12.45 | -28.00 | 1465.94 | 373.14 | 371.44 | 355.89 | 0.2428 |
| P | 15 | 64 | 328.11 | 11 | -10.55 | -14.75 | -24.20 | 1280.62 | 317.56 | 313.36 | 303.91 | 0.2373 |
| P | 6h | 64 | 567.17 | 67 | -185.46 | -46.35 | -113.92 | 9238.20 | 381.71 | 520.82 | 453.25 | 0.0491 |

Model O:

| model | d | markets_with_stay | reward | fills | fill_a | fill_b | fill_c | ch | net_a | net_b | net_c | net_c_per_ch |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| O | 0 | 64 | 396.59 | 13 | -23.55 | -7.65 | -23.60 | 1489.01 | 373.04 | 388.94 | 372.99 | 0.2505 |
| O | 1 | 64 | 394.89 | 13 | -23.55 | -7.65 | -23.60 | 1480.82 | 371.34 | 387.24 | 371.29 | 0.2507 |
| O | 2 | 64 | 392.12 | 13 | -12.75 | -14.45 | -29.00 | 1471.81 | 379.37 | 377.67 | 363.12 | 0.2467 |
| O | 5 | 63 | 383.89 | 13 | -10.75 | -12.45 | -28.00 | 1465.94 | 373.14 | 371.44 | 355.89 | 0.2428 |
| O | 15 | 64 | 327.98 | 12 | -3.95 | -17.05 | -26.00 | 1280.31 | 324.03 | 310.93 | 301.98 | 0.2359 |
| O | 6h | 64 | 560.00 | 96 | -162.86 | -47.15 | -127.92 | 9192.30 | 397.14 | 512.85 | 432.08 | 0.0470 |

## Table 2. Minutes stayed (d = 0, model P)

Standing minutes = minutes with a quote that can be placed (cap above zero); span = minutes from the first to the last standing minute. Of 91 markets: 64 have a stay, 27 an empty one (entry at age of 120 minutes or more). Of the 64 stays,
41 ended by the competitor rule (64.1%) and 23 by the 120-minute rule (35.9%); none ended because the table data ran out first.

| statistic | standing minutes | span (minutes) |
|---|---|---|
| minimum | 1 | 1 |
| 10th percentile | 9.6 | |
| 25th percentile | 25.5 | 28.0 |
| median | 32.5 | 42.0 |
| 75th percentile | 97.2 | 108.2 |
| 90th percentile | 117.0 | |
| maximum | 120 | 120 |
| mean, total | 53.9, 3,452 | |

Histogram of standing minutes (stays with at least one standing minute): [0, 1): 0, [1, 5): 5, [5, 15): 5, [15, 30): 13, [30, 60): 17, [60, 90): 6, [90, 119): 17, [119, 121): 1.

By d (model P):

| d | empty | competitor | age | median_stand_min | mean_stand_min |
|---|---|---|---|---|---|
| 0.00 | 27.00 | 41.00 | 23.00 | 32.5 | 53.9 |
| 1.00 | 27.00 | 41.00 | 23.00 | 32.5 | 53.6 |
| 2.00 | 27.00 | 41.00 | 23.00 | 32.5 | 53.2 |
| 5.00 | 27.00 | 41.00 | 23.00 | 33.0 | 53.9 |
| 15.00 | 27.00 | 41.00 | 23.00 | 26.5 | 47.0 |

## Table 3. Sensitivities (decide nothing), model P, every d

Competitor threshold 1 and 100 (age limit 120), age limit 60 and 180 (threshold 10). `base` repeats the deciding configuration.

| variant | d | markets_with_stay | reward | fills | fill_a | fill_b | fill_c | ch | net_a | net_b | net_c | net_c_per_ch |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| base | 0 | 64 | 396.59 | 13 | -23.55 | -7.65 | -23.60 | 1489.01 | 373.04 | 388.94 | 372.99 | 0.2505 |
| base | 1 | 64 | 394.89 | 13 | -23.55 | -7.65 | -23.60 | 1480.82 | 371.34 | 387.24 | 371.29 | 0.2507 |
| base | 2 | 64 | 392.12 | 13 | -12.75 | -14.45 | -29.00 | 1471.81 | 379.37 | 377.67 | 363.12 | 0.2467 |
| base | 5 | 63 | 383.89 | 13 | -10.75 | -12.45 | -28.00 | 1465.94 | 373.14 | 371.44 | 355.89 | 0.2428 |
| base | 15 | 64 | 328.11 | 11 | -10.55 | -14.75 | -24.20 | 1280.62 | 317.56 | 313.36 | 303.91 | 0.2373 |
| theta1 | 0 | 64 | 364.75 | 11 | -39.05 | -6.85 | -22.80 | 1363.03 | 325.70 | 357.90 | 341.95 | 0.2509 |
| theta1 | 1 | 64 | 363.05 | 11 | -39.05 | -6.85 | -22.80 | 1354.84 | 324.00 | 356.20 | 340.25 | 0.2511 |
| theta1 | 2 | 64 | 360.27 | 11 | -28.25 | -13.65 | -28.20 | 1345.83 | 332.02 | 346.62 | 332.07 | 0.2467 |
| theta1 | 5 | 63 | 352.06 | 11 | -26.25 | -11.65 | -27.20 | 1340.29 | 325.81 | 340.41 | 324.86 | 0.2424 |
| theta1 | 15 | 64 | 294.37 | 9 | -26.05 | -13.95 | -23.40 | 1158.17 | 268.32 | 280.42 | 270.97 | 0.2340 |
| theta100 | 0 | 64 | 429.55 | 14 | -21.25 | -4.25 | -23.20 | 1810.47 | 408.30 | 425.30 | 406.35 | 0.2244 |
| theta100 | 1 | 64 | 427.85 | 14 | -21.25 | -4.25 | -23.20 | 1802.29 | 406.60 | 423.60 | 404.65 | 0.2245 |
| theta100 | 2 | 64 | 425.22 | 14 | -10.45 | -11.05 | -28.60 | 1798.80 | 414.77 | 414.17 | 396.62 | 0.2205 |
| theta100 | 5 | 64 | 416.93 | 14 | -8.45 | -9.05 | -27.60 | 1792.61 | 408.48 | 407.88 | 389.33 | 0.2172 |
| theta100 | 15 | 64 | 346.92 | 13 | -2.25 | -14.25 | -26.00 | 1572.72 | 344.67 | 332.67 | 320.92 | 0.2041 |
| age60 | 0 | 63 | 324.53 | 9 | -38.00 | -9.95 | -22.00 | 1010.99 | 286.53 | 314.58 | 302.53 | 0.2992 |
| age60 | 1 | 63 | 322.87 | 9 | -38.00 | -9.95 | -22.00 | 1003.12 | 284.87 | 312.92 | 300.87 | 0.2999 |
| age60 | 2 | 63 | 320.14 | 9 | -27.20 | -16.75 | -27.40 | 994.42 | 292.94 | 303.39 | 292.74 | 0.2944 |
| age60 | 5 | 62 | 309.93 | 8 | -18.80 | -14.75 | -24.40 | 971.00 | 291.13 | 295.18 | 285.53 | 0.2941 |
| age60 | 15 | 63 | 246.91 | 6 | -18.60 | -17.05 | -20.60 | 773.56 | 228.31 | 229.86 | 226.31 | 0.2926 |
| age180 | 0 | 64 | 425.92 | 18 | -69.55 | -11.66 | -38.20 | 1741.49 | 356.37 | 414.26 | 387.72 | 0.2226 |
| age180 | 1 | 64 | 424.22 | 18 | -69.55 | -11.66 | -38.20 | 1733.31 | 354.67 | 412.56 | 386.02 | 0.2227 |
| age180 | 2 | 64 | 421.45 | 18 | -58.75 | -18.46 | -43.60 | 1724.29 | 362.70 | 402.99 | 377.85 | 0.2191 |
| age180 | 5 | 63 | 413.22 | 18 | -56.75 | -16.46 | -42.60 | 1718.40 | 356.47 | 396.76 | 370.62 | 0.2157 |
| age180 | 15 | 64 | 357.44 | 16 | -56.55 | -18.76 | -38.80 | 1533.08 | 300.89 | 338.68 | 318.64 | 0.2078 |

Ratios against the six-hour stay at d = 0 (NET_6 +453.25, per collateral-hour 0.04906) and KEEP_5, per variant:

| variant | NET_S | per_ch | ratio_per_ch_vs_6h | ratio_net_vs_6h | KEEP_5 |
|---|---|---|---|---|---|
| base | 372.99 | 0.2505 | 5.11 | 0.823 | 0.954 |
| theta1 | 341.95 | 0.2509 | 5.11 | 0.754 | 0.950 |
| theta100 | 406.35 | 0.2244 | 4.57 | 0.897 | 0.958 |
| age60 | 302.53 | 0.2992 | 6.10 | 0.667 | 0.944 |
| age180 | 387.72 | 0.2226 | 4.54 | 0.855 | 0.956 |

## Table 4. Selection row fixed in the protocol (reported, no verdict)

Markets born 22:00-10:00 UTC, in events of at least 6 markets, with a rate under 60 USD a day and a minimum size of 20. The rate is the one at the market's first valid minute and the size is the minimum size there; the number of markets of an event is counted in the young set of 91
(choice 14 of NOTES_IMPL.md). Step by step: 91 young markets, 75 born 22-10 UTC, 6 of them in events with at least 6 young markets,
0 of those with a rate under 60, 0 with a minimum size of 20. **The row holds 0 markets under this reading and no number can be given** (`out/T4_selection.csv` is all zeros).

Alternative reading, added after the freeze and after seeing that the row is empty (NOTES_IMPL.md addendum): the event's size counted in the whole minute-table universe (1,383 markets) instead of the young set. Steps: 75 born 22-10 UTC, 23 of them in such events, 3 with a rate under 60, 3 with a minimum size of 20: 3 markets of 1 event. Three markets of one event are an anecdote, not a sample:

| model | d | markets_with_stay | reward | fills | fill_a | fill_b | fill_c | ch | net_a | net_b | net_c | net_c_per_ch |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| P | 0 | 3 | 1.49 | 0 | 0.00 | 0.00 | 0.00 | 17.29 | 1.49 | 1.49 | 1.49 | 0.0864 |
| P | 1 | 3 | 1.39 | 0 | 0.00 | 0.00 | 0.00 | 16.35 | 1.39 | 1.39 | 1.39 | 0.0849 |
| P | 2 | 3 | 1.28 | 0 | 0.00 | 0.00 | 0.00 | 15.41 | 1.28 | 1.28 | 1.28 | 0.0834 |
| P | 5 | 3 | 0.97 | 0 | 0.00 | 0.00 | 0.00 | 12.59 | 0.97 | 0.97 | 0.97 | 0.0772 |
| P | 15 | 3 | 0.15 | 0 | 0.00 | 0.00 | 0.00 | 4.75 | 0.15 | 0.15 | 0.15 | 0.0310 |
| P | 6h | 3 | 6.89 | 6 | 0.60 | -0.80 | -15.80 | 300.22 | 7.49 | 6.09 | -8.91 | -0.0297 |
| O | 0 | 3 | 1.49 | 0 | 0.00 | 0.00 | 0.00 | 17.29 | 1.49 | 1.49 | 1.49 | 0.0864 |
| O | 1 | 3 | 1.39 | 0 | 0.00 | 0.00 | 0.00 | 16.35 | 1.39 | 1.39 | 1.39 | 0.0849 |
| O | 2 | 3 | 1.28 | 0 | 0.00 | 0.00 | 0.00 | 15.41 | 1.28 | 1.28 | 1.28 | 0.0834 |
| O | 5 | 3 | 0.97 | 0 | 0.00 | 0.00 | 0.00 | 12.59 | 0.97 | 0.97 | 0.97 | 0.0772 |
| O | 15 | 3 | 0.15 | 0 | 0.00 | 0.00 | 0.00 | 4.75 | 0.15 | 0.15 | 0.15 | 0.0310 |
| O | 6h | 3 | 6.96 | 8 | 0.80 | -0.60 | -16.80 | 300.74 | 7.76 | 6.36 | -9.84 | -0.0327 |

## Table 5. By creation day and without the creation burst of 26 November (model P)

The burst = the 20 young markets created at 00:47 and 02:27 UTC on 26 Nov (rates 400, 360 and 960 USD a day); they belong to 6 events (1461200, 1461523, 1461526, 1461527, 1461529, 1461530), which hold no other young market (20 markets in all, as the protocol says six events).

| scope | d | markets_with_stay | reward | fills | fill_c | ch | net_a | net_b | net_c | net_c_per_ch |
|---|---|---|---|---|---|---|---|---|---|---|
| created 2026-11-26 | 0 | 25 | 245.15 | 2 | -1.60 | 784.26 | 245.50 | 249.55 | 243.55 | 0.3106 |
| created 2026-11-26 | 1 | 25 | 245.12 | 2 | -1.60 | 783.49 | 245.47 | 249.52 | 243.52 | 0.3108 |
| created 2026-11-26 | 2 | 25 | 243.42 | 2 | -1.60 | 780.88 | 243.77 | 247.82 | 241.82 | 0.3097 |
| created 2026-11-26 | 5 | 25 | 238.17 | 2 | -1.60 | 769.98 | 238.52 | 242.57 | 236.57 | 0.3072 |
| created 2026-11-26 | 15 | 25 | 181.12 | 2 | -1.60 | 643.69 | 181.47 | 185.52 | 179.52 | 0.2789 |
| created 2026-11-26 | 6h | 25 | 282.11 | 13 | -21.10 | 5855.66 | 255.51 | 279.06 | 261.01 | 0.0446 |
| created 2026-11-27 | 0 | 39 | 151.44 | 11 | -22.00 | 704.75 | 127.54 | 139.39 | 129.44 | 0.1837 |
| created 2026-11-27 | 1 | 39 | 149.78 | 11 | -22.00 | 697.33 | 125.88 | 137.73 | 127.78 | 0.1832 |
| created 2026-11-27 | 2 | 39 | 148.70 | 11 | -27.40 | 690.92 | 135.60 | 129.85 | 121.30 | 0.1756 |
| created 2026-11-27 | 5 | 38 | 145.72 | 11 | -26.40 | 695.95 | 134.62 | 128.87 | 119.32 | 0.1714 |
| created 2026-11-27 | 15 | 39 | 146.99 | 9 | -22.60 | 636.93 | 136.09 | 127.84 | 124.39 | 0.1953 |
| created 2026-11-27 | 6h | 39 | 285.06 | 54 | -92.82 | 3382.54 | 126.20 | 241.76 | 192.24 | 0.0568 |
| without the burst events | 0 | 44 | 166.61 | 12 | -21.00 | 1048.93 | 143.96 | 161.06 | 145.61 | 0.1388 |
| without the burst events | 1 | 44 | 164.92 | 12 | -21.00 | 1040.75 | 142.27 | 159.37 | 143.92 | 0.1383 |
| without the burst events | 2 | 44 | 163.81 | 12 | -26.40 | 1033.57 | 151.96 | 151.46 | 137.41 | 0.1329 |
| without the burst events | 5 | 43 | 160.58 | 12 | -25.40 | 1033.22 | 150.73 | 150.23 | 135.18 | 0.1308 |
| without the burst events | 15 | 44 | 160.47 | 10 | -21.60 | 943.41 | 150.82 | 147.82 | 138.87 | 0.1472 |
| without the burst events | 6h | 44 | 313.40 | 61 | -108.32 | 4653.07 | 139.29 | 271.10 | 205.08 | 0.0441 |
| burst events only | 0 | 20 | 229.98 | 1 | -2.60 | 440.07 | 229.08 | 227.88 | 227.38 | 0.5167 |
| burst events only | 1 | 20 | 229.98 | 1 | -2.60 | 440.07 | 229.08 | 227.88 | 227.38 | 0.5167 |
| burst events only | 2 | 20 | 228.31 | 1 | -2.60 | 438.24 | 227.41 | 226.21 | 225.71 | 0.5150 |
| burst events only | 5 | 20 | 223.31 | 1 | -2.60 | 432.71 | 222.41 | 221.21 | 220.71 | 0.5101 |
| burst events only | 15 | 20 | 167.64 | 1 | -2.60 | 337.21 | 166.74 | 165.54 | 165.04 | 0.4894 |

## What would make this untrustworthy (checks done)

1. Look-ahead in the exit trigger. The exit minute x is the first minute t at or after the entry with the others' score of minute t-1 (column `comp0`, sample at t-1 plus 30 s) at least 10; minute t-1 must be scored, else no trigger (no carry-forward).
   Three tests over 455 stays (91 markets x 5 values of d, threshold 10, age limit 120): (a) an independent slow per-minute scan gives the same exit minute in all of them (0 mismatches);
   (b) in all 205 competitor-exit stays, replacing the scores of minutes x and later by 1e9 or by missing leaves the exit minute, the rewards and the fills identical (205 unchanged, 0 changed);
   (c) removing the score of minute x-1 moves the exit in 205 of 205 (the trigger does depend on t-1 and on nothing later). The lowest triggering score is 10.86. The cross-check against R4-01's whole-record machine
   (independent route: its rewards and fills of rows inside each d = 0 stay window) agrees on all 64 stays: 0 reward or collateral mismatches (max difference 3.1e-06), 0 fill-list mismatches.
   What the score is: `comp0` is the competitors' score computed with our quote at the best bid, not with the half-band quote that stands; the recorded books never contain a quote of ours. A live quoter would see the score including its own effect on the adjusted midpoint; that is not modelled.
2. The pool assumed live from the first valid minute (the reward configuration has a date, not a time). The short stay is more exposed to this than the six-hour stay, because its reward is front-loaded. The stay's reward by market age: 226.82 in age 0-30 min (4 fills, net +223.82),
   97.71 in 30-60 min (5 fills, net +78.71), 72.06 from 60 min on (4 fills, net +70.46). Descriptive, not variants: from age 30 min on NET_S is +149.18 (883 collateral-hours,
   0.1690 per hour) against +226.03 (8603 hours, 0.0263) for six hours; from age 60 min on +70.46 against +127.76
   (ratio 0.55). So per collateral-hour the short stay stays several times better, but NET_S falls under 0.80 of NET_6 as soon as the first 30 minutes are dropped: the SHORT label depends on the pool being live in the first minutes, which the record cannot show.
   26 young markets have their first valid minute on a later UTC date than `createdAt` (reward configuration start date later than the creation day); all 26 have an empty stay. Age of the first valid minute (minutes; min / 10 / 25 / 50 / 75 / 90 / max percentiles): 0.4, 0.7, 0.8, 2.9, 553.6, 1128.3, 1739.4.
3. Rates taken from later snapshots: inherited from R4-01, not recomputed. The young set is the 91 markets of R4-01, whose rates (at least 50 USD a day at the first valid minute) come from snapshots of 27 Nov 15:40 and 30 Nov 20:49 UTC, so markets whose pool was removed early are invisible (survivorship, bias upward for both stays).
4. Two creation days only (26 and 27 Nov); the chronological halves are the two creation days. NET_S / NET_6 is 0.933 for the 26 Nov markets and 0.673 for the 27 Nov markets; the 26 Nov burst (20 markets in 6 events) holds 20 markets and a NET_S of +227.38 of +372.99.
   Without the burst events NET_S is +145.61 against NET_6 +205.08: ratio 0.710, under 0.80, so SHORT 2 is not met on this part alone (descriptive, not a variant);
   the per-collateral-hour ratio there is 3.15 (above 2) and KEEP_5 0.928. The verdict SHORT therefore leans on the burst for the net condition.
5. Mark (c) on a thin book: fills of the d = 0 stay whose exit bid is missing: 0 of 13 (six-hour stay: 0 of 67); so no fill was valued at the loss of the price paid and the net with such fills valued at zero is the same +372.99.
   Fills of the stay marked at (b) at a book wider than two bands: 0; at (b) with the short horizon: 0; without a book: 0. 6 of the 13 stay fills lose more than 0.10 per share at (c): the exit bid at +120 minutes
   is where the loss shows. 60 of the 91 d = 0 stays have a positive net, 3 negative, 28 zero (27 empty stays and one without reward).
6. Per collateral-hour is a flattering yardstick for a short stay: the six-hour stay ties up 9,238 USD-hours for 567 USD of reward, the short stay 1,489 USD-hours for 397 USD, but the freed collateral earns something only if another young market is quoted. The record holds young markets with rate of 50 USD a day or more on two days only
   (R4-01's account with a 200 USD budget held markets on 26 and 27 Nov only), so the capital is idle on the other days; the dollar result of the short stay is 18% under the six-hour one.
7. The cap of 120 minutes and the threshold 10 were fixed by the protocol before any number; none was tuned. The five variants of Table 3 were computed because the protocol lists them. The exit rule keeps the quote until the minute after a competitor appears; a competitor that appears and takes the first fill in the same minute is not preventable by this rule (fills in the exit minute count).
8. Fill model and reward share as in R4-01: bound C (no unseen competitors), fills as through-trades (P) or at-the-price trades (O), no queue position. With 13 fills in the short stay the fill result is noisy (-23.60 USD in all).

## Ideas, not tested

- Enter on the market-creation feed and leave on a one-sided rule (quote only the side where the band is empty).
- Use `comph` (score with the half quote standing) instead of `comp0` for the exit; the recorded books cannot show which of the two a live quoter would see.
- Exit threshold relative to the pool (score at least 10 against score at least 10 percent of the pool rate); the thresholds 1, 10 and 100 give NET_S of 341.95, 372.99 and 406.35 and a per-collateral-hour value of 0.251, 0.250 and 0.224 (Table 3): a lower threshold costs net, a higher one costs per-hour value.
- An age limit between 60 and 120 (NET_S / NET_6 falls with a shorter limit: 0.667 at 60 minutes, 0.823 at 120, 0.855 at 180; per collateral-hour 0.299, 0.250, 0.223).
- Redeploy the freed collateral at once into the next young market (R4-01's Table 4 account with an exit rule): not modelled here.
- Re-run when markets created on 28 Nov - 6 Dec are in the record, and read the reward configuration's time from the API at creation, as R4-01 already proposed.

## Files

Scripts, in order: `r1_stays.py` (stays, state machine and marks copied unchanged from R4-01, gate), `r2_analyze.py` (deciding numbers, verdict, Tables 1-5, checks), `r3_checks.py` (cross-check against R4-01, descriptive bootstrap, alternative selection), `r4_report.py` (this file).
Intermediates (git-ignored): `data/round4_r02_short_entry/` (`stays.parquet`, `fills.parquet`, `rowsq.parquet`, `configs.csv`). `out/numbers.json` holds every number above; `out/r2_analyze.log` is the run log.
