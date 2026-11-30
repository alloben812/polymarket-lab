# Addendum 2 to the football check: what a signal is worth when it comes before the market's first move

Written by the coordinator session on 2026-11-30 at 22:13 UTC, after the results and the audit of addendum 1 were read
(they are the reason for it) and before any number of this addendum exists. `protocol.md` and `addendum_1.md` are
not changed. From the commit that carries this file the addendum is frozen. It has no PASS / FAIL: it measures the
size of a prize.

## Why

Addendum 1 measured buyers who act 5 s or more after the first print of a jump. Without a signal they lose about
10 cents per dollar. Even an oracle who knows that the move holds for ten minutes keeps only +3.7 cents per dollar
with 50 USD orders and nothing with 5,000 USD. The audit of addendum 1 looked at 21 events before the first print:
ten seconds before it the side of the move paid about 55 cents per dollar, and one millisecond before it the price
was already gone, because quotes move before trades. The owner's system is exactly a signal that comes before the
market. This addendum measures on all events how much such a signal is worth, by how early it is and by order size,
and how long before the first trade the quotes start to move.

## What is computed (same events, books and out-of-sample matches as addendum 1; in-sample separately)

Events and t0 (the first print that deviates from the stable level by at least 0.03) as in addendum 1.

1. The market's own first reaction. For every event: tq = the earliest moment in [t0 - 120 s, t0] from which the best
   ask of the side of the move stays at least 0.02 above its value at t0 - 120 s until t0, or the ask side of that
   side is empty until t0. If there is none, tq = t0. Reported: the distribution of t0 - tq (median, quartiles, share
   of events with more than 1 s, 3 s, 10 s), by family and by phase of the match.
2. Buyers who are early. The order is matched at t0 - X, X in {120, 60, 30, 10, 3, 1, 0.001} s (the order was sent
   one matching delay earlier; both moments are reported).
   - E0, "knows what happened": buys the side of the move (the direction as the main protocol finds it at t0 + 5 s).
   - E1, "knows what happened and that it stands": the same, only for moves that still hold 600 s after t0.
   - E2, "knows the result": buys the side that the official result pays.
3. Order: fill-and-kill for B USD, B in {50, 500, 5,000}, walking the asks of the bought side from the best ask.
   Two caps, both reported: best ask + 0.02 (as in addendum 1) and best ask + 0.10 (a buyer who knows pays up).
   E2 also never pays above 0.97. Fee as in the main protocol. The liveness condition of the main protocol applies
   at the order moment.
4. Value: by exit (sell into the book at t0 + 600 s + matching delay, fee paid) and by hold (official result) for
   E0 and E1; by hold for E2.

## Reported

For each buyer, lead, size and cap, for each family and pooled: events tried, orders filled, dollars filled against
dollars sent, mean price paid against the best ask at the order moment and against the stable level L, result per
event, per dollar filled and per week (scaled as in the main protocol), 95% intervals by bootstrap over matches,
the result without the five best matches. One table "how much of the prize is left" by lead time, from 120 s
before the first print to 120 s after it (the after-part is taken from addendum 1). For E0: the share of events
where the move is real and the precision a real signal needs to break even at each lead and size.

## What this cannot tell

The lead is measured against the market's own first print, not against the event in the real world: the data does
not hold the moment of the goal. Who has such a lead, and from which source, is a separate question. Market makers
may pull their quotes faster when a real order arrives; a recorded book cannot show that. Orders of 5,000 USD against
resting depth of a few thousand dollars are an upper bound on what was there, not a forecast of a fill.
