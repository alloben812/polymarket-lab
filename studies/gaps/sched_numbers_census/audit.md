# Audit: sched_numbers_census (independent, fresh context, 2026-11-30)

## Verdict: WEAKENED (mildly). The "no live micro-test here" conclusion survives; the "a 3-second program earns nothing outside macro" sentence does not, because of the fill rule.

## What I recomputed (own code, `audit/recompute_eggs.py`, run with `python3 -I`, no import of measure.py)
Key number: the egg-ladder stale pool (rank 4), from the raw tapes in `data/gaps_sched_census/tapes/`.
- Pool in 120 s after the CPI second, winner-side price < 0.95, 1% fee: August $240.7, September $75.3, October $205.1; total **$521.1**.
  Matches `out/measure.json` (240.66 / 75.28 / 205.13) and results.md ("$521 in total, 3 releases"). Sign, join, fee: correct.
- The CPI-second join is right (reference month -> release second: Aug -> 2026-09-11 12:30 UTC, Sep -> 10-14 12:30, Oct -> 11-10 13:30 UTC = 8:30 ET with the DST change handled).
- All egg stale profit is BUY-of-winner; no SELL-of-loser prints are counted there. First stale prints are 16-21 s after the second, at winner-side prices 0.51-0.93: genuinely stale, slow incumbents (6 wallets).
- The July event (T not in the econ cache, "zero pool"): with its true CPI second (2026-08-12 12:30 UTC) it has one stale print at +52 s (wp 0.946, 650 shares, $34.5). Small, not zero; immaterial to the ranking.
- Cell P at W=5 s reproduced for every family (`audit/cell_window.py`): box office $8.2 / 3 orders, home values $19.1 / 5, gas $1.9 / 1, rest 0. Same as results.md (9 filled orders).

## What I checked and found right
- Time zones: `rules_time` uses zoneinfo America/New_York; Netflix T = Tuesday 15:00 EDT/EST in all 12 events (DST end on 11-01 handled). Netflix finding holds and is stronger than stated: the winner is already >= 0.95 2-5 days before T (T-106,000..-455,000 s) in the 11 events I inspected; almost no prints after T.
- Fee: rate x p x (1-p) x shares applied once. Winner from outcomePrices == 1.0. Block time vs match time (block - 3 s) handled consistently in windows and cells.
- Pool counts both BUY-winner and SELL-loser prints. A SELL-loser is a holder exiting, not a profit taker, so "profit that takers made" is overstated in wording; as a measure of stale liquidity that was hit it is fine.
- Top-8 markets by volume per event: the winning ladder bucket was inside the sample in the egg events (winner volumes $11-20K); no evidence of the winner being cut off.

## What is doubtful (re-run this)
1. **Cell P/F fill window of 5 s is a measurement of the incumbents' speed, not of the stale liquidity.** A resting limit-0.95 buy keeps working; the cell only fills against prints inside [A'+3, A'+8]. For slow families (eggs: first stale print at +16 s) it gives $0 by construction. I re-ran cell P with the same S-share, $20 cap, chronological fill, window 5 / 30 / 120 s (`audit/cell_window.py`, sums over sampled events, then x events per month / sample size):
   - box office: $8 / $19 / $80 over 12 events -> about $170 a month at 120 s, **late part about $29 a month** (vs $4 in results.md); early about $310.
   - egg ladder: $0 / $41 / $41 over 3 anchored events -> about $10 a month (late one event $18).
   - home values $19 / $26 / $47 (about $16 a month), company numbers $0 / $0 / $52 (about $29 a month, almost all early), others under $5.
   These are well below the live-test bar, and for every D-anchored family they assume the trader knows the number at D (as early as the first informed taker), so they are upper bounds. But box office late > $5 a month would meet the protocol's PAPER TEST wording if the 120-s window were allowed; the study's "no paper test" statement depends on the 5-s window choice.
2. The 0.95 limit leaves out the 0.95-0.99 band (1-5% per trade). Not measured. Netflix shows no volume there either, so I do not expect a hidden edge, but it was not checked for the other families.
3. Small samples: box office 12 events (late 6), eggs 3-4, home values 6; CIs in results.md already say so. Pool figures are what real takers took, not what a $20 order would get.

## Headline as it should read
Outside macro the stale pool after a scheduled number is small and mostly printed in the first informed block; the only slow-incumbent family is the egg ladder (stale prints 16-21 s after CPI, about $130 a month pool, about $10 a month for a $20 resting order, one event a month). No new family reaches the frozen live-test bar; with a resting-order fill rule box office gets about $30 a month in the late part, D-anchored, so paper-test material at most.

## Not run
No forward data, no order books, no new API calls (all from cache). No background processes started.
