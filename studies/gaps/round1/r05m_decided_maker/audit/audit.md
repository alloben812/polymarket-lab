# RND1-05M audit

Independent auditor, 2026-11-30, 23:50:59 to about 00:01 UTC (`date -u`). Own code: `audit/a1_replay.py` (replay, quote, score,
allocation, fills), `audit/a2_numbers.py` (deciding numbers, comparison). Nothing from the executor's scripts is imported.
The executor's files and the frozen files were not edited.

## Verdict: HOLDS

The KILL follows from the protocol and the data. Three of the four kill conditions fire on my own full recomputation (all 49
scored market-days, not a sample), and the numbers match the executor's to the last digit. The verdict rests on one choice the
protocol does not state: an order that would cross the book is not placed (executor deviation 1). That is the only reading that
can actually happen. At the opposite extreme price the resting size is always at least 40 shares, more than our 20, so a
crossing order would fill in full as a taker and leave nothing on the book. Two wording problems in results.md are listed
below. Neither changes a number or the verdict.

## Frozen texts

`git log` shows COMMON.md and protocol.md last changed in 8edb6db and 1e96579. `git diff HEAD` is empty for both. The sha256 of
the working files equals that of `git show HEAD:` and the values in results.md: COMMON.md `1751e693...1f38`, protocol.md
`3e045b99...d998`.

## What I recomputed and what matched

I wrote my own book replay from the order-level extracts (`data/rewards_yield_map/ext`, snapshots and price changes applied in
receive-time order, starting from the opening state). I also wrote my own windows (from the parent's mdays.csv, labels.json and
label_vs_settlement.csv), my own quote prices, my own scoring formula, the allocation R/1440 x share with the 1-USD rule, and
fills from prints in (t, t + 60 s] by receive time. I ran it on all 49 market-days. I also fixed a 14-market-day hash sample
(`audit/sample_md.csv`, sha256 of `RND1-05M-audit|ci|date`) before reading any value; it ran clean, and the full run covers it.

| item | mine | executor |
|---|---|---|
| minutes (T + 60 s) | 12,178, same keys | 12,178 |
| best bid, best ask, tick, quote prices, placed flags per minute | agree in 100% of minutes | |
| share per minute | max abs difference 0.0 | |
| D1 (1-USD rule) / raw | 1.9732 / 2.1343 USD a day | 1.973 / 2.134 |
| market-days with reward | 752 (28 Nov) 2.51, 1015 (28 Nov) 2.15, 721 (29 Nov) 1.26, 30 (29 Nov) 0.48 (set to 0 by the 1-USD rule) | same |
| D2a median / mean window share | 0.0% / 4.70%; 4 of 49 windows at or above 5% | 0.0% / 4.70% |
| D2b | c_adj = 0 in 99.4% of the 171 minutes with both quotes placed; executor's c_raw = 0 in 99.992% | 99.992% |
| D3 | peak collateral 360 USD (sweep over windows), 0.00548 | 0.00548 |
| D4 at settlement / at label | +0.5527 / +0.5527 USD a day; 3 bid and 3 ask fills, 115.42 shares | +0.553 |
| D1 + D4 | 2.526 | 2.526 |
| kill conditions | D1 < 5 yes, D2a < 5% yes, D3 < 0.02 yes, D1 + D4 <= 0 no | same |
| sample condition | 49 market-days, all with a replayed book in the window | 49 of 49 |
| pool in windows | 90.99 USD a day; D1 is 2.17% of it | about 91, 2.2% |
| top event | 78.7% of the reward after the rule (event 1457169 holds markets 752 and 1015 and all 6 fills) | 78.7% |

The specific checks:
- **Formula.** I wrote my own version: a level counts if its size is at least the minimum size and it lies within the band
  v = 45 thousandths of the adjusted midpoint. The weight is ((v - s)/v)^2. Outside 0.10-0.90 the score is the minimum of the
  two sides (two-sided requirement); inside, max(min, max/3) for us and lo + (hi - lo)/3 for the others. It agrees with the
  rewards study's `shares` and `side_score`. The executor's copies of `best_bid_idx`, `best_ask_idx`, `side_score` and `shares`
  are byte-identical to `rewards_yield_map/s4_build.py`.
- **Adjusted midpoint.** It is taken at the sample instant t + 30 s from the replayed book with our live orders added
  (max of our bid and the best bid of at least the minimum size; min for the ask). No later data is used.
- **Allocation.** R/1440 x share per minute, summed per market-day, then the 1-USD rule, as in `s5_sim.py` (lines 153 and 266).
- **Fills.** Only prints with receive time in that minute count, capped at our size. A fill in the first half removes that
  side from the sample.
- **Labels.** They come from the parent's labels.json (a 100% match). The settlement is used only to define the scored sample
  (the protocol requires it) and to value D4. Label and settlement disagree in 0 of 50 scored markets.
- **One market or one day.** D1 > 0 comes from 4 markets in 3 events, all on 28-29 Nov. The KILL mechanism, though, holds in
  every market and every day:
  - In 34 of 38 markets, both quotes are placed in at most 10% of minutes.
  - Both quotes are placed in 0% of minutes on 27 Nov, 2.0% on 28 Nov and 1.1% on 29 Nov.

## Findings

1. **The verdict hinges on the crossing rule (deviation 1). Size: decisive. Judged correct.**
   - Dead bucket (25 markets, 11,240 minutes): the best Yes ask is 0.001 in 99.21% of minutes. The size there is at least
     40 shares in every minute, with a median of 4,204, so our 20-share bid at 0.001 would fill in full as a taker.
   - Certain bucket (13 markets, 938 minutes): the best Yes bid is 0.999 in 91.26% of minutes. The size there is at least 45
     shares, with a median of 1,795.
   - The dead bucket has no Yes bid at all in 100% of its minutes, so there is no price below 0.001 left to bid.
   - If the crossing order were treated as resting, our quote would take nearly the whole pool (about 91 USD a day) and the
     verdict would flip. That cannot happen on a real book, and the protocol forbids adding other prices.
2. **The pooled crossing figure is understated in the executor's summary. Size: wording only.** The summary says our order
   crosses "in 91% of minutes". Pooled over both buckets, at least one of our orders cannot be placed in 98.6% of minutes
   (12,007 of 12,178). 91.3% is the certain bucket alone.
3. **The "farmers leave" reading of D2b is not supported. Size: interpretation only, no effect on the verdict.** D2b is 0 in
   99.99% of minutes because the raw book is one-sided:
   - Dead bucket: no raw midpoint in 100% of minutes.
   - Certain bucket: no raw midpoint in 96.5% of minutes.
   - Others hold thousands of shares at the extreme tick, inside the band, but on one side. The formula gives them 0 for the
     same reason it gives us 0.
   - results.md line 29 ("so the farmers leave") overstates this. Line 99 ("most were already not two-sided before it") is
     closer to what the data shows.
4. **The relaxed `valid` gate (deviation 2) and receive-time prints (deviation 3) change nothing measurable.** All minutes
   are valid, and my receive-ordered replay agrees with the executor's venue-ordered replay with receive-time visibility in
   every minute.
5. **D4 and the label rest on six fills in two markets of one event.** Neither can be read as evidence about wrong-label risk:
   0 wrong labels in 38 markets is still a sample.

## Safe to say

- The quote that RND1-05M prescribes (minimum size, one tick from the known value, the other side at w = 0.030) earns about
  2 USD a day in model reward over 27-29 Nov. All four model readings (live-only, raw, T + 600 s) stay under 5 USD a day and
  under 0.02 per USD of collateral.
- The cause is that the extreme tick on the side we would need is already taken by large resting size in about 99% of dead
  and 91% of certain minutes.
- The maker leg as frozen is closed: KILL.

## Not safe to say

- That the venue pays nothing on decided markets, or that no maker can collect there. The data cannot show whether the venue
  pays at all. The result also depends on the rewards study's reconstruction of the midpoint and the two-sided rule at extreme
  midpoints.
- That farmers leave after the decision (see finding 3).
- Anything about the cost of a wrong label beyond "0 of 38, sample of 38".
