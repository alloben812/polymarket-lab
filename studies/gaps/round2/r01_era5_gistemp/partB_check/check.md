# RND2-01 Part B: independent check of the "2026 rank 1" lead

Verifier run 2026-12-01, 00:44 to about 00:57 UTC (clock by `date -u`). Own code in this folder (`an1.py` .. `an4.py`, `an_load.py`, `book_calc.py`);
no function of the test was imported. Inputs: the files the test saved under `data/r01_era5_gistemp/` (no re-download). New requests: gamma (2 reads), CLOB book (2 + 2 reads,
2 s apart, User-Agent research-probe/1.0), carbonbrief.org (robots.txt, 3 guessed terms URLs, 1 article; see section 7). Never requested: data.giss.nasa.gov. No trade, no order, no key.
Not advice. Raw outputs: `an1_out.txt`, `an2_out.txt`, `an3_out.txt`, `book_out.txt`, `levels.txt`, `gamma_event.json`, `book_rank1.json`, `book_rank2.json` (first reads in `first/`).

## Verdict in three lines

1. The arithmetic is not the weak point: with the copy of the NASA table, November plus December need only 2.62, and November alone is very likely above 1.5 (ERA5 says about 1.71 on the NASA scale).
   Under every scenario of the brief that has any support in the history, rank 1 holds; the only scenario that fails it (c) is a path with no precedent in the 46 Novembers-Decembers since 1980.
2. The lead is only as good as three things nobody has checked from the source: the Jan-Oct values (a hobbyist copy of the table; two months sit 0.01 outside the buckets the monthly markets resolved to),
   the ERA5 daily November (no second source yet; C3S bulletin due about 5-8 Dec), and what the resolution page shows (the rules name a page I may not read).
3. At ask 0.94 the market charges about 6 cents for non-arithmetic risk. I found no evidence that this is mispriced and I cannot price that risk; the order book offers only $48.67 of rank-1 asks at or below 0.97.

## 1. January-October 2026: values against the resolved buckets

Monthly values the forecast used (copy of the GISS table in the repository Volgat/nasa-jukebox-2026, `raw/volgat_gistemp_monthly.csv`; my read of the file gives the same ten values and sum 12.68)
against the winning bucket of each closed monthly market (`ladders.csv`, `final_yes = 1`; a bucket is read as inclusive at 0.01 resolution; where a month has two ladders both are applied, I took the intersection):

| month | copy value | resolved bucket (intersection of ladders) | inside? |
|---|---|---|---|
| Jan | 1.08 | 1.05-1.09 | yes |
| Feb | 1.23 | 1.20-1.24 | yes |
| **Mar** | **1.30** | 1.25-1.29 | **no, 0.01 above the top** |
| Apr | 1.16 | 1.15-1.19 | yes |
| May | 1.13 | 1.10-1.14 | yes |
| Jun | 1.18 | 1.15-1.19 | yes |
| Jul | 1.24 | 1.20-1.24 | yes (top edge) |
| **Aug** | **1.42** | 1.38-1.41 (higher-strikes ladder; the other ladder says >1.29) | **no, 0.01 above the top** |
| Sep | 1.39 | 1.35-1.39 | yes (top edge) |
| Oct | 1.55 | >1.49, i.e. 1.50 or more | yes |

Two months are outside, both by 0.01 and both above (the copy is higher than what the market resolved to; the usual cause is a later revision of the table by 0.01, which I could not confirm without the source).
What the resolved buckets alone imply for the Jan-Oct sum:
- lowest: 1.05+1.20+1.25+1.15+1.10+1.15+1.20+1.38+1.35+1.50 = **12.33** (then Nov+Dec would need 2.97, average 1.485);
- highest: the nine closed buckets give at most 11.18, and October has no upper edge (">1.49"). With October at the copy's 1.55 the highest is **12.73** (Nov+Dec would need 2.57). Without an October value there is no finite highest.
- the copy sum 12.68 sits inside [12.33, 12.73]; if March and August are each 0.01 lower (as the buckets say) it is 12.66 and the need is 2.64.
Context, same test on older months (all numeric ladders, 29 ladders, 2024-09 to 2026-10): the copy lies outside the resolved bucket in 7 of 29 (2024-09, 2024-11, 2025-06, 2025-10 twice, 2026-03, 2026-08).
Earlier misses are in both directions and larger (2025-06: copy 1.06 against bucket 1.00-1.04). The datahub copy of GISTEMP (`gh_datasets_monthly.csv`, to 2025-12) differs from the Volgat copy in 22 of 324 months, always by 0.01.
So the 2026 values are right to about +-0.01 per month by the buckets, but the table as it stands today is not what each market resolved to; the annual market resolves on the table as NASA shows it when the row appears.

## 2. The market: full rules from gamma (read 00:44:50 UTC; again 00:50:19, unchanged)

Event "Where will 2026 rank among the hottest years on record?", slug `where-will-2026-rank-among-the-hottest-years-on-record`, rank-1 market id 678686 ("Will 2026 be the hottest year on record?"), negRisk, active, not closed. The text of the event and of the market is identical. Exact sentences:

- Subject: "This market will resolve according to the numerical rank of how hot 2026 is when compared against all other years for which the Global Land-Ocean Temperature Index has data."
- Ranking: "Years will be ranked in descending order, starting with the hottest as number 1, the second hottest as number 2, etc."
- Ties: "If 2026 ties with any other year, it will resolve according to the place the year it ties with occupies."
- Timing and revisions: "This market will resolve immediately once the specified data becomes available, regardless of whether the figure for the relevant years is later revised."
- Source and figure: "The primary resolution source for this market will be the figure found in the table titled "Land-Ocean Temperature Index (C)" under the column "No_Smoothing" in the row "2026" (https://data.giss.nasa.gov/gistemp/graphs/graph_data/Global_Mean_Estimates_based_on_Land_and_Ocean_Data/graph.txt)."
- Fallback if unavailable: "If NASA's "Global Temperature Index" is rendered permanently unavailable, other information from NASA may be used. If no information for 2026 is provided by NASA by March 1, 2027, 11:59 PM ET, this market will resolve based on a consensus of credible reporting."
- End date: gamma `endDate` 2027-03-02T04:59:00Z (= March 1, 2027, 11:59 PM ET). Resolution by oracle (UMA, bond 500), `fallbackResolutionType` none.
- Rounding: the rules say nothing about rounding. The figure is whatever the page shows in its column (the copy's annual means are means of twelve 0.01 values, published to 0.01). A tie therefore means equal at two decimals and takes rank 1 if it ties 2024.
- "Changes": the rules say that a later revision does not matter, but they do not say what happens if the figure shown for 2026 changes before it is "available", or if the row first appears as a partial-year value. See risks.
- Gamma also says `restricted: true`, fee type `weather_fees`, rate 0.01, exponent 1, takerOnly, rebate 0.25, min order 5 shares, tick 0.001.

Which year holds the record in the figure the market uses: I cannot read that page. In the copy of the table (annual = mean of the twelve monthly values) the record is **2024 at 1.28** (1.282 unrounded), then 2025 1.19 (1.186), 2023 1.17 (1.169), 2016 1.01, 2020 1.01.
2026 needs a published 1.28 or more: mean of twelve monthly values at least 1.275, sum at least 15.30, so with Jan-Oct 12.68 **Nov+Dec of at least 2.62 (average 1.31)**. Tie at 1.28 gives rank 1.
Unverified: that the page's 2024 figure is 1.28 and not revised; that the 2026 row exists only after December data.

## 3. ERA5 November 2026 to date, recomputed

Code `an2.py`; file `raw/era5_daily_global.csv` (Climate Pulse; header says 1940-01-01 to 2026-11-28; column `anom_1991_2020`). Baseline: **1991-2020** (the file's own climatology), anomaly in degC.
- Rows for 2026-11: 28 (27 FINAL, 28 Nov PRELIMINARY). **Mean of daily anomalies 1-28 Nov = 1.1504** (FINAL days only 1.1417; days 1-14 1.0673; days 15-28 1.2334; range 0.97 to 1.38). Same number as the test's.
- Continuity: 20-31 Oct daily values 0.88-1.10, 1-5 Nov 1.08-1.16; no jump or gap at the month boundary.
- Shortcut "mean of daily values = published monthly": for the last 36 months (2023-11 to 2026-10) the difference (daily mean minus published monthly) has mean -0.0001, SD 0.0029, **largest absolute 0.0054** (+0.0054 in Feb 2025 and Feb 2026; -0.0048 in Sep 2024, Sep 2025 and Sep 2026). Every month is listed in `an2_out.txt`. Since 1990 (442 months): same, SD 0.0028, max 0.0054. The shortcut is good to about +-0.005.
- Partial month: days 1-28 minus the full November mean, 1940-2025: mean -0.0008, SD 0.0094, range -0.020 to +0.024. So the unseen 29-30 Nov move the monthly value by about +-0.01 (the forecast ignored this; it is small).
- How unusual: no month in the 1042-month ERA5 monthly series (1940-01 to 2026-10) exceeds 1.1504; the previous top is Sep 2023 at 0.931 and Oct 2026 at 0.904 (second). November 2026 to date is 0.22 above any monthly value ever, and the highest previous November is 0.854 (2023).
  Change October to November: 2026 so far +0.246 against 1940-2025 mean -0.020, SD 0.112, previous maximum +0.240 (1976): z about +2.4, a record rise. November minus the mean of the previous three months: +0.293, z +2.6 (ERA5 monthly series 1940-2026), equalled or exceeded in only 6 of 1039 months.
  The size fits the situation reported publicly (record El Nino, three months above 1.5 C), and the daily series is internally smooth, but I have no second source for November. Climate Pulse is the same ERA5 product as the monthly file.
- Link to the NASA scale (the forecast's regression, refitted by me on 2016-11 to 2026-10, 120 months): a = 0.5917, b = 0.9734, residual SD 0.0577: identical to the forecast. Prediction for November: **1.7115**. The mean residual of the last 12 months is +0.038 (Feb and Mar 2026 +0.12 and +0.19), so NASA has recently run above the line, not below.
  NASA minus ERA5 by month in 2026: 0.57, 0.70, 0.77, 0.64, 0.58, 0.62, 0.57, 0.57, 0.57, 0.65 (annual 2023 0.568, 2024 0.562, 2025 0.594; 2026 Jan-Oct 0.623, 2024 Jan-Oct 0.568, 2025 0.600).

## 4. NASA monthly changes since 2000 (copy series `volgat`, 1999-2026) and ERA5

Full table in `an3_out.txt` (26 years). Summary, 2000-2025:
- October to November (NASA): mean +0.009, SD 0.114; best +0.22 (2001), **worst -0.24 (2022), -0.19 (2003, 2018)**.
- November to December (NASA): mean -0.058, SD 0.141; best +0.22 (2003); **worst -0.36 (2010), -0.28 (2020), -0.26 (2012), -0.22 (2004)**. Since 1980 (datahub copy, 46 changes, used in scenario (b)): mean -0.014, SD 0.143, min -0.36 (2010), max +0.25 (1982).
- Worst single-month NASA drop since 1999: -0.36 (Dec 2010); since 1880 (datahub): -0.48 (Mar 1960); no drop of -0.80 or more in 1880-2025.
- Largest disagreement between the ERA5 monthly change and the NASA monthly change: October to November: **0.101 in 2017** (ERA5 -0.111, NASA -0.01), SD of the disagreement 0.042; November to December: **0.124 in 2010** (ERA5 -0.236, NASA -0.36), SD 0.036.
  Any pair of consecutive months since 1999: largest 0.180 (Jul to Aug 2014: ERA5 +0.07, NASA +0.25), SD 0.060.
  The forecast needs the NASA October-to-November change to be about +0.16 (1.55 to 1.71) while ERA5 says +0.25: that is NASA lagging ERA5 by 0.09, inside what has happened (0.10 in 2017, 0.18 in 2014) but not nothing.
  If NASA only repeated the ERA5 rise (1.55 + 0.246) it would be 1.80; if it gave back 0.18 of that it would be 1.62.

## 5. Scenarios for P(rank 1)

Common frame: copy Jan-Oct sum 12.68 (rank 1 needs Nov+Dec >= 2.62), record 2024 = 1.28, 2025 = 1.19. All draws are on the NASA scale. P is for the arithmetic only, never for source or resolution risk.

(a) The forecast's own: November = 0.5917 + 0.9734 x 1.1504 + N(0, 0.0577) (centre 1.7115); December ERA5 = November ERA5 + N(0, 0.1055), NASA December = line + N(0, 0.0577).
 My replication: 200,000 draws, seed 11: **0 failures, minimum Nov+Dec 2.862**; analytic: sum mean 3.423, SD 0.131, z = 6.1 to 2.62. P(rank 1) > 0.999999 on this model; the model has no fat tails and no December shift, so this is a statement about the model, not the world.

(b) November NASA = regression minus 3 residual SD = 1.7115 - 3 x 0.0577 = **1.5383**; December = November + a change drawn from the 46 empirical November-to-December changes of 1980-2025 (datahub copy):
 rank 1 needs the change >= 2.62 - 2 x 1.5383 = **-0.457**; the worst of 46 is -0.36, so **46 of 46 pass: P = 1.000** (empirical frequency, so the resolution is 1/46; with the Rule of Three the 95 percent upper bound on a failure is about 6.5 percent per draw if the 46 are all the information, which they are not for a 0.46 fall).
 Same with November also drawn N(1.7115, 0.0577) and December = November + empirical change, 200,000 draws: 0 failures (threshold 2.62 and 2.64).
 Sensitivity to the Jan-Oct sum: threshold 2.64 (sum 12.66, March and August each 0.01 lower): need -0.437, 46/46. Threshold 2.57 (12.73): 46/46. Threshold 2.97 (12.33, the lowest sum the buckets allow, which also needs October to be exactly 1.50): need -0.107, **34 of 46 pass, P = 0.74**.
 That last row is the one place where the bucket uncertainty matters, and it is an extreme corner: the lowest sum needs every month at the bottom of its bucket.

(c) November = lowest of Aug-Oct 2026 minus 0.2 = 1.39 - 0.2 = **1.19**; December = 0.3 below = **0.89**. Sum 2.08; annual mean (12.68 + 2.08)/12 = 1.2300, published 1.23: above 2025 (1.19), below 2024 (1.28): **rank 2, P(rank 1) = 0** in this scenario by construction. It needs NASA November 0.52 below the regression, 0.36 below October and 0.26 below the Aug-Oct mean (25 of 1749 months since 1880 fell that far below their previous three-month mean, the last in 2017), then December 0.30 lower again: December 0.89 would be 0.49 below the mean of Sep-Nov, which has happened once since 1880 (Jan 1893).
 (Mixed case shown for scale: Nov 1.39 gives December needed 1.23, a change of -0.16, which 5 of 46 Novembers-Decembers exceeded.)

(d) What would have to happen for rank 1 to fail: Nov+Dec < 2.62 (average < 1.31, published annual 1.27 or lower). Pairs (November -> December needed -> change needed -> share of the 46 historical Nov-to-Dec changes that are at least that bad):
 1.71 -> below 0.91 -> -0.80 -> 0/46; 1.60 -> 1.02 -> -0.58 -> 0/46; 1.55 (= October) -> 1.07 -> -0.48 -> 0/46; 1.50 -> 1.12 -> -0.38 -> 0/46; 1.45 -> 1.17 -> -0.28 -> 1/46; 1.39 (= September) -> 1.23 -> -0.16 -> 5/46; 1.31 -> 1.31 -> 0 -> 25/46; 1.19 -> 1.43 -> +0.24 -> 45/46.
 Relative to the preceding three months (Aug-Oct 2026 mean 1.4533): the two-month average 1.31 is 0.143 below it. In the copy series (1999-2026) 33 of 330 two-month windows were that far below the preceding three-month mean (10 percent), the last starting Dec 2025 (1.213 -> 1.065) and May-Jun 2025, 2024-05; only one of them was a November-December window, 2022 (0.93 -> 0.76).
 In the datahub series since 1950: 158 of 1748 windows, 12 Nov-Dec windows, last November 2022. That is the unconditional base rate and it is not small; what protects rank 1 is that November is already half observed in ERA5. Conditional on November at the regression value, December would have to be 0.64 below the mean of Sep-Nov: **never happened** (0 months since 1880 in the datahub series). Conditional on November equal to October (1.55), December would have to fall 0.48: never since 1980, at most -0.36.
 Failure therefore needs either NASA November at about 1.40 or lower (0.31 below the line, 5.4 residual SDs; ERA5-versus-NASA monthly-change disagreement of 0.10 to 0.18 would not do it alone), or a December collapse with no precedent in the series, or a lower Jan-Oct base (revisions, a different table), or a source or resolution event.

## 6. Order book, rank 1 and rank 2 (CLOB `book`, read only)

Clock: gamma 00:44:50, first books rank 1 00:45:18 (book timestamp 00:44:38), rank 2 00:45:20 (00:45:10); second reading gamma 00:50:19, rank 1 00:50:22 (book timestamp 00:49:55), rank 2 00:50:24 (00:49:47). Rank-1 asks identical in both readings. Days to end date 2027-03-02 04:59 UTC: 91.17.
Gamma (second reading): rank 1 bid 0.927, ask 0.940, last 0.949, price 0.9335 (updated 00:48:59); rank 2 bid 0.05, ask 0.063, last 0.032. Volume of the rank market 3.97 M USD; rank-1 market 0.81 M.

Rank 1 (Yes token), asks up to 0.97, price x shares: **0.940 x 5 | 0.949 x 5.23 | 0.950 x 10 | 0.966 x 20.5 | 0.970 x 10**. Total 50.73 shares = $48.67. Next: 0.977 x 205, 0.978 x 150.9, 0.979 x 936, 0.980 x 4345 (23 more levels above 0.97).
Bids: 0.927 x 19.99 | 0.923 x 220 | 0.922 x 500 | 0.920 x 1230 | 0.916 x 10 | 0.906 x 10 | 0.881 x 13 | 0.880 x 13 | 0.85 x 20 | 0.849 x 20 (57 levels; $1,990 of depth at 0.90 or better).
Rank 2 (Yes token), asks up to 0.97: 0.063 x 15.63 | 0.070 x 5 | 0.073 x 18 | 0.074 x 10 | 0.075 x 100 | 0.077 x 1000 | 0.079 x 30 | 0.080 x 20 | 0.083 x 40 | 0.084 x 740 | 0.085 x 19 | 0.086 x 10 | 0.087 x 233 | 0.088 x 1035 | 0.089 x 545 | 0.090 x 45.5 | 0.094 x 90 | 0.095 x 860 | 0.096 x 790 | then 0.146 x 150, 0.147 x 8, 0.151 x 390, 0.160 x 100, 0.249 x 400, 0.250 x 150, 0.279 x 1892, 0.280 x 6060, 0.359 x 770, 0.360 x 333, 0.532 x 775, 0.589 x 770, 0.590 x 750, 0.640 x 5, 0.80 x 500, 0.85 x 15, 0.87 x 20, 0.94 x 22, 0.945 x 636, 0.948 x 1323, 0.949 x 5882, 0.950 x 2915, 0.96 x 34, 0.967 x 1000, 0.969 x 2025, 0.970 x 9000. Full list in `levels.txt`. Bids: 0.05 x 5 | 0.031 x 100 | 0.030 x 5 | 0.022 x 41 | 0.021 x 571 | 0.020 x 2760. The rank-2 levels above 0.10 are far from the touch (0.063); I did not look into what they are.
Fee: gamma `feeSchedule` rate **0.01**, exponent 1, takerOnly, `feeType` weather_fees; docs in the repository (`data/pm_docs/trading_fees.md`): fee = C x rate x p x (1 - p), takers only, in USDC. At 0.94 the fee is 0.000564 USDC per share (0.06 percent).
Net return per USD if rank 1 resolves Yes (buying at the ask, taker, payout 1 per share; I did not model how the fee is collected, it is 0.06 percent or less):
- at 0.940: cost 0.940564, **net +6.32 percent per USD**, per day to the end date 0.0693 percent (simple, 91.17 days; annualised 25 percent). Break-even probability 0.9406.
- at 0.949: +5.32 percent; 0.950: +5.21 percent; 0.966: +3.48 percent.
- walking the book: $100 buys at an average 0.9683, net +3.24 percent; $1,000 at 0.9775, +2.28 percent; $5,000 at 0.9794, +2.08 percent (ask depth up to 0.97 is only $48.67).
- the end date is the outside limit. The rules say the market resolves once the data is available; if NASA publishes the December table in mid-January (the 2025 release was 2026-01-14 per the GISS news page), about 44 days remain: 6.32 percent / 44 = 0.143 percent per day. This date is an assumption.
If rank 1 does not resolve Yes the stake is lost (rank 1 is a Yes/No share).

## 7. Public reporting (web search; NASA GISS host never requested)

- **The NASA note of 13 November 2026 about instrument drift: not found.** Three searches (AIRS, GISTEMP, drift, Gavin Schmidt) returned only 2019-2020 papers and presentations on AIRS channel drift (Strow and DeSouza-Machado 2020, a 2020 AIRS/CrIS slide set), nothing from November 2026. The GISS GISTEMP news page, as the search index shows it, lists the 2026-01-14 release as the latest item. So the note exists only in the forecast's text; I could not see it, and I cannot say it is absent.
- Copernicus C3S Climate Bulletin for October 2026 (the test saved the page, `raw/bull/2026-10.html`; read from that file): October 0.90 above 1991-2020 (record October); Jan-Oct 2026 at 0.64, second warmest, 0.07 below the same period of 2024; the C3S model gave about 80 percent for second place and about 20 percent for tying or exceeding 2024 (0.72) **in ERA5**, computed before November. That model is an ERA5 statement. On ERA5 data alone November at 1.15 changes the picture (2026 would need November-December of about 1.10 on average to tie 2024 in ERA5; November is running at 1.15), but this is my arithmetic and not C3S's.
- Carbon Brief, "State of the climate: 2026 likely to tie with 2024 as the warmest year on record" (published 2026-11-03, modified 2026-11-11, data through September; read with curl, robots.txt `Disallow:` empty, crawl delay 10 s honoured; the site shows a CC licence footer and I did not find a terms page: the three terms URLs I tried were 404 or the privacy page): record **likely in NASA GISTEMP (82 percent)**, very likely in Berkeley Earth (97), 48 in JRA-3Q, 34 in NOAA, 18 in ERA5; July 2026 a narrow record in GISTEMP and NOAA; August a record in all six datasets; a strong El Nino with Nino3.4 peak expected around December. It also notes that datasets may split (as in January 2015). This agrees in direction with the forecast and is independent of the copy, but predates the October value and November.
- Berkeley Earth update for September 2026: 2026 likely a record year (no number found). No October 2026 update found.
- Nothing found about GISTEMP being discontinued, delayed or revised as of November 2026; the searches returned only pieces up to January-June 2026, so this is absence of evidence. A January 2026 AFP piece mentions federal climate-science funding cuts without any effect on the GISTEMP release.
- No public reporting on the November 2026 daily ERA5 values found; no C3S November bulletin yet.

## 8. What I could not verify

1. Any NASA figure from the source: the Jan-Oct monthly values and the annual table come from a hobbyist repository (a Space Apps sonification project; its README says the file was downloaded from the GISS CSV and it was taken about 15 Nov); the only independent support is the monthly market buckets (+-0.01 to +-0.04 wide) and Carbon Brief's qualitative statements about July and August. Two months disagree with the buckets by 0.01.
2. What `graph.txt` shows today: whether a 2026 row exists, whether it can appear as a partial-year value before December data is in (the rules say "resolve immediately once the specified data becomes available"), what the 2024 and 2025 annual figures there are, whether the "No_Smoothing" annual value equals the mean of the twelve rounded monthly values. A partial-year row before the end of the year would be a resolution risk in either direction.
3. The NASA note of 13 November 2026 and any content on instrument drift; whether it changes the table or the analysis.
4. ERA5 November from a second source; days 29-30 Nov; the final value of 28 Nov (PRELIMINARY).
5. The December NASA value: the model is a random walk with no El Nino term; the El Nino forecast peak in December would push upward, but this is not modelled.
6. How UMA/Polymarket would treat a revised or unavailable figure beyond the rules text; the timing of the NASA release (mid-January is an inference from the 2025 release date).
7. Why the rank-1 No side is priced at 0.0665 (the 6.6 cents are not explained by the arithmetic); what the far rank-2 ask levels are.
8. Whether fee collection reduces shares or USDC on the buy; the net return above uses the formula only.
9. The CLOB book is a snapshot: at 00:50 only $48.67 of rank-1 asks were at or below 0.97, so the return above applies to a few dollars, not to size.
