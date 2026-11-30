# Protocol: exchange sweep from the trade tape (all families, 90 days)

Written 2026-11-30 13:20-13:40 UTC, before any outcome statistic on the main sample. Frozen after saving: no changed
thresholds, no added variants; new ideas go to "Ideas, not tested" in results.md.

## Question

The lab so far went from sources to markets and found that stale resting orders are taken within 1-2 s wherever it
looked. Here we go from the book's footprint (the public trade tape) to the source, without choosing markets: in
every market family of the exchange, find every repricing in the largest markets and measure how much money resting
at the old price was still being taken (by real takers) 0-1, 1-2, 2-5, 5-10, 10-30, 30-120, 120-600 s after the
repricing started, who took it, and what a slow small taker (Mac in Serbia or AWS eu-west-1, reacts a few seconds
after seeing the first print, 20-50 USD orders, new account, no rebates) could have taken.

## Data and sample

- Universe: gamma listing already in the lab (`data/gaps_calibration_map/listing/`, closed markets with
  `volumeNum >= 500`, endDate 2026-08-25..12-04), restricted to markets whose `closedTime` (fallback `endDate`) date is
  2026-09-01..2026-11-29. 443,580 markets. Early part: closed before 2026-10-16; late part: on or after.
- Families: `families.py` (rule below), then every family with fewer than 200 markets in the window is merged into its
  parent (`families.parent`), repeated until stable. Result: 82 families (list and counts in `out/universe.json`).
- Ranking: within a family, markets by gamma `volumeNum` descending. Nominal cap 150 per family (12,300 markets).
- Tapes: Data API v2 `trades?condition=<cid>` (taker-side rows: wallet, side, outcome index, price, size, block-time
  stamp in seconds). The API returns newest first and accepts no time window or offset (checked 13:17 UTC), so a tape
  can only be cut from the old end. **Per-market cap: the newest 4 pages = 4,000 rows.** A market with more fills is
  marked truncated; what we see of it is the last 4,000 fills (the end of its life). The share of its volume covered is
  reported.
- **Download order and the cap rule (fixed in advance):** markets are downloaded round robin by rank (rank 1 of every
  family, then rank 2, ...), 3 threads, at most ~2.9 requests/s in total, neutral User-Agent `research-probe/1.0`,
  until a hard deadline of 14:32 UTC. The effective cap `r_eff` is the largest r such that every family has all of its
  ranks 1..min(r, family size) downloaded (failed downloads excluded and counted). Only ranks <= r_eff enter the
  tables. If r_eff < 150 the report says so in the first lines. A 403 stops everything; a 429 pauses all requests for
  at least 60 s (or Retry-After), doubles the gap between requests, and a third 429 stops the download (no change of
  identity, no added concurrency).
- Pilot (code testing only, outside the sample window): the two largest markets of the 15 largest families among
  markets closed 2026-08-25..31 (30 markets, `data/exchange_sweep_tapes/pilot.json`; 12 were downloaded before a 429,
  enough to test code). No statistic from the pilot is reported.
- Resolution: gamma `outcomePrices` of the listing (`op`; [1,0]/[0,1] = resolved; anything else = unresolved).
- Raw API pages are never written to disk; compact rows are written under `data/exchange_sweep_tapes/raw/tapes/`.

## Families (`families.py`)

Up/down crypto by slug: `crypto-updown-{5m,15m}-{btc,eth,alt}`, `crypto-updown-1h`, `-4h`; commodities up/down
(xau, xag, wti, natgas) `finance-updown-short`. Other crypto (pmlab family "crypto"): `crypto-updown-daily`,
`crypto-hit` (hit-price, reach, dip-to), `crypto-level` (multi-strikes, above/below/between/price-of), `crypto-other`.
Esports by game tag: cs2, lol, dota2 split into `-ml` (moneyline types) and `-other`; `esports-valorant`;
`esports-other`. Sports: league by first matching tag (nfl, cfb, nba, cbb, wnba, mlb, nhl, soccer-top = EPL/La Liga/
Bundesliga/Serie A/Ligue 1/UCL/UEL/UECL, soccer-intl = Nations Leagues/friendlies/qualifiers, soccer-other, tennis, mma,
cricket, golf, f1, else sports-other) x type from `sportsMarketType` (ml = moneyline/child_moneyline/
tennis_completed_match; spread = *spread*/*handicap*; total = *total*/nrfi; prop = any other value; futures = none).
Rest by tag, first match: mentions, weather-temperature/weather-other, counters (tweets/posts/views/box office),
economics, finance-earnings/finance-prices/finance-other, elections, geopolitics, politics, tech-ai,
culture-awards/culture-other, other.

## Definitions

Price line. Every print is mapped to the implied price of outcome 0: a print on outcome 0 at q gives q, on outcome 1
gives 1 - q. Times are block-time stamps (s); a match happened about 2-3 s earlier (NOTES.md); all delays below are
measured stamp-to-stamp, so the shift cancels.

Repricing event (per market, scanning prints in time order):
- Pre-window: prints with stamp in [t - 300, t) where t is the stamp of the candidate print. Stable if it holds at
  least 5 prints and max - min <= 0.04. Level L = median of the pre-window. Require 0.05 <= L <= 0.95.
- Candidate t0: the first print whose implied price differs from L by >= 0.03, with a print within [t0, t0 + 10 s]
  that differs from L by >= 0.10 in the same direction. Jump J = the signed extreme deviation from L within
  [t0, t0 + 10 s]. Direction s = sign(J).
- After an event, the next event in the same market can start only after t0 + 600 s.
- Post level P10 = median implied price of the prints with stamps in [t0 + 540, t0 + 660]; if fewer than 3, the
  median of the last 3 prints with stamps in [t0 + 300, t0 + 600]; if none, missing.
- Confirmed: P10 present and s * (P10 - L) >= 0.10; or P10 missing and the market resolved in direction s (outcome 0
  paid 1 if s > 0, 0 if s < 0). Otherwise reverted (including P10 missing and unresolved/opposite).
- Value of the right side V (for confirmed events): price of the moved-to outcome at P10 (P10 if s > 0, 1 - P10 if
  s < 0); if P10 missing, the resolution value (1).

Clustering unit (one real-world event): repricing events of markets with the same gamma event slug whose t0 lie
within 120 s of the cluster's first t0 form one cluster; events of different event slugs in the same family with the
same t0 second are merged into that cluster too. Errors and intervals are clustered by it (bootstrap over clusters,
2,000 draws, 90% intervals).

Stale prints (measure 2, what real takers got). For a confirmed event, every print with stamp in [t0, t0 + 600] that
bought the moved-to outcome at price q, or sold the other outcome at price q' (equivalent buy at q = 1 - q'), with
q <= V - 0.02. Dollars = q x size. Profit after fee = size x (V - q - rate x q x (1 - q)). Buckets by stamp - t0:
0-1 (stamp = t0), 1-2, 2-5, 5-10, 10-30, 30-120, 120-600 s, i.e. [0,1), [1,2), [2,5), [5,10), [10,30), [30,120),
[120,600]. "Standing after 5 s" = buckets from 5 s on.

Fee rate: today's category rates (NOTES.md, since 2026-11-20): the listing's `feeRate` if present, else by family:
crypto up/down 5m/15m btc 0.05, other crypto 0.01, sports and esports 0.05, finance 0.05, tech 0.05, elections 0.05,
politics 0.01, economics 0.01, culture/counters 0.01, weather 0.01, mentions 0.01, geopolitics 0, other 0.05.
Rebates 0, makers pay nothing. All dollar results are "at today's fee rates".

Who takes it (measure 3): per family, wallets with stale prints: count, share of stale profit of the top 3, median
stamp - t0 of the top-3 wallets' stale prints; wallets that are top-5 by stale profit in 3 or more families are named
by their first 8 characters.

Small taker (measure 4). Reaction delay d in {1, 2, 5, 10, 30} s after t0, plus the market's taker delay (1 s on
sports and esports except NBA 0; 1 s, i.e. 0.15 s rounded up to the next stamp, on crypto up/down; 0 elsewhere):
arrival a = t0 + d + delay. The order can fill only against prints with stamps in [a, a + 5] (liquidity that really
traded after arrival; the 5 s allows for block-time jitter), equivalent price q <= its limit, in stamp order, up to its
budget B in {20, 50} USD (cost q x shares, fee on top). Sharing: it gets half of each print's size (the real taker the
other half). Displacing (labelled upper bound): it gets the whole print. P&L per share = V' - q - fee, where V' is
the value of the side bought at P10 (if P10 missing: resolution value; if neither: excluded and counted).
Rule variants (3 in total, all reported):
- UB (upper bound, uses the future): confirmed events only; buys the moved-to side, limit V - 0.02.
- R1 (real time): ALL events (confirmed and reverted); at time t0 + d it knows only prints with stamps <= t0 + d;
  buys the side the move went to, limit = the most extreme implied price in the move direction among prints in
  [t0, t0 + d] (converted to that side's price).
- R2 (real time): ALL events; same side; limit = the last print's price at or before t0 + d (that side), minus 0.02.
Per family and part: total P&L, P&L per week, number of filled orders, top-cluster share, cluster bootstrap interval.

Weeks: the sample window has 90 days = 12.86 weeks (early 45 days, late 45 days); "per week" divides by these.

## Decision rule

A family "has slow stale money worth taking" only if all of:
1. stale profit taken after 5 s (measure 2, today's fees) >= 25 USD per week in the sample;
2. R1 or R2 at d = 5 s, B = 50 USD, sharing, has positive P&L in BOTH the early and the late part, with the cluster
   bootstrap 90% interval of the pooled total above 0;
3. the largest cluster carries at most 30% of that P&L, and at least 10 clusters contribute fills.
If no family passes: "nowhere (measured)". UB-only results are reported as ceilings, never as a find. A family that
passes is attacked (look-ahead, impossible fills, mirrored double counting, one event) before it is reported.

## Count of variants

One event definition, one stale definition, 3 taker rules (UB, R1, R2) x 5 delays x 2 sizes x 2 fill modes (grid,
all reported in out/families.json). Nothing else.

## Amendment 1 (2026-11-30 13:23 UTC): the download was stopped by the API; data source changed to the lab's caches

What happened. The main download started 13:18 UTC. The Data API answered 429 three times within 3.5 minutes at
<= 2.9 and then <= 1.4 requests/s (another agent shares this machine's address and the same API), and the downloader
stopped by the rule above after 76 markets (rank 1 of 76 of the 82 families). By the task's constraints a refusal is
final: no further requests to the trades endpoint are made by this study. With the rule as written r_eff = 0.

Disclosure. Before the stop, the analysis code was tested on the 67 main-sample markets then on disk (r_eff forced to
1, a code test): two families' rank-1 markets were seen (cricket-ml, soccer-intl-ml). Nothing below was chosen with
that output in view except what follows from it being tiny.

Change (data only; definitions, thresholds, delays, sizes, rules R1/R2/UB, fee and fill rules, clustering and the
decision rule are unchanged). Sample = for every family, the markets of the same 443,580-market universe for which a
whole-market tape (Data API v2 `trades?condition=`, downloaded earlier by this study or by earlier lab studies) is on
disk, ranked by gamma volume, top 150 per family. Sources, in the order searched: `data/exchange_sweep_tapes/raw/tapes`
(this study's 76), then the earlier caches `data/tape`, `gaps_maker_edge/tapes`, `gaps_copy/tape`,
`gaps_cross_venue_signal/tapes`, `gaps_sports_lag/tapes`, `gaps_weather_obs/tape`, `gaps_news/tapes`, `mentions_tapes`,
`culture_tapes`, `gaps_counter/tapes`, `gaps_resolution_bonds/tapes`, `gaps_sched_census/tapes`, `gaps_econ/tapes`,
`gaps_macro_nonus/tapes`, `econ_tapes`, `gaps_earnings/tapes`, `gaps_earnings/tapes_b`, `politics_wallets/tapes`,
`gaps_levels/tape` (never `exchange_sweep_books`). If a market is in several, the copy with the most rows is used.
A copy is used only if it parses into (stamp, side, outcome, price, size) rows, has at least 10 rows, and its newest
print is no more than 24 h before the market's closedTime (otherwise it was cut at the new end, and the next market in
rank is taken). Every tape is cut to its newest 4,000 rows (same rule) and is always treated as possibly truncated at the
old end (an event needs a full 300 s pre-window inside the tape). Wallet may be missing in some caches (counted
as "unknown" in measure 3).

Consequence, stated in results: this sample is selected by what earlier studies chose to download, so families differ
in coverage; a family with no cached tapes is reported as "not measured", never as "nothing found". Status: partial.
