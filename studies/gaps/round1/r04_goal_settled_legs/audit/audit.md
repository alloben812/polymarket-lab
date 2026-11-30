# RND1-04 audit (independent auditor)

Auditor run 2026-11-30, 23:26 to 23:35 UTC (`date -u`). Raw hour files deleted after use. Own code in this folder (`a1`..`a6`); none of the executor's functions imported.

## Verdict: HOLDS

The executor's KILL follows from the protocol and the data. Two kill conditions fire on the declared main set:

- D1 = 0.999 (42 events that show any ask; limit 0.995).
- D2 = 0.00 USD. It is 0.00 both over all 863 guard-passing events and over the 42 events with an ask, so the verdict does not depend on how D2's set is read.

D3 = 863 (>= 50). The INCONCLUSIVE recording condition does not fire: 22 of 863 events (2.55 percent, limit 20 percent) have no row in the 60 s around the order moment.

D4 (+18.03 USD) and D5 (5.34 USD a day) do not fire on the main set. The 4 fills against depth the venue feed did not show carry 9.15 USD. Without them D5 is 2.86 USD a day and fires too. Every finding below would make the KILL stronger or leaves it unchanged; none weakens it.

## Frozen files

`COMMON.md` and `protocol.md` were checked against commit 8edb6db, the commit that carries them:

- `git diff 8edb6db` on both files is empty.
- sha256 `1751e693...1f38` (COMMON.md) and `9b979718...10ca` (protocol.md) are equal on disk and at that commit.

## What I recomputed, and what matched

### 1. Hash-fixed sample replay from the extracted rows (`a1_replay_sample.py`, `a2_compare_sample.py`)

The sample hours were fixed before any value was read: the 4 single-hour groups with the smallest sha1(`RND1-04-audit:`+tag) (`sample_hours.json`). They are 2026-08-26T18, 2026-10-12T17, 2026-09-27T14 and 2026-09-01T16.

My code reads the npz arrays with numpy and replays the side token's book in receive-time arrival order from the hour's opening state. On that replay it does its own event search, guard, order-moment book, fills (50 and 500 USD, caps 0.99 and 0.995) and fees.

- The event set is the same: 68 events, with the same markets.
- t_b, the guard bid, and the 64 guard-passes are equal in 68 of 68 events.
- For the 64 guard-passing events, best bid, best ask, depth <= 0.99 and every fill or net are exactly equal.
- In this sample: 8 of 64 events show an ask, the median ask is 0.999, the median depth is 0, and there are 0 fills.

### 2. Targeted replay of every fill

I replayed the 8 hours that hold all 17 fills of 50 USD with the same code. All 253 guard-passing events in them are equal on t_b, the guard bid, bid, ask, depth and the 50 and 500 USD net. All 17 fills are reproduced, with a total of +18.03.

In total, 317 of the 863 guard-passing events (36.7 percent) were replayed by my code.

### 3. Raw archive check (`a3_raw_hour.py`, `a4_compare_raw.py`)

I downloaded 2 hour files (2026-09-01T16 and 2026-08-31T19, the hour with 6 of the 17 fills) under the COMMON request rules and deleted them after use. My replay reads the raw parquet straight, without the executor's extract:

- 33 of 33 events are equal, and so are their t_b.
- All 30 guard-passing events are equal on guard bid, bid, ask, depth and net.
- The raw recorded `best_bid_ask` ask is equal to the executor's `rec_ask` in 30 of 30.

The other token of each market (token1) holds only `last_trade_price` and `tick_size_change` rows. All book rows are on token0, so ignoring token1 drops no asks. The recorded `best_ask` is 1.0000 (empty) in the settled states, so the "no ask" finding is in the venue feed itself, not only in the replay.

### 4. Aggregation (`a5_aggregate.py`, from `out/events_all.csv`, whose per-event values were checked in 1 to 3)

These numbers match the executor's to the cent:

| set | D1 | D2 | D3 | D4 | D5 |
|---|---|---|---|---|---|
| main | 0.999 (n = 42) | 0.00 | 863 | +18.03 (17 fills) | 5.34 |
| alive60 | 0.999 | 0.00 | 857 | +18.03 | 5.34 |
| start-observed | 0.988 (n = 17) | 0.00 (873.35 over the D1 set) | 212 | +9.88 | 3.18 |
| replay equals recorded best_bid_ask | 0.999 (n = 37) | 0.00 | 858 | +8.89 | 2.86 |

- **D4 bootstrap:** over 402 matches, 2,000 draws, seed 7: +7.03 / +32.84.
- **D5 inputs:** 1,218 candidate hours and 94.542 days. The 40 fetched hours are exactly the first 40 of `planned_hours.json` `order`. D5 is 5.34 both when the account holds cost plus fee and when it reserves the full 50 USD (15 orders taken, 2 skipped).
- **Halves by events:** net +15.79 and +2.24.
- **Concentration:** the top 1 / 3 / 10 matches carry 39.9 / 59.0 / 89.4 percent of the absolute contributions.
- **Order moment:** no ask in 821 events, no ask <= 0.99 in 846, depth >= 50 USD in 15.
- **500 USD order:** +106.52. With the 0.995 cap: +107.74. The 0.995 cap does not change the 50 USD order.
- **Outcomes:** one loser among guard-passing events (aze1-pfk-gab total 3.5, no fill). Guard failures: 55 won, 10 lost.
- **By line type:** the table matches.

### 5. Labels

I checked gamma `outcomePrices` in the lab listing for 58 markets: the 17 fills, the loser and 40 hash-chosen markets. Outcome 0 is Over or Yes in all 58, and the 0/1 result equals `result0` in all 58.

The soccer classification by `sportsMarketType` is sound. `team_totals` belongs only to NFL, CFB, NBA and MLB. `soccer_first_to_score` (1,284 markets) is excluded as a reading choice; adding it could not move a median that sits on 95 percent no-ask events.

## Findings

1. **Fills against depth the venue did not show.** Size: 4 of 17 fills, +9.15 of +18.03 USD (51 percent of D4).
   - Example: fr2-dij-ass btts. The replayed ask is 0.87 against a bid of 0.99, while the raw `best_bid_ask` at that moment shows no ask (1.0000). I confirmed this from the raw hour.
   - These are stale levels of the replay semantics. The rule as written (COMMON: fills against the replayed book) keeps them, and the executor disclosed them.
   - Removing them gives D4 +8.89 and D5 2.86, so a third kill condition fires. Direction: the KILL becomes stronger.
2. **The positive D4 is not the hypothesis.** All 13 non-crossed fills are lines at bid 0.970 to 0.981 that had not yet settled (for example over 0.5 before a goal). This is disclosed. D4 > 0 is no evidence for buying a settled leg below 1.
3. **One match carries a large share of D4.** Size: the top match is 39.9 percent and the top 10 are 89.4 percent of absolute D4. With 17 fills in 863 events, D4 and D5 are fragile: D5 by halves of processed hours is 9.17 and 1.51 USD a day, as reported. This does not touch D1 and D2.
4. **A mislabelled table column in results.md.** The "share of events with depth < 20 USD" at t_b + 300 s and t_b + 600 s is divided by all 863 events, although 25 and 104 of them have no book in the coverage.
   - Among the events with a book the shares are 97.9 and 98.3 percent, not 95.0 and 86.4.
   - Size: cosmetic. It makes the book look less empty than it is and touches no deciding number.
5. **Look-ahead checks: none found.**
   - q − t_b = 181,000 ms for all 929 events.
   - t_b lies in [start, start + 3 h) for all events.
   - No market resolved or closed before q.
   - Event and guard use the book only, and the fills use only rows received by q.
   - The hindsight labels are the gamma result and closedTime (the account's return time), as the protocol prescribes.
6. **Censoring.** 1,219 markets were already settled at the start of the coverage, and 25 events are right-censored; neither is in D1 to D4. This is a declared reading. The executor's diagnostic points the same way: 13 of the 1,219 left-settled markets show any ask at the start of the coverage. I did not recompute that diagnostic. The censoring cannot turn a median of 0.999 and 0 USD into a pass.
7. **Process notes, not decision-relevant.**
   - Storage went to 2.9 GB before conversion, against the 2 GB allowance of COMMON.
   - ESPN robots.txt answered HTTP 403 and requests went on anyway. That is contestable under "a 403 is final", but ESPN enters no deciding number. I did not recompute the ESPN cross-check.

## What is safe to say, and what is not

**Safe to say:**

- On 40 archive hours (863 guard-passing events, 402 matches, 36 days), a goal line whose side bid stays >= 0.97 for 180 s almost never shows a buyable ask at <= 0.99 at t_b + 181 s: 846 of 863 events show none.
- The median ask over the events that show one is 0.999, and the median displayed depth at <= 0.99 is 0 USD.
- KILL by D1 and D2, robust to the liveness filter, to the D2 set reading, to left censoring for D2, and to dropping replay artefacts.

**Not safe to say:**

- That the rule earns money. D4 > 0 comes from unsettled lines and from 4 artefact fills, and D5 = 5.34 sits next to its limit and falls to 2.86 without the artefacts.
- Anything about the 0.97 to 0.98 "not yet settled" lines as a strategy. That would be a new idea with a new protocol.
- Anything about the 1,178 hours that were not fetched, beyond the sampling caveat. D1 and D2 are the same in both halves.
