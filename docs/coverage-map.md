# Coverage map: where stale orders were looked for on Polymarket, and where not

Written 2026-11-30 by the critic who closes the two exchange-wide sweeps. English, for a reader who has not seen the
studies. Every number below was read from the study files themselves (dates in "Sources"); summary files such as
HANDOFF.md were not used as evidence. Scratch code and the merged numbers: `docs/coverage_map_work/`
(`build.py`, `gen_table.py`, `stale_fix.py`, `other_check.py`, `out.json`; run with `python3 -I <script> <repo>`).

## The answer in five lines

1. The lab has now looked at the whole exchange, not 26 events: the book sweep replayed every market of the exchange
   for 240 hours (20-29 Nov: 423,318 markets recorded, 155,746 traded, 97,731 repricing events), the tape sweep read
   4,714 large markets over 90 days (979 events, 6,974 under the audit's wider definition), and 27 earlier study
   folders (about a dozen of them source-to-market) measured specific sources and other mechanisms.
2. Families holding 84.5% of the 90-day dollar volume (93.8% of markets) now have a measured "no" for the time-gap
   mechanism; 8.8% of the volume (League of Legends, MLB, NFL and NBA player props) was not measured at all, mostly
   because those seasons were off during the book window; 2.2% is barely measured.
3. Stale orders do stand 5 s and longer, worth millions of dollars a week, but only in live markets (in-play tennis,
   soccer, US college and pro sports, CS2, Dota 2, 5- and 15-minute crypto) and there they are hindsight about the next
   goal, point or price tick, not orders somebody forgot. No rule that sees only the past takes them at a profit.
4. Where information arrives once (macro numbers, weather reports, filings, AI leaderboards, politics, elections) the
   stale orders are gone in 1-2 s, taken by a few fast wallets.
5. One weak lead survives the audits: NHL match winner, following the visible repricing after a goal (momentum, not
   stale orders). It deserves a zero-money paper test, nothing more. Dota 2 is not confirmed; everything else is no.

## 1. Coverage of the whole exchange

### 1.1 The denominators

- **481,931 markets** listed by the calibration study (gamma listing of markets closed Aug 25 - Dec 4 with volume of at
  least 500 USD, written 2026-11-27; `studies/gaps/calibration_map/out/universe.json`). Its 17 coarse families
  (after dropping 70,563 5-minute up/down markets and 19,676 with an anchor outside the window) are: sports-line
  99,015; sports-other 88,940; sports-ml 53,080; weather-temp 41,462; updown-15m 36,664; esports 20,840; crypto-level
  12,637; finance 10,078; politics 9,838; other 5,914; crypto-hit 3,550; counters 2,476; mentions 2,080; updown-4h
  1,928; economics 1,428; weather-other 1,110; updown-1h 652.
- **443,580 markets closed 2026-09-01..11-29, 13.11 billion USD of gamma volume** (same listing, the tape study's
  universe, `studies/gaps/exchange_sweep_tapes/out/universe.json`). This is the denominator used below, because it
  carries volume and the finer families both sweeps use. Gamma volume of up/down crypto markets is in shares, so the
  dollar share of those families is approximate; gamma counts both sides of a trade (the book audit found recorded
  notional = 0.52 x gamma volume, flat across families).
- The table regroups the tape study's 82 families and the book study's 97 families into 50 groups that both can be
  mapped to (mapping in `build.py`). One correction made here: the tape study's merge rule put the 167 NFL moneyline
  markets (490 M USD, 3.7% of all volume) into its "other" bucket; the map moves them to "NFL winner".

### 1.2 What each method saw

| method | markets | dollar volume | time | what it can see |
|---|---|---|---|---|
| Book sweep (`exchange_sweep_books`) | every market that traded 20-29 Nov: 155,746 traded of 423,318 recorded; of the 443,580 markets of the 90-day universe, 40,607 (9.2%) closed inside the window | 802 M USD of recorded prints in 10 days, about 1.54 B in gamma terms (802 / 0.52), i.e. about 11.8% of the 90-day volume; markets closing in the window: 0.98 B (7.5%) | 10 of 90 days | resting orders at the old price, whether taken or not; every family |
| Tape sweep (`exchange_sweep_tapes`) | 4,714 markets (1.06%), the largest with a cached tape; 1,252 closed in the early half | 1.73 B USD (13.2%) | 90 days, but each tape is its newest 4,000 rows | only liquidity somebody took; a measured "no" for about 10 families only (audit) |
| Union of the two (closed in the book window, or in the tape sample) | 43,474 (9.8%) | 2.45 B (18.7%) | | |
| Earlier source-to-market studies (27 folders in `studies/gaps/`, plus `live_goals`, `speed_infra`, `wallets`) | specific families | macro, soccer and NFL, tennis, weather, BTC up/down, news, earnings, mentions, counters | mostly Aug-Nov | a named source against the price |

So, by markets and by dollars, the time-gap mechanism has been tested on about 10-19% of the 90-day exchange in the
literal sense (markets or dollars that were inside a sample), and on families that hold 84.5% of the volume in the
sense that each such family has a measured verdict from at least one method. The book sweep is the reason for the
second figure: it covers every family, but only ten days.

### 1.3 Family by family

Columns: 90-day markets and gamma volume; the book sweep (markets traded in 20-29 Nov, repricing events a week, its
no-future two-print rule at 50 USD and 5 s, USD a week, both halves); the tape sweep (markets analysed with how many in
the early half, confirmed protocol events); earlier studies by mechanism (time gap from a known source, resting orders,
model or calibration, structural arbitrage, copying) with their audit verdicts; and the status for the time-gap
mechanism. Sorted by 90-day volume.

| group | markets 90 d | volume 90 d, M USD (share) | books 20-29 Nov: markets traded / repricings a week / real-time rule 50 USD at 5 s, USD a week | tapes Sep-Nov: markets analysed (early half) / confirmed events | earlier studies (mechanism: result, audit) | time-gap status |
|---|---|---|---|---|---|---|
| soccer match result | 23,768 | 1,442 (11.0%) | 10,188 / 16,599 / -1,364 | 303 (122) / 244 | source: sports_score_lag (stale window about 1 s; WEAKENED), live_goals and speed_infra (free score feeds 5-69 s behind the price); cross-venue: cross_venue_signal vs Betfair (no gap; WEAKENED); model: calibration_map (no edge); resting: maker_edge_map (no family pays); copy: copy_trading (loses; WEAKENED) | measured, no: books + tapes + source study |
| tennis match winner | 20,986 | 1,274 (9.7%) | 2,394 / 4,347 / +216 | 150 (89) / 1 | source: tennis_walkover (2-s race; HOLDS); model: tennis_walkover_prediction (no edge; HOLDS), calibration_map | measured, no: books (largest stale stock, hindsight); tapes barely (1 event) |
| BTC 5m up/down | 23,481 | 1,101 (8.4%) | 2,888 / 677 / -221 | 150 (61) / 9 | source: whiskas notes and btc5m_lockin (book absorbs Binance in 0.5-2 s; INCONCLUSIVE, WEAKENED), btc5m_tails and btc5m_tail_sniper (no edge; HOLDS); resting: maker_edge_map (makers picked off), pair_accumulation (no edge; HOLDS); copy: wallets/crypto | measured, no: books + tapes + source studies |
| elections | 7,692 | 925 (7.1%) | 3,953 / 420 / -216 | 150 (11) / 37 | source: news_latency (positive number BROKEN by look-ahead; nothing to test); books extension, election night 2-6 Nov (-1,028 USD a week); copy: wallets/politics | measured, no: books (+ election night) + tapes |
| esports CS2 | 11,808 | 828 (6.3%) | 1,651 / 4,071 / -609 | 77 (1) / 2 | copy/in-play: wallets/esports (descriptive, no verdict file, no audit) | measured, no: books only (tapes 77 markets, 1 early) |
| esports LoL | 3,027 | 820 (6.3%) | 3 / 0 / +0 | 10 (0) / 0 | books extension 2-6 Nov: LoL two-print rule +207 USD a week, interval [-15, 482], 53 triggers | NOT measured (off-season in 20-29 Nov: 3 markets traded) |
| soccer totals | 60,606 | 721 (5.5%) | 18,834 / 9,699 / -1,726 | 83 (2) / 13 | none specific (sports_score_lag covers match results) | measured, no: books (rule negative, interval below zero in both halves); tapes thin |
| NBA winner | 336 | 516 (3.9%) | 161 / 289 / -125 | 22 (0) / 1 | none | measured, no: books only |
| esports Dota 2 | 3,192 | 513 (3.9%) | 376 / 917 / +649 | 11 (1) / 0 | copy/in-play: wallets/esports (OpenDota kill alignment, descriptive) | books: formal pass in late half only, early ~0, extension -446 USD a week: not confirmed (author and audit) |
| NFL winner | 167 | 490 (3.7%) | 59 / 209 / +184 | 0 (0) / 0 | source: sports_score_lag (NFL games; WEAKENED) | measured, no: books (rule +184 USD a week, interval covers zero, top 2 games 39%) + source study; tapes filed NFL moneylines under 'other' |
| economics (macro, Fed) | 1,409 | 382 (2.9%) | 1,047 / 489 / -71 | 150 (87) / 30 | source: econ_release_lag (absorbed in about 5 s; WEAKENED), econ_release_sniper (money only if matched about 1 s after the release; paper test first; WEAKENED), macro_nonus_race (goes in the first block; nothing live), sched_numbers_census (WEAKENED mildly); live: Canadian GDP 30 Nov (under 1 s) | measured, no for a few-seconds program: all methods agree |
| NBA spread/total | 14,850 | 361 (2.8%) | 6,584 / 5,769 / -340 | 84 (0) / 5 | none | measured, no: books only |
| MLB (all) | 5,826 | 318 (2.4%) | 0 / 0 / +0 | 4 (4) / 0 | calibration_map (sports-ml/-line cells) | NOT measured for time gap (off-season in 20-29 Nov; tapes 4 markets) |
| BTC 15m up/down | 8,373 | 279 (2.1%) | 962 / 392 / +46 | 150 (0) / 7 | resting: maker_edge_map; source: crypto_lowfee (2-s lag; HOLDS) for thin series | measured, no: books + tapes |
| college football winner | 1,355 | 255 (1.9%) | 235 / 888 / -4 | 19 (1) / 3 | none | measured, no: books only |
| NFL spread | 4,863 | 249 (1.9%) | 1,846 / 1,585 / -76 | 38 (13) / 6 | source: sports_score_lag (NFL games) | measured, no: books + source study |
| geopolitics/world | 1,425 | 238 (1.8%) | 2,589 / 891 / -474 | 150 (40) / 14 | source: news_latency (nothing to test); structural: negrisk_parity (no parity gaps; WEAKENED mildly) | measured, no: books + tapes + source study |
| sports futures (all leagues) | 1,287 | 201 (1.5%) | 4,825 / 342 / -207 | 110 (102) / 3 | model: calibration_map | measured, no: books (rule -207 USD a week; late half -192, interval below zero) |
| soccer props | 40,311 | 184 (1.4%) | 15,758 / 2,995 / -53 | 49 (0) / 3 | none | measured, no: books (few repricings: 2,995 a week over 81,035 markets) |
| crypto hit-price | 3,466 | 180 (1.4%) | 1,133 / 610 / -42 | 150 (1) / 14 | model: crypto_levels_vs_options (INCONCLUSIVE, leaning no; WEAKENED); resolution_bonds (crypto price markets: post-hoc candidate; WEAKENED) | measured, no: books + tapes |
| weather temperature | 40,390 | 180 (1.4%) | 8,757 / 6,291 / -1,046 | 150 (87) / 35 | source: weather_observation_gap (no edge; HOLDS), weather_metar_lag (protocol only, never run); model: weather_forecast_gap (no edge; HOLDS); resting/rewards: weather_rewards_quoting (no edge for 200 EUR; HOLDS) | measured, no: all methods (98% of stale gone in 1 s) |
| crypto above/range | 5,715 | 173 (1.3%) | 7,525 / 941 / -35 | 150 (0) / 4 | model: crypto_levels_vs_options (as above) | measured, no: books + tapes |
| soccer spreads | 16,983 | 169 (1.3%) | 5,092 / 5,118 / -2 | 37 (3) / 7 | none | measured, no: books only |
| college football lines | 13,251 | 164 (1.3%) | 3,467 / 1,070 / -102 | 33 (2) / 1 | none | measured, no: books only |
| counters (tweets, views, box office) | 3,487 | 123 (0.9%) | 417 / 321 / -23 | 150 (62) / 21 | model: counter_markets (INCONCLUSIVE; HOLDS); resting: maker_edge_map (one weak cell: post-count bids at 0.95+); source: sched_numbers_census (box office) | measured, no: books + tapes |
| NFL total | 3,298 | 116 (0.9%) | 844 / 544 / -5 | 12 (1) / 1 | source: sports_score_lag (NFL games) | measured, no: books |
| crypto 1h/4h/daily up/down | 8,802 | 95 (0.7%) | 2,103 / 1,896 / -518 | 340 (2) / 11 | resting: maker_edge_map (picked off) | measured, no: books + tapes |
| alt 5m up/down | 41,037 | 91 (0.7%) | 17,716 / 2,197 / -1,234 | 300 (1) / 12 | source: crypto_lowfee (thin series lag Binance no more than BTC 5m; HOLDS); resting: maker_edge_map, pair_accumulation | measured, no: books + tapes |
| NHL winner | 1,344 | 91 (0.7%) | 102 / 422 / +92 | 8 (0) / 4 | source: speed_infra (ESPN shows goals 52 s after the price, 8 goals) | LEAD: books audit event-follower (momentum after goals), unconfirmed |
| golf/F1/other sports | 4,878 | 80 (0.6%) | 227 / 26 / +1 | 10 (1) / 0 | none | barely measured (books 26 repricings a week) |
| MMA/boxing | 1,188 | 77 (0.6%) | 160 / 15 / -40 | 9 (2) / 1 | none | barely measured (books 15 repricings a week, tapes 9 markets) |
| esports Valorant/other | 2,163 | 63 (0.5%) | 1,573 / 756 / -65 | 11 (2) / 1 | none | measured thinly: books (Valorant 708 repricings a week, rule -45 USD a week) |
| alt 15m up/down | 27,364 | 58 (0.4%) | 6,236 / 792 / -144 | 300 (1) / 10 | source: crypto_lowfee; resting: maker_edge_map | measured, no: books + tapes |
| tennis lines/props/futures | 6,093 | 58 (0.4%) | 790 / 41 / -4 | 458 (329) / 18 | source: tennis_walkover (walkover lines) | measured, no: tapes (458 markets) + books (few repricings) |
| tech/AI/science | 2,408 | 50 (0.4%) | 3,325 / 1,372 / -684 | 102 (0) / 2 | copy: wallets/tech | measured, no: books (AI 96% gone in 1 s) |
| stocks/commodities prices | 7,791 | 45 (0.3%) | 4,381 / 766 / -59 | 115 (1) / 6 | resolution_bonds (crypto/finance price markets) | measured, no: books |
| cricket | 713 | 38 (0.3%) | 41 / 131 / -25 | 4 (0) / 2 | none | measured thinly: books (131 repricings a week, rule -25 USD a week) |
| finance other (CEO, IPO, company news) | 1,426 | 30 (0.2%) | 920 / 198 / -49 | 70 (22) / 13 | copy: wallets/finance | measured, no: books + tapes (one cluster) |
| NHL lines | 2,770 | 29 (0.2%) | 1,039 / 1,771 / -8 | 11 (0) / 2 | none | measured, no: books |
| college basketball winner | 1,040 | 20 (0.2%) | 558 / 2,045 / -80 | 16 (0) / 1 | none | measured, no: books |
| politics | 643 | 19 (0.1%) | 841 / 219 / -89 | 68 (8) / 11 | source: news_latency; structural: negrisk_parity; resolution_bonds (politics INCONCLUSIVE); copy: wallets/politics | measured, no: books + tapes + source study |
| crypto other | 239 | 17 (0.1%) | 528 / 200 / -24 | 2 (1) / 0 | none | barely measured |
| culture/awards | 2,157 | 16 (0.1%) | 2,400 / 493 / -192 | 152 (55) / 17 | copy: wallets/culture | measured, no: books (culture_other) + tapes; awards nights not in the windows |
| college basketball lines | 2,649 | 8 (0.1%) | 5,093 / 4,199 / -79 | 15 (0) / 1 | none | measured, no: books |
| NFL props | 1,638 | 6 (0.0%) | 1,234 / 1 / +0 | 2 (1) / 0 | none | NOT measured (books: 1 repricing in 10 days) |
| other | 262 | 5 (0.0%) | 165 / 65 / -50 | 23 (3) / 1 | - | small leftovers of the family rule (unclassified markets, CFB props, minor futures); the tape study's 23 'other' markets include NFL moneylines: barely measured |
| mentions | 1,841 | 5 (0.0%) | 141 / 73 / -38 | 150 (88) / 3 | model: mentions_model (nothing live; WEAKENED); copy: wallets/mentions | measured, no: books + tapes + model study |
| NBA props | 1,968 | 4 (0.0%) | 4,012 / 14 / +0 | 5 (0) / 0 | none | NOT measured (books: 14 repricings a week over 21,860 markets) |
| weather other | 1,057 | 4 (0.0%) | 361 / 19 / -12 | 1 (0) / 0 | none | barely measured |
| earnings | 757 | 2 (0.0%) | 46 / 21 / -2 | 150 (45) / 3 | source: earnings_release_race (paper pass removed by the attack; HOLDS) | measured, no: source study + books + tapes |

Reading the table: "measured, no" means at least one method had enough events to judge and found no stale money a
slow follower can take. "Books only" means ten days (20-29 Nov) of one season; the tape sweep did not measure it. The
book rule column is the author's two-print rule; the book audit's event-follower is discussed in section 3.

Totals by status (90-day volume / markets): measured "no" 84.5% / 93.8%; not measured (LoL, MLB, NFL props, NBA
props) 8.8% / 2.8%; barely measured (golf, F1, MMA, cricket, Valorant and small esports, WNBA and other leftovers,
crypto other, weather other) 2.2% / 2.4%; Dota 2, not confirmed, 3.9% / 0.7%; NHL winner, open lead, 0.7% / 0.3%.
Only 33.5% of the volume sits in groups that both sweeps measured.

## 2. Reconciliation

### 2.1 The two sweeps where they overlap (20-29 Nov)

1,847 of the tape sample's 4,714 markets closed inside the book window (264 M USD of volume). The two sweeps were
matched event by event only once: the tape auditor checked Barcelona-Villarreal, 22 Nov (first print 14:21:17 block
time). Both found 74.6 shares for 50 USD available 5 s after the move, +22.3 USD (tape, 10-minute level) and +16.5 USD
(book, its own mark), gone by 30 s; on the Barcelona market the tape's fills at 5 s were at the new, still moving price
and the book showed no order left at the old price. A full event match over the 1,847 markets was not done (section 4).

At family level the sweeps agree on the decision and disagree on size. Each disagreement is listed with its likely
cause; none is averaged.

| # | contradiction | books (20-29 Nov) | tapes (Sep-Nov) | likely cause |
|---|---|---|---|---|
| C1 | Size of the hindsight ceiling, soccer match result | upper bound of one 50 USD order at 5 s: 22,075 USD a week as published, about 50,700 corrected by the audit (schema bug); 16,599 repricings a week | 23 USD a week (top leagues) and 20 (other leagues) in the sample; scaled by volume share 56 and 121 USD a week; 11.7 and 13.6 events a week in the sample | different objects: the book counts every resting order at the old price valued at the mid 10 minutes later, on all leagues and every repricing (jump of 0.05 within 5 s); the tape counts only prints somebody took, shares each print with the real taker, needs 5 prints in the 300 s before and a 10-cent move within 10 s, and its tapes are the last 4,000 rows of each market's life; the tape's "per week" divides sample totals by 12.86 weeks. Both ceilings use the future and neither is reachable. |
| C2 | Tennis match winner | largest stale stock of the exchange (4.14 M USD a week at 5 s published, about 9.9 M corrected), 4,347 repricings a week | 1 confirmed event in 150 markets, ceiling 0 | the tape's tennis markets come from the walkover studies (pre-match, cached), and in-play tennis books are thin by the tape's definition; the tape audit's thin-book variant finds 224 events. The book audit's relaxed follower on tennis loses 10,222 USD in 15 hours. Not a contradiction about the answer. |
| C3 | BTC 5m | ceiling 7,497 USD a week published, about 13,400 corrected | 656 USD a week family-scaled (12 in the sample); only 9 events with a stable pre-level | the book's reference for BTC 5m is the resolution for every event (window ends within 10 minutes), so every ask on the winning side counts; the tape needs a stable pre-level. Real-time rules agree: book -221, tape about -357 USD a week family-scaled. |
| C4 | Esports | CS2 4,071 and Dota 2 917 repricings a week; CS2 rule -609, Dota 2 +649 USD a week | 109 esports markets, 6 protocol events, no early half; Dota 2 11 markets, 0 events | the tape sweep did not measure esports (its own audit); the book sweep is the only measurement. |
| C5 | Share gone in the first second, geopolitics | 79% of stale profit gone in 1 s | 11% of stale profit taken in the first 1 s; "after 5 s" 994 USD a week | clock zero differs: the book starts at the repricing in the book (receive clock, ms), the tape at the first print's block stamp (1-2 s jitter); the tape's "after 5 s" money is mostly bought at the moving price (diagnostic); its sample was selected by news_latency for sudden jumps, and its largest thin-book cluster is Miss Universe, misfiled as geopolitics (tape audit). |
| C6 | "Left behind" money after 5 s, soccer | stale stock at 5 s 573 K USD a week published (1.31 M corrected), but it grows with the delay (hindsight) | 355-368 USD a week per soccer family (author's definition: 2 cents under the previous 5 s median); 6,819 USD a week in soccer-top-ml (audit's definition: 2 cents under a price already printed since t0) | neither tape definition is pre-registered and neither isolates orders at the old price; only the book can, and the book says the stock is mostly later news. |
| C7 | Number of "slow" families in the book sweep | 36 families flagged in `out/summary.json` | the book audit re-applied the same screen and got 43 with the author's columns, 44 corrected (`audit/fix_estimate.json`) | implementation difference in the screen (cluster counts, halves); the audit does not explain the 36 vs 43 gap. Irrelevant to the verdict: the screen uses hindsight and passes almost wherever money trades. |
| C8 | Book dollar figures | 131 K USD a week ceiling, 8.6 / 9.65 / 14.65 M stale stock at 0 / 5 / 60 s (results.md) | n/a | schema bug: 20,420 of 41,652 confirmed events (49%) lost their stale and ceiling columns; corrected about 278 K and 18.2 / 21.0 / 31.7 M (book audit). The real-time rule is unaffected. |
| C9 | Coverage claims of the tape sweep | n/a | "82 families, none passed", "150 matches" | 37 families have at most one early-half market (the both-halves test could not pass), 36 have fewer than 10 markets; 150 soccer markets are 124 and 98 matches; NFL moneylines hide in "other" (this map). |

### 2.2 With the earlier studies (source-to-market)

| family | earlier study (date, audit) | earlier finding | sweeps | agree? |
|---|---|---|---|---|
| Macro releases | econ_release_lag (27 Nov, WEAKENED), econ_release_sniper (27 Nov, WEAKENED), macro_nonus_race (30 Nov, no audit file), sched_numbers_census (30 Nov, WEAKENED mildly) | US numbers absorbed in about 5 s (winner at 0.95+ after a median 5 s, 120 of 140 within 30 s); the stale money is there only if matched about 1 s after the release; non-US pool 11.8 K USD in 122 days, gone in the first block | books: economy_macro 38% gone in 1 s, 58% in 2 s, stale stock at 60 s 153 USD a week, rule -71 USD a week; tapes: 25% in 1 s, 60% in 2 s, R1 +9.4 USD a week from 6 fills, all in the early half | yes. The 1-s race exists; a program that reacts in a few seconds gets nothing. |
| Soccer and NFL goals | sports_score_lag (27 Nov, WEAKENED), live_goals, speed_infra (27 Nov) | 78% of 243 K USD taken in the first second; free score feeds 5-69 s behind the price (ESPN soccer median 69 s, NHL 52 s) | books 44% gone in 1 s, 53% in 2 s, rule -1,364; tapes 48% in 1 s (35% of the first 30 s) | yes on the verdict; the shares differ because of the clock (block stamps spread a burst over 0-3 s). |
| Tennis withdrawals | tennis_walkover (27 Nov, HOLDS) | 75% of the cheap side taken within 2 s | tapes 42-98% in 1 s (tiny samples) | yes |
| Weather reports | weather_observation_gap (27 Nov, HOLDS) | money taken 30-180 s after the observation, all before the official report | books 98% gone in 1 s after the repricing; tapes 48% in the first 1 s after the first print | yes: the clocks start at the observation, the repricing and the first print respectively. |
| BTC up/down | whiskas notes, btc5m_* (27 Nov), crypto_lowfee (27 Nov, HOLDS) | the book absorbs a Binance move in 0.5-2 s; thin series lag no more than BTC 5m (2 s) | books rule -221 (BTC 5m), -1,234 (alts); tapes R1 negative | yes |
| Political and sudden news | news_latency (27 Nov, BROKEN positive / nothing to test HOLDS) | buyers' profit sits in the first 10 s after the first print; a real-time trigger makes about zero | books politics 41% gone in 1 s, rule -56; geopolitics 79%, rule -350; tapes after-5 s money mostly "moving" | yes |
| Elections | news_latency; books extension 2-6 Nov | election night: 1,887 events, 36% gone in 1 s, 55% in 2 s; largest cluster (LA mayor) 25% of the stale stock; rule -1,028 USD a week, interval [-1,477, -620] | tapes: 41% in 1 s, R1 -2.4 USD a week | yes |
| Earnings | earnings_release_race (30 Nov, HOLDS) | paper pass at d = 5 s removed by the attack | books 21 repricings a week, ceiling 4 USD; tapes 3 events | yes |
| Mentions | mentions_model (27 Nov, WEAKENED), wallet study | first print after the word already at 0.90+ in 57% of jumps | books 73 repricings a week, 66% gone in 1 s; tapes 3 events | yes |

No earlier study contradicts the sweeps on the decision. The only family where the lab has two opposite readings of
the same data is Dota 2 (book main sample +649 USD a week, late half +1,272 [243, 2,460]; extension 2-6 Nov -446
[-1,153, 312]); the cause is chance in about 112 delay-family tests, with five fills carrying 76% of the late profit.

## 3. Final ranking: where stale money stands for 5 s or more

Source: book sweep (`out/families.json`, 2026-11-30 14:52) with the book audit's correction (`audit/fix_estimate.json`,
15:32; per family scaled by confirmed events / confirmed events with columns, `stale_fix.py`), the book audit's
event-follower (`audit/momentum_all.json`, 15:24) and the tape sweep plus its audit (`out/families.json` 13:31,
`audit/a2_out.json` 13:37). All figures USD a week across the exchange's markets of that family, 20-29 Nov unless
marked. "Stale at 5 s" = profit after fee that every resting order at the old price would pay if bought 5 s after the
repricing and marked at the mid 10 minutes later: it uses the future. "Ceiling" = one order per event of 50 USD at
5 s with side and limit from the future (published / corrected; "ref60" = same with the mid 60 s later). "Rule" = the
book's two-print rule with no future, 50 USD and 20 USD at 5 s, both halves.

| # | family | stale at 5 s, published / corrected | repricings a week (confirmed) | ceiling 50 USD at 5 s, published / corrected / ref60 | rule 50 / 20 USD (no future) | tape sweep | what moves it; public source | verdict |
|---|---|---|---|---|---|---|---|---|
| 1 | tennis match winner | 4.14 M / 9.9 M | 4,347 (2,207) | 11,401 / 27,179 / 5,875 | +216 / +91; intervals cover zero in both halves | 1 event; thin-book follower loses (book audit: -10,222 in 15 h) | points, breaks; no public point feed fast enough (free feeds 15-113 s late) | not worth it |
| 2 | BTC 5m up/down | 1.19 M / 2.13 M | 677 (365) | 7,497 / 13,418 / 3,288 | -221 / -132 | ceiling 656 family-scaled; R1 about -357 | BTC price; Binance, absorbed by the book in 0.5-2 s | not worth it (refuted by earlier studies and both sweeps) |
| 3 | soccer match result (all leagues) | 0.57 M / 1.31 M | 16,599 (5,887) | 22,075 / 50,684 / 5,722 | -1,364 / -466; early interval below zero | ceilings 56 + 121 family-scaled; R1 at most +40, fails halves; left behind 355-368 per family | goals, red cards; free score feeds 5-69 s late | not worth it (refuted) |
| 4 | alt-coin 5m up/down | 0.58 M / 1.15 M | 2,197 (873) | 13,435 / 26,895 / 5,426 | -1,234 / -652 | negative | coin price on exchanges | not worth it (refuted) |
| 5 | esports CS2 | 0.50 M / 0.90 M | 4,071 (1,945) | 11,848 / 21,518 / 3,885 | -609 / -257 | not measured (77 markets) | rounds, maps; official streams are delayed | not worth it |
| 6 | college basketball winner | 0.38 M / 0.81 M | 2,045 (1,131) | 6,095 / 12,862 / 2,440 | -80 / -49 | not measured | baskets in play | not worth it |
| 7 | college football winner | 0.23 M / 0.58 M | 888 (499) | 1,247 / 3,117 / 541 | -4 / +6 | 19 markets | touchdowns, turnovers | not worth it |
| 8 | NBA winner | 0.22 M / 0.52 M | 289 (147) | 613 / 1,417 / 396 | -125 / -43 | 22 markets | in-play scoring | not worth it |
| 9 | soccer totals | 0.23 M / 0.52 M | 9,699 (2,223) | 8,967 / 20,136 / 2,202 | -1,726 / -705; interval below zero in both halves | thin | goals | not worth it (refuted) |
| 10 | esports Dota 2 | 0.24 M / 0.46 M | 917 (484) | 3,207 / 6,109 / 857 | +649 / +309: late +1,272 [243, 2,460], early +27; extension 2-6 Nov -446 [-1,153, 312] | 11 markets, 0 events | kills, objectives; no public feed faster than the book | refuted by the out-of-sample days (author and audit: not confirmed) |
| 11 | NFL winner | 0.27 M / 0.44 M | 209 (128) | 387 / 594 / 78 | +184 / +74; late interval [-283, 1,583], top two games 39% | filed under "other" | touchdowns, turnovers; sports_score_lag found 98% of NFL stale money in the first second | not worth it |
| 12 | NBA spread and total | 0.28 M / 0.66 M | 5,769 | 8,348 / 19,925 / 3,160 | -340 (sum of two) | thin | in-play scoring | not worth it |
| 13 | BTC 15m up/down | 0.13 M / 0.25 M | 392 (169) | 2,523 / 4,897 / 1,930 | +46 / +68; intervals cover zero | ceiling 270 family-scaled; R1 about -45 | BTC price | not worth it |
| 14 | NHL winner | 0.05 M / 0.12 M | 422 (270) | 647 / 1,504 / 239 | +92 / +34 (not significant). Audit's event-follower (buy the side of the visible repricing 5 s later at up to the detection price + 0.01): +1,275 [224, 2,437] early, +1,307 [254, 2,382] late, 41 and 47 game clusters; +820 at + 0.02, +378 at + 0.03 (+61 without the three best games); exact book fills on 5 hours +353 from 65 fills, one fill 61% | 8 markets, not measured | goals; the public source is the Polymarket book itself (ESPN shows the goal 52 s after the price) | source hunt not needed (the book is the source); paper test, zero money |
| 15 | college football, college basketball, NFL, NHL and soccer lines | 17 K-103 K each, published | 283-5,118 each | up to 4,227 published (9,548 corrected) | -106 to +4 each | thin | in-play scoring | not worth it |
| 16 | post counts (tweets) | 4,186 published | 172 | 476 | +23 (98 triggers, interval covers zero); extension +21 | 21 events | posting pace; X timelines | not worth it for the time gap (maker_edge_map's weak cell is a different, resting-order idea) |
| 17 | weather temperature, AI, macro, elections, geopolitics, world, mentions, Fed | under 1,100 published each | 10-6,300 | under 600 | all negative (weather -1,046, AI -653 late, geopolitics -350 late) | economics, weather, elections, geopolitics measured: no | one release or report; 79-98% of stale profit gone in 1 s | not worth it |

What a 20-50 USD taker could take per week, honestly: in every row except NHL, the no-future rule is zero or
negative; the ceilings use the future and cannot be reached. For NHL the book audit's own estimate for an account of
about 200 EUR, with partial fills and the exit cost, is optimistically 100-400 USD a week at 50 USD orders, about 40%
of that at 20 USD, and possibly zero; it is post hoc (one positive family of about 60 non-empty ones) and its
expected value cannot yet be told from zero.

## 4. What is still not covered, and whether it matters

| gap | size | why it matters or not |
|---|---|---|
| League of Legends | 3,027 markets, 820 M USD (6.3% of 90-day volume) | the largest unmeasured family; off-season in 20-29 Nov (3 markets traded); only the book extension saw it (2-6 Nov, rule +207 [-15, 482], 53 triggers). Esports in-play markets behave like CS2 and Dota 2 in the book data, so a different answer is unlikely, but it is not measured. |
| MLB | 5,826 markets, 318 M USD (2.4%) | off-season in the book window; tape sample 4 markets. Baseball has discrete, slow events (pitches, innings), which is where a slow follower would have the best chance; worth one pass in season (from late March). |
| NFL and NBA player props | 3,606 markets, 10 M USD | tiny volume; books saw 15 repricings a week over 27,000 markets. Does not matter by volume. |
| golf, F1, MMA, cricket, Valorant and small esports, WNBA leftovers, crypto other, weather other | about 2.2% of volume | thin; few events; low priority. |
| Time: the book sweep is 10 days of one season; the tape sweep's measured families are about 10 | 80 of 90 days unrecorded in the book | election nights and awards nights fall outside the main window (election night 2-6 Nov is in the extension for small categories only); rare big events are where orders might be left longest. |
| Thin books | both protocols require a stable, tight book before the jump | the book audit's relaxed definition (60 s window, spread up to 0.20, no stability) on four families found about 10x more events and the follower lost; the tape audit's thin-book variant (6,974 events) passed nowhere. Checked on a subset, not everywhere. |
| Markets under 500 USD of lifetime volume | not counted here (the listing keeps only markets of 500 USD or more; the 38,351 listed markets outside the 90-day universe closed before Sep 1 or after Nov 29) | absent from the tape universe; present in the book recording (its 111,724 never-traded `_noslug` markets and other untraded ones had no events). Too small for a 5-50 USD order to matter week to week. |
| Event-level match of the two sweeps | 1,847 overlapping markets | only one event matched by hand. |
| The book sweep's stale and ceiling columns | 49% of confirmed events zeroed | corrected only by scaling; the per-family tables were not re-run. Does not change any verdict (the real-time rule is unaffected). |
| Maker side and copying in esports and sports | | resting-order and copy studies exist for crypto, weather and the wallet categories, not as protocol studies for esports; outside the time-gap question. |

Does it matter? By volume, the unmeasured part is about 11% (8.8% not measured plus 2.2% barely), and three quarters
of it is League of Legends and MLB, both measurable only in season. Nothing in the measured 84.5% suggests that an
unmeasured live-sports or esports family would behave differently: in all measured in-play families the stale stock
grows with the delay, which is the signature of later news, not of forgotten orders.

What a third pass would have to do:
1. Fix the book sweep's writer (explicit schema), re-run `analyze.py`, and quote corrected Tables A and B.
2. Run the same book code on archive hours from inside the LoL and MLB seasons (October 2026 for LoL Worlds and the MLB
   postseason, if the PendulumFlow V3.1 archive holds them), and on 10 more random days spread over Sep-Nov for every
   family, so the "nowhere" is not one ten-day window.
3. Pre-register a staleness reference that excludes later news (for example the median mid over t0 + 20..40 s, or the
   price one second before the next scoring event), and an event-follower rule, before looking.
4. Match the two sweeps event by event on the 1,847 overlapping markets.
5. For the NHL lead only: a forward paper log (below), not more back-testing.

## 5. Recommendation

One family deserves a paper test, and none deserves money: NHL match winner, with the rule the book audit wrote down
(event = mid stable within 0.02 for 30 s with spread at most 0.05, then a jump of at least 0.05 within 5 s; buy the side
of the jump 6 s after detection at no more than the best price at detection + 0.01, fill-and-kill, 20-50 USD; exit
chosen in advance), logged with zero money from a recorder in AWS eu-west-1 for at least 150 events or 40 games (about
two weeks of the season), stopped at a paper loss of 150 USD, and passed only if the game-clustered lower bound of the
net result after the exit is above zero with no game above 25% of it. The reason is that it is the only family where a
rule that sees only public market data was positive in both halves with an interval above zero, the information
(goals) arrives in discrete steps that a program reacting in a few seconds can follow from the book itself (ESPN is 52 s
late), and the cost of a paper test is nil. It is a momentum effect found after looking, not the stale-order gap the
owner hypothesised. No source hunt is recommended anywhere: the audits refuted Dota 2 (negative on 2-6 Nov) and every
in-play family's large stale totals are hindsight, and the single-release families (macro, weather, filings, news)
are 1-2 s races already lost to faster wallets.

## Sources and their dates

All read 2026-11-30.
- `studies/gaps/exchange_sweep_books/`: results.md (15:15), audit.md (15:36), out/families.json (14:52),
  out/summary.json, audit/fix_estimate.json (15:32), audit/momentum_all.json (15:24). Data: HF
  chitoyuuri/polymarket-l2-v3-1-archive, 2026-11-20..29 (+ 2-6 Nov extension), read by the study 2026-11-30.
- `studies/gaps/exchange_sweep_tapes/`: results.md (13:31), audit.md (13:42), out/families.json (13:31),
  out/universe.json, audit/a2_out.json (13:37); sample list `data/exchange_sweep_tapes/raw/cache_tapes/status.jsonl`
  (4,714 markets; caches downloaded 2026-11-27..30).
- 90-day listing: `data/gaps_calibration_map/listing/*.jsonl.gz` and `studies/gaps/calibration_map/out/universe.json`
  (both 2026-11-27).
- Earlier studies: results.md and audit.md of each folder in `studies/gaps/` (2026-11-27, except
  earnings_release_race, macro_nonus_race and sched_numbers_census of 2026-11-30; macro_nonus_race and
  weather_metar_lag have no audit.md, weather_metar_lag has no results). `studies/results.json` (2026-11-27 17:10)
  lists only four studies and was not used as an index. `docs/speed-infrastructure.md` (2026-11-27) for ESPN timing;
  `studies/live_goals/README.md` (2026-11-27); `studies/wallets/esports/` (2026-11-27, descriptive, no verdict file).

## Exact numbers after the writer fix (added 2026-11-30)

The "corrected" book figures quoted above (section 3, items C1, C7 and C8) were the book audit's scaled estimates
(`audit/fix_estimate.json`). The writer bug is now fixed and every affected hour file was computed again from the raw
archive (`studies/gaps/exchange_sweep_books/CORRECTION.md`; sources `out/families.json` and `out/summary.json` of
2026-11-30 after the re-run). USD a week across the exchange's markets of the family, 20-29 Nov. The rest of this file
is unchanged; where it quotes an estimate, the exact figure below replaces it.

Exchange-wide: stale stock at 0 / 1 / 5 / 60 s 18.44 M / 17.54 M / 20.95 M / 32.07 M (estimate 18.2 / - / 21.0 /
31.7 M; published 8.60 / 8.16 / 9.65 / 14.65 M); ceiling of one 50 USD order at 5 s 285,667 (estimate 278 K; published
131,265); same with the 60 s reference 45,436 (estimate 45.9 K; published 21,854), -84%. Real-time rule unchanged
(-8,949). C7: the protocol's slow screen passes 39 families (published 36; the audit's own screen 44): `crypto_other`,
`finance_levels` and `sports_cricket` were added, `geopolitics` does not pass (6 clusters in the early half). Tradable:
still only `esports_dota2` late half, not confirmed. C1: soccer match result ceiling 51,715 (estimate 50,684).

| # | family | stale at 5 s, published / estimate | stale at 5 s, exact | ceiling 50 USD at 5 s, published / estimate / estimated ref60 | ceiling exact / ref60 exact | ceiling exact, early / late half | slow screen |
|---|---|---|---|---|---|---|---|
| 1 | tennis match winner | 4.14 M / 9.9 M | 8.82 M | 11,401 / 27,179 / 5,875 | 26,307 / 6,004 | 25,853 / 26,762 | YES |
| 2 | BTC 5m up/down | 1.19 M / 2.13 M | 2.12 M | 7,497 / 13,418 / 3,288 | 13,242 / 3,399 | 12,316 / 14,168 | YES |
| 3 | soccer match result (all leagues) | 0.57 M / 1.31 M | 1.55 M | 22,075 / 50,684 / 5,722 | 51,715 / 5,517 | 48,457 / 54,973 | YES |
| 4 | alt-coin 5m up/down | 0.58 M / 1.15 M | 1.21 M | 13,435 / 26,895 / 5,426 | 27,012 / 4,660 | 26,191 / 27,833 | YES |
| 5 | esports CS2 | 0.50 M / 0.90 M | 0.95 M | 11,848 / 21,518 / 3,885 | 22,338 / 3,826 | 22,071 / 22,604 | YES |
| 6 | college basketball winner | 0.38 M / 0.81 M | 0.83 M | 6,095 / 12,862 / 2,440 | 12,241 / 2,520 | 9,209 / 15,273 | YES |
| 7 | college football winner | 0.23 M / 0.58 M | 0.72 M | 1,247 / 3,117 / 541 | 4,251 / 651 | 4,080 / 4,422 | YES |
| 8 | NBA winner | 0.22 M / 0.52 M | 0.51 M | 613 / 1,417 / 396 | 1,549 / 412 | 1,457 / 1,641 | YES |
| 9 | soccer totals | 0.23 M / 0.52 M | 0.53 M | 8,967 / 20,136 / 2,202 | 21,659 / 2,204 | 24,094 / 19,225 | YES |
| 10 | esports Dota 2 | 0.24 M / 0.46 M | 0.46 M | 3,207 / 6,109 / 857 | 6,155 / 880 | 5,918 / 6,392 | YES |
| 11 | NFL winner | 0.27 M / 0.44 M | 0.84 M | 387 / 594 / 78 | 1,110 / 126 | 390 / 1,831 | YES |
| 12 | NBA spread and total | 0.28 M / 0.66 M | 0.67 M | 8,348 / 19,925 / 3,160 | 20,166 / 3,012 | 22,143 / 18,189 | YES |
| 13 | BTC 15m up/down | 0.13 M / 0.25 M | 0.30 M | 2,523 / 4,897 / 1,930 | 5,423 / 1,713 | 3,405 / 7,441 | YES |
| 14 | NHL winner | 0.05 M / 0.12 M | 0.09 M | 647 / 1,504 / 239 | 1,646 / 242 | 1,347 / 1,944 | YES |
| 15 | college football, college basketball, NFL, NHL and soccer lines | 17 K-103 K each, published | 22 K-256 K each | up to 4,227 published (9,548 estimated) | up to 10,697 (soccer spread); 456-7,474 for the others | - | YES for eight; college football spread no (largest early cluster 51%) |
| 16 | post counts (tweets) | 4,186 published | 4,497 | 476 published | 530 | - | YES |
| 17 | weather temperature, AI, macro, elections, geopolitics, world, mentions, Fed | under 1,100 published each | under 7,000 each (elections 6,893, macro 1,119, weather high 1,121, AI 816) | under 600 published | under 830 each (weather high 824, AI 230, elections 226, macro 201) | - | weather high and low, AI, macro yes; the others no |

Nothing in the verdicts of section 3 changes: the ceilings still use the future and cannot be reached, and every
no-future number (the two-print rule, the audit's NHL event-follower) was not affected by the bug.
