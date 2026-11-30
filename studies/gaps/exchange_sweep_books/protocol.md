# Protocol: exchange sweep from the book (every market, every repricing, how long stale orders stand)

Written 2026-11-30 13:22 UTC, before any outcome statistic on the main sample. Frozen after saving: thresholds,
definitions and variants below do not change; new ideas go to "Ideas, not tested" in results.md.

## 1. Question

Polymarket closes about 480,000 markets in 90 days; the lab has measured stale-order survival only in hand-picked
places (macro releases, goals, tennis withdrawals, weather reports, filings, sudden news), always finding the stale
orders gone in 1-2 s. This study goes from the book to the source: take every market of the exchange without choosing
it, find every repricing, and measure how much money in resting orders at the old price still stands 0.25 ... 300 s
later, for every market family. Deliverable: one table over all families showing where stale money stays longer than a
few seconds (tradable for a program that reacts a few seconds after it sees something, taker orders of 5-50 USD, new
account, no rebates) and where it does not.

## 2. Data and sample

- Source: HF dataset `chitoyuuri/polymarket-l2-v3-1-archive` (PendulumFlow V3.1, WebSocket recording of the whole CLOB,
  CC BY-NC, research use). Per hour: one data file per category (and per split sub-tag where present, e.g.
  `sports.nba`), `opening_state` (books at the start of the hour), `x_market_index`. Raw files are downloaded to
  `data/exchange_sweep_books/raw/<hour>/`, processed and deleted at once; only derived per-event tables are kept.
- V3.1 stores ONE token per market for book events (`price_change`, `best_bid_ask`, `book`): the complement token's
  mirrored rows were dropped (manifest: "mirror-exact-v2"). The stored token's book holds every resting order of the
  market once (a bid for one outcome is the offer of the other). This study uses exactly that token per market (the
  "canonical token": the token with the most `best_bid_ask` rows in the hour), so every order is counted once.
  Trades (`last_trade_price`) exist for both tokens; trades of the other token are mapped into canonical space
  (price -> 1 - price, taker side flipped).
- Main sample: ALL hours of 2026-11-20 00h to 2026-11-29 23h (240 hours), ALL category files. Early part 20-24 Nov
  (120 h), late part 25-29 Nov (120 h).
- Narrowing rule (applies only if the main run cannot finish by 15:30 UTC): stop launching new hours and process the
  remaining hours in the order "every second hour first" (hours with even HH of every day are queued before odd HH);
  all categories of a processed hour are always processed together, so every category stays in the sample; weekly
  rates are computed from the hours actually processed. Queue order: even hours of all 10 days, then odd hours.
- Extension (only after the main run and only if time is left, labelled as an extension, never pooled with the main
  table): small categories (all except sports*, crypto*, weather) for 2026-11-02 to 2026-11-06 (US election night of
  3 Nov), then earlier days going back from 2026-11-19.
- Pilot (code tests only, outside the sample): hour 2026-11-19T20, all categories. No pilot number enters results.
- Market metadata (slug, sports market type, tags, event slug, fee rate): (a) the lab's cached gamma listing of
  481,931 markets closed in the 90 days before 2026-11-27 (`data/gaps_calibration_map/listing/*.jsonl.gz`),
  (b) `new_market` rows of the archive (slug, question) for markets created inside the sample, (c) gamma
  `markets?condition_ids=` (cached, gentle) only for markets that have at least one repricing event and no slug from
  (a) or (b). Markets with no slug from any source get the family `<category>_noslug`.

## 3. Repricing events (per canonical token, clock = venue `timestamp`, ms; receive lag reported separately)

- Mid series: `best_bid_ask` rows of the canonical token, plus the opening-state best bid/ask as a row at the hour
  start. A row is two-sided if 0 < best bid < best ask < 1.
- Candidate at row i (time t): the state at t - 5 s (last row at or before) is two-sided with spread <= 0.05 and mid
  m0 in [0.05, 0.95]; the mid range over [t - 35 s, t - 5 s] (including the state at its start) is <= 0.02; the book at
  row i is two-sided with spread <= 0.10; |mid_i - m0| >= 0.05.
- Event: the first candidate of a token; next events of the same token only after 60 s (refractory). Direction
  sgn = sign(mid_i - m0). t0 = time of the first row in (t - 5 s, t] whose mid is at least 0.01 off m0 in the move
  direction. Only events with t0 in [h0 + 40 s, h0 + 3000 s) of their hour are counted (time coverage 2,960 s per
  hour; weekly rates divide by this coverage).
- Reference value ref: if the market resolved in the archive (`market_resolved`) at or before t0 + 600 s, the
  resolution value of the token (1 or 0); otherwise the mid at t0 + 600 s if that book is two-sided with spread
  <= 0.10; otherwise no reference (event counted as "no reference", excluded from stale measures).
- Confirmed: sgn * (ref - m0) >= 0.5 * |mid_i - m0|; otherwise reverted.
- Grouping into real-world events (clusters, the unit for errors): events of markets with the same event key that are
  within 60 s of each other chain into one cluster; events of different event keys in the same category whose t0 lie
  within 1 s of each other are also chained. Event key = gamma event slug where known; otherwise for sports-style slugs
  the slug cut after the date (`...-YYYY-MM-DD`); otherwise the market slug; otherwise the condition id.

## 4. Stale money from the book (confirmed events only)

- Book replay of the canonical token: last `book` snapshot (or the opening-state book) at or before the query time,
  plus all `price_change` rows after it up to the query time (new aggregate size per level; ordered by timestamp,
  row_ordinal).
- Stale levels at time q: for an up move, ASK levels with price p <= ref - 0.02 (buy at p, worth ref); for a down move,
  BID levels with price p >= ref + 0.02 (sell the token at p = buy the other outcome at 1 - p, worth 1 - ref).
  Profit per share = |ref - p| - fee(p), fee(p) = rate * p * (1 - p); dollars = shares * cost (p, or 1 - p).
  Only levels with profit > 0 after fee count.
- Delays d = 0, 0.25, 0.5, 1, 2, 5, 10, 30, 60, 120, 300 s after t0: stale shares, dollars, profit after fee standing.
- How stale orders ended (levels standing at t0): reduction of their size by t0 + 1, 5, 60 s; the part matched by
  trades at stale prices in the window (taker buys at p <= ref - 0.02 for up moves; taker sells at p >= ref + 0.02 for
  down moves, canonical-mapped) is "taken" (capped at the reduction), the rest "cancelled". New orders placed after t0
  at stale prices are counted in the standing totals but not in this split.
- Share gone in the first 1 s / 2 s = 1 - standing profit at d / standing profit at 0 (aggregated per family).

## 5. What a small order could take (UPPER BOUND: uses ref, i.e. the future, to choose the side)

- For order budgets of 20, 50 and 200 USD per event, at each delay d (0.25 ... 300 s) plus the taker delay L: walk the
  stale levels at t0 + d + L cheapest first, buy no more than the shown size, stop at the budget; profit after fee.
- Taker delay L: sports and esports 1 s except NBA (slug starts `nba-`, 0 s); crypto up/down (slug contains `updown`
  or `up-or-down`) 0.25 s; everything else 0. Markets without a slug use the category default (sports/esports 1 s).
- Per week = sum over events * 604,800 s / (number of processed hours * 2,960 s).

## 6. Real-time rule, no future (the only tradable number)

- Trigger at a trade print at time tau (canonical-mapped), with tau in [h0 + 40 s, h0 + 3000 s): the state at
  tau - 5 s is two-sided, spread <= 0.05, mid m0 in [0.05, 0.95], mid range over [tau - 35 s, tau - 5 s] <= 0.02;
  |p_tau - m0| >= 0.05; and at least one other trade in [tau - 3 s, tau) is also >= 0.05 off m0 in the same direction.
  Refractory 60 s per token.
- Action: at tau + d + L buy (cheapest first, shown size only) every offer of the outcome in the move direction at or
  below the trigger price + 0.01 (for a down move: buy the other outcome at <= 1 - p_tau + 0.01, i.e. sell into bids
  >= p_tau - 0.01), budget 20 or 50 USD.
- Mark: the token mid at tau + 600 s (two-sided, spread <= 0.10), or the resolution value if the market resolved
  before; also at resolution where the archive shows it within the hour. P&L after fee.
- Variants: the rule has ONE trigger; delays d = 1, 2, 5, 10, 30 s are its five variants (5 variants in total). The
  20 USD budget is the same order truncated, reported beside 50 USD, not a separate variant.
- Run on ALL triggers, including those whose move reverted.

## 7. Families (each market exactly one; rule applied in this order)

1. `mentions`: slug has a whole-word say/says/said/mention/mentions, or a gamma tag containing "mention".
2. Crypto and commodity up/down by slug: `<asset>-updown-<h>` -> `crypto_updown_5m_btc`, `crypto_updown_5m_alt`,
   `crypto_updown_15m_btc`, `crypto_updown_15m_alt`, `crypto_updown_1h`, `crypto_updown_4h`; assets xau/xag/wti/natgas
   -> `commodity_updown`; slugs with `up-or-down` in crypto category -> `crypto_updown_daily`.
3. Other crypto category: slug with "above" -> `crypto_above`; with "hit"/"reach"/"dip" -> `crypto_hit`; with
   "between"/"range"/"price-of" -> `crypto_range`; sub_tag pre-market or slug with fdv/launch/airdrop/token ->
   `crypto_launch`; else `crypto_other`.
4. Esports (category esports or slug prefix cs2/lol/dota2/val/ow/hok/r6): `esports_cs2`, `esports_dota2`,
   `esports_lol`, `esports_valorant`, `esports_other`.
5. Sports (category sports*): league from the slug prefix: nba/wnba -> `nba`; nfl; cfb; cbb/ncaab -> `cbb`; nhl;
   mlb; atp/wta/itf/tennis -> `tennis`; ufc/boxing/mma -> `combat`; cricket prefixes (cric, ipl, t20, odi, test, bbl,
   psl) -> `cricket`; golf/pga/f1/nascar/motogp -> `golf_motor`; slug without a date (`YYYY-MM-DD`) -> `futures`;
   other dated slugs -> `soccer_other` (football leagues and the rest). Market type from gamma `sportsMarketType`,
   or from the slug when missing: moneyline (moneyline, child_moneyline, *halftime_result, first_half_moneyline,
   tennis_completed_match, tennis_first_set_winner, tennis_set_winner, plain game slug), spread (*spread*,
   *handicap*), total (*total*, corners, o/u), prop (everything else: player props, exact score, btts, first to score,
   nrfi, methods of victory). Family = `sports_<league>_<type>` for nba, nfl, cfb, cbb, nhl, mlb, tennis,
   soccer_other; `sports_<league>` for combat, cricket, golf_motor, futures.
6. Weather: sub_tag highest-temperature -> `weather_temp_high`; lowest-temperature -> `weather_temp_low`; else
   `weather_other`.
7. `economy_fed` (economy category with fed/rates in sub_tag or slug), `economy_macro` (rest of economy).
8. Finance: slug with up-or-down/updown -> `finance_updown`; with above/close/hit/reach/high/low -> `finance_levels`;
   else `finance_other`.
9. Elections: sub_tag midterms -> `elections_us_midterms`; global-elections -> `elections_global`; else
   `elections_other`.
10. Pop culture: post/tweet counts (sub_tag tweets-markets or slug with tweets/posts) -> `culture_post_counts`; movies
    or box office -> `culture_movies`; music; awards; gaming -> `culture_music`, `culture_awards`, `culture_gaming`;
    else `culture_other`.
11. One family each for the remaining categories: `politics`, `geopolitics`, `world`, `tech`, `ai`, `science`,
    `business`, `earnings`, `other` (uncategorised/unknown).
12. Markets without a slug from any source: `<category>_noslug` (category from the archive index).

## 8. Fees and fills

- Taker fee per share rate * p * (1 - p), rebates 0, makers pay nothing.
- Rate per market: from 2026-11-20 23:59 UTC the rates of NOTES.md by family (BTC 5m/15m up/down 0.05; other crypto
  0.01; sports and esports 0.05; finance, tech, ai, elections, earnings, business, world, science, other 0.05;
  politics 0.01; economy 0.01; culture and post counts 0.01; weather 0.01; mentions 0.01; geopolitics 0); where the
  gamma listing gives a per-market rate (feeRate) for a non-crypto market it is used instead. Hours before
  2026-11-20 23:59 UTC use the measured pre-change rates (BTC 5m/15m 0.07, weather 0.05, economy 0.04, mentions 0.04,
  elections/finance/tech/ai 0.04) and the current rates elsewhere.
- Fills only against levels shown in the replayed book at the fill time, never more than the shown size; the fill time
  is decision time + taker delay.

## 9. Outputs and decision rule

- Per family: markets, repricing events (confirmed / reverted / no reference), events per week, clusters, stale profit
  standing at each delay (sum and per week), share gone in 1 s and 2 s, taken vs cancelled split, upper-bound capture
  for 20/50 USD at 1, 2, 5, 10, 30 s per week, real-time rule P&L for 20/50 USD at 1, 2, 5, 10, 30 s per week with a
  95% interval from a bootstrap over clusters (2,000 resamples), early and late parts separately.
- "Slow stale money" in a family = upper-bound capture of a 50 USD order at d = 5 s (+ L) >= 20 USD per week in BOTH
  the early and the late part, from >= 10 clusters in each part, with the largest cluster carrying <= 50% of the
  family total.
- "Tradable" = slow stale money AND the real-time rule at some delay >= 2 s has a positive late-part mean P&L per week
  whose 95% cluster-bootstrap lower bound is > 0, with >= 30 triggers in the late part. Five delays are tested, so a
  lone positive delay is reported as such and treated as weak.
- Attacks before any positive claim: look-ahead (only section 6 is tradable), mirrored double counting (one token per
  market by construction), impossible fills (shown size only, after delay), one cluster carrying the total, tiny
  samples, hour-boundary truncation, events without reference.
- Data quality: per file receive lag p50/p99, gaps between consecutive best_bid_ask rows over 10 s and 60 s, missing
  hours or files; cross-check of the archive trades of 20 random markets (chosen by a fixed seed among markets with
  >= 20 archive trades in the sample) against the Data API tape (`trades?condition=`): counts and size sums in the
  same window, timestamps offset.

## Addendum 2026-11-30 13:33 UTC (before any outcome statistic of the main sample was looked at)

The first launch of the main run (13:23-13:28 UTC, 16 hours) was stopped and its outputs deleted after the pilot hour
showed two code problems; the run restarts from zero with the corrected code. Nothing in sections 1-9 changes.
- `book` rows carry the venue time of the book's last change and can arrive hours later (pilot: 31 of 3,166 esports
  book rows had timestamps before the hour, receive lag up to 3.8 h). Snapshots are now placed at their receive time
  (timestamp + recv_lag_ms). Section 4 ("last book snapshot at or before the query time") is read on that clock.
- After a market's `market_resolved` message its book is not tradable: stale levels and fills at or after the
  resolution time count as zero (sections 4-6).
- Added a replay check per event: replayed best bid / best ask vs the `best_bid_ask` state at t0 and t0 + 5 s
  (column `chk`, 0-2); the share of full matches is reported under data quality. Pilot: 218 of 218 sports events
  matched at both points.
- Added ONE exploratory diagnostic, reported beside the protocol numbers and labelled exploratory: the same stale and
  upper-bound measures with the reference taken at t0 + 60 s instead of t0 + 600 s (`ref60`, confirmation by the same
  0.5 rule). Reason seen in the pilot: in live markets (in-play tennis and football) the 10-minute reference includes
  information that arrives after t0 (later points and goals), so "stale" orders by the protocol definition include
  orders that were fair at t0 and became mispriced only later. The protocol numbers stay the primary result and the
  decision rule of section 9 is applied to them unchanged; the 60 s diagnostic is used only to interpret them.
