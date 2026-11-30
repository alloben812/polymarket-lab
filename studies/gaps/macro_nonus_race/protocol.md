# Protocol — non-US macro releases and central banks as a race

Written 2026-11-30 ~12:05 UTC, before any outcome-based statistic of this study was computed. Before writing it I
looked only at: the event lists of `studies/gaps/sched_numbers_census` (`data/gaps_sched_census/events_*.json.gz`:
titles, end dates, rules text, market counts, volumes), the market table and release calendar of
`studies/gaps/econ_release_lag` (`data/gaps_econ/markets.json`, `release_status.json`, `confirm.json`, its
`release_calendar.py`), and the published results and audit of `econ_release_sniper` (I know its aggregates: non-US
releases carried $279 of the $487 primary, UK CPI October $122; RBNZ October carried half of its T + 3 s cell). This
file is frozen once saved; anything thought of later goes to "Ideas, not tested" in results.md.

## 1. Question

For every non-US scheduled release with Polymarket markets (statistics offices and central banks, 2026-08-01 ..
2026-11-30, and the December 2026 calendar): how is the number published and how fast can a program read it; how
big is the stale pool and how fast is it taken (by seconds after the scheduled time, by which wallets); and what does
one prepared taker order of $20 / $50 / $200 make if it is matched 1 s, 3 s or 10 s after the scheduled time, after
the 0.01 taker fee. Rank the series by expected dollars a month at 1 s and 3 s, list the December dates with markets
open now, and say which series deserve a paper probe first. The owner's set-up: Mac in Serbia, reaction "a few
seconds", new account (no rebates), about 200 EUR, live tickets $1-20.

## 2. Data and sample (fixed now; fits the ~110 min budget)

- **S1 (cached, no download):** every non-US market in `data/gaps_econ/markets.json` (121 markets, mechanical
  mapping per that study, all with volumeNum >= 5,000) with the release second T of `econ_release_lag`
  (`confirm.json`). Releases that study DROPPED because the tape did not confirm the time (ECB Sep/Oct, BoE Sep, SNB
  Sep, RBNZ Sep, BoC Sep, BoI Oct) are KEPT here at their scheduled T: they are real releases, and a release where
  nothing moved is a zero, not a missing value. T is never moved.
- **S2 (new download):** every closed non-US release event in the census lists with end date 2026-08-01 .. 2026-11-30
  that is not in S1, markets with volumeNum >= 5,000, binary, resolved (winner from gamma `outcomePrices`). Excluded
  before any tape: deadline markets ("PBoC rate change by Sep 30"), events whose markets closed before the release
  (China GDP Q3: closed 2026-10-19, release 10-20), the UK budget, price-level markets (EWY).
  - Fixed-second class F (standing publication time; date from the rules text): Banxico Aug 6 19:00 UTC (13:00
    Mexico City), RBA Aug 11 04:30 UTC (14:30 AEST), UK GDP Q2 Aug 12 06:00 UTC (ONS 07:00 BST), Argentina CPI July
    Aug 13 19:00 UTC (INDEC 16:00), Japan GDP Q2 Aug 16 23:50 UTC (08:50 JST Aug 17), Canada GDP June Aug 28 12:30 UTC
    (StatCan 8:30 ET), Bank of Israel Aug 31 13:00 UTC (16:00 IDT).
  - No-fixed-second class N (announcement after a meeting or at an unannounced clock time): Bank of Brazil (Copom)
    Aug/Sep/Nov, RBI Aug/Oct, Bank of Korea Aug/Oct/Nov, Bank of Japan Sep/Oct, SARB Sep/Nov, Colombia Sep/Oct, China
    CPI Jul/Aug/Sep/Oct (NBS, rules give only the month). Anchor for class N: D = the first block in which some market
    of the event prints its eventual winner at >= 0.90 after a 30-minute median <= 0.75 and stays >= 0.85 for the next
    10 minutes (the census definition). Class N numbers are "seconds after the fastest informed print", NOT after a
    publication second; they are reported separately and never mixed into the class F ranking at 1 s.
  - Tapes: `trades?condition=` newest first, stop 1,000 rows after crossing T - 2 h (class F) or closedTime - 12 h
    (class N); cap 200,000 rows per market. Cached under `data/gaps_macro_nonus/tapes/`. Sequential, cached.
- Period: 2026-08-01 .. 2026-11-30 = 122 days for S1 + S2 together. (S1 begins 2026-09-01; S2 adds August and the
  class N families; months per series are computed from the releases actually present.)
- Part 2 sources: scripted GETs from this sandbox (Chicago egress through the lab proxy, NOT Serbia, NOT Ireland) to
  the publishers' release pages, calendars and data APIs: at most 4 requests per URL spaced >= 2 s, status, time to
  first byte, total time, cache headers (Cache-Control, Age, CDN status, Server, Last-Modified), one cache-busting
  query per URL, and a HEAD/GET of the predictable address of the next release where a pattern exists.
- Part 2b (live, only if the clock allows): Canada GDP September, StatCan, today 2026-11-30 13:30:00 UTC (Polymarket
  event `canada-gdp-september-2026-mom` open). Poll The Daily page for today and the StatCan WDS API about once a
  second from 13:29:40 to 13:31:00 and record when the number first appears; afterwards read the tape of that event.
- Part 3: December 2026 calendar — open gamma events (census `events_open.json.gz`, refreshed by one gamma read per
  event slug if needed), dates from the rules text, clock time from the publisher's standing time (and from the
  publisher's calendar page where Part 2 reaches it).

## 3. Definitions (as in econ_release_sniper, so the numbers are comparable)

- Block time b = print timestamp - T (seconds). Match time m = b - 3 (lab rule; measured lag 1.06-3.33 s).
- Winner-buyable print: taker BUY of the eventual winner at p (wp = p) or taker SELL of the loser at p (wp = 1 - p).
- Stale print: winner-buyable, b >= 0, wp < 0.95. Taker profit after fee = z (1 - wp) - 0.01 wp (1 - wp) z.
- Pool windows (by m): first block (earliest b >= 0 with a stale print), m <= 1, 3, 5, 10, 30, 120 s, and all after T
  (to the end of the tape). For each: stale $, profit after fee, wallets, top-3 share, releases with any.
- Profit by block second b = 0 .. 20 per series; first-wave wallets (who prints in the first stale block) and the
  median b of each top wallet.

## 4. Strategy cells (all variants of this study; nothing else is tuned)

One prepared taker buy of the eventual winner per market, limit 0.95, arriving (matched) at m = a, consuming
winner-buyable prints with wp <= 0.95 whose match time is in [a, a + 2] (b in [a + 3, a + 5]), cheapest first, each at
most its printed size, until budget B is spent. Fill share S: we get z / (k + 1) of each print, k = distinct real
takers of stale prints in that market and window. Fee 0.01 p (1 - p) per share. Net = shares - cost - fee.

- Main grid: a in {1, 3, 10} s x B in {20, 50, 200} USD, scenario S: 9 cells.
- Bounds at B = 20 for a in {1, 3}: U (we displace every real taker; upper bound) and BI (behind the incumbent: the
  first stale block of each market is lost to the incumbents, we share the rest with S): 4 cells.
- Total 13 cells, all reported. Ranking cells: a = 1 and a = 3, B = 20, S (the owner's ticket size).
- Class F and class N are run with the same code; class N anchors at D (so "a = 1" there means one second after the
  fastest informed print's match time, i.e. b in [D + 1, D + 3]).

## 5. Split, unit, errors

- Early part: releases before 2026-10-15 00:00 UTC; late (reporting) part: from 2026-10-15. Both reported.
- Unit: release second (all events decided at the same second form one cluster). Mean per cluster, 95% bootstrap
  interval of the total by resampling clusters (10,000 draws, seed 1). Per month = total / 122 days x 30.4 for the
  whole sample; for a part: total / days of that part x 30.4 (early 2026-08-01..10-14 = 75 days; late 10-15..11-30 =
  47 days).
- Per series: releases, releases with fills, net per month, and the same at the 1 s and 3 s cells. A series with
  fewer than 2 releases with fills is ranked but marked "one-off".

## 6. Decision rule (fixed now)

- **LIVE MICRO-TEST** (owner's set-up) only if, over class F, the a = 3 s, B = 20, S cell has in the late part a
  positive total with bootstrap 95% lower bound > 0 and >= $20 a month, AND the BI bound at a = 3 s is still >= $10
  a month whole-sample, AND Part 2 shows at least one publisher of the series carrying that money readable by a
  script with no edge cache older than ~1 s (or busting works). The test then covers only those series.
- **PAPER PROBE** (no money; log our detection time and 1 s books at the real release) for the series ranked highest
  at a = 1 s if the a = 1 s, B = 20, S cell over class F is >= $10 a month whole-sample with lower bound > 0, but the
  live rule fails.
- **NOTHING TO TEST** if the a = 1 s, B = 20, S cell over class F is below $10 a month whole-sample or its lower bound
  is <= 0.
- Class N never qualifies for a live test by itself (no publication second to race to); it can only be named for a
  paper probe if its "1 s after the fastest print" cell is >= $10 a month.

## 7. Attacks before reporting a positive

Best release removed; best five markets removed; lag 2 s / 4 s instead of 3 s for the ranking cells; dearest print
first. Releases where the tape moved before T (block < 0, informed-looking prints) are listed. These are checks, not
new variants.
