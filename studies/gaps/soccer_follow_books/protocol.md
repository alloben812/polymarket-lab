# Protocol: football match result, follow the jump (the two tape candidates checked on recorded order books)

Written by the coordinator session on 2026-11-30 before any hour of the archive was read for this rule. From the
commit that carries this file the protocol is frozen: no changed thresholds, no added variants, no changed decision
rule. Ideas that come up later go to "Ideas, not tested" in results.md.

## Where the candidates come from and how far to trust them

The interim table of the tape sweep (Codex, journal 20261130-1947Z, ranks 1-114 of 82 families, 90 days) has two
families that pass the pre-registered rule of `studies/gaps/exchange_sweep_tapes/protocol.md`: `soccer-top-ml`
(+55.03 USD early half, +78.36 late, 63 clusters) and `soccer-other-ml` (+13.18 and +68.52, 60 clusters), both for
rule R1 at a 5 s delay with a 50 USD order that gets half of each print. Three reasons not to trust them yet:
the tape shows what other takers got, not what a late order would get; the frozen event definition lets a print
between the 5th and the 10th second decide whether the event exists, although the order is sent at the 5th; and the
book sweep of 20-29 November (`studies/gaps/exchange_sweep_books/results.md`, Table C) found the follower rule in
football match-result markets negative (about -900 to -1,800 USD a week). The same kind of rule lost 7,340 USD on
408 NHL games (`studies/gaps/nhl_repricing_follow/`).

## Question

Does rule R1, with the event decided only from what is known at the decision moment and the order filled against the
recorded book, make money after fees and a real exit, on football matches the tape sample did not contain?

## Data

- Books and prints: HF `chitoyuuri/polymarket-l2-v3-1-archive` (CC BY-NC, research only; raw files never kept, never
  in git), files `v3.1/<day>/<HH>/<day>T<HH>.sports*.parquet` and the hour's `opening_state`.
- Families: `studies/gaps/exchange_sweep_tapes/families.py`, families `soccer-top-ml` and `soccer-other-ml`, on the
  lab's gamma listing (`data/gaps_calibration_map/listing/`) and a fresh gamma pull where the listing lacks a field.
- In-sample (never part of the verdict): every match (gamma event) with at least one market in
  `studies/gaps/exchange_sweep_tapes/sample_full.json.gz` (ranks 1-150 of the two families).
- Out-of-sample (the only sample the verdict uses): matches of the two families with no market in that file, start
  time 2026-08-18 .. 2026-11-29.
- Hours: an hour is a candidate when at least 5 out-of-sample matches are in play in it (start <= hour end and
  start + 135 min >= hour start). Candidate hours are processed in the order of sha1(hour tag) until the time
  budget ends; a partial run is then a random sample of hours. In each processed hour every market of the two
  families is replayed (in-sample ones are reported separately). If the exit moment of a position falls into an
  hour that was not processed, that hour is downloaded for the exit.
- Requests: neutral User-Agent `research-probe/1.0`; one archive download in flight; a 429 means pause 90 s and
  continue; a 403 is final; gamma at most 1 request per 2 s.

## The rule

Clock: receive time of the recording (`timestamp + recv_lag_ms`). Prints: `last_trade_price` rows of the market,
each mapped to the implied price of outcome 0 (a print on the other token at q counts as 1 - q). Book: replayed from
snapshots and price changes in venue-timestamp order (row_ordinal is numbered per event type), mirrored where the
archive stores one token; replayed best prices are checked against the recorded `best_bid_ask` rows at order
moments (gate 97%; below it the result is INCONCLUSIVE).

1. Stable level. For a print at time t the pre-window is the prints in [t - 300 s, t). It is stable when it holds
   at least 5 prints and max - min <= 0.04. L = its median; 0.05 <= L <= 0.95 is required.
2. Start. t0 = the first print whose implied price differs from L by at least 0.03 after a stable pre-window.
3. Decision at t0 + D. The event exists only if a print in [t0, t0 + D] differs from L by at least 0.10; the
   direction is the sign of the most extreme deviation among the prints in [t0, t0 + D]. Nothing received after
   t0 + D is used. After an event the next event of the same market can start only after t0 + 600 s; a start that
   did not become an event blocks nothing.
4. Order. At t0 + D + the market's matching delay (gamma `secondsDelay`, 1 s where absent) buy the side of the move,
   fill-and-kill, for B USD, at no more than the most extreme implied price of the move among the prints in
   [t0, t0 + D] (converted to the bought side). An up move buys outcome 0 at its asks; a down move buys the other
   outcome through outcome 0's bids at 1 - price. Fills only against the book as replayed at that moment, for no
   more than the shown size. No order if the market has resolved by then. A market must have had at least one row
   received in the 60 s before the order (the recording is alive), otherwise the event is dropped and counted.
5. Fee: rate x p x (1 - p) per share on every taker fill, entry and exit (gamma's rate for the market, 0.05 where
   absent). No rebates.
6. Valuations: V_exit10 (decision): at t0 + 600 s + matching delay sell everything into the book with no price
   limit and pay the fee; what the book cannot absorb is held to resolution; a market resolved before that moment is
   valued at its result with no exit fee. V_mid10: mid at t0 + 600 s. V_hold: 1 or 0 by the official result.

## Variants (all are run and reported; nothing else is run)

D in {1, 2, 5, 10} s; B in {20, 50} USD; three valuations: 24 cells for each family. The decision cell is D = 5 s,
B = 50 USD, V_exit10. Reported next to them with no role in the verdict: the in-sample matches with the same code;
the fade control (same events, opposite side); the fill rate and the result of unfilled events at an assumed full
fill at the limit; the split by entry price (at or below 0.50 / above); per-match and per-day tables; the two
families pooled.

## Statistics

Unit = the match: all events of all markets of one gamma event form one cluster. Intervals: bootstrap over matches,
2,000 resamples, 95%. Halves: out-of-sample matches of the processed hours sorted by start time, split at the
median. USD a week = total x (candidate hours / processed hours) / weeks from the first to the last candidate hour.

## Decision rule (decision cell, each family on its own)

- PASS, all five: (a) at least 150 filled events from at least 40 matches; (b) total net result above zero with the
  bootstrap lower bound above zero; (c) both halves positive; (d) no match carries more than 25% of the total;
  (e) the total without the three best matches is above zero.
- FAIL: (a) holds and the total is zero or negative. The candidate is closed.
- INCONCLUSIVE: anything else.

A PASS allows no money. It allows a recording of live matches from the Mac with the same rule evaluated by other
code, and money only after that, the owner's word and limits written first.

## What would make the result untrustworthy (to be checked and reported)

Anything received after t0 + D used for the event or the limit. Fills against orders that were not in the book.
Recording gaps (markets without rows). One match or one fill carrying the total. A fill rate that depends on what
happens next (filled when the move reverses): report filled against unfilled at an assumed fill. A family rule that
puts another sport or a non-result market into the sample. Any difference between this file and the code.
