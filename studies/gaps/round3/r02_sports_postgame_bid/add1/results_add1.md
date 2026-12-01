# R3-02 addendum 1: the same resting bid for larger accounts, yield on capital: results

**Label: WORTH A PAPER RUN. Reading T2 decides (the 5 s match check passes: 971 of 1051 = 92.4%). 6 of 32 grid cells reach the label's conditions (yield >= 0.10% a day, >= 30 orders with a fill, both halves above 0), the best at 1000 USD, 50 USD per order, level 0.995: 3.541 USD a day, 0.354% a day on the account size, 49 filled orders. The cell whose live-equivalent capital need is below its account size (Table 11) is 5000 USD, 50 USD per order, level 0.995: 6.671 USD a day, 0.133% a day, 103 filled orders; the 1,000 USD cells would be capital-bound live. This is the label of a rule applied to the best of 32 cells on a sample of 125 hours; it is not a verdict on the registry entry, whose KILL stands.**

Executor of addendum 1. Started 2026-12-01 02:51:56 UTC; finished 2026-12-01 02:59:09 UTC (`date -u`). Frozen files, sha256 at the start and at the end (identical):

```
start 82dec01001e30372f09a79f2f27fe7e95da88add9d6c64f8dc5b01279d9ac842  addendum_1.md
start cd01a3dd5b14c4b7dac770ce2bb0ba01555b06828aa6f9e29a8725979e2fd31f  protocol.md
end   82dec01001e30372f09a79f2f27fe7e95da88add9d6c64f8dc5b01279d9ac842  addendum_1.md
end   cd01a3dd5b14c4b7dac770ce2bb0ba01555b06828aa6f9e29a8725979e2fd31f  protocol.md
```

Everything is computed from the main run's files on disk (stage-1 event records, 37 + 601 data-API tapes); nothing was fetched. `NOTES_ADD1.md` was frozen (`NOTES_ADD1.frozen.md`) before any number for an account above 200 USD; deviations are in the last section.

## Order of work and the three gates

1. **Reproduction of the main run (T1, 200 USD, 50 USD per order): reproduced exactly.** 0.781 / 0.601 / 0.434 / 0.254 USD a day at 0.990 / 0.995 / 0.997 / 0.999 (target 0.781 / 0.601 / 0.434 / 0.254). Halves, orders taken and filled, and the bootstrap interval (0.116 to 1.623 at 0.990) of the main run are reproduced as well (table below).
2. **Tape match check, 5 s window, 20 validation markets of the main run:** 971 of 1051 API trades inside the coverage match an archive print = **92.39%** (bar 90%). At 2 s the same code gives 482 of 1051 = 45.86% (the main run's 482 / 1,051, reproduced). On receive time instead of venue time: 504 at 2 s, 961 = 91.44% at 5 s. With the side field compared as well: 971. Markets at or above 90% on their own: 14 of 20 (per-market median 95.2%). Archive prints: 1043; API trades: 1051.
   **Reading that holds: T2.** T2 is valid (share >= 90%), so T2 decides and T1 is the main run's reading, shown beside it.
3. Every cell of the addendum under both readings, then the numbers below. Tables for the deciding reading come first.

## Table 1. All cells, deciding reading T2 (A1 to A4)

D3-style scaling as in the main run (Part S and Part F scaled separately, then summed). Yield = USD a day / account size; for the unlimited account / its peak capital (a sample quantity, see the last section). Bootstrap over games, 2,000 draws, seed 7, percentiles 5 and 95 (of D3, divided by the same base). 'taken / placed': orders the account took against orders that passed the tick, cross and closed-first checks. Skipped for capital = share of placed orders not taken. Losing fills: filled orders whose side lost (their cost is inside A1). Halves: alive events sorted by q, first half / second half, scaled, from one account run; the two sum to A1.

| account | order USD | level | A1 USD a day | yield % a day (bootstrap 5-95) | A2 orders taken | with a fill | filled USD | peak capital USD | skipped for capital | A3 losing fills / cost USD | A4 half 1 | half 2 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1000 | 50 | 0.990 | 3.662 | 0.366 (0.217 to 0.525) | 2011 / 4934 placed | 18 | 844.47 | 1000 | 59.2% | 0 / 0.00 | 1.322 | 2.340 |
| 1000 | 50 | 0.995 | 3.541 | 0.354 (0.252 to 0.464) | 1997 / 4830 placed | 49 | 1880.99 | 1000 | 58.7% | 0 / 0.00 | 1.380 | 2.161 |
| 1000 | 50 | 0.997 | 1.867 | 0.187 (0.130 to 0.252) | 1993 / 4786 placed | 45 | 1716.49 | 1000 | 58.4% | 0 / 0.00 | 0.796 | 1.070 |
| 1000 | 50 | 0.999 | 0.818 | 0.082 (0.061 to 0.104) | 1955 / 4527 placed | 69 | 2574.82 | 1000 | 56.8% | 0 / 0.00 | 0.354 | 0.464 |
| 1000 | 200 | 0.990 | 5.387 | 0.539 (0.209 to 0.914) | 615 / 4934 placed | 9 | 1357.93 | 1000 | 87.5% | 0 / 0.00 | 1.428 | 3.960 |
| 1000 | 200 | 0.995 | 4.361 | 0.436 (0.243 to 0.662) | 620 / 4830 placed | 21 | 2598.21 | 1000 | 87.2% | 0 / 0.00 | 1.481 | 2.879 |
| 1000 | 200 | 0.997 | 2.883 | 0.288 (0.164 to 0.439) | 619 / 4786 placed | 22 | 3040.36 | 1000 | 87.1% | 0 / 0.00 | 0.949 | 1.934 |
| 1000 | 200 | 0.999 | 1.606 | 0.161 (0.102 to 0.227) | 615 / 4527 placed | 29 | 4350.09 | 1000 | 86.4% | 0 / 0.00 | 0.610 | 0.996 |
| 5000 | 50 | 0.990 | 5.105 | 0.102 (0.067 to 0.140) | 4724 / 4934 placed | 29 | 1361.19 | 5000 | 4.3% | 0 / 0.00 | 1.616 | 3.490 |
| 5000 | 50 | 0.995 | 6.671 | 0.133 (0.105 to 0.162) | 4642 / 4830 placed | 103 | 4101.52 | 5000 | 3.9% | 0 / 0.00 | 2.777 | 3.895 |
| 5000 | 50 | 0.997 | 3.877 | 0.078 (0.061 to 0.095) | 4601 / 4786 placed | 100 | 3992.38 | 5000 | 3.9% | 0 / 0.00 | 1.719 | 2.157 |
| 5000 | 50 | 0.999 | 1.460 | 0.029 (0.024 to 0.035) | 4398 / 4527 placed | 135 | 5241.00 | 5000 | 2.8% | 0 / 0.00 | 0.658 | 0.802 |
| 5000 | 200 | 0.990 | 11.752 | 0.235 (0.134 to 0.348) | 2357 / 4934 placed | 18 | 2603.32 | 5000 | 52.2% | 0 / 0.00 | 3.926 | 7.826 |
| 5000 | 200 | 0.995 | 12.620 | 0.252 (0.175 to 0.337) | 2339 / 4830 placed | 54 | 6503.41 | 5000 | 51.6% | 0 / 0.00 | 4.469 | 8.150 |
| 5000 | 200 | 0.997 | 6.629 | 0.133 (0.091 to 0.180) | 2332 / 4786 placed | 51 | 6020.10 | 5000 | 51.3% | 0 / 0.00 | 2.607 | 4.022 |
| 5000 | 200 | 0.999 | 3.166 | 0.063 (0.046 to 0.081) | 2282 / 4527 placed | 78 | 9794.42 | 5004 | 49.6% | 0 / 0.00 | 1.270 | 1.896 |
| 20000 | 50 | 0.990 | 5.105 | 0.026 (0.017 to 0.035) | 4934 / 4934 placed | 29 | 1361.19 | 8100 | 0.0% | 0 / 0.00 | 1.616 | 3.490 |
| 20000 | 50 | 0.995 | 6.688 | 0.033 (0.026 to 0.041) | 4830 / 4830 placed | 104 | 4123.85 | 8100 | 0.0% | 0 / 0.00 | 2.794 | 3.895 |
| 20000 | 50 | 0.997 | 3.887 | 0.019 (0.015 to 0.024) | 4786 / 4786 placed | 101 | 4014.75 | 8100 | 0.0% | 0 / 0.00 | 1.730 | 2.157 |
| 20000 | 50 | 0.999 | 1.464 | 0.007 (0.006 to 0.009) | 4527 / 4527 placed | 137 | 5269.51 | 7050 | 0.0% | 0 / 0.00 | 0.662 | 0.802 |
| 20000 | 200 | 0.990 | 16.825 | 0.084 (0.054 to 0.117) | 4724 / 4934 placed | 29 | 4274.70 | 20000 | 4.3% | 0 / 0.00 | 4.971 | 11.853 |
| 20000 | 200 | 0.995 | 22.655 | 0.113 (0.088 to 0.140) | 4642 / 4830 placed | 103 | 13064.87 | 20000 | 3.9% | 0 / 0.00 | 9.613 | 13.042 |
| 20000 | 200 | 0.997 | 13.182 | 0.066 (0.051 to 0.082) | 4601 / 4786 placed | 100 | 12752.00 | 20000 | 3.9% | 0 / 0.00 | 6.094 | 7.088 |
| 20000 | 200 | 0.999 | 4.888 | 0.024 (0.019 to 0.030) | 4398 / 4527 placed | 135 | 16969.72 | 20000 | 2.8% | 0 / 0.00 | 2.128 | 2.759 |
| unlimited | 50 | 0.990 | 5.105 | 0.063 (0.042 to 0.086) | 4934 / 4934 placed | 29 | 1361.19 | 8100 | 0.0% | 0 / 0.00 | 1.616 | 3.490 |
| unlimited | 50 | 0.995 | 6.688 | 0.083 (0.065 to 0.100) | 4830 / 4830 placed | 104 | 4123.85 | 8100 | 0.0% | 0 / 0.00 | 2.794 | 3.895 |
| unlimited | 50 | 0.997 | 3.887 | 0.048 (0.038 to 0.059) | 4786 / 4786 placed | 101 | 4014.75 | 8100 | 0.0% | 0 / 0.00 | 1.730 | 2.157 |
| unlimited | 50 | 0.999 | 1.464 | 0.021 (0.017 to 0.025) | 4527 / 4527 placed | 137 | 5269.51 | 7050 | 0.0% | 0 / 0.00 | 0.662 | 0.802 |
| unlimited | 200 | 0.990 | 16.825 | 0.052 (0.033 to 0.072) | 4934 / 4934 placed | 29 | 4274.70 | 32400 | 0.0% | 0 / 0.00 | 4.971 | 11.853 |
| unlimited | 200 | 0.995 | 22.672 | 0.070 (0.054 to 0.087) | 4830 / 4830 placed | 104 | 13087.19 | 32400 | 0.0% | 0 / 0.00 | 9.630 | 13.042 |
| unlimited | 200 | 0.997 | 13.193 | 0.041 (0.032 to 0.051) | 4786 / 4786 placed | 101 | 12774.37 | 32400 | 0.0% | 0 / 0.00 | 6.105 | 7.088 |
| unlimited | 200 | 0.999 | 4.892 | 0.017 (0.014 to 0.021) | 4527 / 4527 placed | 137 | 16998.23 | 28200 | 0.0% | 0 / 0.00 | 2.133 | 2.759 |

The 200 USD account (check cells, not part of the grid) under the same reading:

| account | order USD | level | A1 USD a day | yield % a day (bootstrap 5-95) | A2 orders taken | with a fill | filled USD | peak capital USD | skipped for capital | A3 losing fills / cost USD | A4 half 1 | half 2 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 200 | 50 | 0.990 | 1.522 | 0.761 (0.282 to 1.280) | 504 / 4934 placed | 8 | 369.76 | 200 | 89.8% | 0 / 0.00 | 0.294 | 1.228 |
| 200 | 50 | 0.995 | 1.239 | 0.619 (0.342 to 0.923) | 507 / 4830 placed | 18 | 681.75 | 200 | 89.5% | 0 / 0.00 | 0.425 | 0.813 |
| 200 | 50 | 0.997 | 0.809 | 0.404 (0.229 to 0.615) | 506 / 4786 placed | 19 | 794.00 | 200 | 89.4% | 0 / 0.00 | 0.248 | 0.561 |
| 200 | 50 | 0.999 | 0.425 | 0.212 (0.133 to 0.298) | 503 / 4527 placed | 26 | 1079.01 | 200 | 88.9% | 0 / 0.00 | 0.177 | 0.248 |
| 200 | 200 | 0.990 | 1.592 | 0.796 (0.151 to 1.778) | 126 / 4934 placed | 3 | 564.69 | 200 | 97.4% | 0 / 0.00 | 0.000 | 1.592 |
| 200 | 200 | 0.995 | 1.422 | 0.711 (0.101 to 1.488) | 131 / 4830 placed | 6 | 663.64 | 200 | 97.3% | 0 / 0.00 | 0.121 | 1.301 |
| 200 | 200 | 0.997 | 0.913 | 0.457 (0.088 to 0.929) | 130 / 4786 placed | 6 | 847.36 | 200 | 97.3% | 0 / 0.00 | 0.134 | 0.780 |
| 200 | 200 | 0.999 | 0.690 | 0.345 (0.143 to 0.579) | 129 / 4527 placed | 13 | 1574.73 | 200 | 97.2% | 0 / 0.00 | 0.337 | 0.353 |

## Table 2. Label conditions, reading T2

Cells of the grid (1,000, 5,000, 20,000, unlimited) with yield >= 0.10% a day, >= 30 orders with a fill and both halves above 0:

| account | order USD | level | yield % | filled orders | half 1 | half 2 | bootstrap p5 of yield % | top-3 games' share of net | taken orders without a tape |
|---|---|---|---|---|---|---|---|---|---|
| 1000 | 50 | 0.995 | 0.354 | 49 | 1.380 | 2.161 | 0.252 | 0.12 | 1010 of 1997 |
| 1000 | 50 | 0.997 | 0.187 | 45 | 0.796 | 1.070 | 0.130 | 0.14 | 1005 of 1993 |
| 5000 | 50 | 0.995 | 0.133 | 103 | 2.777 | 3.895 | 0.105 | 0.07 | 2905 of 4642 |
| 5000 | 200 | 0.995 | 0.252 | 54 | 4.469 | 8.150 | 0.175 | 0.14 | 1236 of 2339 |
| 5000 | 200 | 0.997 | 0.133 | 51 | 2.607 | 4.022 | 0.091 | 0.16 | 1233 of 2332 |
| 20000 | 200 | 0.995 | 0.113 | 103 | 9.613 | 13.042 | 0.088 | 0.08 | 2905 of 4642 |

Highest yield of any grid cell: 0.539% a day. Grid cells at or above 0.05% a day: 22 of 32. Under the other reading (T1) the label would be **WORTH A PAPER RUN** with 6 qualifying cells (1000/50/0.995, 1000/50/0.997, 5000/50/0.995, 5000/200/0.995, 5000/200/0.997, 20000/200/0.995), best yield 0.368%. If the 200 USD cells were counted in the clause 'no cell reaches 0.05% a day', that clause could not hold (the 200 USD account at 0.990 and 50 USD yields 0.761% a day); the label does not depend on it because a WORTH label is reached first.

Selection: the label asks for 'some cell'; it is the maximum over 32 grid cells. The unlimited-account cells do not qualify at any level because their yield is divided by the sample peak capital (7,050 to 32,400 USD); the qualifying cells are accounts of 1,000 to 20,000 USD at 0.995 and 0.997.

## Table 3. The other reading (T1), all cells (information)

| account | order USD | level | A1 USD a day | yield % a day (bootstrap 5-95) | A2 orders taken | with a fill | filled USD | peak capital USD | skipped for capital | A3 losing fills / cost USD | A4 half 1 | half 2 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1000 | 50 | 0.990 | 3.074 | 0.307 (0.172 to 0.464) | 2228 / 4932 placed | 16 | 744.48 | 1000 | 54.8% | 0 / 0.00 | 1.322 | 1.752 |
| 1000 | 50 | 0.995 | 3.549 | 0.355 (0.252 to 0.461) | 2210 / 4828 placed | 52 | 1975.16 | 1003 | 54.2% | 0 / 0.00 | 1.805 | 1.745 |
| 1000 | 50 | 0.997 | 1.924 | 0.192 (0.135 to 0.254) | 2205 / 4784 placed | 50 | 1877.86 | 1003 | 53.9% | 0 / 0.00 | 1.104 | 0.821 |
| 1000 | 50 | 0.999 | 0.739 | 0.074 (0.055 to 0.094) | 2143 / 4525 placed | 68 | 2569.50 | 1000 | 52.6% | 0 / 0.00 | 0.354 | 0.385 |
| 1000 | 200 | 0.990 | 3.677 | 0.368 (0.104 to 0.712) | 677 / 4932 placed | 5 | 771.23 | 1000 | 86.3% | 0 / 0.00 | 2.082 | 1.595 |
| 1000 | 200 | 0.995 | 2.225 | 0.222 (0.080 to 0.408) | 679 / 4828 placed | 13 | 1130.22 | 1000 | 85.9% | 0 / 0.00 | 1.372 | 0.853 |
| 1000 | 200 | 0.997 | 1.541 | 0.154 (0.061 to 0.273) | 677 / 4784 placed | 14 | 1388.62 | 1000 | 85.8% | 0 / 0.00 | 0.822 | 0.719 |
| 1000 | 200 | 0.999 | 0.842 | 0.084 (0.044 to 0.132) | 669 / 4525 placed | 23 | 2501.12 | 1000 | 85.2% | 0 / 0.00 | 0.406 | 0.436 |
| 5000 | 50 | 0.990 | 4.147 | 0.083 (0.052 to 0.118) | 4858 / 4932 placed | 25 | 1161.21 | 5000 | 1.5% | 0 / 0.00 | 1.322 | 2.825 |
| 5000 | 50 | 0.995 | 5.960 | 0.119 (0.094 to 0.146) | 4757 / 4828 placed | 96 | 3819.68 | 5000 | 1.5% | 0 / 0.00 | 2.540 | 3.420 |
| 5000 | 50 | 0.997 | 3.481 | 0.070 (0.054 to 0.086) | 4713 / 4784 placed | 94 | 3727.67 | 5000 | 1.5% | 0 / 0.00 | 1.608 | 1.873 |
| 5000 | 50 | 0.999 | 1.256 | 0.025 (0.020 to 0.030) | 4462 / 4525 placed | 125 | 4701.62 | 5000 | 1.4% | 0 / 0.00 | 0.579 | 0.677 |
| 5000 | 200 | 0.990 | 10.882 | 0.218 (0.120 to 0.335) | 2602 / 4932 placed | 17 | 2565.26 | 5000 | 47.2% | 0 / 0.00 | 4.580 | 6.302 |
| 5000 | 200 | 0.995 | 14.046 | 0.281 (0.199 to 0.369) | 2577 / 4828 placed | 62 | 7546.98 | 5003 | 46.6% | 0 / 0.00 | 7.118 | 6.927 |
| 5000 | 200 | 0.997 | 7.508 | 0.150 (0.105 to 0.198) | 2569 / 4784 placed | 59 | 7070.81 | 5003 | 46.3% | 0 / 0.00 | 4.223 | 3.284 |
| 5000 | 200 | 0.999 | 2.640 | 0.053 (0.039 to 0.068) | 2497 / 4525 placed | 77 | 9054.78 | 5004 | 44.8% | 0 / 0.00 | 1.220 | 1.420 |
| 20000 | 50 | 0.990 | 4.147 | 0.021 (0.013 to 0.030) | 4932 / 4932 placed | 25 | 1161.21 | 7150 | 0.0% | 0 / 0.00 | 1.322 | 2.825 |
| 20000 | 50 | 0.995 | 5.977 | 0.030 (0.023 to 0.037) | 4828 / 4828 placed | 97 | 3842.00 | 7100 | 0.0% | 0 / 0.00 | 2.557 | 3.420 |
| 20000 | 50 | 0.997 | 3.491 | 0.017 (0.014 to 0.021) | 4784 / 4784 placed | 95 | 3750.05 | 7100 | 0.0% | 0 / 0.00 | 1.618 | 1.873 |
| 20000 | 50 | 0.999 | 1.260 | 0.006 (0.005 to 0.008) | 4525 / 4525 placed | 127 | 4730.13 | 7050 | 0.0% | 0 / 0.00 | 0.584 | 0.677 |
| 20000 | 200 | 0.990 | 14.375 | 0.072 (0.043 to 0.104) | 4858 / 4932 placed | 25 | 3710.23 | 20000 | 1.5% | 0 / 0.00 | 4.580 | 9.795 |
| 20000 | 200 | 0.995 | 20.539 | 0.103 (0.079 to 0.128) | 4757 / 4828 placed | 96 | 12192.10 | 20000 | 1.5% | 0 / 0.00 | 9.067 | 11.472 |
| 20000 | 200 | 0.997 | 11.944 | 0.060 (0.045 to 0.075) | 4713 / 4784 placed | 94 | 11895.48 | 20000 | 1.5% | 0 / 0.00 | 5.797 | 6.147 |
| 20000 | 200 | 0.999 | 4.061 | 0.020 (0.016 to 0.025) | 4462 / 4525 placed | 125 | 14708.26 | 20000 | 1.4% | 0 / 0.00 | 1.893 | 2.169 |
| unlimited | 50 | 0.990 | 4.147 | 0.058 (0.037 to 0.083) | 4932 / 4932 placed | 25 | 1161.21 | 7150 | 0.0% | 0 / 0.00 | 1.322 | 2.825 |
| unlimited | 50 | 0.995 | 5.977 | 0.084 (0.066 to 0.103) | 4828 / 4828 placed | 97 | 3842.00 | 7100 | 0.0% | 0 / 0.00 | 2.557 | 3.420 |
| unlimited | 50 | 0.997 | 3.491 | 0.049 (0.038 to 0.060) | 4784 / 4784 placed | 95 | 3750.05 | 7100 | 0.0% | 0 / 0.00 | 1.618 | 1.873 |
| unlimited | 50 | 0.999 | 1.260 | 0.018 (0.014 to 0.022) | 4525 / 4525 placed | 127 | 4730.13 | 7050 | 0.0% | 0 / 0.00 | 0.584 | 0.677 |
| unlimited | 200 | 0.990 | 14.375 | 0.050 (0.030 to 0.073) | 4932 / 4932 placed | 25 | 3710.23 | 28600 | 0.0% | 0 / 0.00 | 4.580 | 9.795 |
| unlimited | 200 | 0.995 | 20.556 | 0.072 (0.056 to 0.090) | 4828 / 4828 placed | 97 | 12214.43 | 28400 | 0.0% | 0 / 0.00 | 9.084 | 11.472 |
| unlimited | 200 | 0.997 | 11.954 | 0.042 (0.032 to 0.053) | 4784 / 4784 placed | 95 | 11917.85 | 28400 | 0.0% | 0 / 0.00 | 5.807 | 6.147 |
| unlimited | 200 | 0.999 | 4.066 | 0.014 (0.011 to 0.018) | 4525 / 4525 placed | 127 | 14736.77 | 28200 | 0.0% | 0 / 0.00 | 1.897 | 2.169 |

Same orders, same queue, same cash model; T1 ends every order at the end of its recorded hour (archive prints only). T2 adds data-API trades after the hour where a tape is on disk; orders without a tape keep their long capital lock and get archive fills only.

## Table 4. Check against the main run, 200 USD account, T1 (main run's numbers in the last column)

| level | order USD | D3 here | main run | halves here | orders with a fill | bootstrap p5 / p95 (50 USD) |
|---|---|---|---|---|---|---|
| 0.990 | 50 | 0.781 | 0.781 | 0.294 / 0.487 | 4 | 0.116 / 1.623 |
| 0.995 | 50 | 0.601 | 0.601 | 0.301 / 0.301 | 12 | 0.235 / 1.024 |
| 0.997 | 50 | 0.434 | 0.434 | 0.180 / 0.254 | 13 | 0.180 / 0.731 |
| 0.999 | 50 | 0.254 | 0.254 | 0.123 / 0.130 | 22 | 0.142 / 0.383 |
| 0.990 | 200 | 1.348 | 1.348 | 1.046 / 0.302 | 2 | - |
| 0.995 | 200 | 0.809 | 0.809 | 0.658 / 0.151 | 5 | - |
| 0.997 | 200 | 0.485 | 0.485 | 0.394 / 0.091 | 5 | - |
| 0.999 | 200 | 0.316 | 0.316 | 0.309 / 0.007 | 11 | - |

## Table 5. Part S and Part F, USD a day and yield (reading T2, 50 USD per order; 200 USD per order in the csv)

Each part's net is scaled with its own factor (S 0.15157, F 0.58227 USD a day per USD of sample net). Yield = part's USD a day / account size (unlimited: / peak capital of the whole cell). The parts are not accounts of their own.

| account | level | S USD a day | S yield % | F USD a day | F yield % | total |
|---|---|---|---|---|---|---|
| 1000 | 0.990 | 0.459 | 0.0459 | 3.203 | 0.3203 | 3.662 |
| 1000 | 0.995 | 0.691 | 0.0691 | 2.850 | 0.2850 | 3.541 |
| 1000 | 0.997 | 0.401 | 0.0401 | 1.465 | 0.1465 | 1.867 |
| 1000 | 0.999 | 0.240 | 0.0240 | 0.578 | 0.0578 | 0.818 |
| 5000 | 0.990 | 1.021 | 0.0204 | 4.085 | 0.0817 | 5.105 |
| 5000 | 0.995 | 1.875 | 0.0375 | 4.796 | 0.0959 | 6.671 |
| 5000 | 0.997 | 1.097 | 0.0219 | 2.779 | 0.0556 | 3.877 |
| 5000 | 0.999 | 0.561 | 0.0112 | 0.898 | 0.0180 | 1.460 |
| 20000 | 0.990 | 1.021 | 0.0051 | 4.085 | 0.0204 | 5.105 |
| 20000 | 0.995 | 1.893 | 0.0095 | 4.796 | 0.0240 | 6.688 |
| 20000 | 0.997 | 1.108 | 0.0055 | 2.779 | 0.0139 | 3.887 |
| 20000 | 0.999 | 0.566 | 0.0028 | 0.898 | 0.0045 | 1.464 |
| unlimited | 0.990 | 1.021 | 0.0126 | 4.085 | 0.0504 | 5.105 |
| unlimited | 0.995 | 1.893 | 0.0234 | 4.796 | 0.0592 | 6.688 |
| unlimited | 0.997 | 1.108 | 0.0137 | 2.779 | 0.0343 | 3.887 |
| unlimited | 0.999 | 0.566 | 0.0080 | 0.898 | 0.0127 | 1.464 |

## Table 6. Yield by family (reading T2; USD a day of the family inside the cell; yield % a day on the account size)

Cells shown: 1,000 / 5,000 account at 50 USD and 0.995, and 5,000 / 20,000 at 200 USD and 0.995 (the qualifying ones); every cell is in `out/family_part_yield.csv`. Soccer-intl is in Part F.

| family | alive events | 1000/50/0.995 USD a day (yield %) | 5000/50/0.995 USD a day (yield %) | 5000/200/0.995 USD a day (yield %) | 20000/200/0.995 USD a day (yield %) |
|---|---|---|---|---|---|
| soccer-top-ml | 207 | 0.114 (0.0114) | 0.310 (0.0062) | 0.569 (0.0114) | 1.128 (0.0056) |
| soccer-other-ml | 3840 | 0.576 (0.0576) | 1.566 (0.0313) | 1.687 (0.0337) | 4.353 (0.0218) |
| soccer-intl-ml | 89 | 0.065 (0.0065) | 0.211 (0.0042) | 0.065 (0.0013) | 0.650 (0.0032) |
| tennis-ml | 585 | 1.711 (0.1711) | 3.028 (0.0606) | 6.397 (0.1279) | 10.967 (0.0548) |
| esports-cs2-ml | 132 | 0.197 (0.0197) | 0.343 (0.0069) | 0.392 (0.0078) | 0.833 (0.0042) |
| esports-dota2-ml | 31 | 0.293 (0.0293) | 0.293 (0.0059) | 1.170 (0.0234) | 1.170 (0.0059) |
| nba-ml | 16 | 0.439 (0.0439) | 0.585 (0.0117) | 1.756 (0.0351) | 2.341 (0.0117) |
| cfb-ml | 50 | 0.146 (0.0146) | 0.190 (0.0038) | 0.585 (0.0117) | 0.629 (0.0031) |
| nfl-ml | 7 | 0.000 (0.0000) | 0.146 (0.0029) | 0.000 (0.0000) | 0.585 (0.0029) |

## Table 7. Left-open events against start-observed events (reading T2)

Left-open = the hold was already on at the start of the recorded hour (3,031 of the 4,957 alive events). Net scaled to USD a day; share = left-open net / cell net.

| account | order USD | level | left-open net | start-observed net | left-open share of net | taken left-open / start-observed |
|---|---|---|---|---|---|---|
| 1000 | 50 | 0.990 | 1.265 | 2.397 | 0.35 | 1326 / 685 |
| 1000 | 50 | 0.995 | 0.882 | 2.659 | 0.25 | 1319 / 678 |
| 1000 | 50 | 0.997 | 0.563 | 1.304 | 0.30 | 1320 / 673 |
| 1000 | 50 | 0.999 | 0.259 | 0.559 | 0.32 | 1314 / 641 |
| 1000 | 200 | 0.990 | 3.020 | 2.368 | 0.56 | 412 / 203 |
| 1000 | 200 | 0.995 | 1.664 | 2.696 | 0.38 | 412 / 208 |
| 1000 | 200 | 0.997 | 0.968 | 1.915 | 0.34 | 412 / 207 |
| 1000 | 200 | 0.999 | 0.405 | 1.201 | 0.25 | 412 / 203 |
| 5000 | 50 | 0.990 | 1.635 | 3.470 | 0.32 | 2936 / 1788 |
| 5000 | 50 | 0.995 | 2.286 | 4.385 | 0.34 | 2889 / 1753 |
| 5000 | 50 | 0.997 | 1.505 | 2.372 | 0.39 | 2879 / 1722 |
| 5000 | 50 | 0.999 | 0.449 | 1.011 | 0.31 | 2837 / 1561 |
| 5000 | 200 | 0.990 | 3.358 | 8.395 | 0.29 | 1557 / 800 |
| 5000 | 200 | 0.995 | 3.066 | 9.554 | 0.24 | 1543 / 796 |
| 5000 | 200 | 0.997 | 2.194 | 4.436 | 0.33 | 1543 / 789 |
| 5000 | 200 | 0.999 | 0.897 | 2.269 | 0.28 | 1534 / 748 |
| 20000 | 50 | 0.990 | 1.635 | 3.470 | 0.32 | 3023 / 1911 |
| 20000 | 50 | 0.995 | 2.303 | 4.385 | 0.34 | 2973 / 1857 |
| 20000 | 50 | 0.997 | 1.515 | 2.372 | 0.39 | 2962 / 1824 |
| 20000 | 50 | 0.999 | 0.453 | 1.011 | 0.31 | 2909 / 1618 |
| 20000 | 200 | 0.990 | 4.772 | 12.053 | 0.28 | 2936 / 1788 |
| 20000 | 200 | 0.995 | 7.679 | 14.976 | 0.34 | 2889 / 1753 |
| 20000 | 200 | 0.997 | 5.290 | 7.892 | 0.40 | 2879 / 1722 |
| 20000 | 200 | 0.999 | 1.415 | 3.473 | 0.29 | 2837 / 1561 |
| unlimited | 50 | 0.990 | 1.635 | 3.470 | 0.32 | 3023 / 1911 |
| unlimited | 50 | 0.995 | 2.303 | 4.385 | 0.34 | 2973 / 1857 |
| unlimited | 50 | 0.997 | 1.515 | 2.372 | 0.39 | 2962 / 1824 |
| unlimited | 50 | 0.999 | 0.453 | 1.011 | 0.31 | 2909 / 1618 |
| unlimited | 200 | 0.990 | 4.772 | 12.053 | 0.28 | 3023 / 1911 |
| unlimited | 200 | 0.995 | 7.696 | 14.976 | 0.34 | 2973 / 1857 |
| unlimited | 200 | 0.997 | 5.301 | 7.892 | 0.40 | 2962 / 1824 |
| unlimited | 200 | 0.999 | 1.419 | 3.473 | 0.29 | 2909 / 1618 |

## Table 8. Time from the order to the first fill and to the return of capital (reading T2, orders the account took)

First fill = receive time (archive) or block time (API) of the print at which the cumulative eligible size passes the queue ahead; filled orders only. Unfilled capital returns at the order end; the filled part at max(closedTime, order end).

| account | order USD | level | filled orders | t0 to first fill, median / p90 s | t0 to order end, median / p90 h | t0 to return of the filled capital, median / p90 h |
|---|---|---|---|---|---|---|
| 1000 | 50 | 0.990 | 18 | 330 / 4308 | 1.62 / 2.87 | 1.67 / 61.96 |
| 1000 | 50 | 0.995 | 49 | 152 / 3345 | 1.60 / 2.77 | 2.17 / 7.68 |
| 1000 | 50 | 0.997 | 45 | 204 / 3228 | 1.60 / 2.70 | 2.10 / 6.88 |
| 1000 | 50 | 0.999 | 69 | 603 / 2313 | 1.60 / 2.59 | 2.16 / 3.31 |
| 1000 | 200 | 0.990 | 9 | 2520 / 5512 | 1.45 / 2.65 | 2.57 / 10.25 |
| 1000 | 200 | 0.995 | 21 | 252 / 3934 | 1.45 / 2.59 | 2.26 / 3.95 |
| 1000 | 200 | 0.997 | 22 | 158 / 3696 | 1.45 / 2.59 | 2.01 / 3.87 |
| 1000 | 200 | 0.999 | 29 | 663 / 3445 | 1.45 / 2.55 | 2.15 / 3.31 |
| 5000 | 50 | 0.990 | 29 | 292 / 3329 | 1.81 / 2.90 | 2.15 / 61.96 |
| 5000 | 50 | 0.995 | 103 | 170 / 1833 | 1.79 / 2.85 | 2.18 / 6.84 |
| 5000 | 50 | 0.997 | 100 | 175 / 2076 | 1.79 / 2.84 | 2.15 / 4.96 |
| 5000 | 50 | 0.999 | 135 | 435 / 1712 | 1.77 / 2.80 | 2.19 / 3.96 |
| 5000 | 200 | 0.990 | 18 | 330 / 4308 | 1.63 / 2.78 | 1.67 / 61.96 |
| 5000 | 200 | 0.995 | 54 | 160 / 3241 | 1.61 / 2.68 | 2.05 / 6.97 |
| 5000 | 200 | 0.997 | 51 | 178 / 3148 | 1.62 / 2.65 | 2.10 / 7.00 |
| 5000 | 200 | 0.999 | 78 | 503 / 2144 | 1.60 / 2.54 | 2.15 / 3.18 |
| 20000 | 50 | 0.990 | 29 | 292 / 3329 | 1.83 / 2.93 | 2.15 / 61.96 |
| 20000 | 50 | 0.995 | 104 | 169 / 1815 | 1.81 / 2.90 | 2.18 / 6.82 |
| 20000 | 50 | 0.997 | 101 | 172 / 2073 | 1.81 / 2.89 | 2.15 / 4.76 |
| 20000 | 50 | 0.999 | 137 | 435 / 1769 | 1.78 / 2.81 | 2.19 / 3.95 |
| 20000 | 200 | 0.990 | 29 | 292 / 3329 | 1.81 / 2.90 | 2.15 / 61.96 |
| 20000 | 200 | 0.995 | 103 | 170 / 1833 | 1.79 / 2.85 | 2.18 / 6.84 |
| 20000 | 200 | 0.997 | 100 | 175 / 2076 | 1.79 / 2.84 | 2.15 / 4.96 |
| 20000 | 200 | 0.999 | 135 | 435 / 1712 | 1.77 / 2.80 | 2.19 / 3.96 |
| unlimited | 50 | 0.990 | 29 | 292 / 3329 | 1.83 / 2.93 | 2.15 / 61.96 |
| unlimited | 50 | 0.995 | 104 | 169 / 1815 | 1.81 / 2.90 | 2.18 / 6.82 |
| unlimited | 50 | 0.997 | 101 | 172 / 2073 | 1.81 / 2.89 | 2.15 / 4.76 |
| unlimited | 50 | 0.999 | 137 | 435 / 1769 | 1.78 / 2.81 | 2.19 / 3.95 |
| unlimited | 200 | 0.990 | 29 | 292 / 3329 | 1.83 / 2.93 | 2.15 / 61.96 |
| unlimited | 200 | 0.995 | 104 | 169 / 1815 | 1.81 / 2.90 | 2.18 / 6.82 |
| unlimited | 200 | 0.997 | 101 | 172 / 2073 | 1.81 / 2.89 | 2.15 / 4.76 |
| unlimited | 200 | 0.999 | 137 | 435 / 1769 | 1.78 / 2.81 | 2.19 / 3.95 |

## Table 9. What one wrong reading costs against a day's result (reading T2)

In the data: 1 wrong reading in 4,957 alive events (0.020%, Wilson 95% 0.004% to 0.114%); it is a thin book with no trade in its hour; the table 'losing fills' column of Table 1 shows whether any cell filled it.
Losing fills in all 80 cells of both readings together: 0. 

A fully filled order on the wrong side loses shares x level (about B x level). Scaled like the result (S x 0.1516, F x 0.5823) and set against the cell's USD a day: the days of that cell's result one such fill erases. Break-even wrong-fill rate of a level = 1 - level (a win pays 1 - level per share, a loss costs the level).

| account | order USD | level | cell USD a day | one lost fill, Part S, USD a day | days erased | one lost fill, Part F, USD a day | days erased | break-even wrong rate of fills |
|---|---|---|---|---|---|---|---|---|
| 1000 | 50 | 0.995 | 3.541 | 7.58 | 2.1 | 29.11 | 8.2 | 0.5% |
| 1000 | 50 | 0.997 | 1.867 | 7.58 | 4.1 | 29.11 | 15.6 | 0.3% |
| 5000 | 50 | 0.995 | 6.671 | 7.58 | 1.1 | 29.11 | 4.4 | 0.5% |
| 5000 | 200 | 0.995 | 12.620 | 30.31 | 2.4 | 116.45 | 9.2 | 0.5% |
| 5000 | 200 | 0.997 | 6.629 | 30.31 | 4.6 | 116.45 | 17.6 | 0.3% |
| 20000 | 200 | 0.995 | 22.655 | 30.31 | 1.3 | 116.45 | 5.1 | 0.5% |

## Table 10. Concentration and bootstrap over games (reading T2)

2,612 games (gamma events with at least one alive event), 2,000 draws, seed 7. Shares: net share of the top 1, 3, 10 games by absolute contribution (the main run's definition); the absolute-contribution shares are in `out/cells_T2.csv`.

| account | order USD | level | D3 | bootstrap p5 | p95 | top 1 | top 3 | top 10 |
|---|---|---|---|---|---|---|---|---|
| 1000 | 50 | 0.990 | 3.662 | 2.167 | 5.248 | 0.08 | 0.24 | 0.80 |
| 1000 | 50 | 0.995 | 3.541 | 2.524 | 4.643 | 0.04 | 0.12 | 0.41 |
| 1000 | 50 | 0.997 | 1.867 | 1.303 | 2.520 | 0.05 | 0.14 | 0.47 |
| 1000 | 50 | 0.999 | 0.818 | 0.609 | 1.036 | 0.04 | 0.11 | 0.36 |
| 1000 | 200 | 0.990 | 5.387 | 2.090 | 9.135 | 0.22 | 0.59 | 1.00 |
| 1000 | 200 | 0.995 | 4.361 | 2.427 | 6.625 | 0.13 | 0.40 | 0.82 |
| 1000 | 200 | 0.997 | 2.883 | 1.643 | 4.392 | 0.12 | 0.36 | 0.77 |
| 1000 | 200 | 0.999 | 1.606 | 1.021 | 2.272 | 0.07 | 0.22 | 0.72 |
| 5000 | 50 | 0.990 | 5.105 | 3.363 | 6.977 | 0.06 | 0.17 | 0.58 |
| 5000 | 50 | 0.995 | 6.671 | 5.273 | 8.108 | 0.02 | 0.07 | 0.22 |
| 5000 | 50 | 0.997 | 3.877 | 3.058 | 4.739 | 0.02 | 0.07 | 0.23 |
| 5000 | 50 | 0.999 | 1.460 | 1.192 | 1.749 | 0.02 | 0.06 | 0.20 |
| 5000 | 200 | 0.990 | 11.752 | 6.687 | 17.416 | 0.10 | 0.30 | 0.87 |
| 5000 | 200 | 0.995 | 12.620 | 8.771 | 16.834 | 0.05 | 0.14 | 0.46 |
| 5000 | 200 | 0.997 | 6.629 | 4.543 | 9.007 | 0.05 | 0.16 | 0.53 |
| 5000 | 200 | 0.999 | 3.166 | 2.324 | 4.026 | 0.04 | 0.11 | 0.37 |
| 20000 | 50 | 0.990 | 5.105 | 3.363 | 6.977 | 0.06 | 0.17 | 0.58 |
| 20000 | 50 | 0.995 | 6.688 | 5.290 | 8.110 | 0.02 | 0.07 | 0.22 |
| 20000 | 50 | 0.997 | 3.887 | 3.067 | 4.751 | 0.02 | 0.07 | 0.23 |
| 20000 | 50 | 0.999 | 1.464 | 1.194 | 1.751 | 0.02 | 0.06 | 0.20 |
| 20000 | 200 | 0.990 | 16.825 | 10.777 | 23.452 | 0.07 | 0.21 | 0.68 |
| 20000 | 200 | 0.995 | 22.655 | 17.523 | 28.098 | 0.03 | 0.08 | 0.26 |
| 20000 | 200 | 0.997 | 13.182 | 10.191 | 16.360 | 0.03 | 0.08 | 0.27 |
| 20000 | 200 | 0.999 | 4.888 | 3.891 | 5.942 | 0.02 | 0.07 | 0.24 |
| unlimited | 50 | 0.990 | 5.105 | 3.363 | 6.977 | 0.06 | 0.17 | 0.58 |
| unlimited | 50 | 0.995 | 6.688 | 5.290 | 8.110 | 0.02 | 0.07 | 0.22 |
| unlimited | 50 | 0.997 | 3.887 | 3.067 | 4.751 | 0.02 | 0.07 | 0.23 |
| unlimited | 50 | 0.999 | 1.464 | 1.194 | 1.751 | 0.02 | 0.06 | 0.20 |
| unlimited | 200 | 0.990 | 16.825 | 10.777 | 23.452 | 0.07 | 0.21 | 0.68 |
| unlimited | 200 | 0.995 | 22.672 | 17.527 | 28.112 | 0.03 | 0.08 | 0.26 |
| unlimited | 200 | 0.997 | 13.193 | 10.209 | 16.370 | 0.03 | 0.08 | 0.27 |
| unlimited | 200 | 0.999 | 4.892 | 3.894 | 5.942 | 0.02 | 0.07 | 0.24 |

## Table 11. Tape coverage of the deciding reading T2, and what the capital needs live (reading T2 if T2 decides)

'Taken without a tape': taken orders whose end lies after the recorded hour and for which no data-API tape is on disk (fills from archive prints only, a floor; their capital stays locked to the long end). 'Partial': a tape on disk that does not reach back to the end of the hour. 'Fills depending on API trades': taken orders whose fill came partly from API trades; 'depending on trades within 5 s after the hour': the same orders if API trades up to 5 s after the hour end are dropped as possible duplicates of archive prints (diagnostic, not a variant). 'Average capital, live equivalent' = capital-hours of the taken orders (reserved B from t0 to the order end, plus the cost of fills until their return), scaled like the net (S x 0.1516, F x 0.5823) and divided by 24 h: the average money that same flow would tie in a day of live trading. The sample merges its hours chronologically across 100 days, so it never makes two hours compete for the same capital; live they would.

| account | order USD | level | taken | without a tape | partial | fills depending on API trades | of which depend on trades within 5 s after the hour | API-filled USD | average capital, live equivalent USD | account size / peak USD |
|---|---|---|---|---|---|---|---|---|---|---|
| 1000 | 50 | 0.990 | 2011 | 1016 | 0 | 4 | 1 | 199.98 | 1656 | 1000 |
| 1000 | 50 | 0.995 | 1997 | 1010 | 0 | 8 | 1 | 281.84 | 1626 | 1000 |
| 1000 | 50 | 0.997 | 1993 | 1005 | 0 | 7 | 1 | 264.70 | 1590 | 1000 |
| 1000 | 50 | 0.999 | 1955 | 991 | 0 | 15 | 0 | 539.38 | 1491 | 1000 |
| 1000 | 200 | 0.990 | 615 | 80 | 0 | 4 | 1 | 564.46 | 2087 | 1000 |
| 1000 | 200 | 0.995 | 620 | 87 | 0 | 7 | 1 | 870.28 | 2036 | 1000 |
| 1000 | 200 | 0.997 | 619 | 88 | 0 | 6 | 1 | 854.02 | 2015 | 1000 |
| 1000 | 200 | 0.999 | 615 | 91 | 0 | 15 | 1 | 1999.71 | 1994 | 1000 |
| 5000 | 50 | 0.990 | 4724 | 2966 | 0 | 4 | 1 | 199.98 | 3501 | 5000 |
| 5000 | 50 | 0.995 | 4642 | 2905 | 0 | 8 | 1 | 281.84 | 3429 | 5000 |
| 5000 | 50 | 0.997 | 4601 | 2884 | 0 | 7 | 1 | 264.70 | 3372 | 5000 |
| 5000 | 50 | 0.999 | 4398 | 2743 | 0 | 15 | 0 | 539.38 | 3108 | 5000 |
| 5000 | 200 | 0.990 | 2357 | 1242 | 0 | 4 | 1 | 564.46 | 7447 | 5000 |
| 5000 | 200 | 0.995 | 2339 | 1236 | 0 | 8 | 1 | 872.77 | 7323 | 5000 |
| 5000 | 200 | 0.997 | 2332 | 1233 | 0 | 7 | 1 | 856.52 | 7281 | 5000 |
| 5000 | 200 | 0.999 | 2282 | 1215 | 0 | 17 | 1 | 2261.46 | 6841 | 5000 |
| 20000 | 50 | 0.990 | 4934 | 3137 | 0 | 4 | 1 | 199.98 | 3663 | 20000 |
| 20000 | 50 | 0.995 | 4830 | 3054 | 0 | 8 | 1 | 281.84 | 3573 | 20000 |
| 20000 | 50 | 0.997 | 4786 | 3030 | 0 | 7 | 1 | 264.70 | 3514 | 20000 |
| 20000 | 50 | 0.999 | 4527 | 2840 | 0 | 15 | 0 | 539.38 | 3198 | 20000 |
| 20000 | 200 | 0.990 | 4724 | 2966 | 0 | 4 | 1 | 564.46 | 13847 | 20000 |
| 20000 | 200 | 0.995 | 4642 | 2905 | 0 | 8 | 1 | 872.77 | 13557 | 20000 |
| 20000 | 200 | 0.997 | 4601 | 2884 | 0 | 7 | 1 | 856.52 | 13377 | 20000 |
| 20000 | 200 | 0.999 | 4398 | 2743 | 0 | 17 | 1 | 2261.46 | 12426 | 20000 |
| unlimited | 50 | 0.990 | 4934 | 3137 | 0 | 4 | 1 | 199.98 | 3663 | 8100 |
| unlimited | 50 | 0.995 | 4830 | 3054 | 0 | 8 | 1 | 281.84 | 3573 | 8100 |
| unlimited | 50 | 0.997 | 4786 | 3030 | 0 | 7 | 1 | 264.70 | 3514 | 8100 |
| unlimited | 50 | 0.999 | 4527 | 2840 | 0 | 15 | 0 | 539.38 | 3198 | 7050 |
| unlimited | 200 | 0.990 | 4934 | 3137 | 0 | 4 | 1 | 564.46 | 14498 | 32400 |
| unlimited | 200 | 0.995 | 4830 | 3054 | 0 | 8 | 1 | 872.77 | 14135 | 32400 |
| unlimited | 200 | 0.997 | 4786 | 3030 | 0 | 7 | 1 | 856.52 | 13945 | 32400 |
| unlimited | 200 | 0.999 | 4527 | 2840 | 0 | 17 | 1 | 2261.46 | 12788 | 28200 |

The same live-equivalent capital under T1 (information):

| account | order USD | level | average capital, live equivalent USD |
|---|---|---|---|
| 1000 | 50 | 0.990 | 814 |
| 1000 | 50 | 0.995 | 837 |
| 1000 | 50 | 0.997 | 812 |
| 1000 | 50 | 0.999 | 757 |
| 1000 | 200 | 0.990 | 989 |
| 1000 | 200 | 0.995 | 980 |
| 1000 | 200 | 0.997 | 978 |
| 1000 | 200 | 0.999 | 987 |
| 5000 | 50 | 0.990 | 1431 |
| 5000 | 50 | 0.995 | 1462 |
| 5000 | 50 | 0.997 | 1430 |
| 5000 | 50 | 0.999 | 1331 |
| 5000 | 200 | 0.990 | 3510 |
| 5000 | 200 | 0.995 | 3592 |
| 5000 | 200 | 0.997 | 3589 |
| 5000 | 200 | 0.999 | 3384 |
| unlimited | 50 | 0.990 | 1447 |
| unlimited | 50 | 0.995 | 1476 |
| unlimited | 50 | 0.997 | 1444 |
| unlimited | 50 | 0.999 | 1345 |
| unlimited | 200 | 0.990 | 5614 |
| unlimited | 200 | 0.995 | 5707 |
| unlimited | 200 | 0.997 | 5630 |
| unlimited | 200 | 0.999 | 5318 |

## What would make this untrustworthy

1. **Capital competition is not modelled across hours, and it matters for most qualifying cells.** The 125 sampled hours are merged chronologically, so the account in the sample meets its next batch of orders only when the previous batch has long returned. A live day has about 36 candidate hours (12.9 of Part S and 23.3 of Part F) whose orders would compete for the same money. Table 11 gives the average capital the same flow would tie in a live day. Qualifying cells whose average need is above the account (they would be capital-bound live, so their yield is an overstatement): 1000/50/0.995 (1626 USD), 1000/50/0.997 (1590 USD), 5000/200/0.995 (7323 USD), 5000/200/0.997 (7281 USD). Qualifying cells whose average need is below the account size (peak need is higher): 5000/50/0.995 (3429 USD), 20000/200/0.995 (13557 USD). The yield of the unlimited account divides a scaled daily result by a sample peak (8100 USD at 50 USD and 0.995), so it is not comparable with the others.
2. **Reading T2 is a floor for large accounts, with a gap I cannot close without fetching.** Only 638 tapes are on disk, all for orders that a 200 USD or 50 USD account took in the main run. At 5,000 USD and 50 USD per order 2905 of 4642 taken orders have no tape: their fills are archive prints inside the hour (a floor) while their capital is locked to the long end (a ceiling on skipped orders). Both effects lower the number; the T1 and T2 labels agree, which is why the label does not rest on this, but the size of T2 is not a measurement for these cells. Compared with T1 the yield at 5,000 USD / 50 USD / 0.995 is 0.119% against 0.133%.
3. **The 5 s match check passes by a clock offset, not by new evidence about completeness.** At 5 s the archive and the API hold the same trades (1,043 prints against 1,051 API trades on the 20 markets; the audit found a steady offset of about 2 s). The pass is real under the addendum's rule; it does not say the API tape after the hour is complete (the tapes were fetched back from the hour start, not checked after it). Trades within 5 s after the end of an hour may be duplicates of archive prints inside the hour; Table 11 counts the filled orders that depend on them.
4. **Few fills, a selection among 32 cells, and the 0.995 level carries the label.** The qualifying cells have 45 to 103 filled orders; the best-yield cell is picked after the fact. At 0.990 the grid cells have 9 to 29 filled orders (all below 30), so the level that the main run called p* does not qualify, and its top 3 games carry 0.17 to 0.59 of the net. The bootstrap over games is wide (Table 10), but its 5th percentile is above 0 in every qualifying cell; the top 3 games carry 0.07 of the net at the 5,000 USD / 50 USD / 0.995 cell, so that cell is not a one-game result.
5. **Wrong readings: 1 in 4,957 events, no fill on it in any cell (0 losing fills in all cells of both readings).** The break-even wrong rate at 0.995 is 0.5% of fills; the observed upper bound of the event rate is 0.114%. One lost fill erases 1.1 to 4.6 days (Part S) or 4.4 to 17.6 days (Part F) of the qualifying cells' result (Table 9). The wrong reading found was a thin-book false hold with no trade; a filled wrong reading needs a market that trades, which this sample does not contain. The main run's 120 s hold variant did produce wrong fills; this addendum uses the frozen 300 s rule.
6. **Queue rule and fills.** Cancellations ahead of us are ignored (conservative); the queue is the displayed size at the level at t0. At 0.995 and 0.997 the queue is empty in 92% to 98% of events (main run), so fills depend on someone selling into a bid at 0.995, which is exactly what the archive prints show in the hour; whether sellers do so once the market resolves quickly is the open trap named in the addendum.
7. **Part S is not all of soccer and the F hours are 1.7% of the candidate hours.** Scaling factors 0.152 (S) and 0.582 (F) amplify each sample fill: one more 50 USD Part F fill at 0.995 adds about 0.29 USD a day to a cell. Few NBA and NFL events (16 and 7); tennis and soccer-other dominate.
8. **Both halves above 0 is a weak condition.** It holds in every qualifying cell here; it does not separate a stable effect from two lucky halves with this many fills.

## Deviations from the frozen notes

- Added a diagnostic not listed in the notes: capital-hours and the live-equivalent average capital (Table 11), and the count of fills that depend on API trades within 5 s after the hour. Neither changes a cell, a threshold or the label. The code for capital-hours was added after the first full run of all cells (the numbers of the cells did not change between the two runs).
- The notes say orders are written one row per placed order per cell; the files `out/orders_<reading>_<account>_B<size>_<n>.csv` hold exactly that (placed orders, with taken 0 or 1), indexed by `event_idx` of `out/events_add1.csv`.

## Files

`add1/NOTES_ADD1.md`, `NOTES_ADD1.frozen.md`, `results_add1.md`; scripts `a1_common.py`, `a2_check200.py`, `a3_cells.py`, `a4_report.py` (run each with `python3 -I`; they import the main run's `lib.py` and `sim2.py` unchanged and read only files on disk); `out/`: `cells.json` and `cells_T1.csv`, `cells_T2.csv` (every number of every cell), `check200_T1.json`, `match_check.json`, `match_check_5s.csv`, `events_add1.csv`, `family_part_yield.csv`, `orders_*.csv` (one row per placed order per cell, each under 1 MB).
