# Addendum 1 results: liquidity rewards for accounts of 200, 1,000, 5,000 and 20,000 USD

Executed by a fresh agent session on 2026-11-30, start 21:55:02 UTC, results written from 22:12 UTC (all clock times from `date -u`).
Frozen addendum: `addendum_1.md`, sha256 at start and at end `bfcd94d884b5bcc07e15e1594c2502c5e3f409fe27ae01fb490cfb2ee58658f5`
(the end value is in the last section). Choices made before the larger accounts were run: `NOTES_ADDENDUM_1.md` (22:02 UTC).
Code: `add1_sim.py` (simulator), `add1_tables.py` (tables). Small tables: `out/add1_*.csv`, `out/add1_accounts.json`.

## Summary in five lines

1. My extended simulator reproduces the 200-USD account of the main run to the cent (+163.65 and +162.05 USD a day, reporting period); with partial fills at the same size it gives +159.42 (P) and +165.81 (O).
2. Under the addendum's size rule the model gives, in USD a day (P / O): 200 account +195 / +192 (about 97% a day), 1,000 +598 / +611 (60%), 5,000 +1,643 / +1,585 (32%), 20,000 +1,785 / +1,856 (9%); by the addendum's wording all four sizes are CANDIDATE (the main run's own verdict stays INCONCLUSIVE because of the recording-gap check).
3. Dollars grow with the account up to about 5,000 USD and then stop: from 5,000 to 20,000 USD the net rises by only 9-17% while fill losses grow three to four times, and the net peaks near 10,000 USD (+1,975 / +2,006); the percent a day falls to half of the 200-USD figure at about 2,500-2,600 USD of capital.
4. The picture is the same as in the audit: 55-63% of every account's reward comes from market-days where nobody else rests in the band; remove them and the 200 / 1,000 / 5,000 / 20,000 accounts make +52 / +202 / +569 / +418 USD a day (P).
5. If a new quote in an empty band is picked off once a day (the audit's stress), the 5,000 and 20,000 accounts are about zero or negative under P (-28 and -375) and the small ones fall to +37 and +47; so the size result is an upper bound that rests on the same "no new flow, no new makers" assumption as the main run, more heavily the larger the account.

## What was done (short)

Reproduction first, then choices written, then the three larger accounts and the 200-USD account under the addendum rule, both fill models, on the
reporting period (28-29 November) and for reference on the choice period (26-27 November); then the stress variants of the audit; then a size
grid (exploratory, outside the frozen addendum) for the paragraph on where size stops helping. Placement half band and the three excluded families
are those the main run fixed on the choice period. Nothing of the main run was recomputed; the books were not replayed again. Share at a larger size is
obtained exactly from the stored share (odds scale with the multiple of the size; see NOTES_ADDENDUM_1.md, choice 1). Partial fills use the prints
the main run keeps in `data/rewards_yield_map/build/prints_<day>.s<j>.parquet`.

## Reproduction of the main run's 200-USD account (extended code, m = 1, no 2-USD rule, no 20% cap)

| run | P | O |
|---|---:|---:|
| reporting period, full fills (main run: `out/account.json`) | +163.649 (+163.65) | +162.049 (+162.05) |
| choice period, full fills | +103.120 (+103.12) | +101.320 (+101.32) |
| reporting period, partial fills | +159.42 | +165.81 |
| choice period, partial fills | +103.90 | +102.10 |

The print reconstruction (my half-minute index from the print file) matches the per-half extremes `minbid0/1` of the main run in all
7,312,320 (report) and 6,042,240 (choice) market-minute halves. My stress code gives the audit's figures on the same 200-USD main account
(Table 5; the list-only variant differs by 0.6-0.7 USD a day from the audit's, +114.77 / +112.21 against +115.4 / +112.9; cause not looked for).

## Reported

Columns: "200 main run" = frozen main account (m = 1, full fills); "200 main rule, partial" = the same with partial fills; "200 addendum rule" = the 200-USD
account under the addendum's size rule (2-USD rule, 20% cap, partial fills); then 1,000, 5,000, 20,000 (addendum rule, partial fills).
Percent a day = net / account size. Net = reward after the 1-USD rule + fill result (fills valued at settlement, else at the end mark of 30 November 05:00 UTC; 65-80% of
the fills are valued at settlement, the rest at the end mark, see `out/add1_accounts.json`). "Share" = Q_us / (Q_us + C) at the reward sample of each minute in which the account has a live quote and a positive share;
the largest share is 1.000 everywhere because in an empty band (C = 0) the account holds the whole in-band score; the row "competitors rest in the band"
therefore also shows 1.000 for the largest (a competitor with a tiny score gives 0.9999) and the median of such minutes is the informative figure. The row "largest daily reward / daily pool"
shows that the account collects 99.6% of the daily pool of a market-day at 1,000 USD and the whole pool at 5,000 and 20,000 USD (an empty band).


### Table 1. Four account sizes side by side, reporting period 28-29 November

| model P, report period | 200 main run | 200 main rule, partial | 200 addendum rule | 1,000 | 5,000 | 20,000 |
|---|---:|---:|---:|---:|---:|---:|
| USD a day (net) | 163.65 | 159.42 | 195.30 | 597.93 | 1,643.37 | 1,784.93 |
| percent a day on the account | 81.82 | 79.71 | 97.65 | 59.79 | 32.87 | 8.92 |
| reward a day (after 1-USD rule) | 189.59 | 161.82 | 199.04 | 634.94 | 1,851.95 | 2,576.55 |
| fill result a day | -25.95 | -2.40 | -3.74 | -37.01 | -208.58 | -791.62 |
| capital in use, mean (USD) | 190 | 189 | 199 | 999 | 4,998 | 19,991 |
| capital in use, peak (USD) | 192 | 190 | 200 | 1,000 | 5,000 | 20,000 |
| markets quoted | 10 | 9 | 11 | 51 | 228 | 478 |
| market-days quoted | 16 | 15 | 19 | 92 | 389 | 829 |
| share of market-days under 1 USD | 0.188 | 0.267 | 0.211 | 0.174 | 0.183 | 0.257 |
| fills (events) | 48 | 42 | 52 | 148 | 1,079 | 2,659 |
| shares filled | 1,110 | 570 | 721 | 1,837 | 17,017 | 60,921 |
| pairs completed (shares) | 480 | 253 | 308 | 658 | 7,098 | 26,227 |
| worst day (USD) | 124.37 | 115.07 | 137.22 | 411.22 | 1,003.12 | 1,144.14 |
| largest share of a market's in-band score | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 |
| median share (scored market-minutes) | 0.106 | 0.094 | 0.071 | 0.157 | 0.107 | 0.045 |
| 90th percentile share | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 |
| share of scored minutes with the whole in-band score (empty band) | 0.194 | 0.179 | 0.189 | 0.301 | 0.271 | 0.149 |
| largest share where competitors rest in the band | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 |
| median share where competitors rest in the band | 0.051 | 0.047 | 0.034 | 0.049 | 0.041 | 0.030 |
| largest daily reward / daily pool of a market-day | 0.639 | 0.639 | 0.673 | 0.996 | 1.000 | 1.000 |
| median m (entries) | 1 | 1 | 1 | 1 | 1 | 1 |
| mean m (entries) | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.58 |

| model O, report period | 200 main run | 200 main rule, partial | 200 addendum rule | 1,000 | 5,000 | 20,000 |
|---|---:|---:|---:|---:|---:|---:|
| USD a day (net) | 162.05 | 165.81 | 192.28 | 611.13 | 1,585.13 | 1,855.96 |
| percent a day on the account | 81.02 | 82.90 | 96.14 | 61.11 | 31.70 | 9.28 |
| reward a day (after 1-USD rule) | 190.58 | 184.99 | 201.06 | 652.31 | 1,787.99 | 2,445.00 |
| fill result a day | -28.54 | -19.19 | -8.78 | -41.18 | -202.86 | -589.04 |
| capital in use, mean (USD) | 190 | 189 | 199 | 999 | 4,998 | 19,988 |
| capital in use, peak (USD) | 192 | 190 | 200 | 1,000 | 5,000 | 19,995 |
| markets quoted | 10 | 9 | 11 | 51 | 228 | 479 |
| market-days quoted | 16 | 15 | 19 | 92 | 388 | 829 |
| share of market-days under 1 USD | 0.188 | 0.200 | 0.158 | 0.163 | 0.196 | 0.267 |
| fills (events) | 61 | 55 | 79 | 225 | 1,621 | 4,176 |
| shares filled | 1,370 | 710 | 913 | 2,557 | 24,442 | 89,087 |
| pairs completed (shares) | 600 | 299 | 404 | 1,019 | 10,800 | 40,026 |
| worst day (USD) | 120.40 | 114.82 | 133.40 | 431.47 | 938.31 | 1,176.84 |
| largest share of a market's in-band score | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 |
| median share (scored market-minutes) | 0.116 | 0.104 | 0.077 | 0.148 | 0.090 | 0.039 |
| 90th percentile share | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 |
| share of scored minutes with the whole in-band score (empty band) | 0.195 | 0.193 | 0.186 | 0.300 | 0.259 | 0.139 |
| largest share where competitors rest in the band | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 |
| median share where competitors rest in the band | 0.054 | 0.049 | 0.034 | 0.042 | 0.036 | 0.027 |
| largest daily reward / daily pool of a market-day | 0.639 | 0.639 | 0.673 | 0.996 | 1.000 | 1.000 |
| median m (entries) | 1 | 1 | 1 | 1 | 1 | 1 |
| mean m (entries) | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.58 |


### Table 2. The same on the choice period 26-27 November (for reference)

| model P, choice period | 200 main run | 200 main rule, partial | 200 addendum rule | 1,000 | 5,000 | 20,000 |
|---|---:|---:|---:|---:|---:|---:|
| USD a day (net) | 103.12 | 103.90 | 121.69 | 309.49 | 1,272.24 | 1,404.44 |
| percent a day on the account | 51.56 | 51.95 | 60.84 | 30.95 | 25.44 | 7.02 |
| reward a day (after 1-USD rule) | 108.32 | 107.94 | 127.11 | 326.77 | 1,303.50 | 1,500.60 |
| fill result a day | -5.19 | -4.04 | -5.42 | -17.28 | -31.26 | -96.16 |
| capital in use, mean (USD) | 190 | 190 | 200 | 995 | 4,995 | 19,989 |
| capital in use, peak (USD) | 190 | 190 | 200 | 1,000 | 5,000 | 20,000 |
| markets quoted | 8 | 8 | 11 | 42 | 70 | 151 |
| market-days quoted | 16 | 16 | 20 | 72 | 126 | 272 |
| share of market-days under 1 USD | 0.250 | 0.250 | 0.250 | 0.264 | 0.190 | 0.239 |
| fills (events) | 7 | 7 | 14 | 107 | 166 | 263 |
| shares filled | 170 | 133 | 225 | 1,744 | 5,188 | 13,521 |
| pairs completed (shares) | 20 | 20 | 61 | 674 | 1,589 | 4,493 |
| worst day (USD) | 44.88 | 46.20 | 57.45 | 254.38 | 471.58 | 703.61 |
| largest share of a market's in-band score | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 |
| median share (scored market-minutes) | 1.000 | 1.000 | 1.000 | 0.052 | 0.063 | 0.018 |
| 90th percentile share | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 |
| share of scored minutes with the whole in-band score (empty band) | 0.612 | 0.612 | 0.570 | 0.406 | 0.385 | 0.179 |
| largest share where competitors rest in the band | 0.994 | 0.994 | 0.994 | 1.000 | 1.000 | 1.000 |
| median share where competitors rest in the band | 0.005 | 0.003 | 0.005 | 0.007 | 0.013 | 0.012 |
| largest daily reward / daily pool of a market-day | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 |
| median m (entries) | 1 | 1 | 1 | 1 | 1 | 1 |
| mean m (entries) | 1.00 | 1.00 | 1.00 | 1.00 | 1.04 | 3.13 |

| model O, choice period | 200 main run | 200 main rule, partial | 200 addendum rule | 1,000 | 5,000 | 20,000 |
|---|---:|---:|---:|---:|---:|---:|
| USD a day (net) | 101.32 | 102.10 | 119.42 | 304.11 | 1,209.63 | 1,357.66 |
| percent a day on the account | 50.66 | 51.05 | 59.71 | 30.41 | 24.19 | 6.79 |
| reward a day (after 1-USD rule) | 108.32 | 107.94 | 127.38 | 326.32 | 1,295.95 | 1,490.37 |
| fill result a day | -6.99 | -5.84 | -7.96 | -22.21 | -86.32 | -132.71 |
| capital in use, mean (USD) | 190 | 190 | 200 | 995 | 4,995 | 19,989 |
| capital in use, peak (USD) | 190 | 190 | 200 | 1,000 | 5,000 | 20,000 |
| markets quoted | 8 | 8 | 11 | 42 | 70 | 151 |
| market-days quoted | 16 | 16 | 20 | 72 | 126 | 272 |
| share of market-days under 1 USD | 0.250 | 0.250 | 0.250 | 0.264 | 0.183 | 0.246 |
| fills (events) | 8 | 8 | 16 | 155 | 230 | 359 |
| shares filled | 190 | 153 | 265 | 2,644 | 7,276 | 18,802 |
| pairs completed (shares) | 20 | 20 | 61 | 1,088 | 2,712 | 6,436 |
| worst day (USD) | 41.28 | 42.60 | 53.39 | 233.76 | 346.66 | 564.80 |
| largest share of a market's in-band score | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 |
| median share (scored market-minutes) | 1.000 | 1.000 | 1.000 | 0.050 | 0.061 | 0.018 |
| 90th percentile share | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 |
| share of scored minutes with the whole in-band score (empty band) | 0.612 | 0.612 | 0.570 | 0.404 | 0.383 | 0.180 |
| largest share where competitors rest in the band | 0.994 | 0.994 | 0.994 | 1.000 | 1.000 | 1.000 |
| median share where competitors rest in the band | 0.005 | 0.003 | 0.003 | 0.006 | 0.011 | 0.012 |
| largest daily reward / daily pool of a market-day | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 |
| median m (entries) | 1 | 1 | 1 | 1 | 1 | 1 |
| mean m (entries) | 1.00 | 1.00 | 1.00 | 1.00 | 1.04 | 3.13 |


### Table 3. Verdict (wording of addendum 1)

| account | net P | net O | reward a day P / O | universe test (main run) | verdict |
|---|---:|---:|---:|---|---|
| 200 USD | 195.30 | 192.28 | 199.04 / 201.06 | t 3.65, 2539 market-days | CANDIDATE |
| 1,000 USD | 597.93 | 611.13 | 634.94 / 652.31 | t 3.65, 2539 market-days | CANDIDATE |
| 5,000 USD | 1,643.37 | 1,585.13 | 1,851.95 / 1,787.99 | t 3.65, 2539 market-days | CANDIDATE |
| 20,000 USD | 1,784.93 | 1,855.96 | 2,576.55 / 2,445.00 | t 3.65, 2539 market-days | CANDIDATE |
| 200 USD, main run (m = 1, full fills) | 163.65 | 162.05 | 189.59 / 190.58 | same | CANDIDATE (the main run's own verdict is INCONCLUSIVE: recording-gap check) |


The addendum's wording is applied as written. The universe-wide condition is taken from the main run (mean net per market-day +0.779, t 3.65, 2,539 market-days, model P).
Two things stand next to that wording and are not part of it: the main run's own verdict is INCONCLUSIVE because the pre-written recording-gap check fails (the audit
found no missing prints and called the flag a price-representation artefact), and the audit showed that the universe t of 3.65 depends on empty-band market-days
(without them +0.30, t 1.61). A CANDIDATE here allows no money, as in the main protocol.

### Table 4. Stress variants defined by the audit of the main run, not part of the frozen addendum

Reporting period 28-29 November, addendum size rule, partial fills; USD a day (percent a day on the account) as net = reward + fill result.

| account | variant | net P | reward P | fills P | net O | reward O | fills O |
|---|---|---:|---:|---:|---:|---:|---:|
| 200 | frozen addendum rule (no stress) | 195.30 (97.6%) | 199.04 | -3.74 | 192.28 (96.1%) | 201.06 | -8.78 |
| 200 | (a) market-days with competitors' median score below 10 not eligible | 52.47 (26.2%) | 72.86 | -20.39 | 43.69 (21.8%) | 63.00 | -19.31 |
| 200 | (b) pick-off: losing side of the first flat quote of each market-day filled once, judged at settlement / end mark | 36.89 (18.4%) | 52.29 | -15.40 | 30.30 (15.1%) | 50.51 | -20.21 |
| 200 | (c) (a) and (b) | 2.67 (1.3%) | 23.11 | -20.44 | -10.05 (-5.0%) | 15.11 | -25.15 |
| 200 | (b') pick-off judged by the mid 120 minutes later | 48.40 (24.2%) | 50.06 | -1.65 | 50.86 (25.4%) | 58.54 | -7.68 |
| 200 | (c') (a) and (b') | -3.39 (-1.7%) | 15.32 | -18.71 | -3.91 (-2.0%) | 14.67 | -18.57 |
| 200 | only markets still on the reward list of 30 November | 108.17 (54.1%) | 112.13 | -3.96 | 103.38 (51.7%) | 107.61 | -4.23 |
| 1,000 | frozen addendum rule (no stress) | 597.93 (59.8%) | 634.94 | -37.01 | 611.13 (61.1%) | 652.31 | -41.18 |
| 1,000 | (a) market-days with competitors' median score below 10 not eligible | 202.31 (20.2%) | 285.43 | -83.12 | 204.99 (20.5%) | 272.54 | -67.56 |
| 1,000 | (b) pick-off: losing side of the first flat quote of each market-day filled once, judged at settlement / end mark | 47.33 (4.7%) | 116.60 | -69.27 | 51.04 (5.1%) | 132.51 | -81.47 |
| 1,000 | (c) (a) and (b) | 16.66 (1.7%) | 91.43 | -74.77 | 29.68 (3.0%) | 101.00 | -71.31 |
| 1,000 | (b') pick-off judged by the mid 120 minutes later | 80.01 (8.0%) | 112.74 | -32.72 | 104.60 (10.5%) | 146.20 | -41.60 |
| 1,000 | (c') (a) and (b') | -9.03 (-0.9%) | 86.01 | -95.05 | 11.17 (1.1%) | 85.05 | -73.89 |
| 1,000 | only markets still on the reward list of 30 November | 625.15 (62.5%) | 653.90 | -28.76 | 589.54 (59.0%) | 613.27 | -23.74 |
| 5,000 | frozen addendum rule (no stress) | 1,643.37 (32.9%) | 1,851.95 | -208.58 | 1,585.13 (31.7%) | 1,787.99 | -202.86 |
| 5,000 | (a) market-days with competitors' median score below 10 not eligible | 569.26 (11.4%) | 797.55 | -228.29 | 583.82 (11.7%) | 744.54 | -160.72 |
| 5,000 | (b) pick-off: losing side of the first flat quote of each market-day filled once, judged at settlement / end mark | -27.85 (-0.6%) | 371.38 | -399.23 | 12.44 (0.2%) | 413.99 | -401.55 |
| 5,000 | (c) (a) and (b) | -4.57 (-0.1%) | 312.20 | -316.76 | 99.92 (2.0%) | 338.58 | -238.66 |
| 5,000 | (b') pick-off judged by the mid 120 minutes later | 265.05 (5.3%) | 376.14 | -111.10 | 317.97 (6.4%) | 400.67 | -82.70 |
| 5,000 | (c') (a) and (b') | 132.12 (2.6%) | 311.76 | -179.63 | 204.85 (4.1%) | 316.76 | -111.90 |
| 5,000 | only markets still on the reward list of 30 November | 1,401.27 (28.0%) | 1,479.58 | -78.30 | 1,310.49 (26.2%) | 1,350.52 | -40.03 |
| 20,000 | frozen addendum rule (no stress) | 1,784.93 (8.9%) | 2,576.55 | -791.62 | 1,855.96 (9.3%) | 2,445.00 | -589.04 |
| 20,000 | (a) market-days with competitors' median score below 10 not eligible | 417.71 (2.1%) | 1,030.31 | -612.60 | 553.95 (2.8%) | 972.88 | -418.94 |
| 20,000 | (b) pick-off: losing side of the first flat quote of each market-day filled once, judged at settlement / end mark | -374.52 (-1.9%) | 727.48 | -1,102.00 | -114.60 (-0.6%) | 785.72 | -900.31 |
| 20,000 | (c) (a) and (b) | -339.60 (-1.7%) | 429.08 | -768.68 | -146.24 (-0.7%) | 457.09 | -603.33 |
| 20,000 | (b') pick-off judged by the mid 120 minutes later | 258.07 (1.3%) | 724.07 | -466.00 | 400.00 (2.0%) | 760.33 | -360.33 |
| 20,000 | (c') (a) and (b') | 75.78 (0.4%) | 407.16 | -331.37 | 226.74 (1.1%) | 429.34 | -202.61 |
| 20,000 | only markets still on the reward list of 30 November | 1,459.84 (7.3%) | 1,675.05 | -215.20 | 1,394.30 (7.0%) | 1,540.57 | -146.27 |


How to read it. (a) removes market-days whose competitors' median score is below 10: the account's reward falls by 63% (200), 55% (1,000), 57% (5,000) and 60% (20,000) (P).
(b) fills the losing side of the first flat quote of each market-day once, in full size, at our price, with no reward in that minute, as `audit/a8_account.py` mode `adverse`
(side judged at settlement or end mark); (b') judges the side by the mid 120 minutes later (audit finding 11 gives both). (c) = (a) with (b). The list-only row keeps
markets present on the reward list of 30 November (audit finding 12). These are stress variants defined by the audit, not part of the frozen addendum; no verdict is attached to them.

### Table 5. Test of the stress code: the 200-USD main account (m = 1, full fills) against the audit's figures

| variant | my P | audit P | my O | audit O |
|---|---:|---:|---:|---:|
| none | 163.65 | +163.64 | 162.05 | +162.05 |
| thin | 66.28 | +66.2 | 54.30 | +54.4 |
| adv | 15.15 | +15.2 | 16.09 | +16.1 |
| thin_adv | -6.63 | -6.6 | -4.61 | -4.5 |
| inlist | 114.77 | +115.4 | 112.21 | +112.9 |


### Table 6. Size curve, reporting period (addendum rule, partial fills; sizes other than 200 / 1,000 / 5,000 / 20,000 are exploratory, not part of the frozen addendum)

| account | net P | pct P | reward P | fill result P | markets P | net O | pct O | reward O | fill result O |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 200 | 195.30 | 97.6 | 199.04 | -3.74 | 11 | 192.28 | 96.1 | 201.06 | -8.78 |
| 300 | 202.47 | 67.5 | 211.45 | -8.99 | 13 | 208.92 | 69.6 | 235.02 | -26.10 |
| 500 | 299.25 | 59.8 | 318.54 | -19.29 | 26 | 304.84 | 61.0 | 333.23 | -28.38 |
| 750 | 434.85 | 58.0 | 464.41 | -29.56 | 38 | 446.82 | 59.6 | 483.57 | -36.75 |
| 1,000 | 597.93 | 59.8 | 634.94 | -37.01 | 51 | 611.13 | 61.1 | 652.31 | -41.18 |
| 1,500 | 846.27 | 56.4 | 901.64 | -55.37 | 75 | 827.77 | 55.2 | 885.39 | -57.62 |
| 2,000 | 1,062.79 | 53.1 | 1,139.50 | -76.71 | 104 | 1,057.86 | 52.9 | 1,132.62 | -74.76 |
| 3,000 | 1,391.73 | 46.4 | 1,530.40 | -138.67 | 159 | 1,337.22 | 44.6 | 1,480.57 | -143.35 |
| 4,000 | 1,482.24 | 37.1 | 1,664.86 | -182.63 | 190 | 1,439.01 | 36.0 | 1,616.94 | -177.93 |
| 5,000 | 1,643.37 | 32.9 | 1,851.95 | -208.58 | 228 | 1,585.13 | 31.7 | 1,787.99 | -202.86 |
| 7,500 | 1,949.53 | 26.0 | 2,274.44 | -324.91 | 330 | 1,933.21 | 25.8 | 2,190.08 | -256.88 |
| 10,000 | 1,974.77 | 19.7 | 2,435.96 | -461.19 | 391 | 2,006.29 | 20.1 | 2,330.88 | -324.59 |
| 20,000 | 1,784.93 | 8.9 | 2,576.55 | -791.62 | 478 | 1,855.96 | 9.3 | 2,445.00 | -589.04 |
| 50,000 | 1,806.33 | 3.6 | 2,767.82 | -961.48 | 591 | 1,956.16 | 3.9 | 2,636.53 | -680.38 |
| 100,000 | 1,625.36 | 1.6 | 2,919.25 | -1,293.89 | 673 | 1,760.41 | 1.8 | 2,782.22 | -1,021.81 |
| 250,000 | 786.95 | 0.3 | 3,138.79 | -2,351.84 | 763 | 488.01 | 0.2 | 3,001.80 | -2,513.79 |


## Where a larger account stops helping

The pools of thin markets are finite and the model pays a market at most its daily pool: already at 1,000 USD the account collects 99.6% of the daily pool of a
market-day, at 5,000 and 20,000 USD the whole pool of at least one. A market-day with an empty band pays its whole pool to the first quote that sits in the band, and
a second dollar in the same market adds nothing there; extra capital therefore goes to markets where competitors rest (the median share where competitors rest is 3-5% at every size,
3.0% at 20,000 USD) and to more and more markets (11 / 51 / 228 / 478 markets at 200 / 1,000 / 5,000 / 20,000 USD, 763 at 250,000), each earning less per dollar. From 5,000 to 20,000 USD the
reward rises by 39% (P: 1,852 to 2,577) or 37% (O) while the fill result grows from -209 to -792 (P) and from -203 to -589 (O), so the net rises by 9% (P) or 17% (O) for four times the capital,
and the 10,000-USD account (+1,975 / +2,006) is already at the plateau that lasts to 50,000 USD (+1,806 / +1,956); at 100,000 USD it is +1,625 / +1,760 and at 250,000 USD +787 / +488, because the reward
saturates near 3,000 USD a day (about 3% of the 110,000 USD a day of pools in the universe) while fill losses keep growing. The model never runs out of places to put capital (the
reserve rule fills the budget at every size, capital in use is 99-100% of it), so the question is what the next dollar earns: the percent a day falls from 96-98% at 200 USD to 60-61% at 1,000 USD, 32-33% at 5,000 USD and
9% at 20,000 USD, and it **halves relative to the 200-USD account at about 2,600 USD (P) and 2,500 USD (O) of capital** (Table 7). The 200-USD figure is itself the top of the curve, held in 11 markets of which two
carry most of it (PSOE Toledo +122 and US gas +87 USD over the two days); against the 500-1,000-USD level of about 60% a day the percent halves at about 6,000 USD (P) and 5,400 USD (O). On the choice period the same curve is lower and
falls faster: 61% a day at 200 USD, 31% at 1,000, 25% at 5,000, 7% at 20,000 (P), so there the percent halves at about 1,000 USD. In dollars a day the model's account stops growing between 5,000 and 10,000 USD; under the audit's
thin-band exclusion the net is +569 / +584 at 5,000 and +418 / +554 at 20,000 USD, so the plateau starts at 5,000 USD there, and under the pick-off judged at settlement the 5,000 and 20,000 accounts earn about zero or lose (P / O: -28 / +12 and -375 / -115 USD a day; judged by the 120-minute mid they keep +265 / +318 and +258 / +400). All of this is a model on recorded books with no reaction of other makers; the larger the quote, the less that assumption holds.

## What this cannot tell

Everything the main protocol lists, and the one thing the addendum adds: a larger resting quote is more visible, and how other makers and takers react to it is not in recorded data. In the model
the 20,000-USD account holds the whole in-band score in about 14-15% of its scored minutes and has a median share of 3-4.5% over all of them; a real account of that size would be seen. Further limits of this run:

- Partial fills use the print sizes of the archive; a print that fills us would also have been shared with makers ahead in the queue (models P and O bracket this only for the price test, not for the size).
- A side that was partly filled stops being quoted from the next minute (the closing side only, reduce-only size); with both sides live at different remaining sizes within one minute the split of the score between the sides is approximated (NOTES_ADDENDUM_1.md, choice 5). The effect on the reported figures was not measured separately.
- 28-29 November pools rest to a large part on the 27 November configuration (audit); 91% of the 200-USD account's reward of the main run came from markets not on the 30 November list. The list-only row shows what is left; at 20,000 USD it is +1,460 / +1,394 (7.3% / 7.0% a day).
- Two reporting days only (16-19 market-days at 200 USD, 829 at 20,000 USD); the day-to-day spread is large (200-USD account net +253 on 28 November, +137 on 29 November).
- The 200-USD account under the addendum rule earns more than the main account (+195 against +164) although the median m is 1: the 2-USD estimate and the 20% cap change which markets are taken, not the size.
  This difference is a selection effect of one rule on two days and is not evidence for the rule.
- The size grid and the 50,000-250,000 USD runs are exploratory and outside the frozen addendum.

## Process notes

- All simulation runs were repeated once after two output columns were added (share of scored minutes with the whole band, largest daily reward against the pool); the 104 job results of both passes were compared and are identical to 1e-9 on net, reward, fills, markets, capital and median share.
- During the repeat the container reported that some process was killed for lack of memory (shared limit); all 104 job files were present afterwards and each file is written only after its job ends, so none is partial. No job was run twice with different logic.
- Two worker processes at most, each holding one period (about 0.7 GB); no network request was made; no commit, no push, no git command; nothing under `audit/`, `protocol.md`, `addendum_1.md`, `results.md`, `audit.md` was edited; `latency/` and `codex/release-race` not read.

## Files

- `studies/gaps/rewards_yield_map/add1_sim.py`, `add1_tables.py`, `NOTES_ADDENDUM_1.md`, `addendum_1_results.md`
- `out/add1_runs.csv` (every run, one row), `out/add1_accounts.json` (same with daily tables), `out/add1_stress.csv`, `out/add1_curve.csv`, `out/add1_halving.json`
- `data/rewards_yield_map/add1/job_*.json` (104 runs), `add1/tables.md`, `add1_*.log`

## Hashes and clock

- addendum_1.md sha256 at start (21:55:02 UTC): `bfcd94d884b5bcc07e15e1594c2502c5e3f409fe27ae01fb490cfb2ee58658f5`
- addendum_1.md sha256 at end (Mon Nov 30 22:11:14 UTC 2026): `bfcd94d884b5bcc07e15e1594c2502c5e3f409fe27ae01fb490cfb2ee58658f5`
- protocol.md sha256 at end (not edited by me): `5ae36626d55c4b28d6a05e2ef036b949da832905a6eedee20b9ce58c32c24cdb`
- start 21:55:02 UTC, end Mon Nov 30 22:11:14 UTC 2026; no background process left running; no network request; I made no commit and no push (the repository history shows add1_sim.py inside a work-in-progress commit by another agent, 7594bd8).
