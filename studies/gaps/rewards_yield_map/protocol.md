# Protocol: liquidity rewards after the pool increase of 25-27 November, all rewarded markets, 200-dollar account

Written by the coordinator session on 2026-11-30 before any fill, reward share, markout or account number of this
study was computed. From the commit that carries this file the protocol is frozen: no changed thresholds, no added
variants, no changed verdict rule. Ideas that come up later go to "Ideas, not tested" in results.md.

## Why

Every taker rule the lab tested loses to faster traders. Liquidity rewards are the one mechanism of the exchange in
which a slow small account is not at a disadvantage: resting two-sided quotes near the midpoint are paid daily from
a pool, and makers pay no fee. What is known:

- The snapshot screen of 2026-11-27 (`catalog/raw/r3_structure.md`, section 2): 8,802 markets with an active pool,
  144,132 USD a day in total, most pools re-issued on 25-27 November. With 200 USD of two-sided quotes the credited
  reward per market per day was 1.74 / 3.37 / 11.73 USD (pessimistic / central / optimistic median). Under the
  "quiet pool" rule the makers in aggregate kept +0.61% a day on in-band depth after the 1-hour markout. One book
  snapshot per market, a few days of fills, no small-maker fill model.
- The books study on October temperature markets (`studies/gaps/weather_rewards_quoting/`): inconclusive in October,
  nothing at today's weather rates; adverse selection of 1.4-1.9 cents a share; the 1-dollar minimum payout removes
  most of what a 200-dollar account earns in 10-dollar pools.

Not measured: what the minimum two-sided quote earns, minute by minute on real books, in the pools as they are after
25-27 November, across all families, with fills taken from real prints. This study measures that.

## Question

After 25-27 November, does a 200-dollar account that rests two-sided quotes in rewarded markets end the day with
more money than it started, after the losses on its fills? In which markets and families, and how many dollars a day?

## What is fixed elsewhere and only referred to here

The mechanics of `studies/gaps/weather_rewards_quoting/protocol.md`, sections 4.2 (book replay, mirror, quality gate,
tick), 4.3 (reward score, adjusted midpoint, competitors' bound C, our score, one sample a minute at t_m + 30 s,
income R / 1440 x share, 1-dollar minimum per market per UTC day), 4.4 (quotes, inventory and pair rules, capital)
and 4.5 (prints, fill models P and O, marks, settlement) apply unchanged unless a line below says otherwise. Its
code (`s3_build.py`, `s4_sim.py`) may be read and reused; pitfalls of the archive are in
`studies/gaps/nhl_repricing_follow/NOTES_IMPL.md` and `studies/gaps/leads_archive_replay/lead1/NOTES_IMPL.md`
(row_ordinal is numbered per event type: order by venue timestamp). Tables are written with an explicit schema.

## Data

- Books and prints: HF `chitoyuuri/polymarket-l2-v3-1-archive` (CC BY-NC, research only, raw files never kept and
  never in git), hours 2026-11-26T00 .. 2026-11-29T23 plus the published hours of 2026-11-30 (marks only).
  Only the category files that contain universe markets are downloaded.
- Reward parameters: two snapshots of `GET https://clob.polymarket.com/rewards/markets/multi`: the lab's snapshot of
  2026-11-27 15:40 UTC (`data/r3/reward_markets_all.json`) and a new one taken at the start of this study (saved next
  to it with its time). For market m and UTC day D the rate, minimum size and band are: the new snapshot's, if its
  `start_date` <= D; otherwise the 27 November snapshot's, if its `start_date` <= D; otherwise unknown, and the
  market-day is out of the universe. A re-configuration is taken to start at 00:00 UTC of its `start_date`. The
  share of the pool whose rate on a day rests on the older snapshot is reported.
- Market facts (tokens, tick, outcome, closed time, event, tags): gamma, closed markets included.
- Requests: neutral User-Agent `research-probe/1.0` everywhere; documented limits respected and at most 1 request
  per 2 s per public API host unless its documentation allows more; archive downloads at most 2 in flight;
  a 429 means pause 90 s and continue at the same or a lower rate; a 403 is final. No logins, no keys, no orders.

## Universe

A market-day (m, D), D in 2026-11-26 .. 2026-11-29, is in the universe when the rate known for it is at least
20 USD a day and the minimum two-sided quote costs at most 200 USD (minimum size x (YES bid + NO bid) at the first
valid minute of the day). Family of a market: `studies/gaps/exchange_sweep_tapes/families.py`, plus one family
`ornn-gpu` for markets whose question contains "Ornn" (checked before the family rule). Cluster = gamma event.
Choice period: 26-27 November. Reporting period: 28-29 November.

## Quoter (per market, one state machine over the four days)

Size on each side = the minimum size in force. Placements (four): k = 0, 1, 2 ticks behind the best bid of each side
(as in the weather protocol), and "half band": each bid at distance v / 2 from the adjusted midpoint, rounded to the
tick away from the midpoint, whatever the best bid is. Fill models (two): P and O. Eight variants, all reported.
Inventory, pairs, refresh once a minute and capital as in the weather protocol.

Marks of a fill: mid 5, 30 and 120 minutes later; settlement if the market resolved with a 0/1 result by the time of
the study; and the last valid mid at or before 2026-11-30 05:00 UTC ("end mark"). Net of a market-day = reward of
the UTC day after the 1-dollar rule + result of that day's fills at settlement, or at the end mark where the market
has not resolved. Both parts are reported separately everywhere.

## The 200-dollar account (decides the verdict)

Fixed on the choice period only: the placement = the one with the highest mean net per market-day in the choice
period under fill model P; a family is excluded when its choice-period net under model P is negative. Simulation on
the reporting period under both fill models, budget 200 USD, no compounding, reserve per market = minimum size x
1 USD, every minute: drop markets that left the universe; fill free capital greedily by estimated reward per reserved
dollar from information available at that minute (rate x share at t_m / reserve), markets with unpaired inventory
first; unpaired inventory stays and its cost stays locked. The 1-dollar rule applies per market per day. Reported:
dollars a day and percent a day on 200 USD, reward and fill result separately, markets and market-days quoted, fills,
pairs completed, worst day, the same on the choice period for reference.

## Verdict (nothing else decides)

- CANDIDATE: in the reporting period the account's net is positive under BOTH fill models, its reward after the
  1-dollar rule is at least 1 USD a day, and the net per market-day of the chosen placement over the whole universe
  in the reporting period is positive with t above 2 by event on at least 100 market-days under model P.
- NO EDGE: the account's net is negative under both fill models, or its reward after the 1-dollar rule is below
  1 USD a day.
- INCONCLUSIVE: anything else.

A CANDIDATE allows no money. It allows a paper quoter on live books and, after the owner's word and a funded
account, one live measurement of the minimum quote in at most three markets with a loss limit written first, whose
purpose is to read the reward actually paid.

## Reported besides the verdict (all of it; nothing else is run)

The map: per family and per market, pool a day, competitors' in-band score (median over valid minutes), share and
reward of the minimum quote (pessimistic bound C and the one-maker sensitivity C'), share of market-days under
1 USD, fills a day and markouts per share (5, 30, 120 min, settlement or end mark) with t by event, net per
market-day and per dollar of capital-day for the eight variants; the same split by rate class (20-50, 50-200,
above 200 USD a day), by 24-hour volume class and by minimum size; the "quiet pool" rule of the 27 November screen
(rate at least 100 USD a day, 24-hour volume under 5,000 USD) as one pre-named class; the 20 markets with the
highest net per dollar in the choice period and what they did in the reporting period.

For information, from public profile data: daily reward income and trade result of the 45 wallets in
`data/r3/reward_wallets.json` for 15-30 November.

## Checks that decide whether the numbers can be trusted (reported)

- Recording gaps. Some markets in this archive have hours with no rows although they traded (seen in BTC 5-minute
  markets in August and September). For a random sample of 40 universe markets (seed 7), the archive's prints are
  compared with the Data API tape of the same days (count and prices). If more than 10% of sampled market-days miss
  prints, the fill results are reported as not trustworthy and the verdict is INCONCLUSIVE.
- Book quality gate of the weather protocol (rebuilt best prices equal the feed's): share of invalid minutes.
- Reward share in [0, 1]; a market-day's income never above its daily rate.
- Realised YES win rate of fills priced 0.40-0.60 where resolved.
- Look-ahead: quotes placed at t_m use the book at t_m; parameters of day D only from snapshots as stated above.

## What public data cannot tell (to be repeated in the results)

Queue position (models P and O bracket it); which maker owns which order (hence the bound C); whether rewards under
a dollar are cut per market or per account; the exact sampling instants; whether the pool is paid as configured to a
new small account (only a funded account can read that); how competitors react to a new quote; rates between the two
snapshots where a configuration changed twice.
