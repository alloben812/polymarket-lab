# R3-02, addendum 1. The same resting bid for larger accounts: yield on capital

Written by the coordinator on 2026-12-01 02:51 UTC, after the main run was accepted (KILL for an account of 200 USD: 0.78 USD a
day at 0.990; audit WEAKENED) and before any number for another account size was computed. Frozen from the commit that
carries this file. `protocol.md` is not edited and its verdict stands. This addendum gives no KILL or CANDIDATE for
the registry entry; it gives a label for the owner's risk matrix.

## Why

In the main run the account of 200 USD took 556 of 4,932 placed orders at 0.990 and skipped 4,376 because its capital
sat in unfilled orders; 4 orders were filled, and the winner was read wrongly once in 4,957 events. The question left
open is what the same rule pays per dollar when the account is large enough to stand in more markets at once.

## Data

Only what the main run left on disk: its event records and order tables (`out/`, `data/r02_sports_postgame_bid/`), the
archive prints of the processed hours and the data-API tapes it downloaded. Nothing is fetched.

## Rule

- Events, the side, the placement checks, the queue rule, the fills, the order end and the result of a fill are those
  of `protocol.md`, unchanged. One order per event and level.
- Accounts: 1,000, 5,000 and 20,000 USD, and an account without a capital limit. Order size 50 USD and 200 USD.
  Levels 0.990, 0.995, 0.997, 0.999. Each (account, size, level) is its own cell with its own capital.
- Two readings of the tape, both computed:
  - T1: archive prints only; every order ends at the latest at the end of its recorded hour (the main run's reading).
  - T2: archive prints inside the hour and data-API trades after it, as `protocol.md` describes, with the match check
    of the tape redone with a 5 s window instead of 2 s (the audit found a steady offset of about 2 s between the two
    clocks). T2 is valid if at least 90% of data-API trades inside the coverage match an archive print on the 20
    validation markets at 5 s; if not, T2 is reported as information only and T1 decides.
- Capital of a cell: committed = reserved amounts of open orders + cost of filled shares not yet paid; an order is
  taken only if the account's free capital covers it; peak capital = the largest committed amount over the sample.
- USD a day: as in the main run (Part S and Part F scaled separately, then summed). Yield = USD a day divided by the
  account size; for the unlimited account, divided by its peak capital.

## Numbers (per cell, for the reading that decides)

- A1: USD a day and yield in percent a day.
- A2: orders taken, orders with a fill, filled USD, peak capital, the share of orders skipped for capital.
- A3: losing fills and their cost (all are in A1).
- A4: A1 in the chronological halves of the alive events.

## Label

"WORTH A PAPER RUN" if some cell with an account of 1,000 USD or more has a yield of at least 0.10% a day, at least 30
orders with a fill, and both halves above 0. "NOT WORTH IT" if no cell reaches 0.05% a day. "UNCLEAR" otherwise, or
if fewer than 30 orders with a fill exist in every cell.

## Also reported

The same for the 200 USD account as a check against the main run (it must reproduce 0.781 / 0.601 / 0.434 / 0.254 at
50 USD under T1); yield by family and by Part S and Part F; how much of the result comes from left-open events at the
start of an hour; time from the order to the first fill and to the return of capital; what one wrong reading costs
against a day's result; the top 1, 3 and 10 games' share of the net; bootstrap over games (2,000 draws, seed 7).

## Traps

Left-open events put many orders at the start of an hour: peak capital is set there. A large account's own orders
lengthen the queue for nobody but itself, yet more than one order of ours in a market is not allowed. The queue rule
ignores cancellations ahead of us, which is conservative; it also ignores that sellers may not hit a bid at all once
the market resolves quickly. The scaling of Part S by candidate hours stays as in the main run. Fills are few: every
yield carries a wide interval, and it is printed.
