# R4-02 (registry RND3-01). Short entry into a new rewarded market: leave at the first competitor or at two hours

Written by the coordinator on 2026-12-01 before any number of this test was computed. Frozen by the commit that adds
this file. `studies/gaps/round2/COMMON.md` and `studies/gaps/round1/COMMON.md` apply in full (verdict order with
INCONCLUSIVE first, no thresholds changed after the fact, no variants added). No network request is needed.

## Why

R4-01 (CANDIDATE, audit HOLDS) shows that in the first six hours of a new rewarded market 79.5% of the formula reward
falls into the first two hours, while most of the fill loss falls into hours two to six. Synthesis round 3 proposes a
rule change: stay only while the band is empty. This test asks whether the short stay beats the six-hour stay on the
same markets, and how much an entry delay costs.

## Data

The young set, the minute tables, the rebuilt fills and the marks of `studies/gaps/round4/r01_new_market_hours/`
(its `NOTES_IMPL.md`, `results.md`, `audit/audit.md`, scripts, `out/`, and `data/round4_r01_new_market_hours/`).
Nothing is changed in that folder. The young set is the same 91 markets; the event is the unit of clustering.

## Rule

- The same quote as R4-01: minimum size, both sides, half the reward band from the adjusted midpoint (`halfP`),
  fills by model P (a tape trade through the quote's price after the quote's time). Model O is reported.
- Entry at the first valid minute of the market plus d minutes, d in {0, 1, 2, 5, 15}.
- Exit at the first minute t at which the others' in-band score of minute t-1 was at least 10, or at age 120 minutes,
  whichever comes first. The exit decision uses only minutes already past. No re-entry. Quotes are cancelled at the
  exit; a fill in the exit minute counts.
- Inventory left at the exit is valued at mark (c) of R4-01 (best bid of the bought side for the fill's size at
  +120 minutes after the fill). Marks (a) and (b) are reported.
- Collateral-hours: price x minimum size, both sides, for the minutes the quote stands.

## Deciding numbers (d = 0, model P, mark (c))

- NET_S = formula reward of the stay plus the result of its fills at mark (c).
- NET_6 = the same quantity for R4-01's stay of six hours on the same markets, at mark (c), recomputed by this test's
  code (R4-01 reports +453.25).
- NET_S per collateral-hour and NET_6 per collateral-hour.
- Bootstrap of NET_S over events, 2,000 resamples, seed 20261201: the 5th percentile.
- The largest share of one event in the sum of positive event nets of the stay.
- KEEP_5 = NET_S at d = 5 divided by NET_S at d = 0.

## Verdict (INCONCLUSIVE first)

| Verdict | Condition |
|---|---|
| INCONCLUSIVE | valid minutes cover under 50% of the minutes of age 0-2 h of the young set |
| KILL | NET_S is zero or negative; or the 5th percentile is zero or negative; or one event carries over 50% of the positive net; or KEEP_5 is under 0.40 |
| SHORT | not KILL, and NET_S per collateral-hour is at least 2 times NET_6 per collateral-hour, and NET_S is at least 0.80 of NET_6 |
| SIX | everything else (the short stay does not beat the six-hour stay) |

SHORT or SIX permits nothing with money. The result sets the exit rule that is proposed for a later paper or live run.

## Tables to report (no verdict attached)

1. NET_S, reward, fills, fill result at (a), (b), (c), collateral-hours for every d, models P and O.
2. Minutes stayed: distribution; share of stays ended by the competitor rule and by the 120-minute rule.
3. The same numbers with the competitor threshold at 1 and at 100, and with the age limit at 60 and 180 minutes
   (sensitivities; they decide nothing).
4. A selection row fixed here: markets born at 22:00-10:00 UTC, in events of at least 6 markets, with a rate under
   60 USD a day and a minimum size of 20: the same numbers and the number of markets (reported, no verdict).
5. By creation day (26 and 27 November) and without the six events of the creation burst of 26 November.

## What would make the result untrustworthy (check and report)

Look-ahead in the exit trigger; the pool assumed live from the first valid minute (the reward configuration has a
date, not a time); rates taken from later snapshots; two creation days only; mark (c) on a thin book (count fills
whose exit bid is missing and say how they were valued).
