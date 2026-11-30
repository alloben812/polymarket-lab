# RND1-05M. Quoting around the known value in rewarded markets that are already decided (maker leg)

Common rules: `../COMMON.md`. Follow-up of RND1-05 (`../r05_decided_rewarded/`), written by the coordinator on
2026-11-30 after its taker leg was accepted (nothing to take: asks of the winner vanish before the public time) and
before any number of the maker leg was computed. Frozen from the commit that carries this file.

## Question

RND1-05 found that about 23 rewarded market-days a day stay on the reward list after their outcome is decided (pool
1,097.75 USD a day; 457.75 USD a day for the US temperature markets it could label). What would a minimal two-sided
quote around the known value collect by the reward formula in those minutes, who else stands there, and what does a
wrong label cost?

## Data (on disk; nothing is downloaded)

- The labels of RND1-05: `../r05_decided_rewarded/out/labelled_marketdays.csv` and its scripts; only the scored
  market-days (US daily highest temperature with a gamma record; 49 market-days in 38 markets).
- The order-level extracts, the minute tables, the reward parameters (rate, band v, minimum size, tick) and the reward
  allocation code of `studies/gaps/rewards_yield_map/` (the main run's score and allocation functions are used
  unchanged; the executor names them in NOTES_IMPL.md).

## Rule

- Window of a market-day: from the decided time T + 60 s (T as RND1-05 defines it) until the earlier of the end of
  that UTC day, the market's close, and its removal from the reward list.
- Our quote, minimum size on each side, replaced every minute on the book visible at that minute:
  - bucket labelled dead (its "Yes" loses): bid "Yes" at one tick; ask "Yes" at one tick + w;
  - bucket labelled certain (its "Yes" wins): ask "Yes" at 1 - one tick; bid "Yes" at 1 - one tick - w;
  - w = the largest multiple of the tick that is at most min(v, 0.03) and at least two ticks.
- Score and reward: the adjusted midpoint is computed from the recorded book with our two orders added; our score and
  the others' score by the reward formula, with the two-sided requirement at midpoints outside 0.10-0.90; the minute's
  reward by the main run's allocation.
- Fills: a print at or through one of our prices fills that order for min(print size, our size). A filled order is
  placed again the next minute. Each fill is valued at the label and, separately, at the settlement.
- Collateral: the minimum size in USD per market while its window is open (a full set is split to hold both tokens).

## Deciding numbers

- D1: the model reward in USD a day, all scored market-days of 27-29 November, divided by 3 days.
- D2: the median over windows of our share of the minute's pool, and the share of window minutes where the others'
  in-band score is 0.
- D3: the reward of D1 per USD of peak collateral, a day.
- D4: the result of all fills valued at the settlement, USD a day.

KILL if D1 is under 5 USD a day, or the median share in D2 is under 5%, or D3 is under 0.02, or D1 + D4 is at or
below 0. CANDIDATE if none fires. INCONCLUSIVE if fewer than 30 scored market-days have book data in their window.

## Also reported

By station and by bucket type (dead, certain); the others' score before and after T (do farmers leave or stay);
the same with T + 600 s; the pool that is left in the window as a share of the day's rate; the number of fills by side;
what one wrong label costs (the collateral of that market).

## What each outcome means

CANDIDATE: the next step is a funded check, with the owner's word, that the venue pays the reward on a decided market
(one market, minimum size). No money before that. KILL: the maker leg is closed for this family.

## Traps

Whether the venue pays rewards on a decided market is not in the data. The public time of an observation is a
convention (observation + 300 s). The tick is 0.001 near 0 and 1 only where the market's tick has changed; the tick of
the recorded book is used, not an assumed one. A label that is right in 50 of 50 cases is still a sample. The model
reward is an upper bound: other makers can join once a quote is visible.
