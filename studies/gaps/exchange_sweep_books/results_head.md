# Results: exchange sweep from the book (every market, every repricing)

**Verdict: no slow stale money for a slow follower, anywhere on the exchange.** Over 240 hours (20-29 Nov 2026),
all 423,318 recorded markets and 97,731 repricing events, there is no family where a program that reacts a few
seconds after a public signal can take stale orders profitably. The book does show orders still standing 5 s and
more after a repricing at prices that later prove wrong, but only in markets where news keeps arriving (in-play
tennis, football, US college and pro sports, esports, 5- and 15-minute crypto up/down). There the "stale" stock grows
with the delay instead of shrinking, falls by about 80-85% when the reference is moved from 10 minutes to 60 seconds
after t0, and the only real-time rule (follow a visible two-print move) loses money after fees in 27 of the 28 families
where it fires often enough to judge. In markets where information arrives once (weather reports, AI leaderboards,
macro numbers, geopolitics, politics, elections, mentions) the stale orders are gone in 1-2 s (weather 98% in 1 s,
AI 96%, geopolitics 79%) and the totals are small. The one family that formally passes the protocol's "tradable" test
(Dota 2 match markets, late part only) is zero in the early part, is as good at 30 s as at 2 s (momentum, not
staleness), and five trades carry 76% of its profit; it is reported as a weak, unconfirmed result.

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
