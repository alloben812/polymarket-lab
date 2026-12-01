# RND2-01. ERA5 against GISTEMP: results

Executor run 2026-12-01 (start 00:11:58 UTC). Frozen inputs: `../COMMON.md`, `../../round1/COMMON.md`, `protocol.md` (hashes at the end).
Implementation decisions: `NOTES_IMPL.md` (frozen copy `NOTES_IMPL.frozen.md`, written 00:22:57 UTC before any deciding number).
Code: `common.py`, `model.py`, `s01_events.py` .. `s09_results.py` (`results_template.md` is the text skeleton that `s09_results.py` fills from `out/`). Small tables: `out/`.

## Verdict: KILL

Three of the four kill conditions fire (K2, K3, K4). The sample condition holds (43 usable ladders, at least 24 needed). Verdict order of
`../COMMON.md`: no INCONCLUSIVE condition applies, so the kill conditions decide.

| condition (frozen in NOTES_IMPL) | value | fires? |
|---|---|---|
| sample: usable priced ladders >= 24 | 43 of 43 ladders (226 markets, 26 target months 2024-09..2026-10) | holds |
| K1 residual SD > 0.06 (mean over 26 target months of the in-sample SD of the 120-month fit) | 0.0577 (median 0.0576, max 0.0586) | **no** |
| K2 ladders with Brier(model) < Brier(market mid, normalised) fewer than 24 | **7 of 43** (raw, unnormalised market prices: 6) | **yes** |
| K3 market price of the realised bucket >= 0.8 at entry in >= 70% of ladders | **33 of 43 = 76.7%** | **yes** |
| K4 rule negative after fees | **total -1289.51 USD on 1340 USD spent, -29.99 USD per ladder** | **yes** |
| CANDIDATE bound: 5th percentile of the bootstrap mean net per event > 0 | -35.69 (95th percentile -24.00); 2,000 draws over ladders, seed 7 | not met |

Reading of the numbers, with the cautions that matter:

- Mean Brier over ladders: model 0.4988, market (normalised) 0.0740, market (raw) 0.0875. Paired difference (model minus market),
  mean 0.4248 normalised and 0.4113 raw: the model is worse by a wide margin, not a narrow one.
  The reason is visible in the K3 row: at the entry point the market already prices the realised bucket at 85% on average (temperature ladders: >= 0.8 in 72.4%, rank ladders in 85.7%),
  while a one-variable ERA5 fit with SD 0.058 spreads its probability over 3-4 buckets of width 0.05.
- K1 does not fire on the number the frozen rule uses, but it is close, and the other readings of "residual SD" are above 0.06: out-of-sample
  RMSE of the one-step prediction against the revised series 0.0696 (SD of the errors 0.0667, mean error +0.024); against the true-to-date bucket midpoints
  (n = 22 interior winning buckets) RMSE 0.0626, SD 0.0618, mean +0.016. These do not decide under the frozen definition; they are given so the reader can see that a
  stricter definition of the SD would also have fired K1.
- K3 by month (a month counts when all its usable ladders are hits): 17 of 26 = 65.4%, which would not fire. K3 is decided on ladders as frozen; K2 and K4 fire either way.
- The rule trades 67 buckets in 34 of 43 ladders at a mean price of 0.043, where the model's mean is 0.282; 2 of 67 trades won
  (0 of 59 on temperature ladders, 2 of 8 on rank ladders). Gross result before fees -1276.69 USD, fees 12.82 USD. The loss is not a fee effect.
- This is a TAPE RESULT: the price is the last CLOB `prices-history` print at or before the entry time (all within 8 h of it, median 1 h), not a best ask from a recorded book, and 20 USD is assumed filled at it. Nothing here shows what depth was available.
  Entry time is the fallback (7th of the following month, 12:00 UTC) for every ladder, see "What would make this untrustworthy".

## Reported with every deciding number

Sample: 43 ladders = 29 temperature ladders (26 months plus the sibling ladders Apr 2025 "Lower Ranges", Oct 2025 "Lower strikes", Aug 2026 "HIGHER STRIKES") and 14 rank
ladders (Sep 2025..Oct 2026); 226 markets; 26 target months; 26 distinct entry calendar days (the 7th of 2024-10..2026-11); one entry price per market, so market-days = 226 market-entries;
gamma volume of the 43 events 35.2 M USD (sum of market volumes over each event's life). Markets not processed: none; all 226 resolved 0/1 with one Yes per ladder, all priced at fidelity 60 minutes.

| subset | ladders | model Brier < market | mean dBrier (norm.) | mean dBrier (raw) | market >= 0.8 on realised | trades | ladders with a trade | total net USD | mean net per ladder USD |
|---|---|---|---|---|---|---|---|---|---|
| all usable | 43 | 7 | 0.4248 | 0.4113 | 76.7% | 67 | 34 | -1289.51 | -29.99 |
| temperature ladders | 29 | 2 | 0.5946 | 0.5748 | 72.4% | 59 | 27 | -1191.50 | -41.09 |
| rank ladders | 14 | 5 | 0.0730 | 0.0725 | 85.7% | 8 | 7 | -98.01 | -7.00 |
| first half (2024-09..2025-12) | 22 | 3 | 0.4501 | 0.4461 | 72.7% | 35 | 19 | -671.76 | -30.53 |
| second half (2026-01..2026-10) | 21 | 4 | 0.3984 | 0.3748 | 81.0% | 32 | 15 | -617.75 | -29.42 |

Concentration (share of the sum of absolute ladder results, cluster = ladder): top 1 = 4.5%, top 3 = 13.6%, top 10 = 45.4%. Only two ladders have a positive
result (both rank ladders: +14.88 and +8.29 USD); the other 41 are zero (9 ladders without a trade) or negative. Both halves have the same sign (K4 on halves: -671.76 and -617.75 USD; K2 wins 3 of 22 and 4 of 21).
K1 on halves of the 26 target months: mean in-sample SD 0.0578 and 0.0577 (first 13 and last 13 months).

If the four ladders whose price sum is far from 1 (Oct 2024 0.796, Sep 2026 0.672, Mar 2026 0.379, Oct 2026 1.116; thin buckets whose last print may be stale) are dropped, the other 39 ladders still lose -1087.59 USD (-27.89 per ladder). This is a description of the sample, not a variant of the rule.

## Tables

### T1. The fit and K1 (per target month; the GISTEMP column is the revised public copy, see the untrustworthy list)

Fit: OLS on the 120 months before the target month, ERA5 anomaly (1991-2020) against GISTEMP (1951-1980 base). The slope b stays between 0.94 and 0.98.

| month | a | b | s (in-sample) | ERA5 anom | prediction | GISTEMP (revised copy) | error |
|---|---|---|---|---|---|---|---|
| 2024-09 | 0.6062 | 0.9436 | 0.0586 | 0.7286 | 1.2937 | 1.21 | -0.0837 |
| 2024-10 | 0.6057 | 0.941 | 0.0585 | 0.7992 | 1.3578 | 1.34 | -0.0178 |
| 2024-11 | 0.6051 | 0.9414 | 0.0584 | 0.7284 | 1.2908 | 1.29 | -0.0008 |
| 2024-12 | 0.6044 | 0.9428 | 0.0584 | 0.7586 | 1.3196 | 1.26 | -0.0596 |
| 2025-01 | 0.606 | 0.9376 | 0.0586 | 0.7867 | 1.3436 | 1.37 | 0.0264 |
| 2025-02 | 0.6032 | 0.9437 | 0.0583 | 0.6263 | 1.1942 | 1.25 | 0.0558 |
| 2025-03 | 0.599 | 0.9525 | 0.0574 | 0.6493 | 1.2174 | 1.36 | 0.1426 |
| 2025-04 | 0.5934 | 0.9661 | 0.0575 | 0.6006 | 1.1736 | 1.24 | 0.0664 |
| 2025-05 | 0.5882 | 0.9779 | 0.057 | 0.5304 | 1.1068 | 1.07 | -0.0368 |
| 2025-06 | 0.5869 | 0.9793 | 0.057 | 0.4744 | 1.0515 | 1.06 | 0.0085 |
| 2025-07 | 0.5856 | 0.9817 | 0.0569 | 0.4491 | 1.0265 | 1.02 | -0.0065 |
| 2025-08 | 0.5858 | 0.9812 | 0.0569 | 0.4903 | 1.0669 | 1.17 | 0.1031 |
| 2025-09 | 0.5867 | 0.9817 | 0.0576 | 0.6629 | 1.2375 | 1.24 | 0.0025 |
| 2025-10 | 0.5872 | 0.981 | 0.0576 | 0.6954 | 1.2694 | 1.19 | -0.0794 |
| 2025-11 | 0.5883 | 0.9759 | 0.0579 | 0.6492 | 1.2219 | 1.21 | -0.0119 |
| 2025-12 | 0.5872 | 0.9764 | 0.0572 | 0.4865 | 1.0622 | 1.05 | -0.0122 |
| 2026-01 | 0.5873 | 0.9749 | 0.057 | 0.5109 | 1.0854 | 1.08 | -0.0054 |
| 2026-02 | 0.5875 | 0.9732 | 0.0567 | 0.5307 | 1.104 | 1.23 | 0.126 |
| 2026-03 | 0.5892 | 0.9697 | 0.0571 | 0.5303 | 1.1035 | 1.3 | 0.1965 |
| 2026-04 | 0.5907 | 0.9671 | 0.0582 | 0.523 | 1.0965 | 1.16 | 0.0635 |
| 2026-05 | 0.5906 | 0.9688 | 0.0585 | 0.5503 | 1.1237 | 1.13 | 0.0063 |
| 2026-06 | 0.5909 | 0.9688 | 0.0584 | 0.5586 | 1.1321 | 1.18 | 0.0479 |
| 2026-07 | 0.5919 | 0.9683 | 0.0584 | 0.6711 | 1.2418 | 1.24 | -0.0018 |
| 2026-08 | 0.5937 | 0.9662 | 0.0577 | 0.8457 | 1.4108 | 1.42 | 0.0092 |
| 2026-09 | 0.593 | 0.9674 | 0.0576 | 0.824 | 1.3901 | 1.39 | -0.0001 |
| 2026-10 | 0.5937 | 0.9666 | 0.0575 | 0.9039 | 1.4674 | 1.55 | 0.0826 |

Prediction errors against the revised series: mean +0.024, SD 0.0667, RMSE 0.0696, range -0.084 .. +0.197; 38% of months outside 1 s and 12% outside 2 s (a normal model expects 32% and 5%).
Largest misses: Mar 2026 +0.197, Mar 2025 +0.143, Feb 2026 +0.126, Aug 2025 +0.103; the model is too low in most of these (positive error = GISTEMP above the prediction), mostly in February to April.

### T2. Bucket midpoints against the prediction (true to their dates, interior winning buckets only; `out/midpoint_check.csv`)

| month | winning bucket | midpoint | prediction | midpoint - prediction |
|---|---|---|---|---|
| 2026-09 | 1.35–1.39ºC | 1.37 | 1.3901 | -0.0201 |
| 2025-02 | 1.25-1.29 | 1.27 | 1.1942 | 0.0758 |
| 2025-03 | 1.32-1.36 | 1.34 | 1.2174 | 0.1226 |
| 2024-11 | 1.30-1.34 | 1.32 | 1.2908 | 0.0292 |
| 2024-12 | 1.25-1.29 | 1.27 | 1.3196 | -0.0496 |
| 2024-09 | 1.23-1.28 | 1.255 | 1.2937 | -0.0387 |
| 2025-07 | 1.00–1.04 | 1.02 | 1.0265 | -0.0065 |
| 2026-01 | 1.05–1.09ºC | 1.07 | 1.0854 | -0.0154 |
| 2025-04 | 1.22-1.26 | 1.24 | 1.1736 | 0.0664 |
| 2025-11 | 1.20–1.24ºC | 1.22 | 1.2219 | -0.0019 |
| 2024-10 | 1.29-1.34 | 1.315 | 1.3578 | -0.0428 |
| 2025-12 | 1.05–1.09ºC | 1.07 | 1.0622 | 0.0078 |
| 2026-03 | 1.25–1.29ºC | 1.27 | 1.1035 | 0.1665 |
| 2025-06 | 1.00-1.04 | 1.02 | 1.0515 | -0.0315 |
| 2026-04 | 1.15–1.19ºC | 1.17 | 1.0965 | 0.0735 |
| 2025-05 | 1.05-1.09 | 1.07 | 1.1068 | -0.0368 |
| 2025-10 | 1.20–1.24ºC | 1.22 | 1.2694 | -0.0494 |
| 2026-02 | 1.20–1.24ºC | 1.22 | 1.104 | 0.116 |
| 2026-05 | 1.10–1.14ºC | 1.12 | 1.1237 | -0.0037 |
| 2026-06 | 1.15–1.19ºC | 1.17 | 1.1321 | 0.0379 |
| 2026-07 | 1.20–1.24ºC | 1.22 | 1.2418 | -0.0218 |
| 2026-08 | 1.38–1.41ºC | 1.395 | 1.4108 | -0.0158 |

### T3. Per ladder: Brier, market price of the realised bucket, trades, net (all 43; `out/ladders_summary.csv`; trades in `out/trades.csv`)

| target month | type | event slug (cut) | model mean | Brier model | Brier market (norm.) | price sum | price of realised bucket | trades | net USD |
|---|---|---|---|---|---|---|---|---|---|
| 2024-09 | temp | september-2024-temperature-increase-c | 1.2937 | 0.63592 | 0.36742 | 1.04 | 0.555 | 1 | -20.20 |
| 2024-10 | temp | october-2024-temperature-increase-c | 1.3578 | 0.67554 | 0.11796 | 0.796 | 0.575 | 2 | -40.37 |
| 2024-11 | temp | november-2024-temperature-increase-c | 1.2908 | 0.64575 | 0.06704 | 1.0095 | 0.81 | 3 | -60.56 |
| 2024-12 | temp | december-2024-temperature-increase-c | 1.3196 | 0.81087 | 0.06347 | 0.9995 | 0.81 | 2 | -40.40 |
| 2025-01 | temp | january-2025-temperature-increase-c | 1.3436 | 0.37951 | 0.00098 | 1.005 | 0.978 | 2 | -40.40 |
| 2025-02 | temp | february-2025-temperature-increase-c | 1.1942 | 1.07188 | 0.00185 | 1.0045 | 0.9695 | 2 | -40.39 |
| 2025-03 | temp | march-2025-temperature-increase-c | 1.2174 | 1.27937 | 0.02782 | 0.9745 | 0.855 | 3 | -60.60 |
| 2025-04 | temp | april-2025-temperature-increase-c-lower-ranges | 1.1736 | 0.382 | 7e-05 | 1.004 | 0.997 | 2 | -40.40 |
| 2025-04 | temp | april-2025-temperature-increase-c4 | 1.1736 | 1.25845 | 0.00022 | 1.002 | 0.9895 | 1 | -20.20 |
| 2025-05 | temp | may-2025-temperature-increase-c | 1.1068 | 0.6881 | 0.00101 | 1.004 | 0.978 | 3 | -60.59 |
| 2025-06 | temp | june-2025-temperature-increase-c-549 | 1.0515 | 0.65291 | 0.00238 | 1.0005 | 0.961 | 3 | -60.59 |
| 2025-07 | temp | july-2025-temperature-increase-c-513 | 1.0265 | 0.57937 | 0.00025 | 1.0035 | 0.9895 | 2 | -40.40 |
| 2025-08 | temp | july-2025-temperature-increase-c-394 | 1.0669 | 0.78732 | 0.0009 | 1.0075 | 0.982 | 2 | -40.40 |
| 2025-09 | rank | 2025-september-1st-2nd-3rd-hottest-on-record | 1.2375 | 0.16428 | 0.34412 | 0.98 | 0.572 | 1 | 14.88 |
| 2025-09 | temp | september-2025-temperature-increase-c | 1.2375 | 0.08656 | 0.01362 | 0.993 | 0.905 | 1 | -20.18 |
| 2025-10 | rank | 2025-october-1st-2nd-3rd-hottest-on-record | 1.2694 | 0.03245 | 0.00247 | 1.005 | 0.9625 | 1 | -20.20 |
| 2025-10 | temp | october-2025-temperature-increase-c | 1.2694 | 0.01673 | 0.02281 | 1.0095 | 0.885 | 0 | 0.00 |
| 2025-10 | temp | october-2025-temperature-increase-c-577 | 1.2694 | 0.80853 | 0.4155 | 0.982 | 0.475 | 1 | -20.20 |
| 2025-11 | rank | 2025-november-1st-2nd-3rd-hottest-on-record | 1.2219 | 0.03911 | 0.00705 | 0.9935 | 0.934 | 0 | 0.00 |
| 2025-11 | temp | november-2025-temperature-increase-c | 1.2219 | 0.57112 | 0.20932 | 1.0115 | 0.64 | 1 | -20.18 |
| 2025-12 | rank | 2025-december-1st-2nd-3rd-hottest-on-record | 1.0622 | 0.0026 | 6e-05 | 1.0015 | 0.995 | 0 | 0.00 |
| 2025-12 | temp | december-2025-temperature-increase-c | 1.0622 | 0.57308 | 0.57385 | 0.917 | 0.406 | 2 | -40.39 |
| 2026-01 | rank | 2026-january-1st-2nd-3rd-hottest-on-record | 1.0854 | 0.00641 | 0.00028 | 1.002 | 0.9875 | 0 | 0.00 |
| 2026-01 | temp | january-2026-temperature-increase-c | 1.0854 | 0.58513 | 0.06236 | 1.0205 | 0.82 | 3 | -60.56 |
| 2026-02 | rank | 2026-february-1st-2nd-3rd-hottest-on-record | 1.104 | 8e-05 | 0.1436 | 0.974 | 0.7055 | 1 | 8.29 |
| 2026-02 | temp | february-2026-temperature-increase-c | 1.104 | 1.15175 | 0.28375 | 0.9805 | 0.545 | 3 | -60.59 |
| 2026-03 | rank | 2026-march-1st-2nd-3rd-hottest-on-record | 1.1035 | 0.0 | 5e-05 | 0.998 | 0.992 | 0 | 0.00 |
| 2026-03 | temp | march-2026-temperature-increase-c | 1.1035 | 1.32234 | 0.29346 | 0.3785 | 0.2125 | 3 | -60.60 |
| 2026-04 | rank | 2026-april-1st-2nd-3rd-hottest-on-record | 1.0965 | 0.7913 | 0.00307 | 1.012 | 0.9635 | 1 | -20.20 |
| 2026-04 | temp | april-2026-temperature-increase-c | 1.0965 | 1.04673 | 0.00569 | 1.016 | 0.9505 | 2 | -40.39 |
| 2026-05 | rank | 2026-may-1st-2nd-3rd-hottest-on-record | 1.1237 | 0.31622 | 0.00169 | 1.007 | 0.9725 | 2 | -40.39 |
| 2026-05 | temp | may-2026-temperature-increase-c | 1.1237 | 0.61508 | 0.00108 | 0.989 | 0.9615 | 2 | -40.40 |
| 2026-06 | rank | 2026-june-1st-2nd-3rd-hottest-on-record | 1.1321 | 0.09604 | 0.00104 | 1.0085 | 0.9815 | 1 | -20.20 |
| 2026-06 | temp | june-2026-temperature-increase-c | 1.1321 | 0.71816 | 0.00445 | 1.011 | 0.955 | 2 | -40.39 |
| 2026-07 | rank | 2026-july-1st-2nd-3rd-hottest-on-record-202607 | 1.2418 | 0.07438 | 0.00606 | 1.016 | 0.95 | 1 | -20.19 |
| 2026-07 | temp | july-2026-temperature-increase-c-2026060814082 | 1.2418 | 0.62482 | 0.00835 | 1.0215 | 0.94 | 3 | -60.59 |
| 2026-08 | rank | 2026-august-1st-2nd-3rd-hottest-on-record-2026 | 1.4108 | 0.00099 | 0.00109 | 1.0095 | 0.982 | 0 | 0.00 |
| 2026-08 | temp | august-2026-temperature-increase-c-20260728155 | 1.4108 | 0.00091 | 0.00023 | 1.0075 | 0.9945 | 0 | 0.00 |
| 2026-08 | temp | august-2026-temperature-increase-c-higher-stri | 1.4108 | 0.69203 | 0.01106 | 0.996 | 0.915 | 3 | -60.58 |
| 2026-09 | rank | september-2026-1st-2nd-or-3rd-hottest-on-recor | 1.3901 | 0.01041 | 0.00136 | 1.002 | 0.971 | 0 | 0.00 |
| 2026-09 | temp | september-2026-temperature-increase-c | 1.3901 | 0.60415 | 0.07795 | 0.672 | 0.505 | 3 | -60.58 |
| 2026-10 | rank | october-2026-1st-2nd-or-3rd-hottest-on-record | 1.4674 | 0.00023 | 0.00038 | 1.0015 | 0.9855 | 0 | 0.00 |
| 2026-10 | temp | october-2026-temperature-increase-c-20260928t1 | 1.4674 | 0.64927 | 0.03375 | 1.1155 | 0.93 | 2 | -40.38 |

### T4. Vintage check (two public copies and the resolved buckets)

- The two public copies of the GISS table (`datasets/global-temp`, 1880..2025-12, and the Volgat copy of about 2026-11-15) agree on 302 of 324 overlapping months 1999-2025; 22 differ by 0.01 (max 0.01). Refitting the three months where both reach, with each copy, gives the same s to 0.0002. So these two copies do not measure GISS's own vintage drift.
- A better check: of the 29 temperature ladders, in 7 the value in the Volgat (revised) copy lies outside the bucket the market resolved to at the time (Sep 2024 1.21 vs bucket 1.23-1.28, Nov 2024 1.29 vs 1.30-1.34, Jun 2025 1.06 vs 1.00-1.04, Oct 2025 1.19 vs 1.20-1.24 (and the lower-strikes ladder
  resolved ">1.19"; two ladders of the same month), Mar 2026 1.30 vs 1.25-1.29, Aug 2026 1.42 vs 1.38-1.41). GISS revised those months by one to several hundredths (up to 0.07 in September 2024) after the bucket resolved, or the copy differs from the table the market read.
  The fit is therefore on a series that differs from what an observer had; the "true to date" SD (midpoints) is the one to trust if only one is.

## What would make this untrustworthy

Checks done are marked "done"; the rest are open weaknesses.

1. **Entry time is a fallback and a guess.** The C3S bulletin pages carry no publication date (checked on the October 2026 and September 2025 bulletin pages and one news page: no `<time>`, no `datePublished`; `Last-Modified` of the October page is 2026-11-30, an edit time). So every ladder
   uses the 7th of the following month at 12:00 UTC (10th minus 3 days, a proxy for the GISS plan, which I may not request). If the true C3S bulletin comes earlier or later, prices move. The market already holds >= 0.8 on the winner in 77% of ladders at that point; at an earlier entry it might hold less and the model might look relatively better,
   but that is a different entry rule and was not tested (Ideas). The verdict does not depend on a fine choice of the hour (done: all last prints are within 8 h of the entry, median 1 h), but it does depend on the day.
2. **Tape result, not book result.** "Ask" is the last print (`p` of `prices-history`, a print or mid, not a bid/ask); fills are assumed at 20 USD. On thin buckets a last print can be far from the live ask (four ladders have a price sum between 0.38 and 1.12). A real ask on a stale low print would usually be higher or not fill; I did not show this.
   The lab holds recorded books only for 20-29 Nov 2026 hours and trade tapes only for the final hours of two October 2026 markets (done: search of all 226 condition ids), so neither is usable at these entry times; I did not download archive hours.
3. **GISTEMP history is a revised public copy, not the series an observer had.** Only today's table is available from the two allowed copies. Consequence: the fit and the residual SD are "as revised"; the true-to-date SD (midpoints, 0.062) is larger. Section T4 shows 7 of 29 resolved buckets disagree with the revised copy.
   The owner's one manual download from GISS would give today's table too; real vintages would need archived monthly files, which I did not look for. The Volgat copy is a third party's copy (Apache-2.0 repository, a competition submission, README says it is the GISS table of the day) that I could not check against GISS; it is consistent with the resolved Oct 2026 buckets and with the resolved bucket in 22 of 29 temperature ladders.
4. **Base period.** GISTEMP is on 1951-1980, ERA5 anomalies on 1991-2020; a linear fit absorbs the offset and the slope 0.94-0.98 is stable (T1). Not tested: an ERA5 anomaly on a 1951-1980 base.
5. **Definitions of "residual SD" and "ladders".** K1 is decided on the in-sample SD (0.0577, not fired). Under out-of-sample RMSE (0.0696) or on the midpoints (0.0626) it would fire. K3 is decided on ladders (76.7%, fires); by month it is 65.4% (does not). The verdict does not change (K2 and K4 fire regardless).
   Sibling ladders of one month are counted as separate ladders (three pairs, and 14 rank ladders share months with temperature ladders): the 43 ladders are not independent, there are 26 months. K2 would need 24 model wins out of 43 (or of 26 months); it gets 7.
6. **Rank ladders use the same normal model against the sorted earlier values.** Its Brier is small in absolute terms (0.110 vs the market's 0.037) but it loses 9 of 14 pairs. Ties take the rank of the value they tie with, as the market text says.
7. **Fee.** 0.01 on every market (today's weather rate), whether or not the market charged it at the time; fees are 12.82 USD of a -1289.51 USD result, so the fee assumption is irrelevant to the verdict.
8. **Data hosts.** The ERA5 CSVs came from `sites.ecmwf.int` (no robots.txt; terms read on `www.ecmwf.int`: public content CC BY 4.0), the GISTEMP copies from `raw.githubusercontent.com` (no robots.txt; GitHub's Acceptable Use Policies allow research use of public data, and open-access publication of research results is its condition), bulletin pages from `climate.copernicus.eu` (robots `Crawl-delay: 10` honoured; site terms allow reproduction with attribution). ERA5 was read once, as downloaded on 2026-12-01; ERA5T-to-ERA5 revisions of earlier months are ignored (not measured).
   One request was a mistake: the Climate Pulse stylesheet was fetched along with the page shell (harmless, counted).
9. **Search coverage of the universe.** Events were found by gamma `public-search` with 12 queries (closed and active); the last four queries returned nothing new (43 in-scope events). A ladder missed by every query would be missing; I did not walk the full events listing.
10. **Look-ahead.** Fit months end the month before the target; ERA5 of the target month is used at entry on the 7th, assuming Climate Pulse had published it by then (its monthly file of 2026-10 existed on 2026-12-01; the publication date is not known, so for older months this is assumed); prices are cut at the entry time in the request itself (`endTs`); ranks use only earlier years.
    Hindsight: the GISTEMP series used in the fit includes revisions published after each target month (T4).
11. **Single price per bucket, no bid-ask spread, no depth, no taker rebates** (the market's `rebateRate` 0.25 is not used; takers pay).

## Part B

Written last, `partB_forecast.md` (2026-12-01 00:31:33 UTC): P(2026 is rank 1) by the same fit and a random-walk December is 1.0000 (needs a December GISS value of at least 0.91 given a central November estimate of 1.71; ERA5 December anomaly of at least about 0.33 against 1.15 in
November so far); the market is 0.9335 (bid 0.927 / ask 0.940). The gap is not explained by this arithmetic and is not a trade. Part A says to be slow in reading a gap between a simple ERA5 model and a market as an edge.

## Ideas, not tested

- Enter before the market knows: ERA5 daily values are public about two days after each day, so an entry in the last days of the target month (partial-month ERA5 mean as the input) could sit well before the C3S bulletin and before the price move that the 7th already contains. The fit would have to forecast the month from its first 25-28 days. This is a new rule needing its own protocol, not a variant of this one.
- Use the other agencies' monthly values published before GISS (NOAA, Berkeley Earth, JMA, C3S itself), which the market evidently uses; the question would be whether any of them lags the C3S bulletin by hours. These need their own source checks.
- A model of the revision direction of GISS: 7 of 29 resolved buckets differ from today's copy by 0.01-0.07; the market resolves on the first published value ("regardless of whether the figure is later revised"), so a model of the first print is what a fit would need.
- The year-rank market, where the Part B gap sits at about 6.6 cents with an arithmetic probability near 1: how often such a market was priced below arithmetic on resolution risk alone needs the past years' annual markets (2023-2025), which this run did not price.
- Sibling events of one month ("Lower strikes", "HIGHER STRIKES") against the main ladder: three pairs exist; whether the price sums across siblings leave an arbitrage was not tested.

## Hosts touched and requests

User-Agent `research-probe/1.0` throughout. At most one request per 2 s per host (10 s on `climate.copernicus.eu`, whose robots.txt asks for `Crawl-delay: 10`). No 429 anywhere. The only 403 was on `api.github.com` (first path, proxy message), which was then never requested again.
Request log: `data/r01_era5_gistemp/request_log.tsv` (git-ignored; the first 8 lines are hand-entered counts of the curl requests made before the Python helper existed).

| host | requests | robots.txt | terms | notes |
|---|---|---|---|---|
| pulse.climate.copernicus.eu | 7 (all 200) | `Allow: /` | credits, FAQ and about pages are single-page shells (no terms text); the app code named the data host | page shell, 3 sub-pages, stylesheet (by mistake), app script |
| sites.ecmwf.int | 4 (3 x 200, robots 404) | none (404) | via `www.ecmwf.int/en/terms-use`: public content CC BY 4.0; data header CC-BY-4.0 | status JSON, monthly CSV, daily CSV (one download of each) |
| www.ecmwf.int | 2 (200) | no restriction on `/en/terms-use` | read | robots.txt, terms page |
| climate.copernicus.eu | 8 (200) | `Crawl-delay: 10`, no disallow on bulletin pages | data-protection page: reproduction authorised with source acknowledged | home, privacy, bulletin list, Oct 2026 bulletin (+1 HEAD), Sep 2025 bulletin, one news page; no bulletin date found |
| raw.githubusercontent.com | 4 (3 x 200, robots 404) | none (404) | GitHub Acceptable Use Policies read on `docs.github.com` | `datasets/global-temp` monthly.csv; `Volgat/nasa-jukebox-2026` README and gistemp_monthly.csv |
| docs.github.com | 2 (200) | `User-agent: *` with no disallow | the page itself | robots.txt, acceptable use policies |
| api.github.com | 2 (403, 403) | n/a | n/a | proxy refusal; host treated as dead; nothing used from it |
| gamma-api.polymarket.com | 22 (200) | allowed without check (round 2 rules) | n/a | public-search (events with markets), one event read for Part B |
| clob.polymarket.com | 229 (200) | allowed without check | n/a | `prices-history`: 226 Yes tokens, plus 3 early test calls |

Never requested: `data.giss.nasa.gov`, `api.weather.gov`, `bls.gov`, `api.bls.gov`, ESPN, LiveScore, 365Scores, BBC, SofaScore, FotMob, Flashscore. One web-search call was used to find the republications of the GISS table (a search, not a request to a data host). No logins, keys or accounts; the proxy's
environment tokens were not used.

## Deviations and open points against the protocol

- Bulletin dates could not be read from the C3S pages, so the protocol's fallback entry (planned GISS date minus 3 days) is used for all 43 ladders, with the 10th of the following month as the planned-date proxy and 12:00 UTC as the hour (frozen in NOTES_IMPL before any number).
- "One download" of ERA5 was read as one download per series: monthly and daily CSV (two files, one host). The daily file is used only in Part B.
- The GISTEMP monthly table was never requested from GISS; two public copies were used (the revised table, not a vintage). The coordinator's alternative (bucket midpoints) is reported as a second residual SD.
- Prices are `prices-history` prints (tape result); no recorded books exist for these entry times.
- Nothing in the frozen files was edited; thresholds and the decision rule are applied as written.

## Hashes (`date -u`)

Start 2026-12-01 00:11:58 UTC, end 2026-12-01 00:35:39 UTC:

```
127c04a62d3a02612e1f2a469841832defd7fe1bbc3c6842a8d13c495071bbe8  round2/COMMON.md          (start and end)
54723c8d07a970fab5e6e2bc09fc5682a0475ee252cd794c585432ea33f12b33  round2/r01_era5_gistemp/protocol.md   (start and end)
1751e69326f56dded121a7d6e128a5de1095bfd45fbae09725ff3976b11f1f38  round1/COMMON.md          (start and end)
cff68d75caee6eecadf01e166a8a61aa38260a96700b509ceb9361952ffd369f  NOTES_IMPL.frozen.md (00:22:57 UTC; NOTES_IMPL.md is byte-identical)
```

Disk: `data/r01_era5_gistemp/` about 11 MB (raw downloads, price histories, event JSON); nothing of other studies touched or deleted.

