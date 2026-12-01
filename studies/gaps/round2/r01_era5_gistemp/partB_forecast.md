# RND2-01 Part B: P(2026 is the hottest year) from exact values and ERA5

Written 2026-12-01 00:31:33 UTC (clock of the run; inputs read between 00:13 and 00:32 UTC). Not a trade, not advice. Numbers are
in `out/partB_numbers.json` and `out/partB_market_snapshot.json`; code `s06_partB.py`; method frozen in `NOTES_IMPL.frozen.md`.

## Inputs and sources

| input | value | source, as of |
|---|---|---|
| GISTEMP Jan-Oct 2026 (exact, 0.01) | 1.08, 1.23, 1.30, 1.16, 1.13, 1.18, 1.24, 1.42, 1.39, 1.55; sum 12.68, mean 1.268 | public copy of the GISS table, repository `Volgat/nasa-jukebox-2026`, taken about 2026-11-15 (not from GISS) |
| GISTEMP annual means 1999-2025 (mean of the twelve monthly values, each at 0.01) | 2024 = 1.28 (record), 2025 = 1.19, 2023 = 1.17, 2016 = 1.01, 2020 = 1.00 | same copy |
| ERA5 monthly anomaly Oct 2026 (1991-2020) | 0.9039 | Climate Pulse monthly CSV, last month 2026-10 |
| ERA5 November 2026 | mean of daily anomalies 1-28 Nov = 1.1504 (28 of 30 days; 28 Nov is PRELIMINARY) | Climate Pulse daily CSV, file created 2026-11-30 04:17 UTC |
| ERA5 December 2026 | not available; modelled N(Nov estimate, 0.1055), where 0.1055 is the SD of month-to-month changes of the monthly ERA5 anomaly, 1996-01..2026-10 | derived |
| GISS November 2026 | not published (due about 10 Dec); estimated a + b*ERA5_Nov + N(0, s), a = 0.5917, b = 0.9734, s = 0.0577 (120 months 2016-11..2026-10) | derived |
| market | "Where will 2026 rank among the hottest years on record?", rank 1: bid 0.927, ask 0.940, last 0.949, outcomePrices 0.9335; rank 2: bid 0.05, ask 0.063 | gamma, read 2026-12-01 00:31:33 UTC |

Check of the daily-mean shortcut: the mean of daily anomalies minus the published monthly anomaly is -0.0002 (Oct 2026), -0.0048
(Sep 2026), +0.0006 (Aug 2026), +0.0024 (Nov 2025), -0.0002 (Oct 2025).

## Result

- Central estimate: GISS November 2026 about 1.71 (ERA5 November anomaly 1.15 is 0.25 above October's 0.90).
- Record to beat: 2024 at 1.28 (the market resolves on the 2-decimal annual figure; a tie takes the rank of the year it ties with).
  With Jan-Oct summing to 12.68, rank 1 needs Nov + Dec GISS >= 2.62 in total (annual mean >= 1.275 before rounding), average 1.31 per month.
  October, September and August 2026 were 1.55, 1.39 and 1.42.
- At the central November estimate the **December GISS anomaly needed for rank 1 is 0.91** (December 2025 was 1.05), which on the fitted line is an
  **ERA5 December anomaly (1991-2020 base) of about 0.33**; ERA5 was 0.90 in October and has averaged 1.15 in November (last days 1.26-1.38).
  December would have to fall about 0.83 below the November level in one month, which is 7.8 times the SD of such changes.
- Monte Carlo (200,000 draws, seed 7): P(rank 1) = 1.0000 (no draw below the record), P(rank 2) = 0.0000, P(rank 3) = 0.0000, P(rank 4 or lower) = 0.0000.
- Market: rank 1 mid 0.9335 (bid 0.927 / ask 0.940), volume 3.97 M USD. The 0.0665 left to the other outcomes is not explained by this arithmetic.
  What it can only be, within this model: non-arithmetic risk (the resolution figure is the annual `No_Smoothing` value of a GISS page I may not request,
  possible changes or unavailability of the NASA figure, which the rules route to a "consensus of credible reporting", and the GISS note on AIRS drift of 13.11.2026
  that I could not read) or plain illiquidity of a thin side. I did not test which.

## What this does and does not say

- It says: on the numbers above the arithmetic puts 2026 above 2024 by a wide margin and the market price leaves about 6.6 cents of
  unexplained room. It does not say the 6.6 cents is free: part A shows that on monthly ladders the market already prices the outcome far better than this model
  (see results.md), and nothing here tests resolution risk.
- Weak points: November is 28 days (last day preliminary) and the fit uses the revised public copy of GISTEMP; December is a random-walk guess with an
  SD taken from 30 years of changes, which understates the chance of a sharp reversal, but the needed reversal is far outside any observed change (the
  largest one-month drop in the 1996-2026 ERA5 anomaly series is -0.34, in Feb 1999; none is below -0.5, against the -0.83 needed here).
- To check on 10 December: the November GISS value (needed: the sum of Nov and Dec at 2.62 or more) and the ERA5 November monthly file.
