# Addendum 1 to the football check: what a buyer with a signal gets, by delay and by order size

Written by the coordinator session on 2026-11-30 at 21:36 UTC, before the
coordinator had seen any event, fill or result number of this study. `protocol.md` is not changed (sha256
16661139de7a92cf9016a3143b9e71c61429a4526346c668ea41209d107f3a6d). From the commit that carries this file the
addendum is frozen. It has no PASS / FAIL: it measures the size of a prize.

## Why

The owner's system is not a follower. It gets a signal that tells what happened, and puts the bet before the market
has finished moving. The main protocol tests a buyer without a signal (he follows every jump). The final tape table
(Codex, 82 families) shows that in football most of the money made by buyers after a jump is made tens of seconds and
minutes after it starts, when the jump holds. That number uses hindsight and prints of other takers. This addendum
measures the same thing on recorded books, with real depth: what a buyer gets who knows that the jump is real, how
that depends on the delay of his signal and on the size of his order, and how good the signal has to be.

## What is computed (same events, same books, same out-of-sample matches as the main run; in-sample separately)

Events: the events of the main protocol found at D = 5 s (the event exists from prints received by t0 + 5 s).

Buyers:
- B0, no signal: buys the side of the move after every event.
- S1, "the move is real": buys the side of the move only when the mid of the market 600 s after t0 is still at least
  0.10 beyond the old level L in the direction of the move (or the market has resolved in that direction by then).
- S2, "the result is known": buys the side that the official result of the market pays, after every event, whatever
  the direction of the move.

Order: at t0 + D + matching delay, fill-and-kill for B USD, walking the asks of the bought side from the best ask up
to best ask + 0.02 (for S2 also not above 0.97). Delays D in {5, 15, 30, 60, 120} s. Sizes B in {50, 500, 5,000} USD.
Fee as in the main protocol. The liveness condition of the main protocol applies at the order moment.

Value: B0 and S1 by V_exit10 (sell into the book at t0 + 600 s + matching delay, fee paid) and by V_hold (official
result); S2 by V_hold.

## Reported

For each buyer, delay and size, for each family and pooled: events tried, orders filled, dollars filled against
dollars sent (capacity), mean price paid against the best ask at the order moment (slippage by size), result per
event and per week (scaled as in the main protocol), result per dollar filled, intervals by bootstrap over matches.
For S1: the share of events where the move is real, the mean gain on real moves and the mean loss on the others (from
B0), and from them the precision a real-world signal needs to break even at each delay and size:
loss / (gain + loss). The split by the kind of moment where it can be told from the data: the last event of a market
before its resolution against earlier events.

## What this cannot tell

S1 and S2 are oracles: they know the next ten minutes or the result. A real signal (a score feed, an official
page, a broadcast) is late by its own delay and wrong some of the time; the table shows what it would have to beat.
"The move holds for ten minutes" is not the same as "the goal stands": a later goal of the other side turns a real
move into a lost one. A resting quote of 5,000 USD that others see is not in recorded data.
