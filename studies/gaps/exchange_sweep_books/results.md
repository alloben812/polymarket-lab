# Results: exchange sweep from the book (every market, every repricing)

**Verdict: no slow stale money for a slow follower, anywhere on the exchange.** Over 240 hours (20-29 Nov 2026),
all 423,318 recorded markets and 97,731 repricing events, there is no family where a program that reacts a few
seconds after a public signal can take stale orders profitably. The book does show orders still standing 5 s and
more after a repricing at prices that later prove wrong, but only in markets where news keeps arriving (in-play
tennis, football, US college and pro sports, esports, 5- and 15-minute crypto up/down). There the "stale" stock grows
with the delay instead of shrinking, the upper bound falls by 83% when the reference is moved from 10 minutes to 60
seconds after t0, and the only real-time rule (follow a visible two-print move) has no positive interval in 27 of the
28 families where it fires often enough to judge (30+ triggers in the late part); summed over all families it loses
8,949 USD a week at 50 USD per trigger and 5 s. In markets where information arrives once (weather reports, AI leaderboards,
macro numbers, geopolitics, politics, elections, mentions) the stale orders are gone in 1-2 s (weather 98% in 1 s,
AI 96%, geopolitics 79%) and the totals are small. The one family that formally passes the protocol's "tradable" test
(Dota 2 match markets, late part only) is zero in the early part, is as good at 30 s as at 2 s (momentum, not
staleness), five trades carry 76% of its profit, and on the extension days (2-6 Nov) the same rule loses
(-446 USD a week, interval [-1,153, 312]); it is a chance result, not a find.

The protocol's own "slow stale money" flag (upper bound of a 50 USD order at 5 s >= 20 USD a week in both halves)
fires in 36 families. That flag uses the price ten minutes later to choose what to buy; in live markets it measures
hindsight about the next ten minutes, not orders left unattended (section "How to read the upper bound").

## Question

Polymarket closes about 480,000 markets in 90 days. Earlier studies of this lab went from a source to the markets it
moves (macro releases, goals, tennis withdrawals, weather reports, filings, sudden news) and always found the stale
orders gone in 1-2 s. This study goes the other way: it takes every market of the exchange from a recording of the
whole order book, finds every moment a price was repriced, and measures how much money in resting orders at the old
price still stood 0.25, 0.5, 1, 2, 5, 10, 30, 60, 120 and 300 s later, per market family. Tradable here means: a simple
program on a Mac in Serbia or a small server in eu-west-1 that reacts a few seconds after it sees something, taker
orders of 5-50 USD, new account, no rebates, about 200 EUR in total.

## Data

- Source: HF `chitoyuuri/polymarket-l2-v3-1-archive` (PendulumFlow V3.1, WebSocket recording of the whole CLOB,
  CC BY-NC, read 2026-11-30). Raw files were deleted after extraction; only per-event tables are kept
  (`data/exchange_sweep_books/hours/`, 3.5 GB).
- Main sample: all 240 hours of 2026-11-20 00h - 2026-11-29 23h, every category file of every hour: 4,661 category
  files (incl. split parts and the `sports.nba`, `sports.cfb`, `crypto.bitcoin`, `unknown` files where present),
  22.48 billion rows, no missing hour, no failed file. Early part 20-24 Nov (120 h), late part 25-29 Nov (120 h).
  No narrowing was needed.
- Markets: 423,318 markets appear in the recording (market index), 155,746 of them traded in the sample; recorded
  trade prints sum to 802 million USD of notional (price x size of `last_trade_price`). This is the whole exchange's
  CLOB as recorded: by markets 100% of what the recorder subscribed to, and by dollar volume the recorded prints match
  the Data API tape to within 0.3% in all 13 cross-checked markets that overlapped (below).
- Events: 97,731 repricing events (41,652 confirmed, 42,209 reverted, 13,870 without a usable 10-minute reference),
  29,156 independent clusters among the confirmed ones; 10,248 real-time triggers.
- Metadata for families: gamma (156,609 markets, 100 condition ids per request, about 2 requests/s), archive
  `new_market` rows (187,578), the lab's cached listing (1,179); 111,724 markets that never traded have no slug
  (`<category>_noslug`). Every market with a repricing event or a trigger has a slug.
- Pilot (code tests only, outside the sample): 2026-11-19T20.

## What was run (every variant)

- Event detection, stale money, upper bound: one definition each (protocol sections 3-5), no variants.
- Real-time follower rule (protocol section 6): one trigger, five variants = delays 1, 2, 5, 10, 30 s after the
  trigger print (plus the taker delay). The 20 USD budget is the same order truncated. Total: 5 variants.
- One exploratory diagnostic fixed before the main run (protocol addendum): the same stale and upper-bound measures
  against the mid 60 s after t0 instead of 600 s ("ref60"). Not a trading rule; used only to read the protocol numbers.
- Code (all in this folder): `sweep.py` (one hour: download, book replay, events, stale money, upper bound, real-time
  rule, deletes raw), `meta.py` (families, fees, delays, event keys), `gamma_meta.py`, `analyze.py`, `report.py`,
  `crosscheck.py`; runners `run_main.sh`, `redo_split.sh`, `run_ext.sh`.
- Process notes: (1) the first launch (13:23-13:28 UTC) was stopped and deleted after the pilot showed two code
  problems (book snapshots placed at venue time although they can arrive hours later; fills counted after resolution),
  see the protocol addendum. (2) During the run a third problem appeared: on busy hours the sports file is split into
  two parts by row range (`sports.p1`, `sports.p2`) and the first code processed them separately, which loses part of
  the price changes (replay check 24% on those files). The code was changed to read all parts of a category as one
  file and the 10 affected hours were re-run from zero. (3) One file (2026-11-29T21 sports) crashed on markets seen
  only in trades; fixed and re-run. No threshold or definition changed.
- Book replay check (replayed best bid and best ask vs the recorded `best_bid_ask` at t0 and t0 + 5 s): full match on
  98.4% of 73,765 checked events.

## How to read the upper bound

The protocol defines "stale" against the mid 10 minutes after t0 (or the resolution). Three facts show that in live
markets this mostly measures news that arrives after t0:

- Exchange-wide, stale profit standing per week is 8.60 M USD at t0, 8.16 M at 1 s, 9.65 M at 5 s and 14.65 M at 60 s:
  it grows with the delay. Unattended orders would be taken or cancelled over time, so the stock would shrink. In
  tennis the stock at 2 s is 52% above the stock at t0.
- Against the mid 60 s after t0 the upper bound of a 50 USD order at 5 s falls from 131,265 USD a week (all families)
  to 21,854 USD (-83%).
- The real-time rule, which buys what the upper bound buys but has to pick the side from visible trades, loses
  8,949 USD a week at 50 USD and 5 s across all families (10,248 triggers).

So the upper bound is "what you could take if you knew where the price will be in ten minutes". It is large where the
next ten minutes bring more points, goals or crypto ticks, and small where one piece of news settles the price.

## Table over all families (97 families, every family including those with nothing)

Machine-readable: `out/families.json` (same numbers, plus per-part detail), `out/summary.json`. Families with zero
events are at the bottom of each table (markets that never repriced in the sample, `_noslug` buckets of markets
that never traded, and protocol families with no markets, e.g. MLB, which is off-season). Weekly figures = sample
total x 604,800 s / (240 h x 2,960 s of counted time per hour).

### Table A. Markets, repricing events and stale profit standing (protocol reference: mid 10 min later), USD per week

Sorted by stale profit still standing 5 s after t0. Stale profit = what all stale resting orders would pay after the taker fee if bought and marked at the reference (upper bound, uses the future).

| # | family | markets (traded) | events conf / rev / noref | events / wk | clusters | stale@0 s | @1 s | @2 s | @5 s | @30 s | @60 s | gone 1 s | gone 2 s | taken / removed by 5 s (shares) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | sports_tennis_moneyline | 3,249 (2,394) | 2592 / 1849 / 665 | 4,347 | 2568 | 2,173,288 | 2,951,223 | 3,310,324 | 4,136,990 | 2,982,695 | 3,767,490 | -36% | -52% | 144,952 / 5,083,883 |
| 2 | crypto_updown_5m_btc | 3,167 (2,888) | 429 / 364 / 2 | 677 | 428 | 1,220,550 | 1,232,540 | 1,217,459 | 1,188,135 | 1,072,129 | 976,930 | -1% | 0% | 56,498 / 801,886 |
| 3 | crypto_updown_5m_alt | 22,001 (17,716) | 1025 / 949 / 607 | 2,197 | 966 | 623,178 | 597,045 | 591,962 | 575,655 | 536,139 | 436,463 | 4% | 5% | 23,056 / 469,702 |
| 4 | sports_soccer_other_moneyline | 14,656 (10,188) | 6915 / 10458 / 2124 | 16,599 | 5042 | 959,849 | 540,527 | 448,162 | 573,113 | 2,347,553 | 2,690,265 | 44% | 53% | 303,615 / 8,506,126 |
| 5 | esports_cs2 | 2,401 (1,651) | 2285 / 1733 / 764 | 4,071 | 2040 | 687,244 | 556,485 | 502,289 | 495,529 | 545,689 | 558,984 | 19% | 27% | 295,023 / 3,840,986 |
| 6 | sports_cbb_moneyline | 1,034 (558) | 1328 / 931 / 143 | 2,045 | 1315 | 322,756 | 363,647 | 361,717 | 384,893 | 554,184 | 652,958 | -13% | -12% | 18,101 / 2,448,210 |
| 7 | sports_nfl_moneyline | 73 (59) | 150 / 66 / 29 | 209 | 146 | 204,854 | 147,796 | 138,951 | 273,608 | 1,005,169 | 767,606 | 28% | 32% | 110,384 / 2,468,145 |
| 8 | esports_dota2 | 432 (376) | 569 / 364 / 144 | 917 | 488 | 380,343 | 309,856 | 279,142 | 240,892 | 298,101 | 308,569 | 18% | 27% | 410,354 / 1,602,761 |
| 9 | sports_cfb_moneyline | 249 (235) | 586 / 365 / 92 | 888 | 579 | 171,958 | 132,332 | 122,963 | 230,871 | 707,232 | 711,379 | 23% | 28% | 48,460 / 1,736,120 |
| 10 | sports_soccer_other_total | 44,962 (18,834) | 2611 / 6204 / 2578 | 9,699 | 1762 | 239,950 | 150,295 | 147,121 | 229,580 | 715,419 | 769,498 | 37% | 39% | 37,996 / 1,749,383 |
| 11 | sports_nba_moneyline | 196 (161) | 173 / 121 / 45 | 289 | 173 | 242,383 | 201,311 | 190,138 | 221,490 | 282,158 | 396,154 | 17% | 22% | 265,705 / 1,974,764 |
| 12 | sports_nba_spread | 5,779 (2,725) | 1931 / 1558 / 561 | 3,448 | 697 | 160,153 | 129,367 | 138,208 | 158,301 | 205,741 | 313,167 | 19% | 14% | 108,675 / 1,584,652 |
| 13 | crypto_updown_15m_btc | 1,057 (962) | 198 / 171 / 91 | 392 | 197 | 119,877 | 124,877 | 129,192 | 130,021 | 176,107 | 164,584 | -4% | -8% | 17,182 / 251,342 |
| 14 | sports_nba_total | 9,486 (3,859) | 1225 / 1089 / 412 | 2,321 | 512 | 91,171 | 80,805 | 80,858 | 122,633 | 139,438 | 172,577 | 11% | 11% | 3,942 / 940,931 |
| 15 | sports_soccer_other_spread | 16,190 (5,092) | 1977 / 3078 / 957 | 5,118 | 1669 | 255,837 | 129,423 | 97,555 | 103,079 | 583,323 | 573,227 | 49% | 62% | 7,820 / 2,164,313 |
| 16 | sports_cfb_spread | 2,962 (2,380) | 394 / 355 / 176 | 788 | 282 | 108,976 | 77,893 | 94,698 | 100,516 | 180,320 | 97,347 | 28% | 13% | 3,882 / 548,847 |
| 17 | sports_nfl_spread | 2,460 (1,846) | 946 / 713 / 203 | 1,585 | 394 | 126,604 | 66,370 | 55,480 | 91,197 | 565,027 | 507,702 | 48% | 56% | 12,586 / 1,624,850 |
| 18 | sports_cbb_spread | 12,815 (2,002) | 1371 / 956 / 227 | 2,174 | 870 | 68,611 | 65,214 | 67,074 | 74,087 | 85,046 | 98,413 | 5% | 2% | 4,417 / 593,230 |
| 19 | sports_nhl_moneyline | 102 (102) | 317 / 144 / 35 | 422 | 313 | 66,921 | 48,908 | 40,285 | 49,894 | 81,285 | 106,414 | 27% | 40% | 8,172 / 571,751 |
| 20 | sports_cbb_total | 13,642 (3,091) | 1221 / 915 / 242 | 2,024 | 769 | 39,372 | 45,931 | 47,080 | 48,945 | 48,078 | 48,210 | -17% | -20% | 334 / 448,316 |
| 21 | crypto_updown_15m_alt | 7,408 (6,236) | 388 / 359 / 183 | 792 | 371 | 44,990 | 44,123 | 42,002 | 42,745 | 46,266 | 45,853 | 2% | 7% | 5,108 / 71,721 |
| 22 | sports_nfl_total | 1,729 (844) | 300 / 263 / 76 | 544 | 202 | 42,704 | 24,735 | 20,132 | 39,435 | 223,446 | 214,317 | 42% | 53% | 2,311 / 445,404 |
| 23 | crypto_updown_1h | 1,852 (1,646) | 711 / 656 / 41 | 1,199 | 650 | 25,783 | 26,138 | 27,734 | 24,776 | 28,669 | 30,447 | -1% | -8% | 7,348 / 155,586 |
| 24 | sports_nhl_total | 690 (613) | 541 / 393 / 107 | 886 | 311 | 18,162 | 17,357 | 16,945 | 21,431 | 36,758 | 44,796 | 4% | 7% | 413 / 169,674 |
| 25 | sports_nhl_spread | 525 (426) | 465 / 473 / 101 | 885 | 298 | 19,853 | 12,786 | 12,382 | 18,172 | 24,209 | 24,564 | 36% | 38% | 1,053 / 176,014 |
| 26 | sports_cfb_total | 1,323 (1,040) | 103 / 148 / 81 | 283 | 94 | 14,354 | 12,372 | 9,914 | 17,356 | 41,719 | 29,508 | 14% | 31% | 4,256 / 158,494 |
| 27 | crypto_updown_4h | 535 (457) | 454 / 349 / 16 | 697 | 415 | 13,370 | 15,370 | 15,695 | 12,465 | 14,519 | 14,104 | -15% | -17% | 1,487 / 89,412 |
| 28 | sports_cricket | 44 (41) | 99 / 48 / 7 | 131 | 99 | 8,856 | 10,233 | 9,540 | 8,038 | 26,438 | 31,798 | -16% | -8% | 15,252 / 73,392 |
| 29 | commodity_updown | 2,812 (2,263) | 282 / 222 / 96 | 511 | 264 | 2,492 | 3,509 | 4,913 | 6,981 | 7,435 | 8,771 | -41% | -97% | 458 / 8,052 |
| 30 | crypto_hit | 1,181 (1,133) | 342 / 335 / 39 | 610 | 295 | 9,034 | 8,177 | 6,664 | 6,110 | 6,016 | 6,304 | 10% | 26% | 5,378 / 136,536 |
| 31 | sports_soccer_other_prop | 81,035 (15,758) | 417 / 1897 / 1204 | 2,995 | 383 | 13,749 | 3,593 | 3,070 | 4,938 | 53,620 | 58,782 | 74% | 78% | 3,165 / 172,989 |
| 32 | culture_post_counts | 278 (275) | 126 / 69 / 7 | 172 | 96 | 5,582 | 4,239 | 4,332 | 4,186 | 3,470 | 3,269 | 24% | 22% | 12,132 / 16,843 |
| 33 | esports_valorant | 1,979 (651) | 373 / 331 / 128 | 708 | 367 | 5,682 | 3,345 | 3,107 | 3,532 | 3,639 | 3,930 | 41% | 45% | 6,957 / 59,579 |
| 34 | crypto_above | 9,757 (6,939) | 322 / 332 / 70 | 616 | 276 | 3,204 | 3,371 | 2,804 | 1,998 | 2,576 | 3,423 | -5% | 12% | 3,463 / 44,722 |
| 35 | crypto_other | 318 (274) | 87 / 107 / 5 | 169 | 85 | 1,008 | 824 | 1,977 | 1,938 | 1,992 | 1,849 | 18% | -96% | 610 / 28,112 |
| 36 | crypto_range | 749 (586) | 109 / 259 / 13 | 324 | 98 | 1,185 | 2,713 | 2,481 | 1,590 | 2,038 | 1,899 | -129% | -110% | 544 / 15,290 |
| 37 | culture_other | 2,474 (2,400) | 389 / 105 / 85 | 493 | 366 | 1,924 | 1,779 | 1,627 | 1,429 | 1,115 | 1,095 | 8% | 16% | 22,480 / 28,675 |
| 38 | economy_macro | 1,058 (973) | 349 / 135 / 78 | 478 | 325 | 3,021 | 1,866 | 1,268 | 1,055 | 765 | 153 | 38% | 58% | 26,951 / 36,142 |
| 39 | finance_updown | 302 (231) | 29 / 24 / 6 | 50 | 29 | 981 | 990 | 1,007 | 994 | 1,165 | 2,054 | -1% | -3% | 107 / 6,689 |
| 40 | finance_levels | 2,778 (1,887) | 135 / 94 / 12 | 205 | 131 | 1,339 | 1,084 | 1,098 | 821 | 855 | 850 | 19% | 18% | 1,563 / 17,853 |
| 41 | ai | 2,624 (2,528) | 982 / 212 / 124 | 1,122 | 938 | 30,256 | 1,305 | 909 | 774 | 687 | 701 | 96% | 97% | 539,500 / 907,079 |
| 42 | weather_temp_high | 6,436 (6,196) | 3867 / 1933 / 648 | 5,490 | 3267 | 62,324 | 1,185 | 964 | 772 | 696 | 735 | 98% | 98% | 54,778 / 1,657,026 |
| 43 | sports_golf_motor | 227 (227) | 18 / 7 / 6 | 26 | 18 | 611 | 633 | 717 | 640 | 1,361 | 483 | -4% | -17% | 700 / 2,250 |
| 44 | elections_other | 4,493 (3,953) | 342 / 102 / 49 | 420 | 322 | 2,063 | 696 | 697 | 312 | 506 | 458 | 66% | 66% | 18,925 / 36,672 |
| 45 | culture_movies | 145 (142) | 123 / 24 / 28 | 149 | 102 | 491 | 274 | 288 | 287 | 302 | 0.3 | 44% | 41% | 3,085 / 5,910 |
| 46 | sports_combat | 168 (160) | 2 / 5 / 11 | 15 | 2 | 869 | 871 | 709 | 284 | 317 | 1,450 | -0% | 18% | 489 / 5,267 |
| 47 | sports_futures | 6,457 (4,825) | 237 / 85 / 80 | 342 | 232 | 564 | 394 | 346 | 274 | 90 | 62 | 30% | 39% | 3,903 / 6,520 |
| 48 | world | 1,022 (1,014) | 261 / 86 / 65 | 351 | 245 | 858 | 314 | 260 | 261 | 241 | 170 | 63% | 70% | 16,704 / 21,396 |
| 49 | finance_other | 1,225 (763) | 106 / 66 / 23 | 166 | 103 | 161 | 271 | 254 | 223 | 200 | 224 | -68% | -58% | 1,410 / 5,593 |
| 50 | tech | 694 (671) | 186 / 52 / 27 | 226 | 178 | 732 | 291 | 295 | 204 | 173 | 255 | 60% | 60% | 19,450 / 25,043 |
| 51 | politics | 896 (841) | 164 / 73 / 20 | 219 | 155 | 492 | 290 | 265 | 188 | 75 | 18 | 41% | 46% | 5,809 / 7,300 |
| 52 | geopolitics | 1,617 (1,575) | 379 / 153 / 102 | 540 | 362 | 962 | 202 | 214 | 98 | 11 | 53 | 79% | 78% | 24,443 / 27,790 |
| 53 | other | 165 (165) | 42 / 25 / 9 | 65 | 42 | 131 | 190 | 188 | 93 | 73 | 12 | -46% | -44% | 743 / 2,348 |
| 54 | weather_temp_low | 3,753 (2,561) | 436 / 341 / 164 | 801 | 405 | 1,088 | 37 | 27 | 40 | 44 | 36 | 97% | 98% | 1,304 / 15,630 |
| 55 | mentions | 153 (141) | 62 / 10 / 14 | 73 | 61 | 32 | 11 | 12 | 13 | 2.9 | 3.4 | 66% | 62% | 919 / 940 |
| 56 | business | 157 (157) | 17 / 18 / 2 | 32 | 16 | 9.5 | 7.4 | 5.4 | 4.5 | 5.5 | 5.9 | 22% | 42% | 313 / 363 |
| 57 | earnings | 49 (46) | 18 / 3 / 4 | 21 | 18 | 811 | 815 | 825 | 4.2 | 4.2 | 4.2 | -0% | -2% | 4,324 / 4,354 |
| 58 | economy_fed | 74 (74) | 10 / 1 / 1 | 10 | 9 | 299 | 30 | 14 | 0.5 | 0.0 | 0.0 | 90% | 95% | 6,685 / 10,536 |
| 59 | sports_tennis_spread | 856 (455) | 25 / 7 / 7 | 33 | 18 | 2.9 | 1.6 | 1.6 | 0.4 | 0.0 | 0.0 | 46% | 46% | 92 / 147 |
| 60 | science | 126 (126) | 22 / 3 / 3 | 24 | 22 | 529 | 7.5 | 0.4 | 0.4 | 0.0 | 0.5 | 99% | 100% | 11,582 / 11,582 |
| 61 | ai_noslug | 187 (0) | 0 / 0 / 0 | 0.0 | 0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | - | - | 0.0 / 0.0 |
| 62 | business_noslug | 51 (0) | 0 / 0 / 0 | 0.0 | 0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | - | - | 0.0 / 0.0 |
| 63 | crypto_launch | 254 (254) | 28 / 6 / 2 | 31 | 27 | 0.5 | 1.9 | 1.0 | 0.0 | 0.0 | 0.0 | -326% | -122% | 30 / 30 |
| 64 | crypto_noslug | 1,059 (1) | 0 / 0 / 0 | 0.0 | 0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | - | - | 0.0 / 0.0 |
| 65 | crypto_updown_daily | 0 (0) | 0 / 0 / 0 | 0.0 | 0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | - | - | 0.0 / 0.0 |
| 66 | culture_awards | 0 (0) | 0 / 0 / 0 | 0.0 | 0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | - | - | 0.0 / 0.0 |
| 67 | culture_gaming | 0 (0) | 0 / 0 / 0 | 0.0 | 0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | - | - | 0.0 / 0.0 |
| 68 | culture_music | 0 (0) | 0 / 0 / 0 | 0.0 | 0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | - | - | 0.0 / 0.0 |
| 69 | economy_noslug | 47 (0) | 0 / 0 / 0 | 0.0 | 0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | - | - | 0.0 / 0.0 |
| 70 | elections_global | 0 (0) | 0 / 0 / 0 | 0.0 | 0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | - | - | 0.0 / 0.0 |
| 71 | elections_noslug | 1,853 (0) | 0 / 0 / 0 | 0.0 | 0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | - | - | 0.0 / 0.0 |
| 72 | elections_us_midterms | 0 (0) | 0 / 0 / 0 | 0.0 | 0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | - | - | 0.0 / 0.0 |
| 73 | esports_lol | 19 (3) | 0 / 0 / 0 | 0.0 | 0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | - | - | 0.0 / 0.0 |
| 74 | esports_noslug | 523 (0) | 0 / 0 / 0 | 0.0 | 0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | - | - | 0.0 / 0.0 |
| 75 | esports_other | 1,292 (922) | 33 / 7 / 16 | 48 | 33 | 3.6 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 100% | 100% | 123 / 123 |
| 76 | finance_noslug | 378 (0) | 0 / 0 / 0 | 0.0 | 0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | - | - | 0.0 / 0.0 |
| 77 | geopolitics_noslug | 106 (0) | 0 / 0 / 0 | 0.0 | 0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | - | - | 0.0 / 0.0 |
| 78 | politics_noslug | 159 (0) | 0 / 0 / 0 | 0.0 | 0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | - | - | 0.0 / 0.0 |
| 79 | pop-culture_noslug | 1,027 (0) | 0 / 0 / 0 | 0.0 | 0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | - | - | 0.0 / 0.0 |
| 80 | science_noslug | 6 (0) | 0 / 0 / 0 | 0.0 | 0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | - | - | 0.0 / 0.0 |
| 81 | sports_cbb_prop | 0 (0) | 0 / 0 / 0 | 0.0 | 0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | - | - | 0.0 / 0.0 |
| 82 | sports_cfb_prop | 416 (47) | 0 / 0 / 0 | 0.0 | 0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | - | - | 0.0 / 0.0 |
| 83 | sports_mlb_moneyline | 0 (0) | 0 / 0 / 0 | 0.0 | 0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | - | - | 0.0 / 0.0 |
| 84 | sports_mlb_prop | 0 (0) | 0 / 0 / 0 | 0.0 | 0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | - | - | 0.0 / 0.0 |
| 85 | sports_mlb_spread | 0 (0) | 0 / 0 / 0 | 0.0 | 0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | - | - | 0.0 / 0.0 |
| 86 | sports_mlb_total | 0 (0) | 0 / 0 / 0 | 0.0 | 0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | - | - | 0.0 / 0.0 |
| 87 | sports_nba_prop | 21,860 (4,012) | 10 / 3 / 4 | 14 | 10 | 0.1 | 0.1 | 0.0 | 0.0 | 3.0 | 3.0 | 0% | 100% | 10 / 10 |
| 88 | sports_nfl_prop | 5,361 (1,234) | 1 / 0 / 0 | 0.9 | 1 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | - | - | 0.0 / 0.0 |
| 89 | sports_nhl_prop | 0 (0) | 0 / 0 / 0 | 0.0 | 0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | - | - | 0.0 / 0.0 |
| 90 | sports_noslug | 78,281 (20) | 0 / 0 / 0 | 0.0 | 0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | - | - | 0.0 / 0.0 |
| 91 | sports_tennis_prop | 327 (0) | 0 / 0 / 0 | 0.0 | 0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | - | - | 0.0 / 0.0 |
| 92 | sports_tennis_total | 1,356 (335) | 7 / 2 / 0 | 7.7 | 6 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | - | - | 0.0 / 0.0 |
| 93 | tech_noslug | 92 (0) | 0 / 0 / 0 | 0.0 | 0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | - | - | 0.0 / 0.0 |
| 94 | uncategorised_noslug | 54 (0) | 0 / 0 / 0 | 0.0 | 0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | - | - | 0.0 / 0.0 |
| 95 | weather_noslug | 1,049 (145) | 0 / 0 / 0 | 0.0 | 0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | - | - | 0.0 / 0.0 |
| 96 | weather_other | 368 (361) | 10 / 3 / 9 | 19 | 10 | 16 | 6.9 | 1.4 | 0.0 | 0.0 | 0.0 | 58% | 92% | 808 / 808 |
| 97 | world_noslug | 116 (0) | 0 / 0 / 0 | 0.0 | 0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | - | - | 0.0 / 0.0 |

### Table B. What one order per event could take (UPPER BOUND, side chosen with the 10-min reference), USD per week

Delay = seconds after t0, plus the market's taker delay. Early = 20-24 Nov, late = 25-29 Nov (each scaled to a week). Ref60 = exploratory diagnostic with the reference 60 s after t0.

| # | family | 20$ @1 | 20$ @2 | 20$ @5 | 20$ @10 | 20$ @30 | 50$ @1 | 50$ @2 | 50$ @5 | 50$ @10 | 50$ @30 | 50$@5 early | 50$@5 late | top cluster share (late) | ref60 50$@5 early / late | slow? |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | sports_tennis_moneyline | 4,981 | 4,868 | 4,585 | 4,569 | 4,217 | 12,291 | 12,037 | 11,401 | 11,373 | 10,404 | 12,096 | 10,707 | 3% | 2,232 / 2,580 | YES |
| 2 | crypto_updown_5m_btc | 3,370 | 3,253 | 3,018 | 3,214 | 3,228 | 8,308 | 8,050 | 7,497 | 7,936 | 8,025 | 6,018 | 8,976 | 7% | 1,812 / 2,022 | YES |
| 3 | crypto_updown_5m_alt | 6,386 | 6,162 | 5,651 | 5,637 | 5,797 | 15,130 | 14,636 | 13,435 | 13,351 | 13,687 | 13,079 | 13,791 | 2% | 2,623 / 1,959 | YES |
| 4 | sports_soccer_other_moneyline | 9,960 | 9,209 | 9,385 | 10,271 | 10,689 | 22,786 | 21,055 | 22,075 | 24,468 | 25,774 | 22,776 | 21,374 | 3% | 1,687 / 2,697 | YES |
| 5 | esports_cs2 | 5,493 | 5,258 | 4,940 | 4,997 | 4,798 | 13,054 | 12,553 | 11,848 | 12,077 | 11,595 | 12,969 | 10,726 | 5% | 2,043 / 2,913 | YES |
| 6 | sports_cbb_moneyline | 2,741 | 2,616 | 2,500 | 2,499 | 2,465 | 6,618 | 6,325 | 6,095 | 6,096 | 6,060 | 4,361 | 7,828 | 4% | 1,077 / 1,422 | YES |
| 7 | sports_nfl_moneyline | 227 | 186 | 156 | 161 | 168 | 555 | 453 | 387 | 401 | 419 | 123 | 651 | 17% | 21 / 43 | YES |
| 8 | esports_dota2 | 1,620 | 1,533 | 1,334 | 1,335 | 1,316 | 3,881 | 3,669 | 3,207 | 3,218 | 3,195 | 3,355 | 3,059 | 13% | 494 / 541 | YES |
| 9 | sports_cfb_moneyline | 697 | 618 | 503 | 563 | 576 | 1,698 | 1,510 | 1,247 | 1,401 | 1,432 | 933 | 1,561 | 10% | 114 / 308 | YES |
| 10 | sports_soccer_other_total | 3,464 | 3,412 | 3,898 | 4,614 | 5,104 | 7,758 | 7,720 | 8,967 | 10,815 | 12,148 | 9,526 | 8,408 | 3% | 942 / 682 | YES |
| 11 | sports_nba_moneyline | 312 | 279 | 248 | 257 | 274 | 764 | 684 | 613 | 639 | 679 | 506 | 719 | 16% | 243 / 239 | YES |
| 12 | sports_nba_spread | 2,023 | 1,864 | 2,018 | 2,270 | 2,279 | 4,798 | 4,458 | 4,952 | 5,546 | 5,583 | 5,614 | 4,291 | 15% | 1,189 / 1,061 | YES |
| 13 | crypto_updown_15m_btc | 1,257 | 1,165 | 1,023 | 1,035 | 927 | 3,068 | 2,871 | 2,523 | 2,563 | 2,304 | 1,746 | 3,300 | 15% | 999 / 1,146 | YES |
| 14 | sports_nba_total | 1,381 | 1,222 | 1,396 | 1,461 | 1,439 | 3,153 | 2,863 | 3,395 | 3,580 | 3,523 | 4,317 | 2,473 | 13% | 604 / 466 | YES |
| 15 | sports_soccer_other_spread | 1,695 | 1,622 | 1,792 | 2,237 | 2,561 | 3,870 | 3,713 | 4,227 | 5,381 | 6,242 | 5,728 | 2,725 | 8% | 233 / 140 | YES |
| 16 | sports_cfb_spread | 567 | 543 | 695 | 866 | 952 | 1,352 | 1,308 | 1,656 | 2,143 | 2,362 | 2,075 | 1,236 | 47% | 139 / 43 | no |
| 17 | sports_nfl_spread | 1,045 | 948 | 919 | 1,074 | 1,132 | 2,359 | 2,146 | 2,198 | 2,652 | 2,806 | 1,283 | 3,112 | 10% | 109 / 467 | YES |
| 18 | sports_cbb_spread | 1,887 | 1,838 | 1,805 | 1,886 | 1,782 | 4,332 | 4,276 | 4,284 | 4,508 | 4,272 | 2,150 | 6,418 | 5% | 488 / 704 | YES |
| 19 | sports_nhl_moneyline | 383 | 355 | 267 | 260 | 254 | 870 | 819 | 647 | 638 | 624 | 407 | 886 | 18% | 105 / 105 | YES |
| 20 | sports_cbb_total | 1,248 | 1,142 | 1,201 | 1,232 | 1,144 | 2,714 | 2,545 | 2,766 | 2,862 | 2,638 | 981 | 4,550 | 4% | 119 / 515 | YES |
| 21 | crypto_updown_15m_alt | 1,952 | 1,867 | 1,838 | 1,700 | 1,752 | 4,333 | 4,216 | 4,212 | 3,838 | 3,977 | 4,879 | 3,545 | 9% | 692 / 502 | YES |
| 22 | sports_nfl_total | 400 | 388 | 420 | 486 | 493 | 913 | 865 | 1,001 | 1,198 | 1,221 | 404 | 1,598 | 10% | 50 / 136 | YES |
| 23 | crypto_updown_1h | 1,641 | 1,566 | 1,405 | 1,465 | 1,390 | 3,572 | 3,487 | 3,111 | 3,323 | 3,154 | 2,412 | 3,809 | 7% | 556 / 713 | YES |
| 24 | sports_nhl_total | 468 | 451 | 507 | 560 | 538 | 1,070 | 1,063 | 1,219 | 1,339 | 1,307 | 1,161 | 1,277 | 8% | 215 / 77 | YES |
| 25 | sports_nhl_spread | 330 | 337 | 297 | 385 | 353 | 736 | 786 | 678 | 920 | 839 | 632 | 724 | 11% | 133 / 126 | YES |
| 26 | sports_cfb_total | 138 | 123 | 130 | 191 | 228 | 309 | 277 | 314 | 462 | 567 | 328 | 300 | 15% | 2.1 / 18 | YES |
| 27 | crypto_updown_4h | 612 | 598 | 486 | 513 | 507 | 1,361 | 1,341 | 1,105 | 1,176 | 1,134 | 1,016 | 1,193 | 25% | 129 / 139 | YES |
| 28 | sports_cricket | 122 | 117 | 95 | 105 | 119 | 288 | 281 | 219 | 254 | 292 | 72 | 366 | 29% | 6.6 / 2.2 | no |
| 29 | commodity_updown | 701 | 849 | 864 | 861 | 819 | 1,417 | 1,744 | 1,905 | 1,928 | 1,858 | 2,599 | 1,212 | 14% | 636 / 467 | YES |
| 30 | crypto_hit | 133 | 115 | 93 | 103 | 102 | 290 | 248 | 202 | 229 | 232 | 285 | 119 | 26% | 101 / 251 | YES |
| 31 | sports_soccer_other_prop | 212 | 195 | 213 | 313 | 403 | 438 | 430 | 472 | 709 | 979 | 742 | 202 | 43% | 135 / 73 | YES |
| 32 | culture_post_counts | 219 | 212 | 203 | 186 | 178 | 505 | 496 | 476 | 431 | 420 | 678 | 275 | 28% | 74 / 108 | YES |
| 33 | esports_valorant | 321 | 311 | 302 | 305 | 308 | 670 | 656 | 659 | 670 | 690 | 407 | 910 | 7% | 18 / 56 | YES |
| 34 | crypto_above | 344 | 324 | 315 | 302 | 257 | 562 | 542 | 509 | 477 | 449 | 464 | 554 | 17% | 105 / 146 | YES |
| 35 | crypto_other | 41 | 50 | 39 | 39 | 45 | 83 | 101 | 80 | 83 | 102 | 126 | 34 | 35% | 0.0 / 13 | no |
| 36 | crypto_range | 92 | 82 | 62 | 69 | 65 | 218 | 186 | 146 | 168 | 148 | 65 | 226 | 39% | 8.2 / 72 | no |
| 37 | culture_other | 84 | 67 | 56 | 48 | 51 | 179 | 139 | 106 | 95 | 106 | 108 | 105 | 95% | 21 / 3.9 | no |
| 38 | economy_macro | 106 | 76 | 75 | 70 | 58 | 233 | 167 | 168 | 159 | 123 | 240 | 96 | 16% | 32 / 13 | YES |
| 39 | finance_updown | 23 | 23 | 23 | 23 | 27 | 57 | 56 | 58 | 57 | 68 | 28 | 87 | 54% | 1.1 / 6.8 | no |
| 40 | finance_levels | 71 | 65 | 35 | 48 | 45 | 143 | 132 | 69 | 102 | 97 | 62 | 75 | 40% | 1.3 / 0.0 | no |
| 41 | ai | 164 | 130 | 104 | 82 | 77 | 332 | 258 | 204 | 157 | 151 | 259 | 150 | 16% | 77 / 50 | YES |
| 42 | weather_temp_high | 536 | 453 | 355 | 351 | 312 | 836 | 722 | 548 | 566 | 510 | 408 | 689 | 14% | 117 / 137 | YES |
| 43 | sports_golf_motor | 12 | 14 | 6.5 | 7.4 | 7.6 | 30 | 35 | 16 | 18 | 18 | 33 | 0.0 | - | 0.0 / 0.0 | no |
| 44 | elections_other | 55 | 42 | 37 | 31 | 25 | 107 | 87 | 70 | 60 | 52 | 26 | 115 | 28% | 24 / 5.6 | no |
| 45 | culture_movies | 24 | 25 | 22 | 25 | 23 | 42 | 51 | 46 | 53 | 52 | 68 | 23 | 100% | 0.0 / 1.5 | no |
| 46 | sports_combat | 4.8 | 3.4 | 4.5 | 6.4 | 5.7 | 12 | 8.5 | 11 | 16 | 14 | 22 | 0.0 | - | 3.3 / 0.0 | no |
| 47 | sports_futures | 21 | 24 | 16 | 15 | 3.5 | 33 | 36 | 26 | 24 | 8.8 | 25 | 26 | 76% | 1.0 / 0.0 | no |
| 48 | world | 23 | 22 | 20 | 14 | 12 | 46 | 41 | 40 | 26 | 20 | 26 | 54 | 20% | 8.7 / 14 | no |
| 49 | finance_other | 17 | 17 | 9.2 | 12 | 11 | 36 | 36 | 18 | 27 | 26 | 25 | 12 | 90% | 2.5 / 0.4 | no |
| 50 | tech | 16 | 16 | 10 | 10 | 10 | 30 | 30 | 21 | 20 | 21 | 42 | 0.9 | 100% | 17 / 0.0 | no |
| 51 | politics | 21 | 24 | 21 | 18 | 16 | 46 | 49 | 41 | 39 | 32 | 35 | 47 | 84% | 4.7 / 45 | no |
| 52 | geopolitics | 32 | 32 | 22 | 17 | 11 | 53 | 54 | 34 | 30 | 11 | 18 | 50 | 32% | 5.5 / 7.1 | no |
| 53 | other | 13 | 12 | 6.4 | 8.0 | 7.9 | 20 | 18 | 11 | 15 | 15 | 22 | 0.0 | - | 0.0 / 0.0 | no |
| 54 | weather_temp_low | 29 | 25 | 33 | 34 | 32 | 34 | 26 | 39 | 44 | 43 | 24 | 54 | 21% | 0.9 / 12 | YES |
| 55 | mentions | 3.1 | 2.3 | 1.6 | 1.6 | 1.3 | 6.2 | 5.5 | 3.9 | 3.9 | 2.4 | 4.1 | 3.8 | 100% | 0.0 / 4.9 | no |
| 56 | business | 3.9 | 1.9 | 1.0 | 0.9 | 1.3 | 5.3 | 3.4 | 2.5 | 0.9 | 2.2 | 5.0 | 0.0 | - | 0.0 / 0.0 | no |
| 57 | earnings | 24 | 24 | 4.2 | 4.2 | 4.2 | 51 | 53 | 4.2 | 4.2 | 4.2 | 8.3 | 0.0 | - | 0.0 / 0.0 | no |
| 58 | economy_fed | 6.9 | 5.9 | 0.5 | 0.5 | 0.0 | 10 | 8.4 | 0.5 | 0.5 | 0.0 | 1.0 | 0.0 | - | 1.0 / 0.0 | no |
| 59 | sports_tennis_spread | 1.6 | 1.0 | 0.4 | 0.4 | 0.0 | 1.6 | 1.0 | 0.4 | 0.4 | 0.0 | 0.8 | 0.0 | - | 0.5 / 0.0 | no |
| 60 | science | 4.8 | 0.4 | 0.4 | 0.4 | 0.0 | 5.6 | 0.4 | 0.4 | 0.4 | 0.0 | 0.0 | 0.7 | 100% | 0.0 / 0.0 | no |
| 61 | ai_noslug | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | - | 0.0 / 0.0 | no |
| 62 | business_noslug | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | - | 0.0 / 0.0 | no |
| 63 | crypto_launch | 1.9 | 1.0 | 0.0 | 0.0 | 0.0 | 1.9 | 1.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | - | 0.0 / 0.0 | no |
| 64 | crypto_noslug | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | - | 0.0 / 0.0 | no |
| 65 | crypto_updown_daily | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | - | 0.0 / 0.0 | no |
| 66 | culture_awards | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | - | 0.0 / 0.0 | no |
| 67 | culture_gaming | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | - | 0.0 / 0.0 | no |
| 68 | culture_music | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | - | 0.0 / 0.0 | no |
| 69 | economy_noslug | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | - | 0.0 / 0.0 | no |
| 70 | elections_global | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | - | 0.0 / 0.0 | no |
| 71 | elections_noslug | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | - | 0.0 / 0.0 | no |
| 72 | elections_us_midterms | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | - | 0.0 / 0.0 | no |
| 73 | esports_lol | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | - | 0.0 / 0.0 | no |
| 74 | esports_noslug | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | - | 0.0 / 0.0 | no |
| 75 | esports_other | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | - | 0.0 / 0.0 | no |
| 76 | finance_noslug | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | - | 0.0 / 0.0 | no |
| 77 | geopolitics_noslug | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | - | 0.0 / 0.0 | no |
| 78 | politics_noslug | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | - | 0.0 / 0.0 | no |
| 79 | pop-culture_noslug | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | - | 0.0 / 0.0 | no |
| 80 | science_noslug | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | - | 0.0 / 0.0 | no |
| 81 | sports_cbb_prop | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | - | 0.0 / 0.0 | no |
| 82 | sports_cfb_prop | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | - | 0.0 / 0.0 | no |
| 83 | sports_mlb_moneyline | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | - | 0.0 / 0.0 | no |
| 84 | sports_mlb_prop | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | - | 0.0 / 0.0 | no |
| 85 | sports_mlb_spread | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | - | 0.0 / 0.0 | no |
| 86 | sports_mlb_total | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | - | 0.0 / 0.0 | no |
| 87 | sports_nba_prop | 0.1 | 0.0 | 0.0 | 0.3 | 0.3 | 0.1 | 0.0 | 0.0 | 0.7 | 0.7 | 0.0 | 0.0 | - | 0.0 / 0.0 | no |
| 88 | sports_nfl_prop | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | - | 0.0 / 0.0 | no |
| 89 | sports_nhl_prop | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | - | 0.0 / 0.0 | no |
| 90 | sports_noslug | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | - | 0.0 / 0.0 | no |
| 91 | sports_tennis_prop | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | - | 0.0 / 0.0 | no |
| 92 | sports_tennis_total | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | - | 0.0 / 0.0 | no |
| 93 | tech_noslug | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | - | 0.0 / 0.0 | no |
| 94 | uncategorised_noslug | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | - | 0.0 / 0.0 | no |
| 95 | weather_noslug | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | - | 0.0 / 0.0 | no |
| 96 | weather_other | 2.0 | 0.4 | 0.0 | 0.0 | 0.0 | 4.7 | 1.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | - | 0.0 / 0.0 | no |
| 97 | world_noslug | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | - | 0.0 / 0.0 | no |

### Table C. Real-time follower rule (no future), P&L after fee per week, marked at the mid 10 min later

Late part (25-29 Nov) with a 95% interval from a bootstrap over clusters; early part point value. n = triggers (filled at 50$, 5 s).

| # | family | triggers early / late | 50$ @1 late | 50$ @2 late | 50$ @5 late | 50$ @10 late | 50$ @30 late | 20$ @5 late | 50$ @5 early | 50$ @5 filled late | tradable? |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | sports_tennis_moneyline | 308 / 256 | 221 [-777, 1,329] | 229 [-756, 1,315] | 125 [-850, 1,183] | 92 [-906, 1,206] | 152 [-683, 1,114] | 50 [-344, 500] | 307 | 174 | no |
| 2 | crypto_updown_5m_btc | 165 / 195 | 901 [-754, 2,748] | 645 [-1,018, 2,425] | 838 [-973, 2,784] | 921 [-1,460, 4,118] | 713 [-1,879, 4,315] | 277 [-463, 1,117] | -1,281 | 105 | no |
| 3 | crypto_updown_5m_alt | 143 / 496 | -1,927 [-3,407, -480] | -2,044 [-3,584, -486] | -1,343 [-2,905, 108] | -1,708 [-3,359, -83] | -3,435 [-5,335, -1,499] | -645 [-1,378, 52] | -1,124 | 183 | no |
| 4 | sports_soccer_other_moneyline | 584 / 533 | -712 [-1,701, 354] | -676 [-1,660, 357] | -937 [-1,936, 75] | -1,096 [-1,978, -151] | -874 [-1,859, 116] | -212 [-701, 306] | -1,790 | 239 | no |
| 5 | esports_cs2 | 320 / 496 | -1,011 [-2,064, 61] | -1,241 [-2,277, -96] | -990 [-1,978, 46] | -1,336 [-2,281, -367] | -1,090 [-1,930, -205] | -384 [-780, 12] | -228 | 214 | no |
| 6 | sports_cbb_moneyline | 42 / 52 | -119 [-333, 88] | -157 [-402, 65] | -144 [-392, 104] | -238 [-527, 20] | -67 [-371, 216] | -75 [-183, 24] | -16 | 23 | no |
| 7 | sports_nfl_moneyline | 42 / 65 | 332 [-279, 1,309] | 368 [-279, 1,352] | 474 [-283, 1,583] | 581 [-88, 1,664] | 598 [-55, 1,786] | 190 [-115, 655] | -106 | 23 | no |
| 8 | esports_dota2 | 177 / 183 | 532 [-138, 1,315] | 1,265 [255, 2,536] | 1,272 [243, 2,460] | 1,242 [338, 2,277] | 1,720 [604, 3,087] | 564 [100, 1,114] | 27 | 97 | YES |
| 9 | sports_cfb_moneyline | 65 / 63 | -58 [-384, 277] | -34 [-333, 318] | 89 [-219, 439] | 308 [-73, 755] | 203 [-215, 713] | 49 [-78, 189] | -97 | 26 | no |
| 10 | sports_soccer_other_total | 247 / 321 | -1,430 [-2,049, -872] | -1,435 [-2,027, -864] | -1,843 [-2,502, -1,191] | -1,522 [-2,164, -879] | -1,669 [-2,283, -1,031] | -748 [-1,019, -479] | -1,608 | 78 | no |
| 11 | sports_nba_moneyline | 96 / 72 | -161 [-582, 251] | -226 [-694, 217] | -198 [-635, 239] | -282 [-678, 131] | 118 [-335, 600] | -63 [-242, 126] | -51 | 35 | no |
| 12 | sports_nba_spread | 48 / 24 | -50 [-216, 126] | -25 [-219, 160] | -175 [-371, -8.6] | -132 [-310, 13] | -131 [-349, 50] | -70 [-147, 0.6] | -211 | 9 | no |
| 13 | crypto_updown_15m_btc | 82 / 147 | -222 [-1,745, 1,498] | -63 [-1,515, 1,670] | -595 [-1,752, 578] | -465 [-1,877, 1,150] | -998 [-1,967, -24] | -137 [-657, 503] | 686 | 67 | no |
| 14 | sports_nba_total | 38 / 17 | -137 [-433, 80] | -79 [-417, 243] | -83 [-179, -5.8] | 9.9 [-191, 263] | 35 [-154, 302] | -35 [-75, 1.7] | -211 | 6 | no |
| 15 | sports_soccer_other_spread | 34 / 18 | 58 [-6.2, 159] | 154 [-32, 416] | 25 [-56, 139] | 26 [-48, 141] | -13 [-35, 1.4] | 13 [-22, 58] | -30 | 8 | no |
| 16 | sports_cfb_spread | 18 / 6 | -98 [-226, -19] | -130 [-245, -49] | -141 [-243, -49] | -137 [-231, -47] | -122 [-219, -45] | -56 [-100, -20] | -71 | 6 | no |
| 17 | sports_nfl_spread | 23 / 9 | -41 [-123, 25] | -54 [-132, 11] | -18 [-70, 27] | 1.7 [-33, 38] | -73 [-144, -8.2] | -19 [-64, 10] | -134 | 3 | no |
| 18 | sports_cbb_spread | 3 / 2 | 0.0 [0.0, 0.0] | 0.0 [0.0, 0.0] | 0.0 [0.0, 0.0] | 0.0 [0.0, 0.0] | 0.0 [0.0, 0.0] | 0.0 [0.0, 0.0] | -12 | 0 | no |
| 19 | sports_nhl_moneyline | 102 / 65 | 289 [-4.8, 613] | 209 [-74, 526] | 190 [-90, 506] | 220 [-31, 530] | 154 [-75, 441] | 68 [-52, 212] | -6.4 | 36 | no |
| 20 | sports_cbb_total | 2 / 7 | -92 [-168, -28] | -90 [-167, -27] | -97 [-166, -30] | -82 [-155, -28] | -105 [-203, -16] | -50 [-94, -14] | -50 | 6 | no |
| 21 | crypto_updown_15m_alt | 43 / 58 | 33 [-339, 400] | 49 [-376, 454] | 8.0 [-424, 426] | -26 [-480, 415] | -45 [-524, 436] | -21 [-212, 165] | -296 | 27 | no |
| 22 | sports_nfl_total | 14 / 7 | 13 [-2.2, 29] | 0.9 [-3.2, 5.9] | 17 [-15, 68] | 12 [-16, 52] | 11 [-3.2, 38] | 7.9 [-5.9, 31] | -28 | 4 | no |
| 23 | crypto_updown_1h | 38 / 83 | -556 [-1,030, -92] | -643 [-1,194, -147] | -808 [-1,365, -276] | -699 [-1,291, -164] | -629 [-1,143, -116] | -330 [-553, -110] | -244 | 53 | no |
| 24 | sports_nhl_total | 6 / 8 | -39 [-186, 82] | -40 [-181, 76] | -25 [-165, 127] | -22 [-165, 136] | -18 [-153, 132] | -9.7 [-73, 51] | 16 | 3 | no |
| 25 | sports_nhl_spread | 17 / 11 | -39 [-148, 56] | -10.0 [-88, 66] | -3.2 [-77, 71] | -58 [-153, 1.1] | -53 [-143, -1.6] | -0.9 [-30, 28] | -3.7 | 4 | no |
| 26 | sports_cfb_total | 4 / 2 | 0 | 0 | 0 | 0 | 0 | 0 | 7.1 | 0 | no |
| 27 | crypto_updown_4h | 2 / 15 | -25 [-130, 77] | 13 [-80, 108] | 17 [-34, 66] | -19 [-79, 37] | -34 [-118, 57] | 7.8 [-14, 27] | -1.6 | 9 | no |
| 28 | sports_cricket | 24 / 19 | 48 [-77, 232] | 43 [-89, 229] | 70 [-81, 294] | 50 [-96, 269] | 77 [-64, 277] | 27 [-32, 122] | -120 | 6 | no |
| 29 | commodity_updown | 7 / 3 | 115 [-166, 396] | 115 [-166, 396] | -83 [-166, 0.0] | -83 [-165, 0.0] | -77 [-154, 0.0] | -33 [-66, 0.0] | -24 | 1 | no |
| 30 | crypto_hit | 25 / 23 | -87 [-169, -22] | -82 [-158, -17] | -90 [-166, -28] | -83 [-156, -24] | -41 [-85, -8.0] | -36 [-67, -8.0] | 5.9 | 14 | no |
| 31 | sports_soccer_other_prop | 31 / 24 | -33 [-85, 0.0] | -29 [-74, 0.0] | -15 [-32, 0.0] | -14 [-29, 0.0] | -38 [-78, -8.7] | -5.7 [-13, 0.0] | -91 | 2 | no |
| 32 | culture_post_counts | 48 / 50 | -142 [-280, -6.2] | -104 [-225, 25] | -19 [-159, 137] | -16 [-134, 115] | 21 [-77, 137] | -17 [-81, 54] | 65 | 23 | no |
| 33 | esports_valorant | 14 / 25 | -96 [-255, 15] | -88 [-259, 32] | -45 [-227, 120] | -58 [-263, 128] | -118 [-319, 78] | -21 [-96, 46] | -66 | 13 | no |
| 34 | crypto_above | 13 / 19 | -52 [-85, -22] | -45 [-80, -14] | -38 [-90, -4.7] | -42 [-96, -4.8] | -16 [-104, 98] | -17 [-39, -1.1] | -30 | 8 | no |
| 35 | crypto_other | 8 / 2 | -0.0 [-0.1, 0.0] | 0.0 [0.0, 0.0] | 0.0 [0.0, 0.0] | 0.0 [0.0, 0.0] | -6.5 [-13, 0.0] | 0.0 [0.0, 0.0] | -3.9 | 0 | no |
| 36 | crypto_range | 2 / 3 | -2.5 [-5.0, 0.0] | 12 [-4.8, 29] | -2.2 [-4.3, 0.0] | -1.3 [-2.7, 0.0] | -0.3 [-0.7, 0.0] | -0.8 [-1.7, 0.0] | 0.0 | 1 | no |
| 37 | culture_other | 158 / 95 | -155 [-280, -53] | -190 [-321, -86] | -174 [-302, -66] | -161 [-245, -94] | -246 [-444, -115] | -58 [-117, 2.8] | -211 | 50 | no |
| 38 | economy_macro | 87 / 67 | -34 [-174, 92] | -133 [-263, -36] | -90 [-160, -21] | -112 [-175, -60] | -146 [-265, -64] | -45 [-88, -6.5] | -49 | 34 | no |
| 39 | finance_updown | 1 / 3 | 2.7 [0.0, 8.0] | 2.7 [0.0, 8.0] | 0.7 [-5.9, 8.0] | 4.1 [-5.9, 18] | 5.2 [-5.9, 22] | 0.5 [-5.9, 7.3] | -1.9 | 2 | no |
| 40 | finance_levels | 5 / 5 | -1.7 [-5.1, 0.0] | -1.7 [-5.1, 0.0] | -0.9 [-2.7, 0.0] | -1.5 [-3.2, 0.0] | -1.3 [-2.7, 0.0] | -0.7 [-2.1, 0.0] | -10 | 1 | no |
| 41 | ai | 192 / 389 | -667 [-842, -501] | -688 [-868, -521] | -653 [-827, -488] | -678 [-859, -505] | -655 [-823, -491] | -270 [-345, -197] | -430 | 262 | no |
| 42 | weather_temp_high | 691 / 1018 | -1,054 [-1,235, -872] | -1,041 [-1,231, -855] | -1,149 [-1,350, -953] | -1,207 [-1,383, -1,018] | -1,317 [-1,493, -1,139] | -647 [-782, -505] | -820 | 537 | no |
| 43 | sports_golf_motor | 2 / 1 | 12 [12, 12] | 12 [12, 12] | 12 [12, 12] | 13 [13, 13] | 13 [13, 13] | 5.1 [5.1, 5.1] | -9.9 | 1 | no |
| 44 | elections_other | 81 / 114 | -252 [-353, -169] | -226 [-325, -132] | -256 [-356, -169] | -245 [-340, -161] | -247 [-346, -160] | -114 [-156, -76] | -175 | 67 | no |
| 45 | culture_movies | 49 / 44 | -11 [-47, 41] | -4.9 [-57, 74] | -4.6 [-47, 58] | 2.4 [-50, 87] | 1.1 [-53, 82] | -1.8 [-26, 34] | -88 | 21 | no |
| 46 | sports_combat | 8 / 0 | 0 | 0 | 0 | 0 | 0 | 0 | -80 | 0 | no |
| 47 | sports_futures | 75 / 59 | -177 [-304, -85] | -194 [-331, -95] | -192 [-324, -99] | -198 [-331, -106] | -210 [-339, -116] | -83 [-134, -40] | -221 | 33 | no |
| 48 | world | 56 / 91 | -178 [-261, -101] | -179 [-263, -104] | -186 [-288, -94] | -193 [-286, -117] | -197 [-296, -121] | -75 [-119, -25] | -106 | 55 | no |
| 49 | finance_other | 15 / 4 | -37 [-102, -0.8] | -37 [-102, -0.8] | -42 [-102, -8.6] | -18 [-32, -8.6] | -45 [-103, -8.6] | -21 [-41, -8.6] | -8.5 | 3 | no |
| 50 | tech | 74 / 42 | -76 [-120, -38] | -80 [-129, -43] | -80 [-123, -44] | -75 [-119, -40] | -79 [-123, -42] | -32 [-51, -17] | -159 | 25 | no |
| 51 | politics | 53 / 39 | -56 [-96, -19] | -54 [-94, -16] | -56 [-106, -18] | -44 [-77, -16] | -43 [-71, -20] | -23 [-43, -7.1] | -121 | 24 | no |
| 52 | geopolitics | 94 / 181 | -314 [-429, -211] | -304 [-425, -194] | -350 [-490, -231] | -308 [-428, -204] | -333 [-449, -228] | -168 [-244, -106] | -306 | 102 | no |
| 53 | other | 13 / 15 | -35 [-67, 2.1] | -37 [-60, -16] | -30 [-67, 11] | -41 [-68, -15] | -43 [-71, -13] | -11 [-28, 7.6] | -71 | 15 | no |
| 54 | weather_temp_low | 21 / 62 | -113 [-193, -55] | -115 [-202, -56] | -109 [-190, -52] | -99 [-178, -36] | -110 [-200, -47] | -63 [-99, -33] | -13 | 37 | no |
| 55 | mentions | 10 / 29 | -68 [-123, -21] | -69 [-121, -25] | -71 [-124, -28] | -68 [-119, -24] | -71 [-123, -30] | -32 [-61, -11] | -5.8 | 16 | no |
| 56 | business | 5 / 9 | -7.1 [-20, 5.6] | -6.9 [-20, 8.8] | -6.9 [-20, 5.9] | -6.9 [-20, 5.9] | -7.2 [-20, 5.3] | -2.8 [-7.9, 2.4] | -42 | 3 | no |
| 57 | earnings | 1 / 0 | 0 | 0 | 0 | 0 | 0 | 0 | -4.1 | 0 | no |
| 58 | economy_fed | 3 / 3 | 0.9 [0.0, 2.6] | 0.9 [0.0, 2.6] | 0.9 [0.0, 2.6] | 0.9 [0.0, 2.6] | 0.9 [0.0, 2.6] | 0.3 [0.0, 1.0] | -4.6 | 1 | no |
| 59 | sports_tennis_spread | 3 / 0 | 0 | 0 | 0 | 0 | 0 | 0 | -6.0 | 0 | no |
| 60 | science | 5 / 9 | -16 [-47, 7.8] | -17 [-49, 5.2] | -19 [-45, 2.1] | -16 [-43, 3.6] | -11 [-36, 3.3] | -8.7 [-20, -0.2] | -25 | 5 | no |
| 61 | ai_noslug | 0 / 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0.0 | 0 | no |
| 62 | business_noslug | 0 / 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0.0 | 0 | no |
| 63 | crypto_launch | 11 / 11 | -35 [-59, -14] | -34 [-59, -14] | -35 [-60, -15] | -32 [-59, -12] | -33 [-55, -15] | -16 [-26, -7.3] | -9.6 | 9 | no |
| 64 | crypto_noslug | 0 / 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0.0 | 0 | no |
| 65 | crypto_updown_daily | 0 / 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0.0 | 0 | no |
| 66 | culture_awards | 0 / 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0.0 | 0 | no |
| 67 | culture_gaming | 0 / 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0.0 | 0 | no |
| 68 | culture_music | 0 / 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0.0 | 0 | no |
| 69 | economy_noslug | 0 / 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0.0 | 0 | no |
| 70 | elections_global | 0 / 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0.0 | 0 | no |
| 71 | elections_noslug | 0 / 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0.0 | 0 | no |
| 72 | elections_us_midterms | 0 / 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0.0 | 0 | no |
| 73 | esports_lol | 0 / 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0.0 | 0 | no |
| 74 | esports_noslug | 0 / 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0.0 | 0 | no |
| 75 | esports_other | 11 / 4 | -7.2 [-22, 0.0] | -7.2 [-22, 0.0] | -7.2 [-22, 0.0] | -7.2 [-22, 0.0] | 0.0 [0.0, 0.0] | -3.6 [-11, 0.0] | -11 | 1 | no |
| 76 | finance_noslug | 0 / 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0.0 | 0 | no |
| 77 | geopolitics_noslug | 0 / 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0.0 | 0 | no |
| 78 | politics_noslug | 0 / 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0.0 | 0 | no |
| 79 | pop-culture_noslug | 0 / 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0.0 | 0 | no |
| 80 | science_noslug | 0 / 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0.0 | 0 | no |
| 81 | sports_cbb_prop | 0 / 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0.0 | 0 | no |
| 82 | sports_cfb_prop | 0 / 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0.0 | 0 | no |
| 83 | sports_mlb_moneyline | 0 / 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0.0 | 0 | no |
| 84 | sports_mlb_prop | 0 / 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0.0 | 0 | no |
| 85 | sports_mlb_spread | 0 / 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0.0 | 0 | no |
| 86 | sports_mlb_total | 0 / 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0.0 | 0 | no |
| 87 | sports_nba_prop | 0 / 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0.0 | 0 | no |
| 88 | sports_nfl_prop | 0 / 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0.0 | 0 | no |
| 89 | sports_nhl_prop | 0 / 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0.0 | 0 | no |
| 90 | sports_noslug | 0 / 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0.0 | 0 | no |
| 91 | sports_tennis_prop | 0 / 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0.0 | 0 | no |
| 92 | sports_tennis_total | 1 / 0 | 0 | 0 | 0 | 0 | 0 | 0 | -3.0 | 0 | no |
| 93 | tech_noslug | 0 / 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0.0 | 0 | no |
| 94 | uncategorised_noslug | 0 / 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0.0 | 0 | no |
| 95 | weather_noslug | 0 / 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0.0 | 0 | no |
| 96 | weather_other | 10 / 5 | -9.7 [-17, -3.0] | -9.7 [-17, -3.0] | -9.7 [-17, -2.9] | -10.0 [-17, -2.9] | -10.0 [-18, -2.9] | -3.6 [-6.1, -1.1] | -14 | 3 | no |
| 97 | world_noslug | 0 / 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0.0 | 0 | no |

## Deep dive: the ten families with the most stale money standing after 5 s

Numbers are per week unless stated; "UB" = upper bound of one 50 USD order at 5 s (+ taker delay); "ref60" = the same
with the 60 s reference; "rule" = real-time rule, 50 USD, 5 s, both halves together. Clusters = independent events.

1. **Tennis match winner** (`sports_tennis_moneyline`; ATP/Challenger/ITF in play). Information: points, breaks and
   sets during the match, read from slugs and questions of the top clusters (e.g. Maxted vs Mitsui, Roncadelli vs La
   Serna, ITF matches). A public real-time source of every point does not exist for these tournaments at the needed
   speed (the lab measured free score feeds 15-113 s behind the market). 2,186 clusters a week; the largest cluster
   carries 1.5% of the stale stock, the top two 3.0%, so it is not one event. UB 11,401 USD (5.17 USD per event),
   ref60 2,406 USD. Stale stock at 2 s is 52% above t0 (grows). Rule +216 USD, intervals cover zero in both halves.
2. **BTC 5-minute up/down** (`crypto_updown_5m_btc`). Information: the BTC price inside the window. Public source:
   exchange feeds (Binance) in real time, but the lab's earlier studies found the book absorbs a Binance move in about
   0.5-2 s and the settlement average is about 5 s behind. 364 clusters; top cluster 1.5%. Reference is the
   resolution for 100% of events (the window ends within 10 minutes), so every ask on the winning side counts as
   "stale": UB 7,497 USD (20.53 USD per event), ref60 1,917 USD; rule -221 USD.
3. **Alt-coin 5-minute up/down** (ETH, SOL, XRP, DOGE, BNB, HYPE). Same mechanism, thinner books. 822 clusters, top
   cluster 0.6%. UB 13,435 USD, ref60 2,291 USD; rule -1,234 USD (early -1,124 with interval below zero).
4. **Football (soccer) match result** (`sports_soccer_other_moneyline`, all leagues other than the US ones; win/draw
   markets of the same match move together). Information: goals, red cards, game time. Earlier lab work: free goal
   sources are 5-15 s behind the market. 4,293 clusters; top cluster 4.6% (Kocaelispor vs Fenerbahce 21 Nov). UB
   22,075 USD (3.75 USD per event), ref60 2,192 USD; 44% of the stale stock is gone in 1 s, 53% in 2 s; rule
   -1,364 USD (early interval below zero).
5. **Counter-Strike 2** (`esports_cs2`, PGL Major Singapore week). Information: rounds and maps in play; official
   streams run with a delay, so no public source is faster than the book. 1,737 clusters, top cluster 5.4%. UB
   11,848 USD, ref60 2,478 USD (largest ref60 family); 19% gone in 1 s; rule -609 USD.
6. **US college basketball winner** (`sports_cbb_moneyline`). In-play scoring. 1,120 clusters, top 2.2%. UB 6,095 USD,
   ref60 1,250 USD; stock grows with delay; rule -80 USD.
7. **NFL winner** (`sports_nfl_moneyline`). Touchdowns and turnovers; 124 clusters a week (one Thanksgiving and one
   Sunday slate), top cluster 20%, top two 39% (Bears vs Lions 26 Nov, Giants vs Colts 29 Nov). UB 387 USD; rule
   +184 USD with intervals covering zero (late [-283, 1,583]).
8. **Dota 2** (`esports_dota2`, game winner and handicap markets). Information: kills and objectives in play. 415
   clusters, top cluster 12%, top two 22%. UB 3,207 USD, ref60 518 USD. Rule: early +27 USD [-733, 785], late
   +1,272 USD [243, 2,460] with 97 fills; the late result holds at every delay and is largest at 30 s (+1,720 USD),
   median P&L per fill +0.89 USD, wins 48%, five fills carry 76% of the late profit, and the 9 late triggers whose
   market resolved inside the hour lose 17 USD at resolution. This is a trend-following result in live Dota, not stale
   orders, and with about 112 delay-family tests a single positive interval is expected by chance. On 2-6 Nov
   (extension) the same rule loses -446 USD a week [-1,153, 312]. Not confirmed.
9. **US college football winner** (`sports_cfb_moneyline`). 493 clusters, top 29%, top two 40% (Rice vs Temple 19 Nov).
   UB 1,247 USD; rule -4 USD.
10. **Football totals** (`sports_soccer_other_total`, over/under goals). Goals move the line at once. 1,500 clusters,
    top 7.5% (Arsenal vs Manchester City O/U 3.5). UB 8,967 USD, ref60 812 USD; rule -1,726 USD, interval below zero
    in both halves.

Common pattern: all ten are markets with continuous in-play information; none has a public real-time source that is
faster than the book; the upper bound is spread over thousands of small events (2-20 USD per event for a 50 USD
order even with perfect hindsight), and the only rule that does not use hindsight loses or is indistinguishable from
zero.

Single-shot information families, for contrast (stale profit gone in 1 s / 2 s; UB 50 USD at 5 s per week; rule):
weather highest temperature 98% / 99%, 548 USD, -984 USD; weather lowest temperature 97% / 98%, 39 USD, -61 USD; AI
(leaderboard and release markets) 96% / 97%, 204 USD, -541 USD; geopolitics 79% / 78%, 34 USD, -328 USD; elections
66% / 66%, 70 USD, -216 USD; world 63% / 70%, 40 USD, -146 USD; mentions 66% / 62%, 4 USD, -38 USD; macro economy
38% / 58%, 168 USD, -69 USD; Fed 90% / 95%, 1 USD. Post counts (tweets) 24% / 22%, 476 USD, +23 USD (98 triggers,
interval covers zero).

## Data quality

- Hours: 240 of 240, files 4,661, failed 0. Receive lag (receive time minus venue time) median of file medians 4 ms,
  median p99 50 ms, worst file p99 397 ms. Gaps between consecutive best-price messages longer than 10 s in the big
  categories (sports, crypto, esports, weather, elections): 66 in 240 hours, longer than 60 s: 12.
- Book replay vs recorded best prices: full match at t0 and t0 + 5 s on 98.4% of 73,765 checked events.
- Cross-check with the Data API tape (`trades?condition=`), 20 markets drawn with seed 20261130 among markets with at
  least 20 recorded prints: 13 markets overlap in time and all 13 match to within 0.3% on notional (median ratio
  1.000) and print counts are equal; 7 markets have no overlap (the API tape of those markets has no rows in the
  sample hours although the recording shows prints; one of the seven ids ends in 30 zero digits, which points to a
  malformed market id in the recording). Output: `out/crosscheck.json`.
- Metadata: every market with an event or trigger has a slug; split categories (`.p1/.p2`) were merged before use.

## Live micro-test

Nothing here deserves a live test with money. The single formal pass (Dota 2 follower, late part) is not a stale-order
effect, does not hold in the early part and loses on the extension days. If the coordinator wants a zero-money forward check, the rule is fixed
here and must not be tuned: on Dota 2 game-winner markets, when two trade prints within 3 s are both at least 0.05
away from a mid that was stable (range <= 0.02) for the 30 s before, wait 5 s after the second print, then buy up to
50 USD of the outcome in the move direction at or below the trigger price + 0.01 with a fill-and-kill taker order;
mark at the mid 10 minutes later. Paper-log at least 150 filled triggers (about one week: the sample had 360 triggers and 213 fills in ten days) and
stop at the first of: 150 filled triggers, or a cumulative paper result below -150 USD. Pass only if the result is
positive with a cluster-bootstrap interval above zero.

## Extension (labelled; not pooled with the main table)

Small categories only (everything except sports, crypto and weather), all 120 hours of 2-6 Nov 2026 (US midterm
election night of 3-4 Nov included), same code, same definitions. Output: `out/extension.json`. 31,573 markets
recorded, 22,543 traded, 205 M USD of recorded prints, 8,650 events (4,986 confirmed, 958 clusters in elections).
Because the extension has no early/late split, the protocol's "slow" and "tradable" flags cannot fire there; the
numbers are reported as they are.

- Elections (`elections_other`, 7,495 traded markets): 1,887 events; stale profit 36% gone in 1 s, 55% in 2 s; upper
  bound of a 50 USD order at 5 s 2,395 USD a week (ref60 604 USD); the largest cluster (Karen Bass, Los Angeles mayor,
  4 Nov 04:19 UTC) carries 25% of the stale stock, the top two 46%. Real-time rule at 50 USD, 5 s: -1,028 USD a week,
  interval [-1,477, -620], 422 triggers. Election night brought many repricings, and the stale orders that stood
  longer than a few seconds were few, concentrated in two or three races, and not catchable by a follower.
- Esports outside the main sample: CS2 rule -328 USD [-1,250, 600] (410 triggers); **Dota 2 rule -446 USD [-1,153,
  312] (197 triggers)**, so the main-sample Dota 2 pass does not repeat on 2-6 Nov; LoL +207 USD [-15, 482] (53
  triggers, 45 clusters, interval covers zero).
- Geopolitics -253 USD [-505, 167]; politics -290 USD [-438, -174]; AI -277 USD [-368, -192]; post counts +21 USD
  [-131, 220]; every other small family is within a few tens of dollars of zero.
- Exchange-wide in the extension: stale stock 1.15 M USD a week at t0, 0.73 M at 5 s (here it does shrink, as
  expected where news arrives once), upper bound 23,750 USD a week for 50 USD orders at 5 s, real-time rule -2,868 USD
  a week.

## Limitations

- The protocol's "stale" measure uses the mid 10 minutes later (or the resolution) as the true value. In markets where
  information keeps arriving (in-play sports and esports, crypto up/down windows, live counts), that reference
  contains later news, so orders that were fairly priced at t0 count as "stale". The protocol numbers are therefore
  an upper bound of an upper bound in those families; the 60 s diagnostic and the real-time rule are the readings
  that matter there. Families whose information arrives once (a release, an announcement) are measured fairly.
- One hour is processed at a time: events in the last 600 s of an hour (and the first 40 s) are not counted (time
  coverage 82%); weekly figures are scaled up by the covered time, which assumes events are spread evenly.
- The recording is one WebSocket recorder (merged from three witnesses). Its trade prints are `last_trade_price`
  messages, not on-chain fills; dollar volume from them is compared with the Data API in the cross-check.
- Clock: venue `timestamp` for price changes and best prices (receive lag median 4-9 ms), receive time for book
  snapshots. Delays of 0.25-0.5 s are close to the noise of message ordering; 1 s and more are not.
- Queue position is unknown: a fill "against the shown size" assumes we would have been first to that size at the
  delay, i.e. that nobody else took it in the same instant. With others racing, the real share is smaller.
- Taker delay is set by the protocol rule (sports and esports 1 s except NBA, crypto up/down 0.25 s), not by each
  market's `secondsDelay`.
- Metadata: markets that never traded in the sample often have no slug (family `<category>_noslug`); all markets with
  a repricing event or a trade were looked up in gamma, and the few not found keep the `_noslug` family.
- Fee rates: per-market where gamma had a rate for non-crypto markets, family rates otherwise; 20 Nov (before the fee
  change at 23:59) uses the measured old rates where known.
- Family rules 9 and 10 split elections and pop culture by the archive's `sub_tag`, but the market index carries no
  sub_tag for most of these markets: all elections markets fell into `elections_other` (so `elections_us_midterms` and
  `elections_global` are empty) and music, awards and gaming markets fell into `culture_other`. The rule was applied as
  frozen; those families are coarser than intended, not missing.
- The protocol's "slow stale money" threshold (20 USD a week for a 50 USD order) is low: weather passes it with about
  0.15 USD per event. It is a screen, not a verdict.
- Ten days. Rare information events (election nights, big court rulings) are not in the main sample; the extension covers election week (2-6 Nov) for the small categories only.

## Ideas, not tested

- A cleaner staleness reference that excludes later news: the price right after the repricing settles (for example
  the median mid over t0 + 20..40 s), or, in sports, the price one second before the next scoring event.
- Per-market `secondsDelay` from gamma instead of the category rule for the taker delay.
- Stitch consecutive hours so that events near the end of an hour get their 10-minute reference.
- A maker-side version: how often our own resting order would be the stale one (adverse selection by family).
- Use the follower rule's triggers to rank families by how often a visible two-print move continues vs reverts
  within 10 minutes (momentum vs reversal), which this study measured only through P&L.
