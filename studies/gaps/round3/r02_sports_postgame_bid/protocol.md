# R09 (round 3, r02). Sports after the game: a resting bid on the winner before settlement (DRAFT)

Common rules: `studies/gaps/round2/COMMON.md` and `studies/gaps/round1/COMMON.md` through it; where they differ, round 2 decides. One exception, as written for RND2-03: fills of a resting order come from tape trades with the queue rule below, never from displayed depth. Draft written 2026-12-01 01:08 UTC (`date -u`) before any book or tape row of the sample was read; only file schemas were looked at. It is frozen from the commit that carries the final `protocol.md`.

## Question

Between the end of a game and the market's settlement, holders sell the winner to get their money out. On recorded books with a queue rule, how much does a bid resting at 0.990, 0.995, 0.997 or 0.999 on the side that the book itself shows as decided collect, for 50 and 200 USD and one account of 200 USD, and what do wrong readings of "the game is over" cost?

## What is already known (numbers with their files)

- Tapes, R09 (`catalog/pool.json` id R09-sports-postgame-bid; `catalog/raw/r3_structure.md` section 3): 239 game markets of 11-27 Nov (the largest by volume), last 24 h before resolution: takers sold 17.36 M USD of the eventual winner to bids at 0.99-1 in 237 markets, maker gain 24.6 K USD, against 1.2 K USD of a loser in 1 market (+0.135% of turnover). `NOTES.md` (27.11): after the game only resting bids fill (5.3 M USD at +0.10%, 9.2 M USD at 15-30 min at +0.14%, no loser); no taker buy at 0.99+ in the last 15 min. 84 of 239 tapes were cut at 3,000 rows. These are hindsight numbers (winner known, no queue).
- Where that turnover is (computed for this draft from `data/r3/resolution_fills.json`, taker sells at 0.99 <= p < 1, game slugs, by slug prefix; turnover only): Dota 2 match 27.4%, NBA 18.0%, tennis ATP/WTA 16.5%, CS2 match 13.8%, soccer match result 10.9%, NFL 6.2%, college football 4.0%; spreads and totals together under 3%.
- The decided side is not for sale: RND1-04 (`studies/gaps/round1/r04_goal_settled_legs/results.md`) 863 events, no ask in 95.1%, median ask 0.999, median depth at <= 0.99 0 USD. RND1-05M (`studies/gaps/round1/r05m_decided_maker/`): books pressed to 0.999. RND2-03 (`studies/gaps/round2/r03_decided_earthquakes/`): a bid at 0.97 filled in 6 of 72 windows, 5.43 USD; KILL at 2.09 USD a month.
- Books go stale in August hours (`studies/gaps/leads_archive_replay/lead1/audit.md`, "Cheap tickets" and monthly rates): prints stop or the book stops updating while the market trades.

## Data

- Markets: lab gamma listing `data/gaps_calibration_map/listing/*.jsonl.gz` (gameStartTime, closedTime, outcomes, tokens, outcomePrices, tags, sportsMarketType). Family by `studies/gaps/exchange_sweep_tapes/families.py::raw_family`; match-winner markets only: soccer-top-ml, soccer-other-ml, soccer-intl-ml, nba-ml, cfb-ml, tennis-ml, esports-dota2-ml, esports-cs2-ml, plus NFL moneylines (slug `nfl-` and sportsMarketType moneyline; the tape study filed them under "other", see `docs/coverage-map.md`). A soccer match has three markets (home, draw, away); each is a binary market here.
- Part S, soccer, on disk, nothing fetched: the 85 hour extracts `data/soccer_follow_books/add2/extract/<tag>/<tag>.cur.pkl` (the 3 hours in `add1/extract/` and the 1 in `audit_add1/extract/` are the same hours and are not used twice). They hold every book snapshot, price_change, best_bid_ask, last_trade_price and market_resolved row of the soccer-top-ml and soccer-other-ml assets of the hour, plus the opening state. Hours were chosen by the football study in sha1 order of the hour tag. soccer-intl-ml is not in them (reported). The goal-line extracts `data/r04_goal_settled_legs/ext/*.npz` hold bids and bid sizes but no trades and no match-winner markets: not used.
- Part F, other families, fetched: candidate hour = a UTC hour [h, h + 1 h) of 2026-08-18 .. 2026-11-30 that contains S + G (S, G below) of at least one Part F market. The candidate list is written to a file, then ordered by sha1 hex of the tag `YYYY-MM-DDTHH` ascending, before any row is read. The first 40 are fetched, one at a time (archive `chitoyuuri/polymarket-l2-v3-1-archive`, copy of `studies/gaps/round1/r04_goal_settled_legs/fetch_hour.sh`), each raw hour deleted after extraction. All files of one hour count as one of the 40. Before fetching, the executor reads the file list (names only) of the first hour and writes which file holds esports, CFB and tennis; a failed hour is listed and not replaced.
- Tape after the coverage: the Polymarket data API trades of the market (takerOnly=true, 1 request per 2 s), trades with block time after the end of the recorded hour. Used only if, on 20 markets, at least 90% of data-API trades inside the coverage match an archive print (same price and size, within 2 s); otherwise archive prints only, declared now.
- Results: gamma outcomePrices exactly 0/1; other markets listed and left out. Capital returns at gamma closedTime.

## Rule

- Clock: receive time = timestamp + recv_lag_ms. Book replay as in `studies/gaps/round1/r04_goal_settled_legs/NOTES_IMPL.md` part B (one stored token; the other token's bids are 1 - asks of the stored one). Prices are compared as integers x 10000. Best bid = highest bid level with size > 0.
- S = gamma gameStartTime. G (minimum game length, fixed now): soccer 105 min, NBA 130 min, NFL and CFB 180 min, tennis 60 min, Dota 2 and CS2 60 min.
- Event (one per market): the first receive time q >= S + G at which the best bid of one token has been >= 0.980 at every moment of [q - 300 s, q], q before any market_resolved row of the market and inside the coverage. The side is that token; it is known at q from rows received by q. If the bid is already >= 0.980 at the coverage start, the 300 s count starts at the coverage start (left-open event, flagged). A crossed book (both bids >= 0.980) does not count as a moment of the hold.
- Liveness (frozen recordings): the event is alive if at least one book-type row (snapshot, price_change, best_bid_ask) of either token is received in [q - 120 s, q]. The event is flagged frozen-later if any print of the market in [q, order end] is received with no book-type row in the 600 s before it. Deciding numbers use alive events; all events and the frozen-later split are reported.
- Order, at placement time t0 = q + 1 s (sports delay), one cell per level p in {0.990, 0.995, 0.997, 0.999} and size B in {50, 200} USD: shares = floor(100 x B / p) / 100, a bid on the side. Conditions in this order, the first that applies decides and is counted: (1) p not a multiple of the tick in force at t0: not placed; (2) best ask of the side at t0 <= p (it would cross): not placed; (3) free capital < B: skipped. A bid below the current best bid is placed.
- Queue rule: ahead = displayed size of side bids at exactly p at t0 (0 if none). Eligible trades: a taker selling the side (side token SELL at price x, or other token BUY at price 1 - x), side price <= p, receive time > t0 (block time > t0 for data-API trades), up to the order end; ordered by (receive time, timestamp, row_ordinal). A pair of prints on the two tokens within 1 s with equal size and prices summing to 1 counts once. Filled shares = min(shares, max(0, cumulative eligible size - ahead)). Size changes ahead after t0 are ignored; bids above p are not ahead of us.
- Order end, earliest of: the first book-type row after t0 with the side's best bid < 0.950 (trades received up to 1 s after it still fill; inside the coverage only); a market_resolved row; gamma closedTime; q + 6 h. If the data-API tape is not usable, also the coverage end (right-censored, counted).
- Result of a fill: shares x (1 - p) if the side won, -shares x p if it lost (a wrong reading is a full loss of the fill and stays in every number). Maker fee 0.
- Account of 200 USD, each cell separately: events of Parts S and F in order of t0; an order reserves B at t0; the unfilled part is freed at the order end; the filled part stays tied at cost until closedTime and then returns shares x 1 (won) or 0 (lost). B = 200 means one order at a time.
- USD a day: net of the account x (candidate hours / processed hours) / (days from the first to the last candidate hour), for Part S (1,218 candidate hours of `data/soccer_follow_books/planned_hours.json`) and Part F separately, then summed.

## Deciding numbers

- D1: alive events (count of markets) and the games they belong to (gamma events).
- D2: wrong-reading rate = alive events whose side lost / alive events, per market, pooled over families; also per game (a game counts once if any of its markets is wrong), with a Wilson 95% interval.
- D3(p): USD a day of the 200 USD account at 50 USD per order, for each level p.
- D4(p): D3(p) in the chronological halves (alive events sorted by q, first ceil(n/2)).

KILL if D3(p) < 1.00 USD a day (30 USD a month, the RND2-03 threshold) for all four levels; or D2 per market > 1.0% (above it no level from 0.990 breaks even even if every order fills); or, for every level with D3(p) >= 1.00, D4(p) <= 0 in either half. CANDIDATE otherwise; it names the level p* with the highest D3 and says that choosing the best of four is a selection.

## INCONCLUSIVE conditions (they rank above every kill condition)

Fewer than 150 alive events; or more than 25% of events not alive; or the book state at t0 missing for more than 20% of alive events (queue not computable); or more than 10% of alive events without a 0/1 result; or Part F hours: fewer than 30 of 40 processed.

## Also reported

All eight cells (fill share per order, filled USD, net, D3); the 200 USD size; the "R09 reading" without queue (ahead = 0); queue ahead at t0 in USD (median, by level); orders not placed by tick and by cross; time from t0 to the first fill and from t0 to closedTime (capital lock); by family and Part S / Part F; left-open against start-observed events; hold 120 s and 900 s and threshold 0.970 / 0.990 as information; fills from archive prints against data-API trades; every lost event listed with its book and tape; top 1 / 3 / 10 games' share of the net; bootstrap over games (2,000 draws, seed 7, percentiles 5 and 95); hours not processed and why.

## What each outcome means

CANDIDATE: a paper run of level p* on live books for one week of NBA, tennis and esports, with the owner's word before any money; KILL: R09 is closed for recorded books (the tape number was the queue and the hindsight); INCONCLUSIVE: the missing piece is named; a second run of 40 Part F hours in the same sha1 order needs the coordinator's word.

## Traps

- Book-only reading: a blowout at 0.98 before the end (NBA, tennis two sets up, esports map lead), overtime, a tennis retirement or esports forfeit or remake resolved by rule, postponed or abandoned games; each lost fill stays in D3. Zero losses in 150 events still allows a loss rate up to 2.0%.
- Tick: 0.995, 0.997 and 0.999 exist only where the book's tick is 0.001 (above 0.96); the recorded tick is used. Minimum order size 5 shares.
- The taker-side convention of `side` in prints and in the data API is checked on 50 prints (a SELL prints at the best bid) before use. Mirrored prints can double count; the pairing rule above applies.
- The queue rule ignores cancellations ahead of us (conservative) and our own effect on sellers. Stale August books create false holds; the liveness condition is reported both ways.
- The tape sample of R09 is the 239 largest games in 11-27 Nov; NBA plays only from late October, so the archive period has fewer NBA games than the tape share suggests.

## Coordinator's rulings (frozen with this file on 2026-12-01 01:14 UTC; they decide where they differ from the text above)

- Part S is scaled by the 1,218 candidate hours as written. results.md says that hours with fewer than five matches
  in play are outside that list, so the soccer figure is not all of soccer.
- The level rule stands: any level at or above 1.00 USD a day, with p* named and the selection stated.
- The kill threshold of 1.00 USD a day stands. The data-API tape after the coverage is used under the 90% match
  check as written. The minimum of 150 alive events stands, and the Wilson interval of the wrong-reading rate is
  printed next to any CANDIDATE. The cap of 40 counts hours.
- Confirmation. If the verdict is CANDIDATE, a second run by a fresh executor applies the unchanged rule to the next
  40 Part F hours of the same sha1 order (ranks 41-80) at level p* only, 50 USD per order. It is CONFIRMED if on that
  sample D3(p*) is at least 1.00 USD a day (Part F only), the wrong-reading rate per market is at most 1.0% and both
  chronological halves are above 0; otherwise the result is "CANDIDATE, not confirmed". The INCONCLUSIVE conditions
  apply to the second sample with 100 alive events instead of 150.
- Requests follow `studies/gaps/round2/COMMON.md`: only the recorded-book archive, gamma listings on disk and the
  public data API. No score feed and no sports site is requested. Another run may download from the archive at the
  same time: on a 429 pause 90 s and continue.
