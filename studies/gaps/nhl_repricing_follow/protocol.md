# Protocol: NHL match winner, follow the repricing (out-of-sample test of a post-hoc lead)

Written by the coordinator session on 2026-11-30 between 15:40 and 15:53 UTC (first commit `c93a26f`, 15:53:33 UTC;
only this header line was corrected right after it, see the git history of the file), before any hour outside 2026-11-20..29 was processed
for this rule. From the commit that carries this header the protocol is frozen: no changed thresholds, no added
variants, no changed decision rule. Ideas that come up later go to a section "Ideas, not tested" in results.md.

## Where the lead comes from and how far to trust it

The whole-exchange book sweep (`studies/gaps/exchange_sweep_books/`, 240 hours of 2026-11-20..29) found no stale
orders that a slow follower can take. Its independent audit (`audit.md`, check 7) ran one extra rule after looking at
the data: follow every repricing in the direction of the move. Over about 60 non-empty families that rule lost about
300k USD a week in total. One family was positive in both halves with an interval above zero: NHL match winner
(approximate fills, entry at mid + 0.01: +1,275 [224, 2,437] and +1,307 [254, 2,382] USD a week; +378 at mid + 0.03;
+61 without the three best games). With exact book fills on the five replayed NHL hours it made +353 USD from 99
events, 65 filled, one fill carrying +215 (`audit/summary_audit.json`, key `nhl_ml`).

This is a post-hoc result: one family out of about 60, found after looking, on ten days, sensitive to the entry cost,
valued at a mid price and not at an exit. Its expected value cannot be told from zero. The test below uses data the
rule has never seen.

## Question

Does the rule, exactly as the auditor ran it, make money after fees and after a real exit on NHL games outside
2026-11-20..29?

## Data

- Source: HF dataset `chitoyuuri/polymarket-l2-v3-1-archive` (PendulumFlow V3.1, CC BY-NC, research only; raw files are
  not kept and never go to git). Hour files `v3.1/<day>/<HH>/<day>T<HH>.sports*.parquet` and the hour's
  `opening_state` file.
- Markets: family `sports_nhl_moneyline` by the family rule of `studies/gaps/exchange_sweep_books/meta.py` (match
  winner markets of NHL games; no totals, spreads, props or futures).
- Out-of-sample sample (the only sample the verdict uses): every such market whose game was played between the first
  NHL game recorded in the archive and 2026-11-19 inclusive (UTC date of the scheduled start). For each game the hours
  from one hour before the scheduled start to four hours after it. Pre-season games are included and flagged.
- In-sample (never part of the verdict): 2026-11-20..29, used only for the reproduction gate below.
- Hours that cannot be downloaded after three polite attempts are listed in results.md; a 429 means back off.

## Reproduction gate (before any out-of-sample hour is processed)

Run the code on the five in-sample hours 2026-11-20T01, 2026-11-22T01, 2026-11-26T02, 2026-11-27T20 and
2026-11-27T22 with delay 5 s, 50 USD, valuation V_mid10. It must give 99 events, 65 filled and +353 USD in total
within 3% (per hour: 38.7, 20.7, 154.3, 91.4, 48.2). If it does not, find the difference first. The auditor's
`audit/recompute.py` may be read and reused: it is the reference implementation of the rule.

## The rule (identical to `audit/recompute.py`, lines 226-268)

Clock: receive time of the recording. Book: best bid, best ask and depth of the market's canonical token, replayed
from snapshots and price changes; check the replayed best prices against the recorded `best_bid_ask` rows at event
times and report the match rate (the gate is 97%).

1. Event. At a book update at time t_det the book is two-sided with spread at most 0.10. The state 5 s earlier is
   two-sided with spread at most 0.05 and mid m0 inside [0.05, 0.95]. |mid(t_det) - m0| is at least 0.05. The mid stayed
   within a 0.02 range over the 30 s before that earlier state. No event on this token in the previous 60 s.
   Primary sample: events whose first 0.01 move (t0) falls between 40 s and 3,000 s of its hour, as in the sweep.
2. Order. At t_det + D + L, where D is the reaction delay and L the market's taker delay (1 s on sports; the
   market's own value where the data has it), buy the side of the move, fill-and-kill, for a budget of B USD, at no more
   than the best price of that side at t_det plus 0.01. An up move buys the token's asks at or below best ask + 0.01. A
   down move buys the other outcome: the token's bids at or above best bid - 0.01, at a cost of 1 - price. Fills count
   only against the book as replayed at that moment, for no more than the shown size. No order if the market has
   resolved by then.
3. Fee. Taker fee rate x p x (1 - p) per share on every taker fill, entry and exit (the market's own rate where the
   data has it, otherwise 0.05). No rebates.
4. Valuations of a filled position:
   - V_exit10 (decision): at t_det + 600 s + L sell everything into the book with no price limit, walking the levels
     shown at that moment, and pay the taker fee. Shares the book cannot absorb are held to resolution. If the market
     resolved before that moment, the value is the resolution value and there is no exit fee. If the exit moment falls
     beyond the hour file, read the next hour.
   - V_mid10 (continuity with the audit): mid at t_det + 600 s, or the resolution value.
   - V_hold: hold to resolution, 1 or 0 by the market's result.

## Variants (all are run and all are reported; nothing else is run)

D in {1, 2, 5, 10, 30} s; B in {20, 50} USD; three valuations. That is 30 cells. The decision cell is D = 5 s,
B = 50 USD, V_exit10.

Reported next to them, without any role in the verdict: the same cells with events of all times (hours stitched);
the fade control (same events, opposite side); the split by price of the bought side (at or below 0.50 / above 0.50);
the split by direction; the fill rate and the P&L of the same events at an assumed full fill; per-day and per-game
tables; the reproduction gate numbers; the in-sample ten days with the same code.

## Statistics

The unit is the game: all events of both tokens of one game form one cluster. Intervals: bootstrap over games, 2,000
resamples, 95%. Halves: the out-of-sample games sorted by start time and split at the median game. USD a week = total
divided by the number of calendar weeks from the first to the last out-of-sample game.

## Decision rule (decision cell only)

- PASS, all five: (a) at least 150 filled events from at least 40 games; (b) total net P&L above zero with the
  bootstrap lower bound above zero; (c) both halves positive; (d) no game carries more than 25% of the total;
  (e) the total without the three best games is above zero.
- FAIL: (a) holds and the total is zero or negative. The lead is closed; no forward log, no money.
- INCONCLUSIVE: anything else. The forward log below decides by the same five conditions.

A PASS does not allow money. It allows the forward stage and, after it, a live micro-stage only with the owner's
written word, a funded account and limits written into `docs/forward-tests.md` first.

## Forward stage (zero money, Mac in Serbia, starts with the games of 2026-12-01 UTC)

A recorder subscribes to every NHL match winner market from 30 minutes before the scheduled start to the resolution
and stores the full book stream and trades on the receive clock. The same rule is evaluated on the recording by code
written independently of this study's code. Stop at 150 filled events or 40 games, or at a paper loss of 150 USD in
the decision cell. The verdict uses the same five conditions. The forward stage runs unless the out-of-sample test
ends in FAIL.

## What would make the result untrustworthy (to be checked and reported)

Look-ahead in the event or the order (anything that uses data after t_det + D + L for the decision). Fills against
orders that were not in the book at that moment (replay errors). One game or one fill carrying the total. A fill rate
that depends on the outcome (filled when the move reverses, unfilled when it continues): report P&L of filled and
unfilled events at an assumed fill. Pre-season or thin games carrying the total. Any difference between the code used
for the gate and for the out-of-sample run.
