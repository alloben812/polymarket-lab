# Live measurement of liquidity rewards: addendum 2 (2026-12-01)

Written by the coordinator before any live order. It corrects the choice of market A in `protocol.md`. The session,
the money limits and the decision rule of `protocol.md` and the second reading of `addendum_1.md` stay as they are.

## Why

Two facts found on 2026-12-01 after `protocol.md` was frozen:

- The six-hour report of the control paper account (no temperature markets, 00:00-06:00 UTC, model P) splits its
  formula reward by the book at the minute of the quote: 103.51 USD came from quotes in books wider than two reward
  bands and 10.94 USD from books not wider than two bands. The phenomenon under test lives in wide books.
- `protocol.md` asks for a market A that passes the program's checks (adjusted spread at most two bands) and has an
  others' in-band score of zero. The two conditions exclude each other: when the best levels of at least the minimum
  size are within one band of the midpoint they score. As written, market A cannot exist.

## Market A, corrected

Market A is chosen at T0 from the current paper basket of the other window among the markets that meet all of:

- on the reward list with a rate of at least 50 USD a day in force on the day of T0;
- ends 7 or more days after T0; not sports, esports or temperature;
- the others' in-band score is zero at T0 by the lab's own reading of the public book, and the venue's own
  competitiveness figure for the market is zero in the reward list read at T0;
- a two-sided book exists (at least one level of the minimum size on each side), however wide;
- the worst case of its minimum quote (the larger of the two sides at the quote prices) is at most 12 pUSD.

Among these the three youngest by creation time are taken, and of the three the one with the earliest end date is
market A (a fill then locks money for the shortest time). If no market meets the conditions at T0, the start waits;
the conditions are not relaxed.

The quote in market A follows the same rule as everywhere else and as the paper quoter: minimum size, both sides,
half the reward band from the adjusted midpoint, rounded away from the midpoint. The program's refusal of books wider
than two bands is waived for market A only, by an explicit per-market setting in the configuration; for at most one
market of a session; every cap stays as it is. The program version that carries this setting must pass an
independent review before the session.

Market B (the control) and market C stay as `protocol.md` defines them: books not wider than two bands.

## What this changes in the risk

In a wide book the midpoint is not a price anybody trades at, and the quote is the best bid on both outcomes by a
wide margin. A fill on one side is likely to be a loss of most of that side's cost. The worst case is unchanged and
is enforced by the program: at most 12 pUSD in market A (one fill per side, no re-entry on a filled side) inside the
30 pUSD of the session. The report states for market A, apart from the rest: the fills, what each bought position
could be sold for at +5, +30 and +120 minutes, and what stays locked until the market's end date.

## What the first six hours of paper already say about wide books (context, not a result of this measurement)

Control paper account, model P, 00:00-06:00 UTC: 12 fills, 10 positions left for 101.40 USD of cost; at the end of
the window only 3 of the 10 had any bid to sell into (exit prices 0.33, 0.39 and 0.195 against purchases at 0.45,
0.61 and 0.30: a loss of 2.40, 4.40 and 5.24 USD). The paper result at the midpoint (-14.26 USD) therefore does not
show what the positions bought in wide books are worth; 7 of the 10 had no bid at all.
