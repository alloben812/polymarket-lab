# RND1-05M. Quoting around the known value in decided rewarded markets (maker leg): results

Run 2026-11-30, start 23:37:58 UTC, computing finished 23:49 UTC (`date -u`). Frozen rules `../COMMON.md` and `protocol.md` were not
edited: sha256 at the start (23:37:58 UTC) and at the end (23:49:23 UTC) identical, COMMON.md
`1751e69326f56dded121a7d6e128a5de1095bfd45fbae09725ff3976b11f1f38`, protocol.md
`3e045b99a9a85119214a26fc3e8c67e473bc0f3874d519347dc4ca356e54d998`. Implementation choices: `NOTES_IMPL.md`, written before any deciding number
(copy at that moment: `NOTES_IMPL.frozen.md`, sha256 `136314f9aebf45e84bf60224dd6320564484003d4bdbcca88bf714a437e4537e`; the addendum
and process notes below the frozen copy were written before and after the first run respectively, and say so). Numbers come from
`out/tables.txt`, `out/summary.json` and the csv files named next to each block.

## Verdict: KILL

Sample: 49 scored market-days in 38 markets (22 events), UTC 27-29 November, windows from T + 60 s; all 49 have recorded rows in their
window (condition for INCONCLUSIVE, fewer than 30, does not hold). Three of the four kill conditions fire; the fourth does not.

| condition (frozen) | value | fires |
|---|---|---|
| D1 under 5 USD a day | **1.97 USD a day** (model reward, after the main run's 1-USD-a-market-day rule; 2.13 before the rule) | yes |
| median share in D2 under 5% | **median over 49 windows = 0.0%** (mean 4.7%; median 97.4% over the 4 windows that had a minute with both quotes placed) | yes |
| D3 under 0.02 | **0.0055** (D1 / peak collateral 360 USD; 0.0026 against the 760 USD of all 38 markets; 0.0041 with a bid cash reserve, peak 476.52 USD) | yes |
| D1 + D4 at or below 0 | D1 + D4 = 1.97 + 0.55 = **2.53 USD a day** | no |
| INCONCLUSIVE: fewer than 30 scored market-days with book data in their window | 49 of 49 have rows in the window and a known book | no |

No kill condition flips under any of the readings the run produced: live minutes only, no 1-USD rule, window start at T + 600 s: D1 is
1.97 / 2.13 / 2.13 / 1.52 USD a day (see the table), the median share is 0 in all, D3 is 0.0042 to 0.0059 in all. The verdict is robust
to those choices. It is also the verdict of both readings of the INCONCLUSIVE ranking, because the sample condition holds.

The reason is mechanical, and it is the main finding: **the quote the protocol prescribes cannot rest on the book in 91% of the
minutes** (details below). The pool is not contested (others' in-band score is 0 in 99.99% of window minutes, so the farmers leave), but the extreme
tick is already occupied on the one side we would need.

## Deciding numbers

Set: window starts at T + 60 s, all minutes, 1-USD rule (the deciding set); `out/deciding_numbers.csv` has all eight combinations
(start T + 60 s or T + 600 s, live minutes only or all, 1-USD rule or raw).

| number | value |
|---|---|
| D1, model reward USD a day (27-29 Nov / 3) | 1.973 (raw sum 2.134) |
| D2a, median over windows of our share of the minute's pool | 0.0% |
| D2a, mean over windows | 4.70% |
| D2b, share of window minutes where the others' in-band score is 0 (formula, two-sided requirement) | 99.992% (12,177 of 12,178 minutes; same on one-sided sum) |
| D3, D1 per USD of peak collateral | 0.00548 (peak 360 USD = 18 markets at 20 USD at the same time) |
| D4, all fills valued at the settlement, USD a day | +0.553 (6 fills, 115.4 shares; valued at the label: identical, 0 wrong labels) |
| D1 + D4 | 2.526 |

Other readings (`out/deciding_numbers.csv`, `out/start_60_vs_600.csv`):

| start | minutes | D1 (1-USD rule) | D1 raw | D2a median | D3 (peak) | D4 | pool left, share of the day's rate |
|---|---|---|---|---|---|---|---|
| T + 60 s | 12,178 | 1.973 | 2.134 | 0.0% | 0.0055 | 0.553 | 14.9% |
| T + 600 s | 11,836 | 1.523 | 1.951 | 0.0% | 0.0042 | 0.553 | 14.4% |
| T + 60 s, live minutes only | 12,108 live | 1.973 | 2.134 | 0.0% | 0.0055 | 0.553 | 14.9% |

(Live: 12,108 of 12,178 minutes; the 70 non-live minutes carry no reward and no fill, so live-only equals all-minutes.)

Pool in the windows: 14.9% of the days' rates, 273 USD over the three days, about 91 USD a day. D1 is 2.2% of that.
Sample sizes: 49 market-days (5 on 27 Nov, 25 on 28 Nov, 19 on 29 Nov), 38 markets, 22 events, 3 calendar days, 12,178 quote minutes
(`out/sample_by_day.csv`); window length 0.97 to 17.0 hours, median 3.03, mean 4.14. The 11 old "polyv2" markets have no settlement and are not run;
not processed: no hour or scored market-day (all 49 have book rows).

Chronological halves (`out/halves.csv`): 27 Nov (5 market-days) D1 = 0.00, D4 = 0.00; 28-29 Nov (44 market-days) D1 = 2.96 USD a day,
D4 = +0.83 USD a day, 6 fills. The first half is one day with five market-days, so the split is thin; both halves are under 5.
Clusters (event, `out/clusters.csv`): reward after the 1-USD rule: top 1 event 78.7%, top 3 100% (two events earned anything after the 1-USD rule, three before it;
22 events in the sample); fills: all in one event (a Miami event of 28 Nov, 2 markets). The whole D1 is four market-days in four
markets (three events): two in Miami on 28 Nov (2.51 and 2.15 USD raw), one in Dallas on 29 Nov (1.26), one in New York on 29 Nov (0.48, removed by the
1-USD rule). No bootstrap (the protocol asks for none).

## Why the quote cannot rest (placement and crossing, `out/crossing.csv`)

The tick of the recorded book is 0.001 in all 12,178 minutes (opening tick of the extract), so "one tick" is 0.001 and w = 0.030.

| bucket | minutes | our bid placed | our ask placed | both placed | median best bid / best ask (thousandths) |
|---|---|---|---|---|---|
| dead (Yes loses), 25 markets | 11,240 | 0.8% | 100% | 0.8% | none / 1 |
| certain (Yes wins), 13 markets | 938 | 100% | 8.7% | 8.7% | 999 / none |

For a dead bucket the book almost always holds an ask for Yes at 0.001 (someone offers the dead outcome at the lowest price), so our bid
"at one tick" would cross it and trade as a taker; for a certain bucket there is a bid at 0.999 and our ask at 0.999 would cross it. A
crossing order is not placed (rule written in NOTES_IMPL.md, as in the main run); there is no lower price for the bid or higher price
for the ask. Without both orders the two-sided requirement at a midpoint outside 0.10-0.90 gives no score. The crossing flags were
recomputed from the feed's own best bid / best ask fields without the replay: identical in all 12,178 minutes (`out/chk_feed.txt`).
This is a property of the prescribed prices, not of the reward formula: the pool is empty of competitors (others' score zero) and
the 14.9% of the rate that is left in the windows stays unclaimed, but the quote is not allowed on the book.

## Others' score before and after T (`out/others_score_vs_T.csv`, raw midpoint, levels with size at least the minimum, no orders of ours)

Pooled market-minutes of the 38 markets; before T the label is known only with hindsight.

| minutes relative to T | market-minutes | others' score zero (formula) | mean score | book has a midpoint (both sides with size >= 20) |
|---|---|---|---|---|
| -30 to -5 | 950 | 82.5% | 3.57 | 44.7% |
| -5 to -1 | 190 | 87.9% | 6.56 | 21.6% |
| 0 to +10 | 418 | 100% | 0 | 0% |
| +11 to +60 | 1,900 | 99.95% | 0.04 | 1.7% |
| +61 to +120 | 2,280 | 100% | 0 | 0% |

Dead and certain buckets alike: before T about 77% (dead) and 92% (certain) of minutes already have zero score (one-sided books); after T
essentially all. The farmers do not stay in band after the decision; most were already not two-sided before it. The T + 600 s start does not change this
(the table is by minute; the T + 600 s windows give D2b zero share 99.992%).

## By bucket type and station (`out/by_bucket.csv`, `out/by_station.csv`, `out/by_station_bucket.csv`)

| bucket | markets | minutes | model reward raw, 3 days (USD) | pool in minutes (USD) | share of pool | fills (bid / ask) |
|---|---|---|---|---|---|---|
| dead | 25 | 11,240 | 3.77 | 245.2 | 1.5% | 1 / 1 |
| certain | 13 | 938 | 2.63 | 27.8 | 9.5% | 2 / 2 |

Reward by station, USD a day (raw sum / 3): KMIA 1.55, KDAL 0.42, KLGA 0.16, all other six stations (KATL, KAUS, KHOU, KLAX, KORD, KSFO) 0. Only
Miami earned a meaningful share (30% of its pool). No station gets near the pool it would need. Windows with both quotes placed at least once: 4.

## Fills (`out/fills.csv`, `out/fill_minutes.csv`)

Six filled orders, 115.4 shares: bid 3 (one dead, two certain), ask 3 (one dead, two certain); all in two Miami markets on 28 Nov in the
minutes when both quotes were placed. Value at the label equals the value at the settlement (all labels agree with the settlement). Dead
bid: -0.02 USD; certain bid: +1.10; dead ask: +0.62; certain ask: -0.04 USD. Total +1.66 USD over three days. A fill costs or earns cents because the quotes
sit at 0.001 and 0.031 or 0.969 and 0.999. No queue position is modelled, so fills are an upper bound.

## What one wrong label costs

Collateral of the market: 20 USD (20 shares, one set split). Wrong labels among the 38 scored markets: 0 (the parent found 50 of 50 with a settlement, 38 of
them in this sample). A wrong label would turn every fill of that market into a loss of up to 1 USD per share, up to 20 USD on one filled order,
against a model reward of 2.13 USD a day (6.40 USD over the three days) for the whole sample. One wrong label would therefore cost several times the three-day reward of all 38 markets.

## What would make this untrustworthy

Checks done:
1. Reuse: `side_score` and `shares` are copied unchanged from `s4_build.py`. Replay logic follows the parent's `s2_replay.py` (same extracts, same
   ordering and receive clock); all 12,178 quote minutes have a known book and pass the quality gate.
2. Crossing recomputed from the feed's best_bid / best_ask without the replay (`chk_feed.py`, `out/chk_feed.txt`): identical flags.
3. Re-run after changing only the path of the scripts: identical `minutes.csv` (sha256 compared).
4. Fills are placed only against recorded prints received after the quote and within the minute; settlement is used only to value fills (D4) and
   check labels; the label itself is the parent's (public time of the observation, no settlement).
5. Result is stable under start T + 600 s, live-only and no 1-USD rule (all kill conditions the same).

Weaknesses that remain:
- The verdict rests on the crossing rule (an order that would trade is not placed). If crossing orders were instead sent and
  matched against the 0.001 or 0.999 level, they would be consumed or turned into takes of cents; no reward would follow from the order that was taken,
  so D1 would not rise. Quoting at a different price is another protocol.
- Whether the venue pays any reward on a decided market is not in the data (the protocol's trap); the figures are a model upper bound
  and ignore other makers joining once a quote is visible (it would only lower the share).
- `valid` of the main run was relaxed (two-sided raw book not required, because our orders add the midpoint); all 12,178 minutes pass the quality gate anyway.
- Prints are placed by receive time (COMMON.md); the main run used venue time. Fills use the same side-aware convention as the main run (bid fills
  on prints where the taker sold at or below our bid, ask fills on prints where the taker bought at or above our ask) and are summed per minute up to our size.
- The book carries sizes per price level, not per order; a level of size at least the minimum counts as one order, as in the main run. Others'
  score may be understated or overstated where several small orders share a level.
- Sample: 38 US-station markets, a few hours each, 3 days; one family only; only three events carry any reward. The parent's label rule and
  its hindsight-free public time (observation + 300 s) are used as they are; the 11 old "polyv2" markets could not be scored and are left out.
- The first half (27 Nov) holds 5 market-days; the halves are thin.
- The 1-USD rule is the main run's convention for a market-day; the venue's real payout rule was not checked.

## Ideas, not tested

- Whether a one-sided rule exists on the venue (for midpoints outside 0.10-0.90 the formula is written two-sided; the extract cannot show how the venue treats a book
  that is one-sided at the extreme tick): a funded check on one decided market, with the owner's word, would show it. This protocol does not recommend it:
  the CANDIDATE step is not reached.
- Prices inside the band that do not cross (for example a dead bucket's ask at 0.031 with a bid at the lowest tick that the book leaves, or both
  sides at 0.01-0.04 where the book allows) would be a different protocol; it would have to say what to do when the extreme tick is occupied.
- The same question on markets with rate under 20 USD a day, on non-US stations and on other families, where the extreme tick may be empty.
- A queue-position model for the six fills; a measure of how long the 0.001 ask at the extreme tick stands after T (it never left in most minutes here).
