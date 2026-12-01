# RND2-01. ERA5 against GISTEMP: results

Executor run 2026-12-01 (start 00:11:58 UTC). Frozen inputs: `../COMMON.md`, `../../round1/COMMON.md`, `protocol.md` (hashes at the end).
Implementation decisions: `NOTES_IMPL.md` (frozen copy `NOTES_IMPL.frozen.md`, written 00:22:57 UTC before any deciding number).
Code: `common.py`, `model.py`, `s01_events.py` .. `s09_results.py` (`results_template.md` is the text skeleton that `s09_results.py` fills from `out/`). Small tables: `out/`.

## Verdict: KILL

Three of the four kill conditions fire (K2, K3, K4). The sample condition holds (@@N_usable@@ usable ladders, at least 24 needed). Verdict order of
`../COMMON.md`: no INCONCLUSIVE condition applies, so the kill conditions decide.

| condition (frozen in NOTES_IMPL) | value | fires? |
|---|---|---|
| sample: usable priced ladders >= 24 | @@N_usable@@ of @@N_events_total@@ ladders (226 markets, 26 target months 2024-09..2026-10) | holds |
| K1 residual SD > 0.06 (mean over 26 target months of the in-sample SD of the 120-month fit) | @@K1_mean_s@@ (median @@K1_median_s@@, max @@K1_max_s@@) | **no** |
| K2 ladders with Brier(model) < Brier(market mid, normalised) fewer than 24 | **@@K2_wins_norm@@ of @@N_usable@@** (raw, unnormalised market prices: @@K2_wins_raw@@) | **yes** |
| K3 market price of the realised bucket >= 0.8 at entry in >= 70% of ladders | **@@hit_n@@ of @@N_usable@@ = @@hit_pct@@%** | **yes** |
| K4 rule negative after fees | **total @@K4_total_net@@ USD on @@spent@@ USD spent, @@mean_net@@ USD per ladder** | **yes** |
| CANDIDATE bound: 5th percentile of the bootstrap mean net per event > 0 | @@boot5@@ (95th percentile @@boot95@@); 2,000 draws over ladders, seed 7 | not met |

Reading of the numbers, with the cautions that matter:

- Mean Brier over ladders: model @@mb_model@@, market (normalised) @@mb_norm@@, market (raw) @@mb_raw@@. Paired difference (model minus market),
  mean @@d_norm@@ normalised and @@d_raw@@ raw: the model is worse by a wide margin, not a narrow one.
  The reason is visible in the K3 row: at the entry point the market already prices the realised bucket at @@real_mid_pct@@% on average (temperature ladders: >= 0.8 in @@hit_temp@@%, rank ladders in @@hit_rank@@%),
  while a one-variable ERA5 fit with SD 0.058 spreads its probability over 3-4 buckets of width 0.05.
- K1 does not fire on the number the frozen rule uses, but it is close, and the other readings of "residual SD" are above 0.06: out-of-sample
  RMSE of the one-step prediction against the revised series @@oos_rmse@@ (SD of the errors @@err_sd@@, mean error @@err_mean@@); against the true-to-date bucket midpoints
  (n = @@mid_n@@ interior winning buckets) RMSE @@mid_rmse@@, SD @@mid_sd@@, mean @@mid_mean@@. These do not decide under the frozen definition; they are given so the reader can see that a
  stricter definition of the SD would also have fired K1.
- K3 by month (a month counts when all its usable ladders are hits): @@hit_m@@ of @@n_months@@ = @@hit_m_pct@@%, which would not fire. K3 is decided on ladders as frozen; K2 and K4 fire either way.
- The rule trades @@n_trades@@ buckets in @@lad_trade@@ of @@N_usable@@ ladders at a mean price of @@tr_price@@, where the model's mean is @@tr_model@@; @@tr_won@@ of @@tr_n@@ trades won
  (0 of @@tr_temp_n@@ on temperature ladders, @@tr_rank_won@@ of @@tr_rank_n@@ on rank ladders). Gross result before fees @@gross@@ USD, fees @@fees@@ USD. The loss is not a fee effect.
- This is a TAPE RESULT: the price is the last CLOB `prices-history` print at or before the entry time (all within 8 h of it, median 1 h), not a best ask from a recorded book, and 20 USD is assumed filled at it. Nothing here shows what depth was available.
  Entry time is the fallback (7th of the following month, 12:00 UTC) for every ladder, see "What would make this untrustworthy".

## Reported with every deciding number

Sample: 43 ladders = 29 temperature ladders (26 months plus the sibling ladders Apr 2025 "Lower Ranges", Oct 2025 "Lower strikes", Aug 2026 "HIGHER STRIKES") and 14 rank
ladders (Sep 2025..Oct 2026); 226 markets; 26 target months; 26 distinct entry calendar days (the 7th of 2024-10..2026-11); one entry price per market, so market-days = 226 market-entries;
gamma volume of the 43 events @@vol_m@@ M USD (sum of market volumes over each event's life). Markets not processed: none; all 226 resolved 0/1 with one Yes per ladder, all priced at fidelity 60 minutes.

@@SPLIT@@

Concentration (share of the sum of absolute ladder results, cluster = ladder): top 1 = @@c1@@%, top 3 = @@c3@@%, top 10 = @@c10@@%. Only two ladders have a positive
result (both rank ladders: +@@pos1@@ and +@@pos2@@ USD); the other 41 are zero (9 ladders without a trade) or negative. Both halves have the same sign (K4 on halves: @@h1net@@ and @@h2net@@ USD; K2 wins @@h1w@@ of @@h1n@@ and @@h2w@@ of @@h2n@@).
K1 on halves of the 26 target months: mean in-sample SD 0.0578 and 0.0577 (first 13 and last 13 months).

If the four ladders whose price sum is far from 1 (Oct 2024 0.796, Sep 2026 0.672, Mar 2026 0.379, Oct 2026 1.116; thin buckets whose last print may be stale) are dropped, the other @@ok_n@@ ladders still lose @@ok_tot@@ USD (@@ok_mean@@ per ladder). This is a description of the sample, not a variant of the rule.

## Tables

### T1. The fit and K1 (per target month; the GISTEMP column is the revised public copy, see the untrustworthy list)

Fit: OLS on the 120 months before the target month, ERA5 anomaly (1991-2020) against GISTEMP (1951-1980 base). The slope b stays between 0.94 and 0.98.

@@FIT@@

Prediction errors against the revised series: mean @@err_mean@@, SD @@err_sd@@, RMSE @@err_rmse@@, range @@err_min@@ .. @@err_max@@; @@g1@@% of months outside 1 s and @@g2@@% outside 2 s (a normal model expects 32% and 5%).
Largest misses: Mar 2026 +0.197, Mar 2025 +0.143, Feb 2026 +0.126, Aug 2025 +0.103; the model is too low in most of these (positive error = GISTEMP above the prediction), mostly in February to April.

### T2. Bucket midpoints against the prediction (true to their dates, interior winning buckets only; `out/midpoint_check.csv`)

@@MID@@

### T3. Per ladder: Brier, market price of the realised bucket, trades, net (all 43; `out/ladders_summary.csv`; trades in `out/trades.csv`)

@@LADDER@@

### T4. Vintage check (two public copies and the resolved buckets)

- The two public copies of the GISS table (`datasets/global-temp`, 1880..2025-12, and the Volgat copy of about 2026-11-15) agree on @@v_agree@@ of @@v_n@@ overlapping months 1999-2025; @@v_diff@@ differ by 0.01 (max @@v_max@@). Refitting the three months where both reach, with each copy, gives the same s to 0.0002. So these two copies do not measure GISS's own vintage drift.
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
7. **Fee.** 0.01 on every market (today's weather rate), whether or not the market charged it at the time; fees are @@fees@@ USD of a @@K4_total_net@@ USD result, so the fee assumption is irrelevant to the verdict.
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

@@FOOTER@@
