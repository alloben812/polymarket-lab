# R4-01 (registry R15). First hours of new rewarded markets, on the recorded books of 26-29 November

Written by the coordinator on 2026-12-01 before any number of this test was computed. Frozen by the commit that adds
this file. `studies/gaps/round2/COMMON.md` and `studies/gaps/round1/COMMON.md` apply in full (requests, hosts,
verdict order with INCONCLUSIVE first, no thresholds changed after the fact, no variants added).

## Why

The paper quoter of the other window (live books, night of 30 Nov - 1 Dec, 200 USD) reported a formula reward of
96.85 USD in six hours; the coordinator's breakdown shows that 95% of it sits in markets created less than six hours
before the window. That is one night and one code base. This test asks the same question on four recorded days with
independent code, and adds the cost side with a later mark.

## Claim under test

A minimum two-sided quote placed at half the reward band from the adjusted midpoint (the placement `halfP` of
`studies/gaps/rewards_yield_map/`, the same rule the paper quoter and `pilot/exp_rewards.py` use) earns, during the
first six hours after a market is created, a formula reward that exceeds its fill losses, and earns per unit of
collateral several times more than the same quote in markets older than three days.

## Data

- The minute tables, universe and fill model of `studies/gaps/rewards_yield_map/` (read its `NOTES_IMPL.md`,
  `results.md`, `audit.md` and `s4_build.py`) and what `studies/gaps/round1/r03_empty_band_age/` built on them
  (`r1_prep.py`, `r2_build30.py`, `NOTES_IMPL.md`). Days 26-29 November 2026, UTC.
- Market creation time: the field `createdAt` of the public market record. Look first for a copy already on disk
  (market metadata saved by earlier studies under `data/`). Only for markets without one, request the public market
  API under the COMMON rules (one request per 2 s, User-Agent research-probe/1.0, several condition ids per request
  where the API allows it). `createdAt` is used as given; where it is absent the market is dropped and counted.
- Age of a market-minute = minute time minus `createdAt`. Buckets: 0-2 h, 2-6 h, 6-24 h, 1-3 d, over 3 d.
- Fills: the study's model P (a tape trade through the quote's price, after the quote's time, after the displayed
  size ahead at that price has traded) and, separately, model O (also a trade exactly at the price). Every fill
  counts; none is excluded.
- Marks for a fill: (a) the study's own mark; (b) the adjusted midpoint 24 hours after the fill, or the last one
  recorded if the record ends earlier (say how many fills used the shorter horizon); (c) the best bid of the bought
  side for the fill's size at +120 minutes (exit price). The decision uses (b); (a) and (c) are reported.
- Collateral of a quote = price x minimum size, both sides.

## The young set

Markets whose `createdAt` lies inside 2026-11-26 00:00 UTC - 2026-11-29 18:00 UTC and whose reward rate is at least
50 USD a day at their first valid minute. N1 = their number. Unit of clustering: the event (as in RND1-03).

## Deciding numbers

- R6 = formula reward of the minimal quote over the minutes of age 0-6 h, summed over the young set (model P).
- F6 = result of all fills of those quotes at mark (b). NET6 = R6 + F6.
- NET6 per collateral-hour, and the same quantity for market-minutes of age over 3 d in the whole universe (OLD).
- Bootstrap of NET6 over events, 2,000 resamples, seed 20261201: the 5th percentile.
- The largest share of a single event in the sum of positive event nets.

## Verdict (INCONCLUSIVE first)

| Verdict | Condition |
|---|---|
| INCONCLUSIVE | N1 under 30; or valid minutes cover under 50% of the minutes of age 0-6 h of the young set; or `createdAt` is missing for over 20% of the universe |
| KILL | NET6 is zero or negative; or the 5th percentile of the bootstrap is zero or negative; or one event carries over 50% of the positive net |
| CANDIDATE | not KILL, and NET6 per collateral-hour is at least 3 times OLD |
| WEAK | everything else |

A CANDIDATE here permits nothing with money. It supports the live measurement of plan item 6.4, whose own rules are
in `studies/gaps/rewards_live/protocol.md`.

## Tables to report (no verdict attached)

1. By age bucket: valid minutes, share of minutes with others' score zero and under 10, formula reward of the
   minimal quote, fills (P and O), fill result at marks (a), (b), (c), net, net per collateral-hour.
2. Time from creation to the first minute with others' score at least 10 and at least 100: Kaplan-Meier median and
   quartiles, markets censored at the end of the record counted.
3. Markets created per day and per UTC hour with a rate of at least 50 USD a day; the sum of their rates.
4. A 200 USD account that at each full hour takes the young markets with the best formula reward per collateral
   known from the previous hour (no look-ahead), minimum quotes, no re-entry on a filled side: reward, fills and net
   per day at marks (a), (b), (c).
5. Share of the total formula reward of the minimal quote by age bucket (to set against the 95% of the paper night).
6. What a visible quote would change and the record cannot show (one paragraph, no numbers invented).

## What would make the result untrustworthy (check and report)

Look-ahead in the choice of markets or sides; `createdAt` later than the first recorded book (count such markets);
frozen recordings (apply the liveness rule of the yield map); one day or one event carrying the total; fills marked
at a midpoint of a book wider than two bands (count them and show the net without them as a sensitivity only).
