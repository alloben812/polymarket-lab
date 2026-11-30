# Results: exchange sweep from the book (every market, every repricing)

> **Correction 2026-11-30 (see `CORRECTION.md`).** A writer bug in `sweep.py` (`pa.Table.from_pylist` took the
> columns from the first event of each file) dropped the stale, upper-bound and ref60 columns of 20,420 of the 41,652
> confirmed events, which were then counted as zero. The writer now uses an explicit schema; the 1,231 affected hour
> files (and 360 of the extension) were computed again from the raw archive. **Superseded:** every stale-stock,
> upper-bound, ref60 and per-event dollar figure in the text below written before this note (verdict paragraph, "How
> to read the upper bound", deep dive, extension). Old -> new, USD a week, all families: stale stock at 0 / 1 / 5 /
> 60 s 8.60 M / 8.16 M / 9.65 M / 14.65 M -> **18.44 M / 17.54 M / 20.95 M / 32.07 M**; upper bound of a 50 USD order
> at 5 s 131,265 -> **285,667** (60 s reference 21,854 -> **45,436**, still -84%); slow screen 36 -> **39** families
> (`crypto_other`, `finance_levels`, `sports_cricket` added); tradable test unchanged (1, `esports_dota2`, not
> confirmed); deep dive per event tennis 5.17 -> 11.92, BTC 5m 20.53 -> 36.26, soccer result 3.75 -> 8.78 USD;
> extension upper bound 23,750 -> 40,247. Not affected: event counts, clusters, triggers, Table C and every
> real-time-rule number (-8,949 USD a week), and the verdict. Tables A, B and C below are the corrected ones.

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
| 1 | sports_tennis_moneyline | 3,249 (2,394) | 2592 / 1849 / 665 | 4,347 | 2568 | 4,701,057 | 6,338,759 | 7,146,364 | 8,821,140 | 6,477,616 | 7,794,900 | -35% | -52% | 400,633 / 12,185,892 |
| 2 | crypto_updown_5m_btc | 3,167 (2,888) | 429 / 364 / 2 | 677 | 428 | 2,190,391 | 2,210,475 | 2,190,035 | 2,116,163 | 1,915,751 | 1,719,920 | -1% | 0% | 107,139 / 1,515,259 |
| 3 | sports_soccer_other_moneyline | 14,656 (10,188) | 6915 / 10458 / 2124 | 16,599 | 5042 | 2,363,159 | 1,415,388 | 1,190,732 | 1,546,869 | 5,308,374 | 6,183,814 | 40% | 50% | 781,768 / 19,806,062 |
| 4 | crypto_updown_5m_alt | 22,001 (17,716) | 1025 / 949 / 607 | 2,197 | 966 | 1,292,930 | 1,247,869 | 1,240,566 | 1,213,648 | 1,121,549 | 892,582 | 4% | 4% | 36,994 / 800,802 |
| 5 | esports_cs2 | 2,403 (1,651) | 2285 / 1733 / 764 | 4,071 | 2040 | 1,208,961 | 986,208 | 933,995 | 945,515 | 964,511 | 990,589 | 18% | 23% | 463,453 / 6,549,416 |
| 6 | sports_nfl_moneyline | 73 (59) | 150 / 66 / 29 | 209 | 146 | 623,794 | 458,871 | 347,368 | 841,988 | 2,360,101 | 2,100,597 | 26% | 44% | 149,196 / 4,300,989 |
| 7 | sports_cbb_moneyline | 1,034 (558) | 1328 / 931 / 143 | 2,045 | 1315 | 745,000 | 800,100 | 767,811 | 829,679 | 1,077,579 | 1,299,770 | -7% | -3% | 43,021 / 4,983,285 |
| 8 | sports_cfb_moneyline | 249 (235) | 586 / 365 / 92 | 888 | 579 | 487,137 | 417,835 | 395,717 | 719,761 | 2,063,938 | 2,238,148 | 14% | 19% | 84,173 / 4,330,477 |
| 9 | sports_soccer_other_total | 44,962 (18,834) | 2611 / 6204 / 2578 | 9,699 | 1762 | 553,768 | 345,657 | 343,968 | 531,368 | 1,563,884 | 1,688,755 | 38% | 38% | 61,298 / 3,870,850 |
| 10 | sports_nba_moneyline | 196 (161) | 173 / 121 / 45 | 289 | 173 | 524,005 | 512,751 | 427,775 | 514,429 | 704,675 | 913,892 | 2% | 18% | 388,606 / 3,730,982 |
| 11 | esports_dota2 | 432 (376) | 569 / 364 / 144 | 917 | 488 | 753,400 | 626,330 | 562,876 | 460,260 | 564,050 | 601,310 | 17% | 25% | 744,644 / 3,215,926 |
| 12 | sports_nba_spread | 5,779 (2,725) | 1931 / 1558 / 561 | 3,448 | 697 | 402,255 | 337,055 | 354,509 | 397,931 | 492,057 | 697,326 | 16% | 12% | 155,177 / 3,669,615 |
| 13 | crypto_updown_15m_btc | 1,057 (962) | 198 / 171 / 91 | 392 | 197 | 287,152 | 300,272 | 311,127 | 303,250 | 402,292 | 380,501 | -5% | -8% | 37,138 / 576,247 |
| 14 | sports_nba_total | 9,486 (3,859) | 1225 / 1089 / 412 | 2,321 | 512 | 196,658 | 178,627 | 185,031 | 273,567 | 281,222 | 347,091 | 9% | 6% | 35,649 / 1,930,341 |
| 15 | sports_nfl_spread | 2,460 (1,846) | 946 / 713 / 203 | 1,585 | 394 | 309,546 | 195,660 | 156,846 | 256,299 | 1,234,649 | 1,121,066 | 37% | 49% | 16,021 / 3,261,508 |
| 16 | sports_soccer_other_spread | 16,190 (5,092) | 1977 / 3078 / 957 | 5,118 | 1669 | 596,952 | 311,368 | 263,014 | 252,939 | 1,331,428 | 1,335,484 | 48% | 56% | 17,837 / 5,121,048 |
| 17 | sports_cfb_spread | 2,962 (2,380) | 394 / 355 / 176 | 788 | 282 | 162,860 | 108,569 | 120,650 | 133,710 | 288,438 | 162,263 | 33% | 26% | 10,609 / 1,092,831 |
| 18 | sports_cbb_spread | 12,815 (2,002) | 1371 / 956 / 227 | 2,174 | 870 | 112,961 | 110,561 | 107,473 | 120,562 | 146,283 | 172,690 | 2% | 5% | 6,005 / 1,048,768 |
| 19 | sports_nfl_total | 1,729 (844) | 300 / 263 / 76 | 544 | 202 | 113,502 | 71,377 | 63,836 | 106,075 | 465,716 | 396,442 | 37% | 44% | 4,143 / 1,233,089 |
| 20 | crypto_updown_15m_alt | 7,408 (6,236) | 388 / 359 / 183 | 792 | 371 | 101,011 | 95,169 | 97,807 | 95,145 | 103,714 | 103,043 | 6% | 3% | 8,652 / 176,677 |
| 21 | sports_nhl_moneyline | 102 (102) | 317 / 144 / 35 | 422 | 313 | 120,365 | 78,058 | 69,312 | 85,401 | 155,853 | 229,988 | 35% | 42% | 55,240 / 1,110,509 |
| 22 | sports_cbb_total | 13,642 (3,091) | 1221 / 915 / 242 | 2,024 | 769 | 67,684 | 75,772 | 78,735 | 80,678 | 85,867 | 88,705 | -12% | -16% | 527 / 797,154 |
| 23 | crypto_updown_1h | 1,852 (1,646) | 711 / 656 / 41 | 1,199 | 650 | 57,733 | 61,787 | 64,907 | 57,990 | 68,232 | 70,364 | -7% | -12% | 12,041 / 317,436 |
| 24 | sports_nhl_total | 690 (613) | 541 / 393 / 107 | 886 | 311 | 54,608 | 42,894 | 42,951 | 46,947 | 80,642 | 91,047 | 22% | 21% | 1,438 / 517,499 |
| 25 | sports_nhl_spread | 525 (426) | 465 / 473 / 101 | 885 | 298 | 63,741 | 41,169 | 33,722 | 38,338 | 70,866 | 75,290 | 35% | 47% | 2,395 / 539,420 |
| 26 | crypto_hit | 1,181 (1,133) | 342 / 335 / 39 | 610 | 295 | 42,865 | 38,152 | 35,660 | 31,860 | 35,310 | 32,312 | 11% | 17% | 11,261 / 360,015 |
| 27 | sports_cfb_total | 1,323 (1,040) | 103 / 148 / 81 | 283 | 94 | 27,243 | 17,449 | 14,178 | 21,553 | 62,793 | 43,292 | 36% | 48% | 10,322 / 325,844 |
| 28 | crypto_updown_4h | 535 (457) | 454 / 349 / 16 | 697 | 415 | 20,992 | 24,513 | 24,932 | 20,608 | 22,203 | 21,332 | -17% | -19% | 2,509 / 150,859 |
| 29 | sports_cricket | 44 (41) | 99 / 48 / 7 | 131 | 99 | 19,476 | 20,384 | 17,908 | 19,800 | 74,977 | 93,147 | -5% | 8% | 24,324 / 141,210 |
| 30 | sports_soccer_other_prop | 81,035 (15,758) | 417 / 1897 / 1204 | 2,995 | 383 | 44,914 | 14,237 | 9,056 | 17,234 | 121,053 | 122,200 | 68% | 80% | 4,891 / 468,743 |
| 31 | commodity_updown | 2,812 (2,263) | 282 / 222 / 96 | 511 | 264 | 5,476 | 7,373 | 9,381 | 12,647 | 13,268 | 15,907 | -35% | -71% | 833 / 14,368 |
| 32 | elections_other | 5,713 (3,953) | 342 / 102 / 49 | 420 | 322 | 15,788 | 6,279 | 6,891 | 6,893 | 4,024 | 2,381 | 60% | 56% | 36,344 / 214,137 |
| 33 | crypto_above | 9,757 (6,939) | 322 / 332 / 70 | 616 | 276 | 10,721 | 10,056 | 8,620 | 6,736 | 9,133 | 9,153 | 6% | 20% | 6,707 / 148,460 |
| 34 | esports_valorant | 1,979 (651) | 373 / 331 / 128 | 708 | 367 | 10,352 | 5,577 | 5,237 | 5,871 | 6,858 | 7,513 | 46% | 49% | 10,709 / 105,820 |
| 35 | culture_post_counts | 278 (275) | 126 / 69 / 7 | 172 | 96 | 6,105 | 4,556 | 4,633 | 4,497 | 3,749 | 3,541 | 25% | 24% | 15,141 / 21,787 |
| 36 | crypto_range | 749 (586) | 109 / 259 / 13 | 324 | 98 | 2,488 | 4,246 | 4,046 | 3,052 | 3,715 | 2,526 | -71% | -63% | 868 / 22,957 |
| 37 | crypto_other | 318 (274) | 87 / 107 / 5 | 169 | 85 | 1,348 | 1,521 | 2,928 | 2,947 | 4,684 | 4,672 | -13% | -117% | 716 / 39,065 |
| 38 | culture_other | 2,635 (2,400) | 389 / 105 / 85 | 493 | 366 | 2,135 | 1,825 | 1,663 | 1,460 | 1,123 | 1,104 | 14% | 22% | 27,265 / 33,608 |
| 39 | sports_golf_motor | 227 (227) | 18 / 7 / 6 | 26 | 18 | 1,186 | 1,200 | 1,218 | 1,443 | 1,870 | 1,044 | -1% | -3% | 2,638 / 7,538 |
| 40 | finance_levels | 2,864 (1,887) | 135 / 94 / 12 | 205 | 131 | 1,903 | 1,700 | 1,632 | 1,327 | 1,482 | 1,531 | 11% | 14% | 1,772 / 24,257 |
| 41 | finance_updown | 302 (231) | 29 / 24 / 6 | 50 | 29 | 1,162 | 1,218 | 1,218 | 1,178 | 1,381 | 2,321 | -5% | -5% | 312 / 9,293 |
| 42 | weather_temp_high | 6,436 (6,196) | 3867 / 1933 / 648 | 5,490 | 3267 | 84,496 | 1,938 | 1,648 | 1,121 | 2,083 | 1,135 | 98% | 98% | 87,084 / 2,280,250 |
| 43 | economy_macro | 1,093 (973) | 349 / 135 / 78 | 478 | 325 | 3,442 | 2,148 | 1,326 | 1,119 | 809 | 231 | 38% | 62% | 31,754 / 43,267 |
| 44 | ai | 2,737 (2,528) | 982 / 212 / 124 | 1,122 | 938 | 36,820 | 1,399 | 961 | 816 | 743 | 718 | 96% | 97% | 722,732 / 1,140,392 |
| 45 | sports_futures | 6,457 (4,825) | 237 / 85 / 80 | 342 | 232 | 1,652 | 930 | 874 | 795 | 1,333 | 823 | 44% | 47% | 9,262 / 16,308 |
| 46 | world | 1,064 (1,014) | 261 / 86 / 65 | 351 | 245 | 1,553 | 613 | 569 | 451 | 683 | 672 | 60% | 63% | 24,597 / 31,457 |
| 47 | culture_movies | 145 (142) | 123 / 24 / 28 | 149 | 102 | 544 | 301 | 313 | 303 | 318 | 14 | 45% | 42% | 4,167 / 7,061 |
| 48 | sports_combat | 168 (160) | 2 / 5 / 11 | 15 | 2 | 869 | 871 | 709 | 284 | 317 | 1,450 | -0% | 18% | 489 / 5,267 |
| 49 | finance_other | 1,233 (763) | 106 / 66 / 23 | 166 | 103 | 240 | 357 | 307 | 236 | 332 | 423 | -48% | -28% | 1,483 / 8,764 |
| 50 | tech | 742 (671) | 186 / 52 / 27 | 226 | 178 | 815 | 300 | 302 | 209 | 179 | 262 | 63% | 63% | 21,417 / 27,525 |
| 51 | politics | 981 (841) | 164 / 73 / 20 | 219 | 155 | 547 | 313 | 282 | 188 | 76 | 19 | 43% | 48% | 7,328 / 8,990 |
| 52 | other | 185 (165) | 42 / 25 / 9 | 65 | 42 | 176 | 214 | 204 | 122 | 100 | 39 | -22% | -16% | 826 / 2,750 |
| 53 | geopolitics | 1,684 (1,575) | 379 / 153 / 102 | 540 | 362 | 1,128 | 218 | 223 | 99 | 12 | 54 | 81% | 80% | 27,768 / 32,699 |
| 54 | weather_temp_low | 3,753 (2,561) | 436 / 341 / 164 | 801 | 405 | 1,362 | 82 | 68 | 90 | 99 | 83 | 94% | 95% | 2,337 / 18,769 |
| 55 | mentions | 154 (141) | 62 / 10 / 14 | 73 | 61 | 32 | 11 | 12 | 13 | 2.9 | 4.0 | 66% | 62% | 919 / 940 |
| 56 | sports_tennis_spread | 856 (455) | 25 / 7 / 7 | 33 | 18 | 3.9 | 4.3 | 4.3 | 4.8 | 2.9 | 1.7 | -10% | -10% | 92 / 152 |
| 57 | business | 176 (157) | 17 / 18 / 2 | 32 | 16 | 9.8 | 7.4 | 5.4 | 4.5 | 5.5 | 5.9 | 25% | 44% | 313 / 383 |
| 58 | earnings | 49 (46) | 18 / 3 / 4 | 21 | 18 | 813 | 815 | 825 | 4.2 | 4.2 | 4.2 | -0% | -2% | 4,394 / 4,424 |
| 59 | economy_fed | 76 (74) | 10 / 1 / 1 | 10 | 9 | 299 | 30 | 14 | 0.5 | 0.0 | 0.0 | 90% | 95% | 6,685 / 10,536 |
| 60 | sports_tennis_total | 1,356 (335) | 7 / 2 / 0 | 7.7 | 6 | 0.1 | 0.5 | 0.5 | 0.5 | 0.0 | 0.0 | -293% | -293% | 0.0 / 0.0 |
| 61 | science | 130 (126) | 22 / 3 / 3 | 24 | 22 | 529 | 7.5 | 0.4 | 0.4 | 0.0 | 0.5 | 99% | 100% | 11,582 / 11,582 |
| 62 | ai_noslug | 74 (0) | 0 / 0 / 0 | 0.0 | 0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | - | - | 0.0 / 0.0 |
| 63 | business_noslug | 32 (0) | 0 / 0 / 0 | 0.0 | 0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | - | - | 0.0 / 0.0 |
| 64 | crypto_launch | 254 (254) | 28 / 6 / 2 | 31 | 27 | 14 | 1.9 | 1.0 | 0.0 | 0.0 | 0.0 | 87% | 93% | 469 / 469 |
| 65 | crypto_noslug | 1,059 (1) | 0 / 0 / 0 | 0.0 | 0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | - | - | 0.0 / 0.0 |
| 66 | crypto_updown_daily | 0 (0) | 0 / 0 / 0 | 0.0 | 0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | - | - | 0.0 / 0.0 |
| 67 | culture_awards | 0 (0) | 0 / 0 / 0 | 0.0 | 0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | - | - | 0.0 / 0.0 |
| 68 | culture_gaming | 0 (0) | 0 / 0 / 0 | 0.0 | 0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | - | - | 0.0 / 0.0 |
| 69 | culture_music | 0 (0) | 0 / 0 / 0 | 0.0 | 0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | - | - | 0.0 / 0.0 |
| 70 | economy_noslug | 10 (0) | 0 / 0 / 0 | 0.0 | 0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | - | - | 0.0 / 0.0 |
| 71 | elections_global | 0 (0) | 0 / 0 / 0 | 0.0 | 0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | - | - | 0.0 / 0.0 |
| 72 | elections_noslug | 633 (0) | 0 / 0 / 0 | 0.0 | 0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | - | - | 0.0 / 0.0 |
| 73 | elections_us_midterms | 0 (0) | 0 / 0 / 0 | 0.0 | 0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | - | - | 0.0 / 0.0 |
| 74 | esports_lol | 19 (3) | 0 / 0 / 0 | 0.0 | 0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | - | - | 0.0 / 0.0 |
| 75 | esports_noslug | 485 (0) | 0 / 0 / 0 | 0.0 | 0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | - | - | 0.0 / 0.0 |
| 76 | esports_other | 1,328 (922) | 33 / 7 / 16 | 48 | 33 | 5.8 | 0.3 | 0.0 | 0.0 | 0.0 | 0.0 | 96% | 100% | 251 / 251 |
| 77 | finance_noslug | 284 (0) | 0 / 0 / 0 | 0.0 | 0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | - | - | 0.0 / 0.0 |
| 78 | geopolitics_noslug | 39 (0) | 0 / 0 / 0 | 0.0 | 0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | - | - | 0.0 / 0.0 |
| 79 | politics_noslug | 73 (0) | 0 / 0 / 0 | 0.0 | 0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | - | - | 0.0 / 0.0 |
| 80 | pop-culture_noslug | 866 (0) | 0 / 0 / 0 | 0.0 | 0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | - | - | 0.0 / 0.0 |
| 81 | science_noslug | 2 (0) | 0 / 0 / 0 | 0.0 | 0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | - | - | 0.0 / 0.0 |
| 82 | sports_cbb_prop | 0 (0) | 0 / 0 / 0 | 0.0 | 0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | - | - | 0.0 / 0.0 |
| 83 | sports_cfb_prop | 416 (47) | 0 / 0 / 0 | 0.0 | 0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | - | - | 0.0 / 0.0 |
| 84 | sports_mlb_moneyline | 0 (0) | 0 / 0 / 0 | 0.0 | 0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | - | - | 0.0 / 0.0 |
| 85 | sports_mlb_prop | 0 (0) | 0 / 0 / 0 | 0.0 | 0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | - | - | 0.0 / 0.0 |
| 86 | sports_mlb_spread | 0 (0) | 0 / 0 / 0 | 0.0 | 0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | - | - | 0.0 / 0.0 |
| 87 | sports_mlb_total | 0 (0) | 0 / 0 / 0 | 0.0 | 0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | - | - | 0.0 / 0.0 |
| 88 | sports_nba_prop | 21,860 (4,012) | 10 / 3 / 4 | 14 | 10 | 0.4 | 0.4 | 0.3 | 0.0 | 3.0 | 3.0 | 0% | 34% | 10 / 39 |
| 89 | sports_nfl_prop | 5,361 (1,234) | 1 / 0 / 0 | 0.9 | 1 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | - | - | 0.0 / 0.0 |
| 90 | sports_nhl_prop | 0 (0) | 0 / 0 / 0 | 0.0 | 0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | - | - | 0.0 / 0.0 |
| 91 | sports_noslug | 78,281 (20) | 0 / 0 / 0 | 0.0 | 0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | - | - | 0.0 / 0.0 |
| 92 | sports_tennis_prop | 327 (0) | 0 / 0 / 0 | 0.0 | 0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | - | - | 0.0 / 0.0 |
| 93 | tech_noslug | 44 (0) | 0 / 0 / 0 | 0.0 | 0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | - | - | 0.0 / 0.0 |
| 94 | uncategorised_noslug | 34 (0) | 0 / 0 / 0 | 0.0 | 0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | - | - | 0.0 / 0.0 |
| 95 | weather_noslug | 1,049 (145) | 0 / 0 / 0 | 0.0 | 0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | - | - | 0.0 / 0.0 |
| 96 | weather_other | 368 (361) | 10 / 3 / 9 | 19 | 10 | 25 | 6.9 | 1.4 | 0.0 | 0.0 | 0.0 | 73% | 95% | 1,035 / 1,035 |
| 97 | world_noslug | 74 (0) | 0 / 0 / 0 | 0.0 | 0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | - | - | 0.0 / 0.0 |

### Table B. What one order per event could take (UPPER BOUND, side chosen with the 10-min reference), USD per week

Delay = seconds after t0, plus the market's taker delay. Early = 20-24 Nov, late = 25-29 Nov (each scaled to a week). Ref60 = exploratory diagnostic with the reference 60 s after t0.

| # | family | 20$ @1 | 20$ @2 | 20$ @5 | 20$ @10 | 20$ @30 | 50$ @1 | 50$ @2 | 50$ @5 | 50$ @10 | 50$ @30 | 50$@5 early | 50$@5 late | top cluster share (late) | ref60 50$@5 early / late | slow? |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | sports_tennis_moneyline | 11,360 | 11,167 | 10,589 | 10,585 | 9,818 | 28,009 | 27,574 | 26,307 | 26,325 | 24,152 | 25,853 | 26,762 | 1% | 5,909 / 6,100 | YES |
| 2 | crypto_updown_5m_btc | 5,983 | 5,805 | 5,328 | 5,528 | 5,490 | 14,785 | 14,380 | 13,242 | 13,697 | 13,651 | 12,316 | 14,168 | 4% | 3,011 / 3,786 | YES |
| 3 | sports_soccer_other_moneyline | 23,436 | 22,143 | 21,888 | 24,013 | 25,261 | 53,745 | 51,032 | 51,715 | 57,532 | 61,230 | 48,457 | 54,973 | 2% | 4,955 / 6,078 | YES |
| 4 | crypto_updown_5m_alt | 12,668 | 12,292 | 11,347 | 11,384 | 11,751 | 30,044 | 29,248 | 27,012 | 27,061 | 27,817 | 26,191 | 27,833 | 1% | 5,136 / 4,184 | YES |
| 5 | esports_cs2 | 10,357 | 9,926 | 9,351 | 9,489 | 9,110 | 24,497 | 23,613 | 22,338 | 22,817 | 21,924 | 22,071 | 22,604 | 2% | 3,404 / 4,248 | YES |
| 6 | sports_nfl_moneyline | 580 | 502 | 447 | 453 | 448 | 1,418 | 1,239 | 1,110 | 1,130 | 1,120 | 390 | 1,831 | 25% | 64 / 188 | YES |
| 7 | sports_cbb_moneyline | 5,502 | 5,243 | 5,003 | 5,025 | 4,963 | 13,301 | 12,725 | 12,241 | 12,256 | 12,203 | 9,209 | 15,273 | 2% | 1,985 / 3,056 | YES |
| 8 | sports_cfb_moneyline | 2,147 | 2,009 | 1,735 | 1,783 | 1,866 | 5,202 | 4,883 | 4,251 | 4,371 | 4,605 | 4,080 | 4,422 | 12% | 537 / 764 | YES |
| 9 | sports_soccer_other_total | 8,035 | 8,162 | 9,286 | 11,333 | 12,538 | 18,182 | 18,560 | 21,659 | 26,832 | 30,146 | 24,094 | 19,225 | 2% | 2,611 / 1,798 | YES |
| 10 | sports_nba_moneyline | 764 | 698 | 625 | 644 | 643 | 1,877 | 1,719 | 1,549 | 1,603 | 1,596 | 1,457 | 1,641 | 7% | 386 / 437 | YES |
| 11 | esports_dota2 | 3,143 | 2,909 | 2,567 | 2,580 | 2,698 | 7,530 | 6,944 | 6,155 | 6,157 | 6,523 | 5,918 | 6,392 | 6% | 1,039 / 721 | YES |
| 12 | sports_nba_spread | 5,300 | 4,902 | 5,085 | 5,825 | 5,625 | 12,569 | 11,725 | 12,435 | 14,236 | 13,794 | 12,430 | 12,440 | 7% | 1,834 / 2,064 | YES |
| 13 | crypto_updown_15m_btc | 2,508 | 2,414 | 2,196 | 2,157 | 1,961 | 6,143 | 5,954 | 5,423 | 5,348 | 4,878 | 3,405 | 7,441 | 8% | 1,350 / 2,076 | YES |
| 14 | sports_nba_total | 3,087 | 2,812 | 3,172 | 3,390 | 3,108 | 7,076 | 6,600 | 7,732 | 8,318 | 7,632 | 9,714 | 5,749 | 6% | 1,291 / 834 | YES |
| 15 | sports_nfl_spread | 2,723 | 2,454 | 2,566 | 2,901 | 3,006 | 6,096 | 5,523 | 6,157 | 7,167 | 7,448 | 7,264 | 5,050 | 6% | 1,144 / 1,004 | YES |
| 16 | sports_soccer_other_spread | 4,450 | 4,113 | 4,510 | 5,604 | 6,202 | 10,187 | 9,378 | 10,697 | 13,537 | 15,130 | 13,256 | 8,139 | 9% | 786 / 573 | YES |
| 17 | sports_cfb_spread | 987 | 940 | 1,129 | 1,372 | 1,499 | 2,312 | 2,203 | 2,672 | 3,383 | 3,707 | 3,068 | 2,275 | 26% | 204 / 307 | no |
| 18 | sports_cbb_spread | 3,331 | 3,279 | 3,177 | 3,387 | 3,299 | 7,522 | 7,540 | 7,474 | 8,061 | 7,909 | 3,404 | 11,544 | 2% | 671 / 1,644 | YES |
| 19 | sports_nfl_total | 733 | 697 | 807 | 940 | 974 | 1,665 | 1,563 | 1,936 | 2,318 | 2,415 | 1,731 | 2,141 | 9% | 191 / 353 | YES |
| 20 | crypto_updown_15m_alt | 4,434 | 4,223 | 4,061 | 3,881 | 3,823 | 9,999 | 9,547 | 9,334 | 8,909 | 8,883 | 9,974 | 8,695 | 5% | 1,499 / 1,504 | YES |
| 21 | sports_nhl_moneyline | 862 | 797 | 688 | 664 | 670 | 1,981 | 1,843 | 1,646 | 1,628 | 1,633 | 1,347 | 1,944 | 18% | 187 / 297 | YES |
| 22 | sports_cbb_total | 2,323 | 2,137 | 2,268 | 2,379 | 2,205 | 4,978 | 4,695 | 5,162 | 5,494 | 5,084 | 1,701 | 8,623 | 2% | 149 / 1,342 | YES |
| 23 | crypto_updown_1h | 3,673 | 3,579 | 3,228 | 3,303 | 3,223 | 8,044 | 8,010 | 7,218 | 7,447 | 7,299 | 4,561 | 9,876 | 4% | 886 / 1,849 | YES |
| 24 | sports_nhl_total | 1,191 | 1,156 | 1,308 | 1,338 | 1,366 | 2,717 | 2,673 | 3,105 | 3,180 | 3,295 | 3,519 | 2,691 | 11% | 431 / 232 | YES |
| 25 | sports_nhl_spread | 968 | 986 | 945 | 1,073 | 1,068 | 2,227 | 2,322 | 2,213 | 2,537 | 2,560 | 2,758 | 1,669 | 6% | 284 / 273 | YES |
| 26 | crypto_hit | 440 | 398 | 342 | 357 | 349 | 980 | 885 | 756 | 806 | 802 | 1,073 | 438 | 10% | 163 / 307 | YES |
| 27 | sports_cfb_total | 217 | 188 | 189 | 315 | 381 | 476 | 427 | 456 | 767 | 945 | 401 | 511 | 10% | 2.5 / 39 | YES |
| 28 | crypto_updown_4h | 1,182 | 1,182 | 1,053 | 1,085 | 1,076 | 2,563 | 2,609 | 2,339 | 2,438 | 2,357 | 2,158 | 2,520 | 12% | 273 / 524 | YES |
| 29 | sports_cricket | 293 | 236 | 184 | 199 | 218 | 694 | 519 | 431 | 485 | 538 | 217 | 645 | 16% | 48 / 72 | YES |
| 30 | sports_soccer_other_prop | 429 | 422 | 583 | 744 | 898 | 888 | 910 | 1,336 | 1,724 | 2,185 | 2,092 | 579 | 15% | 271 / 158 | YES |
| 31 | commodity_updown | 1,658 | 1,824 | 1,858 | 1,888 | 1,791 | 3,321 | 3,705 | 4,001 | 4,111 | 3,949 | 4,993 | 3,009 | 16% | 847 / 628 | YES |
| 32 | elections_other | 121 | 102 | 101 | 91 | 77 | 261 | 231 | 226 | 200 | 176 | 26 | 425 | 32% | 24 / 36 | no |
| 33 | crypto_above | 860 | 765 | 722 | 718 | 654 | 1,408 | 1,286 | 1,158 | 1,164 | 1,142 | 1,124 | 1,192 | 12% | 190 / 305 | YES |
| 34 | esports_valorant | 548 | 526 | 529 | 555 | 538 | 1,162 | 1,138 | 1,179 | 1,246 | 1,217 | 458 | 1,900 | 5% | 26 / 97 | YES |
| 35 | culture_post_counts | 250 | 244 | 230 | 205 | 197 | 567 | 561 | 530 | 476 | 460 | 719 | 341 | 22% | 93 / 159 | YES |
| 36 | crypto_range | 129 | 125 | 97 | 103 | 98 | 306 | 286 | 231 | 249 | 227 | 141 | 321 | 28% | 8.2 / 74 | no |
| 37 | crypto_other | 65 | 71 | 60 | 80 | 111 | 125 | 138 | 116 | 155 | 254 | 157 | 75 | 23% | 47 / 34 | YES |
| 38 | culture_other | 98 | 79 | 65 | 57 | 56 | 204 | 161 | 123 | 112 | 113 | 136 | 111 | 90% | 38 / 5.0 | no |
| 39 | sports_golf_motor | 41 | 43 | 34 | 36 | 42 | 92 | 99 | 76 | 78 | 96 | 63 | 89 | 61% | 4.5 / 0.0 | no |
| 40 | finance_levels | 105 | 97 | 64 | 77 | 76 | 225 | 208 | 135 | 173 | 168 | 192 | 78 | 38% | 1.3 / 0.0 | YES |
| 41 | finance_updown | 29 | 28 | 27 | 28 | 34 | 71 | 68 | 67 | 68 | 82 | 43 | 92 | 51% | 1.1 / 6.8 | no |
| 42 | weather_temp_high | 881 | 750 | 544 | 538 | 491 | 1,360 | 1,172 | 824 | 844 | 779 | 619 | 1,029 | 9% | 149 / 165 | YES |
| 43 | economy_macro | 128 | 100 | 95 | 88 | 65 | 274 | 204 | 201 | 188 | 139 | 259 | 143 | 11% | 44 / 19 | YES |
| 44 | ai | 185 | 142 | 118 | 93 | 92 | 369 | 282 | 230 | 179 | 179 | 291 | 170 | 14% | 84 / 67 | YES |
| 45 | sports_futures | 38 | 36 | 29 | 27 | 15 | 64 | 59 | 54 | 49 | 32 | 48 | 59 | 42% | 2.4 / 11 | no |
| 46 | world | 64 | 60 | 50 | 48 | 44 | 134 | 120 | 102 | 97 | 88 | 27 | 176 | 24% | 8.7 / 19 | no |
| 47 | culture_movies | 32 | 32 | 26 | 28 | 26 | 58 | 66 | 54 | 60 | 59 | 68 | 41 | 57% | 0.0 / 1.5 | no |
| 48 | sports_combat | 4.8 | 3.4 | 4.5 | 6.4 | 5.7 | 12 | 8.5 | 11 | 16 | 14 | 22 | 0.0 | - | 15 / 0.0 | no |
| 49 | finance_other | 24 | 24 | 14 | 19 | 20 | 54 | 51 | 29 | 41 | 47 | 44 | 13 | 81% | 2.5 / 0.4 | no |
| 50 | tech | 20 | 20 | 13 | 15 | 13 | 36 | 36 | 25 | 29 | 25 | 43 | 6.9 | 87% | 17 / 0.0 | no |
| 51 | politics | 26 | 28 | 21 | 19 | 16 | 57 | 56 | 41 | 39 | 33 | 35 | 47 | 84% | 8.9 / 45 | no |
| 52 | other | 15 | 14 | 8.3 | 10 | 9.9 | 25 | 22 | 16 | 19 | 19 | 22 | 9.1 | 100% | 0.0 / 0.0 | no |
| 53 | geopolitics | 37 | 34 | 23 | 18 | 12 | 61 | 58 | 35 | 31 | 12 | 18 | 52 | 31% | 5.5 / 26 | no |
| 54 | weather_temp_low | 66 | 58 | 70 | 72 | 73 | 79 | 67 | 87 | 93 | 95 | 41 | 133 | 18% | 6.0 / 21 | YES |
| 55 | mentions | 3.1 | 2.3 | 1.6 | 1.6 | 1.3 | 6.2 | 5.5 | 3.9 | 3.9 | 2.4 | 4.1 | 3.8 | 100% | 0.0 / 4.9 | no |
| 56 | sports_tennis_spread | 4.3 | 2.8 | 4.8 | 5.0 | 2.8 | 4.3 | 2.8 | 4.8 | 5.1 | 2.9 | 4.3 | 5.4 | 100% | 7.4 / 0.0 | no |
| 57 | business | 3.9 | 1.9 | 1.0 | 0.9 | 1.3 | 5.3 | 3.4 | 2.5 | 0.9 | 2.2 | 5.0 | 0.0 | - | 0.0 / 0.0 | no |
| 58 | earnings | 24 | 24 | 4.2 | 4.2 | 4.2 | 51 | 53 | 4.2 | 4.2 | 4.2 | 8.3 | 0.0 | - | 0.0 / 0.0 | no |
| 59 | economy_fed | 6.9 | 5.9 | 0.5 | 0.5 | 0.0 | 10 | 8.4 | 0.5 | 0.5 | 0.0 | 1.0 | 0.0 | - | 1.0 / 0.0 | no |
| 60 | sports_tennis_total | 0.5 | 0.5 | 0.5 | 0.5 | 0.0 | 0.5 | 0.5 | 0.5 | 0.5 | 0.0 | 1.0 | 0.0 | - | 2.0 / 0.0 | no |
| 61 | science | 4.8 | 0.4 | 0.4 | 0.4 | 0.0 | 5.6 | 0.4 | 0.4 | 0.4 | 0.0 | 0.0 | 0.7 | 100% | 0.0 / 0.0 | no |
| 62 | ai_noslug | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | - | 0.0 / 0.0 | no |
| 63 | business_noslug | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | - | 0.0 / 0.0 | no |
| 64 | crypto_launch | 1.9 | 1.0 | 0.0 | 0.0 | 0.0 | 1.9 | 1.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | - | 0.0 / 0.0 | no |
| 65 | crypto_noslug | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | - | 0.0 / 0.0 | no |
| 66 | crypto_updown_daily | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | - | 0.0 / 0.0 | no |
| 67 | culture_awards | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | - | 0.0 / 0.0 | no |
| 68 | culture_gaming | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | - | 0.0 / 0.0 | no |
| 69 | culture_music | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | - | 0.0 / 0.0 | no |
| 70 | economy_noslug | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | - | 0.0 / 0.0 | no |
| 71 | elections_global | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | - | 0.0 / 0.0 | no |
| 72 | elections_noslug | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | - | 0.0 / 0.0 | no |
| 73 | elections_us_midterms | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | - | 0.0 / 0.0 | no |
| 74 | esports_lol | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | - | 0.0 / 0.0 | no |
| 75 | esports_noslug | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | - | 0.0 / 0.0 | no |
| 76 | esports_other | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | - | 0.0 / 0.0 | no |
| 77 | finance_noslug | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | - | 0.0 / 0.0 | no |
| 78 | geopolitics_noslug | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | - | 0.0 / 0.0 | no |
| 79 | politics_noslug | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | - | 0.0 / 0.0 | no |
| 80 | pop-culture_noslug | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | - | 0.0 / 0.0 | no |
| 81 | science_noslug | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | - | 0.0 / 0.0 | no |
| 82 | sports_cbb_prop | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | - | 0.0 / 0.0 | no |
| 83 | sports_cfb_prop | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | - | 0.0 / 0.0 | no |
| 84 | sports_mlb_moneyline | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | - | 0.0 / 0.0 | no |
| 85 | sports_mlb_prop | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | - | 0.0 / 0.0 | no |
| 86 | sports_mlb_spread | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | - | 0.0 / 0.0 | no |
| 87 | sports_mlb_total | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | - | 0.0 / 0.0 | no |
| 88 | sports_nba_prop | 0.4 | 0.2 | 0.0 | 0.3 | 0.3 | 0.4 | 0.3 | 0.0 | 0.7 | 0.7 | 0.0 | 0.0 | - | 0.0 / 0.0 | no |
| 89 | sports_nfl_prop | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | - | 0.0 / 0.0 | no |
| 90 | sports_nhl_prop | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | - | 0.0 / 0.0 | no |
| 91 | sports_noslug | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | - | 0.0 / 0.0 | no |
| 92 | sports_tennis_prop | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | - | 0.0 / 0.0 | no |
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
| 3 | sports_soccer_other_moneyline | 584 / 533 | -712 [-1,701, 354] | -676 [-1,660, 357] | -937 [-1,936, 75] | -1,096 [-1,978, -151] | -874 [-1,859, 116] | -212 [-701, 306] | -1,790 | 239 | no |
| 4 | crypto_updown_5m_alt | 143 / 496 | -1,927 [-3,407, -480] | -2,044 [-3,584, -486] | -1,343 [-2,905, 108] | -1,708 [-3,359, -83] | -3,435 [-5,335, -1,499] | -645 [-1,378, 52] | -1,124 | 183 | no |
| 5 | esports_cs2 | 320 / 496 | -1,011 [-2,064, 61] | -1,241 [-2,277, -96] | -990 [-1,978, 46] | -1,336 [-2,281, -367] | -1,090 [-1,930, -205] | -384 [-780, 12] | -228 | 214 | no |
| 6 | sports_nfl_moneyline | 42 / 65 | 332 [-279, 1,309] | 368 [-279, 1,352] | 474 [-283, 1,583] | 581 [-88, 1,664] | 598 [-55, 1,786] | 190 [-115, 655] | -106 | 23 | no |
| 7 | sports_cbb_moneyline | 42 / 52 | -119 [-333, 88] | -157 [-402, 65] | -144 [-392, 104] | -238 [-527, 20] | -67 [-371, 216] | -75 [-183, 24] | -16 | 23 | no |
| 8 | sports_cfb_moneyline | 65 / 63 | -58 [-384, 277] | -34 [-333, 318] | 89 [-219, 439] | 308 [-73, 755] | 203 [-215, 713] | 49 [-78, 189] | -97 | 26 | no |
| 9 | sports_soccer_other_total | 247 / 321 | -1,430 [-2,049, -872] | -1,435 [-2,027, -864] | -1,843 [-2,502, -1,191] | -1,522 [-2,164, -879] | -1,669 [-2,283, -1,031] | -748 [-1,019, -479] | -1,608 | 78 | no |
| 10 | sports_nba_moneyline | 96 / 72 | -161 [-582, 251] | -226 [-694, 217] | -198 [-635, 239] | -282 [-678, 131] | 118 [-335, 600] | -63 [-242, 126] | -51 | 35 | no |
| 11 | esports_dota2 | 177 / 183 | 532 [-138, 1,315] | 1,265 [255, 2,536] | 1,272 [243, 2,460] | 1,242 [338, 2,277] | 1,720 [604, 3,087] | 564 [100, 1,114] | 27 | 97 | YES |
| 12 | sports_nba_spread | 48 / 24 | -50 [-216, 126] | -25 [-219, 160] | -175 [-371, -8.6] | -132 [-310, 13] | -131 [-349, 50] | -70 [-147, 0.6] | -211 | 9 | no |
| 13 | crypto_updown_15m_btc | 82 / 147 | -222 [-1,745, 1,498] | -63 [-1,515, 1,670] | -595 [-1,752, 578] | -465 [-1,877, 1,150] | -998 [-1,967, -24] | -137 [-657, 503] | 686 | 67 | no |
| 14 | sports_nba_total | 38 / 17 | -137 [-433, 80] | -79 [-417, 243] | -83 [-179, -5.8] | 9.9 [-191, 263] | 35 [-154, 302] | -35 [-75, 1.7] | -211 | 6 | no |
| 15 | sports_nfl_spread | 23 / 9 | -41 [-123, 25] | -54 [-132, 11] | -18 [-70, 27] | 1.7 [-33, 38] | -73 [-144, -8.2] | -19 [-64, 10] | -134 | 3 | no |
| 16 | sports_soccer_other_spread | 34 / 18 | 58 [-6.2, 159] | 154 [-32, 416] | 25 [-56, 139] | 26 [-48, 141] | -13 [-35, 1.4] | 13 [-22, 58] | -30 | 8 | no |
| 17 | sports_cfb_spread | 18 / 6 | -98 [-226, -19] | -130 [-245, -49] | -141 [-243, -49] | -137 [-231, -47] | -122 [-219, -45] | -56 [-100, -20] | -71 | 6 | no |
| 18 | sports_cbb_spread | 3 / 2 | 0.0 [0.0, 0.0] | 0.0 [0.0, 0.0] | 0.0 [0.0, 0.0] | 0.0 [0.0, 0.0] | 0.0 [0.0, 0.0] | 0.0 [0.0, 0.0] | -12 | 0 | no |
| 19 | sports_nfl_total | 14 / 7 | 13 [-2.2, 29] | 0.9 [-3.2, 5.9] | 17 [-15, 68] | 12 [-16, 52] | 11 [-3.2, 38] | 7.9 [-5.9, 31] | -28 | 4 | no |
| 20 | crypto_updown_15m_alt | 43 / 58 | 33 [-339, 400] | 49 [-376, 454] | 8.0 [-424, 426] | -26 [-480, 415] | -45 [-524, 436] | -21 [-212, 165] | -296 | 27 | no |
| 21 | sports_nhl_moneyline | 102 / 65 | 289 [-4.8, 613] | 209 [-74, 526] | 190 [-90, 506] | 220 [-31, 530] | 154 [-75, 441] | 68 [-52, 212] | -6.4 | 36 | no |
| 22 | sports_cbb_total | 2 / 7 | -92 [-168, -28] | -90 [-167, -27] | -97 [-166, -30] | -82 [-155, -28] | -105 [-203, -16] | -50 [-94, -14] | -50 | 6 | no |
| 23 | crypto_updown_1h | 38 / 83 | -556 [-1,030, -92] | -643 [-1,194, -147] | -808 [-1,365, -276] | -699 [-1,291, -164] | -629 [-1,143, -116] | -330 [-553, -110] | -244 | 53 | no |
| 24 | sports_nhl_total | 6 / 8 | -39 [-186, 82] | -40 [-181, 76] | -25 [-165, 127] | -22 [-165, 136] | -18 [-153, 132] | -9.7 [-73, 51] | 16 | 3 | no |
| 25 | sports_nhl_spread | 17 / 11 | -39 [-148, 56] | -10.0 [-88, 66] | -3.2 [-77, 71] | -58 [-153, 1.1] | -53 [-143, -1.6] | -0.9 [-30, 28] | -3.7 | 4 | no |
| 26 | crypto_hit | 25 / 23 | -87 [-169, -22] | -82 [-158, -17] | -90 [-166, -28] | -83 [-156, -24] | -41 [-85, -8.0] | -36 [-67, -8.0] | 5.9 | 14 | no |
| 27 | sports_cfb_total | 4 / 2 | 0 | 0 | 0 | 0 | 0 | 0 | 7.1 | 0 | no |
| 28 | crypto_updown_4h | 2 / 15 | -25 [-130, 77] | 13 [-80, 108] | 17 [-34, 66] | -19 [-79, 37] | -34 [-118, 57] | 7.8 [-14, 27] | -1.6 | 9 | no |
| 29 | sports_cricket | 24 / 19 | 48 [-77, 232] | 43 [-89, 229] | 70 [-81, 294] | 50 [-96, 269] | 77 [-64, 277] | 27 [-32, 122] | -120 | 6 | no |
| 30 | sports_soccer_other_prop | 31 / 24 | -33 [-85, 0.0] | -29 [-74, 0.0] | -15 [-32, 0.0] | -14 [-29, 0.0] | -38 [-78, -8.7] | -5.7 [-13, 0.0] | -91 | 2 | no |
| 31 | commodity_updown | 7 / 3 | 115 [-166, 396] | 115 [-166, 396] | -83 [-166, 0.0] | -83 [-165, 0.0] | -77 [-154, 0.0] | -33 [-66, 0.0] | -24 | 1 | no |
| 32 | elections_other | 81 / 114 | -252 [-353, -169] | -226 [-325, -132] | -256 [-356, -169] | -245 [-340, -161] | -247 [-346, -160] | -114 [-156, -76] | -175 | 67 | no |
| 33 | crypto_above | 13 / 19 | -52 [-85, -22] | -45 [-80, -14] | -38 [-90, -4.7] | -42 [-96, -4.8] | -16 [-104, 98] | -17 [-39, -1.1] | -30 | 8 | no |
| 34 | esports_valorant | 14 / 25 | -96 [-255, 15] | -88 [-259, 32] | -45 [-227, 120] | -58 [-263, 128] | -118 [-319, 78] | -21 [-96, 46] | -66 | 13 | no |
| 35 | culture_post_counts | 48 / 50 | -142 [-280, -6.2] | -104 [-225, 25] | -19 [-159, 137] | -16 [-134, 115] | 21 [-77, 137] | -17 [-81, 54] | 65 | 23 | no |
| 36 | crypto_range | 2 / 3 | -2.5 [-5.0, 0.0] | 12 [-4.8, 29] | -2.2 [-4.3, 0.0] | -1.3 [-2.7, 0.0] | -0.3 [-0.7, 0.0] | -0.8 [-1.7, 0.0] | 0.0 | 1 | no |
| 37 | crypto_other | 8 / 2 | -0.0 [-0.1, 0.0] | 0.0 [0.0, 0.0] | 0.0 [0.0, 0.0] | 0.0 [0.0, 0.0] | -6.5 [-13, 0.0] | 0.0 [0.0, 0.0] | -3.9 | 0 | no |
| 38 | culture_other | 158 / 95 | -155 [-280, -53] | -190 [-321, -86] | -174 [-302, -66] | -161 [-245, -94] | -246 [-444, -115] | -58 [-117, 2.8] | -211 | 50 | no |
| 39 | sports_golf_motor | 2 / 1 | 12 [12, 12] | 12 [12, 12] | 12 [12, 12] | 13 [13, 13] | 13 [13, 13] | 5.1 [5.1, 5.1] | -9.9 | 1 | no |
| 40 | finance_levels | 5 / 5 | -1.7 [-5.1, 0.0] | -1.7 [-5.1, 0.0] | -0.9 [-2.7, 0.0] | -1.5 [-3.2, 0.0] | -1.3 [-2.7, 0.0] | -0.7 [-2.1, 0.0] | -10 | 1 | no |
| 41 | finance_updown | 1 / 3 | 2.7 [0.0, 8.0] | 2.7 [0.0, 8.0] | 0.7 [-5.9, 8.0] | 4.1 [-5.9, 18] | 5.2 [-5.9, 22] | 0.5 [-5.9, 7.3] | -1.9 | 2 | no |
| 42 | weather_temp_high | 691 / 1018 | -1,054 [-1,235, -872] | -1,041 [-1,231, -855] | -1,149 [-1,350, -953] | -1,207 [-1,383, -1,018] | -1,317 [-1,493, -1,139] | -647 [-782, -505] | -820 | 537 | no |
| 43 | economy_macro | 87 / 67 | -34 [-174, 92] | -133 [-263, -36] | -90 [-160, -21] | -112 [-175, -60] | -146 [-265, -64] | -45 [-88, -6.5] | -49 | 34 | no |
| 44 | ai | 192 / 389 | -667 [-842, -501] | -688 [-868, -521] | -653 [-827, -488] | -678 [-859, -505] | -655 [-823, -491] | -270 [-345, -197] | -430 | 262 | no |
| 45 | sports_futures | 75 / 59 | -177 [-304, -85] | -194 [-331, -95] | -192 [-324, -99] | -198 [-331, -106] | -210 [-339, -116] | -83 [-134, -40] | -221 | 33 | no |
| 46 | world | 56 / 91 | -178 [-261, -101] | -179 [-263, -104] | -186 [-288, -94] | -193 [-286, -117] | -197 [-296, -121] | -75 [-119, -25] | -106 | 55 | no |
| 47 | culture_movies | 49 / 44 | -11 [-47, 41] | -4.9 [-57, 74] | -4.6 [-47, 58] | 2.4 [-50, 87] | 1.1 [-53, 82] | -1.8 [-26, 34] | -88 | 21 | no |
| 48 | sports_combat | 8 / 0 | 0 | 0 | 0 | 0 | 0 | 0 | -80 | 0 | no |
| 49 | finance_other | 15 / 4 | -37 [-102, -0.8] | -37 [-102, -0.8] | -42 [-102, -8.6] | -18 [-32, -8.6] | -45 [-103, -8.6] | -21 [-41, -8.6] | -8.5 | 3 | no |
| 50 | tech | 74 / 42 | -76 [-120, -38] | -80 [-129, -43] | -80 [-123, -44] | -75 [-119, -40] | -79 [-123, -42] | -32 [-51, -17] | -159 | 25 | no |
| 51 | politics | 53 / 39 | -56 [-96, -19] | -54 [-94, -16] | -56 [-106, -18] | -44 [-77, -16] | -43 [-71, -20] | -23 [-43, -7.1] | -121 | 24 | no |
| 52 | other | 13 / 15 | -35 [-67, 2.1] | -37 [-60, -16] | -30 [-67, 11] | -41 [-68, -15] | -43 [-71, -13] | -11 [-28, 7.6] | -71 | 15 | no |
| 53 | geopolitics | 94 / 181 | -314 [-429, -211] | -304 [-425, -194] | -350 [-490, -231] | -308 [-428, -204] | -333 [-449, -228] | -168 [-244, -106] | -306 | 102 | no |
| 54 | weather_temp_low | 21 / 62 | -113 [-193, -55] | -115 [-202, -56] | -109 [-190, -52] | -99 [-178, -36] | -110 [-200, -47] | -63 [-99, -33] | -13 | 37 | no |
| 55 | mentions | 10 / 29 | -68 [-123, -21] | -69 [-121, -25] | -71 [-124, -28] | -68 [-119, -24] | -71 [-123, -30] | -32 [-61, -11] | -5.8 | 16 | no |
| 56 | sports_tennis_spread | 3 / 0 | 0 | 0 | 0 | 0 | 0 | 0 | -6.0 | 0 | no |
| 57 | business | 5 / 9 | -7.1 [-20, 5.6] | -6.9 [-20, 8.8] | -6.9 [-20, 5.9] | -6.9 [-20, 5.9] | -7.2 [-20, 5.3] | -2.8 [-7.9, 2.4] | -42 | 3 | no |
| 58 | earnings | 1 / 0 | 0 | 0 | 0 | 0 | 0 | 0 | -4.1 | 0 | no |
| 59 | economy_fed | 3 / 3 | 0.9 [0.0, 2.6] | 0.9 [0.0, 2.6] | 0.9 [0.0, 2.6] | 0.9 [0.0, 2.6] | 0.9 [0.0, 2.6] | 0.3 [0.0, 1.0] | -4.6 | 1 | no |
| 60 | sports_tennis_total | 1 / 0 | 0 | 0 | 0 | 0 | 0 | 0 | -3.0 | 0 | no |
| 61 | science | 5 / 9 | -16 [-47, 7.8] | -17 [-49, 5.2] | -19 [-45, 2.1] | -16 [-43, 3.6] | -11 [-36, 3.3] | -8.7 [-20, -0.2] | -25 | 5 | no |
| 62 | ai_noslug | 0 / 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0.0 | 0 | no |
| 63 | business_noslug | 0 / 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0.0 | 0 | no |
| 64 | crypto_launch | 11 / 11 | -35 [-59, -14] | -34 [-59, -14] | -35 [-60, -15] | -32 [-59, -12] | -33 [-55, -15] | -16 [-26, -7.3] | -9.6 | 9 | no |
| 65 | crypto_noslug | 0 / 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0.0 | 0 | no |
| 66 | crypto_updown_daily | 0 / 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0.0 | 0 | no |
| 67 | culture_awards | 0 / 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0.0 | 0 | no |
| 68 | culture_gaming | 0 / 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0.0 | 0 | no |
| 69 | culture_music | 0 / 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0.0 | 0 | no |
| 70 | economy_noslug | 0 / 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0.0 | 0 | no |
| 71 | elections_global | 0 / 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0.0 | 0 | no |
| 72 | elections_noslug | 0 / 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0.0 | 0 | no |
| 73 | elections_us_midterms | 0 / 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0.0 | 0 | no |
| 74 | esports_lol | 0 / 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0.0 | 0 | no |
| 75 | esports_noslug | 0 / 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0.0 | 0 | no |
| 76 | esports_other | 11 / 4 | -7.2 [-22, 0.0] | -7.2 [-22, 0.0] | -7.2 [-22, 0.0] | -7.2 [-22, 0.0] | 0.0 [0.0, 0.0] | -3.6 [-11, 0.0] | -11 | 1 | no |
| 77 | finance_noslug | 0 / 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0.0 | 0 | no |
| 78 | geopolitics_noslug | 0 / 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0.0 | 0 | no |
| 79 | politics_noslug | 0 / 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0.0 | 0 | no |
| 80 | pop-culture_noslug | 0 / 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0.0 | 0 | no |
| 81 | science_noslug | 0 / 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0.0 | 0 | no |
| 82 | sports_cbb_prop | 0 / 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0.0 | 0 | no |
| 83 | sports_cfb_prop | 0 / 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0.0 | 0 | no |
| 84 | sports_mlb_moneyline | 0 / 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0.0 | 0 | no |
| 85 | sports_mlb_prop | 0 / 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0.0 | 0 | no |
| 86 | sports_mlb_spread | 0 / 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0.0 | 0 | no |
| 87 | sports_mlb_total | 0 / 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0.0 | 0 | no |
| 88 | sports_nba_prop | 0 / 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0.0 | 0 | no |
| 89 | sports_nfl_prop | 0 / 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0.0 | 0 | no |
| 90 | sports_nhl_prop | 0 / 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0.0 | 0 | no |
| 91 | sports_noslug | 0 / 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0.0 | 0 | no |
| 92 | sports_tennis_prop | 0 / 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0.0 | 0 | no |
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
