# Lead 3 (daily crypto strikes, buy the favourite at 0.95-0.98 in the last hour): replay on recorded order books

**Decision: ARCHIVE-FAIL** (protocol.md, decision rule for lead 3: "the 4th losing ticket in the verdict sample").
The 4th losing ticket came on 2026-08-19 at 15:15:35 UTC, the 13th filled ticket of the archive, on the 2nd calendar
day. By protocol.md, "What each outcome means", this closes the lead: the forward paper stage of lead 3 stops and no
money goes to it. A subset that looks positive does not reopen it.

Conditions, each with its value (verdict sample = filled tickets in t_d order from 2026-08-18 to the stop):

| # | condition | value | state |
|---|---|---|---|
| gate | replay match rate at order decisions >= 97% | 99.76% (959 order decisions, 819 with a recorded row) | true |
| V1 | volume: 270 filled tickets | 13 | false (not reached) |
| V2 | volume: 120 asset-days | 4 | false (not reached) |
| V3 | volume: 42 calendar days | 2 | false (not reached) |
| S1 | stop: 4th losing ticket | 4 losing of 13 | **fired** |
| P1 | pass: at most 3 losing tickets | 4 | false |
| P2 | pass: mean >= +0.135 USD a ticket | -2.800 USD | false |
| P3 | pass: no filled decision that breaks the rule | 0 violations | true |
| C1 | checkpoint at the 50th ticket | removed in rules file 1.3; not applied | - |

The same stop fires on every for-information grid (shifted by 1, 2, 3, 4 s): 4 losing tickets within the first 13-14
filled tickets each time.

## Hashes

| file | sha256 at start (18:11 UTC) | at end (19:00 UTC) | expected (protocol) |
|---|---|---|---|
| studies/gaps/leads_archive_replay/protocol.md | e214b0801823597dc03f7be4a12ab9d6756ae1bbf4cf67b17cc1f1ab082658a2 | same | same |
| pmlab/fair.py | 1644485f71669e6557ac02ac84c0c2295f3c34e2fcbb9c49f8d3c34c8961dd1e | same | same |
| pmlab/stats.py | 7cc7da999a2f0b667679ee6ab958cfa27e3c3357b3beaab089cd0a768f318ba9 | same | same |

protocol.md and docs/forward-tests.md were not edited. All three hashes match.

## Data

- Markets: gamma listing (closed and open) of 12,309 events, 2026-08-17..2026-12-01 by endDate, tags multi-strikes,
  hit-price, daily and weekly (the "between" ladders carry weekly / neg-risk, not multi-strikes). Classes by the live
  program's `classify()` (NOTES_IMPL.md, choice 1). Crypto markets with the window inside the archive: **15,199**
  (above 4,650; between 3,780; between tails 840; reach 2,600; dip 2,600; daily Up/Down 729). Excluded before any
  data: 1,559 stock "above" markets (tag multi-strikes, not crypto, gamma fee 0.05) and 7 Up/Down events whose window
  is not 24 h. Markets without a 0/1 result: **2** (solana-up-or-down-on-september-12-2026,
  solana-up-or-down-on-october-17-2026); neither had a decision.
- Planned hours: **678**. Processed: **676**. Not processed: 2026-11-30T16 and 2026-11-30T17 (HTTP 404: today's hours are
  not in the archive yet; 3 attempts each and one retry at the end). No hour was refused with 429 or 403.
- Decisions (grid 0 mod 5 s, all processed hours): filled **817**, missed **140**, below_min **2**, not_by_book
  **45,188**, not_by_price **36,361** (one row a minute per market, as the live program). Markets with at least one
  order decision: 872; markets traded in the processed hours: 2,181.
- Replay match rate (replayed best bid and ask of the stored token against the last recorded best_bid_ask row received
  by t_d): **99.76%** at order decisions (817 of 819 with a recorded row; 140 more decisions fell before the first
  recorded row of the hour and use the opening state only), **99.39%** over all rows with a recorded row (74,648 of
  75,109).
  In the verdict sample: 13 of 14 match, 3 opening state only; the one mismatch is a missed order (DOGE Up/Down, Aug 18).
- Receive-order check of the book replay: row_ordinal pairs out of receive order are about 1 in 4,000 (pilot hour 97 of
  426,176); printed per hour in data/leads_archive_replay/lead3/replay.log.

## Verdict sample (decides)

13 filled tickets, 4 clusters (asset-days), 2 calendar days (2026-08-18 15:00 to 2026-08-19 15:15 UTC).
Total **-36.41 USD**, mean **-2.800 USD a ticket**, standard error 2.387 (pmlab.stats.ratio_cluster, cluster =
asset-day), lower 90% bound -5.859, t = -1.17. Losing tickets: 4.

| # | market | t_d (UTC) | ask / size / bid at trigger | fill | result |
|---|---|---|---|---|---|
| 1 | will-the-price-of-ethereum-be-between-2000-2100-on-august-19-2026 (favourite No) | 08-19 15:00:00 | 0.978 / 22 / 0.954 | 10.22 sh @ 0.978 | -10.00 |
| 2 | will-the-price-of-ethereum-be-between-1900-2000-on-august-19-2026 (favourite Yes) | 08-19 15:00:10 | 0.974 / 13 / 0.954 | 10.27 sh @ 0.974 | -10.00 |
| 3 | ethereum-above-2000-on-august-19-2026 (favourite No) | 08-19 15:00:50 | 0.976 / 3,104 / 0.955 | 10.25 sh @ 0.976 | -10.00 |
| 4 | will-the-price-of-bitcoin-be-between-66000-68000-on-august-19-2026 (favourite Yes) | 08-19 15:15:35 | 0.965 / 4,875 / 0.944 | 10.36 sh @ 0.965 | -10.00 |

Underlying (Binance 1-minute closes, information only): ETH 1,973.6 at 15:00, 2,085.8 at the 16:00 fix (+5.7% in the
last hour, high 2,115); BTC 66,765 at 15:15, 68,554 at the fix (+2.7%). The favourites were on the right side of the
strike when bought (ETH below 2,000; BTC below 68,000) and the price crossed the strike inside the hour. The same move
also took BTC above-68k and BTC between 68,000-70,000 at 15:24 (tickets 14 and 15, after the stop).

## The same over all processed tickets (information; does not decide)

817 filled tickets with a known outcome, 314 asset-days, 104 calendar days (2026-08-18..2026-11-30 16:00 UTC).
Total **-65.91 USD**, mean **-0.081 USD a ticket**, se 0.116, lower 90% bound -0.229, t = -0.70. Losing tickets:
**38 of 817 (4.65%)**, against the 3.37% break-even of the rules file. Winning tickets make +0.40 USD on average.

## Tickets a day, fills and prices

- Tickets a day: 7.8 filled tickets a day over 105 days (817 / 105); 6.5 a day in the verdict sample.
- Fill rate: 85.2% of order decisions (817 of 959), 93.7% of markets with an order (817 of 872); 67 tickets filled on a
  retry after a miss.
- Missed tickets at an assumed fill at the limit (10 USD / limit shares, fee at the limit): the 55 markets that were
  never filled would have made **+16.73 USD** (+0.304 a ticket, 0 losing); all 142 missed and below-minimum decision rows
  together -21.61 USD (several of them belong to markets that later filled and lost). With the 55 never-filled markets
  added at the limit the whole-archive total stays negative (-49.2 USD over 872 tickets).
- Fill rate by outcome (attack check): markets whose favourite lost were filled 38 of 38 (100%); markets whose
  favourite won 779 of 834 (93.4%). The misses fall on winners only: in the archive the price was there for the losers
  and less often for the winners.
- Entry price: mean fill price 0.9611 against a mean ask at the trigger of 0.9622 (difference -0.0011; by construction
  never above the limit). Mean best ask at the fill moment minus ask at the trigger: -0.0011.
- Fee rate: all 15,199 markets show 0.01 in gamma; the "other rate" variant has 0 tickets.

## For-information variants of the mapping (grid shifted; same rule, same fill delay 2 s)

| grid | verdict | sample: filled / losing / total USD | whole archive: filled / losing / total USD / mean (se) | missed |
|---|---|---|---|---|
| 0 mod 5 s (verdict) | ARCHIVE-FAIL, 4th loss | 13 / 4 / -36.41 | 817 / 38 / -65.91 / -0.081 (0.116) | 140 |
| +1 s | ARCHIVE-FAIL, 4th loss | 13 / 4 / -36.36 | 809 / 39 / -78.79 / -0.097 (0.118) | 140 |
| +2 s | ARCHIVE-FAIL, 4th loss | 14 / 4 / -35.89 | 804 / 38 / -72.05 / -0.090 (0.116) | 149 |
| +3 s | ARCHIVE-FAIL, 4th loss | 14 / 4 / -35.89 | 805 / 38 / -72.81 / -0.090 (0.120) | 145 |
| +4 s | ARCHIVE-FAIL, 4th loss | 13 / 4 / -36.31 | 817 / 36 / -50.94 / -0.062 (0.115) | 121 |

## Tables (whole archive; the verdict sample is all in August, weekdays, before the discovery period)

By month (t_d):

| month | filled | asset-days | losing | total USD | mean | se |
|---|---|---|---|---|---|---|
| 2026-08 | 85 | 33 | 7 | -36.30 | -0.427 | 0.475 |
| 2026-09 | 238 | 88 | 10 | -8.54 | -0.036 | 0.198 |
| 2026-10 | 264 | 104 | 18 | -79.91 | -0.303 | 0.253 |
| 2026-11 | 230 | 89 | 3 | +58.84 | +0.256 | 0.079 |

Weekday / weekend (ET day of endDate):

| part | filled | asset-days | losing | total USD | mean | se |
|---|---|---|---|---|---|---|
| weekday | 658 | 236 | 34 | -85.83 | -0.130 | 0.140 |
| weekend | 159 | 78 | 4 | +19.92 | +0.125 | 0.130 |

By discovery period. The lead's own study (`studies/gaps/resolution_bonds/protocol.md`, lines 12 and 45: universe =
markets with closedTime 2026-10-20 00:00 to 2026-11-25 00:00 UTC, 36 days; the rules file quotes the same 36 days and
66 asset-days) defines the period; tickets are split by their market's closedTime.

| period | filled | asset-days | losing | total USD | mean | se | missed + below_min | not_by_book |
|---|---|---|---|---|---|---|---|---|
| before (08-18..10-19) | 485 | 185 | 35 | -165.63 | -0.342 | 0.186 | 80 | 31,089 |
| inside (10-20..11-24) | 307 | 117 | 3 | +90.29 | +0.294 | 0.059 | 60 | 12,166 |
| after (11-25..11-30) | 25 | 12 | 0 | +9.43 | +0.377 | 0.031 | 2 | 1,933 |

Inside its discovery period the rule replays almost exactly as the tape study found it (307 tickets, 3 losing,
+0.29 USD a ticket; the study had 149 trades, 1 losing, +0.27). In the two months before it the same rule lost 35 of
485 tickets. The only losing ticket the study saw (bitcoin-up-or-down-on-november-8-2026) is one of the 3 here.

By type and asset (information; the rules file says neither saves a "no"):

| type | filled | losing | total USD | mean |
|---|---|---|---|---|
| above | 219 | 11 | -25.47 | -0.116 |
| between | 363 | 19 | -55.28 | -0.152 |
| between tails | 12 | 0 | +4.57 | +0.381 |
| dip | 30 | 0 | +10.48 | +0.349 |
| reach | 26 | 0 | +9.42 | +0.363 |
| daily Up/Down | 167 | 8 | -9.62 | -0.058 |

| asset | BTC | ETH | SOL | XRP | BNB | DOGE |
|---|---|---|---|---|---|---|
| filled / losing | 329 / 17 | 269 / 15 | 104 / 5 | 105 / 1 | 8 / 0 | 2 / 0 |
| total USD | -37.13 | -45.30 | -13.71 | +26.60 | +3.10 | +0.53 |

## Every losing ticket (38, whole archive; 4 in the verdict sample)

Book: ask, size at the ask and bid of the favourite at the trigger poll; fill = best ask at t_d + 2 s and average fill
price. Underlying: Binance 1-minute close at t_d and the last close before the 12:00 ET fix.

| # | market | t_d UTC | ask / size / bid | fill ask / avg | spot at t_d -> fix | what happened |
|---|---|---|---|---|---|---|
| 1-4 | see the verdict sample table above | | | | | ETH +5.7%, BTC +2.7% in the last hour (Aug 19) |
| 5 | bitcoin-above-68k-on-august-19 | 08-19 15:24:00 | 0.978 / 153.6 / 0.970 | 0.978 / 0.978 | 67,206 -> 68,554 | same BTC rally crossed 68k |
| 6 | btc between 68000-70000, aug-19 | 08-19 15:24:50 | 0.976 / 192.8 / 0.950 | 0.976 / 0.976 | 67,206 -> 68,554 | same |
| 7 | ethereum-above-2500-on-august-24 | 08-24 15:25:10 | 0.960 / 12 / 0.940 | 0.960 / 0.960 | 2,524 -> 2,488 | -1.4%, fell through 2,500 |
| 8 | ethereum-above-2500-on-september-3 | 09-03 15:47:20 | 0.959 / 538 / 0.940 | 0.957 / 0.957 | 2,490 -> 2,517 | +1.1%, rose through 2,500 (favourite No) |
| 9-11 | btc above-78k; between 76-78k; between 78-80k, sep-11 | 09-11 15:00-15:07 | 0.950-0.961 | at the ask | 78,774 -> 77,732 | -1.3%, crossed 78k |
| 12 | eth between 2500-2600, sep-20 | 09-20 15:00:00 | 0.953 / 95 / 0.932 | 0.953 | 2,590 -> 2,613 | +0.9%, crossed 2,600 |
| 13-15 | sol above-120; between 120-130; between 110-120, sep-25 | 09-25 15:50-15:57 | 0.950-0.979 | 0.940-0.979 | 119.2 -> 120.13 | +0.8% in the last 10 min, crossed 120 |
| 16-17 | sol and eth up-or-down, sep-29 | 09-29 15:01:30 | 0.950 / 0.979 | at the ask | SOL -1.65%, ETH -1.3% | reversed below the open of the day |
| 18 | bitcoin-up-or-down-on-october-1 | 10-01 15:44:10 | 0.950 / 70 / 0.940 | 0.950 | 83,889 -> 84,163 | +0.3%, crossed the day's open |
| 19-21 | btc above-86k; between 86-88k; between 84-86k, oct-6 | 10-06 15:01-15:13 | 0.950 | 0.930-0.950 | 86,655 -> 85,721 | -1.1%, crossed 86k |
| 22-27 | btc above-82k, between 80-82k, between 82-84k; eth above-2500, between 2400-2500, between 2500-2600, oct-8 | 10-08 15:00-15:03 | 0.950-0.978 | at the ask | BTC -2.0%, ETH -3.8% | both fell through two strikes in the hour |
| 28 | solana-up-or-down-on-october-11 | 10-11 15:00:00 | 0.950 / 87 / 0.920 | 0.950 | 109.7 -> 112.0 | +2.1%, reversed above the open |
| 29 | ethereum-up-or-down-on-october-15 | 10-15 15:00:05 | 0.961 / 144 / 0.941 | 0.954 | 2,399 -> 2,441 | +1.7% |
| 30-35 | btc between 82-84k, above-82k, between 80-82k; eth between 2400-2500, above-2400, between 2300-2400, oct-19 | 10-19 15:21-15:22 | 0.950-0.960 | 0.950-0.960 | BTC -0.65%, ETH -1.0% | small drop through 82k and 2,400 |
| 36 | bitcoin-up-or-down-on-november-8 | 11-08 16:00:00 | 0.960 / 115 / 0.950 | 0.960 | 76,083 -> 75,780 | -0.4% (the study's one loss) |
| 37 | ethereum-up-or-down-on-november-8 | 11-08 16:27:00 | 0.950 / 35 / 0.940 | 0.950 | 2,241 -> 2,231 | -0.5% |
| 38 | xrp-updown-1d-1795021200 (Nov 19) | 11-19 16:50:05 | 0.979 / 20 / 0.957 | 0.979 | 0.9732 -> 0.9693 | -0.4% in the last 10 min |

In every losing ticket the book showed a narrow, real level at the trigger (bid within 0.03; at least 10 USD at the
ask), the fill came at or below the trigger ask, and the spot price crossed the strike (or the day's open) after the
trigger. The losses come in bundles: one move of BTC or ETH through a strike takes the "above" market and both
neighbouring "between" bins together (Aug 19: 6 tickets, Oct 8: 6, Oct 19: 6, Sep 11: 3, Sep 25: 3, Oct 6: 3).
The worst asset-days: SOL 09-25 -30.0, ETH 10-08 -30.0, BTC 10-06 -29.8, ETH 10-19 -29.4, BTC 09-11 -29.2,
ETH 08-19 -29.0 USD.

Full detail per losing ticket (top 10 ask levels at the trigger, recorded best prices) is in
data/leads_archive_replay/lead3/tickets_all_off0.parquet; the Binance check is in
data/leads_archive_replay/lead3/losers_underlying.txt.

## Attacks on the result (it is negative, but the losses must be real)

- Token mapping: for all 204 filled "above" tickets of BTC/ETH/SOL/XRP the favourite was on the side of the strike where
  the Binance spot stood at t_d (204 of 204, `check_side.py`). The losses are not a Yes/No swap.
- Outcomes from gamma `outcomePrices` only; the losing moves are confirmed by Binance in every case above.
- Look-ahead: decisions use the book replayed at t_d on the receive clock; fills the book at t_d + 2 s; nothing after
  the market's `market_resolved` row or after closedTime. 3 of 817 filled tickets have t_d after endDate (+1.03 USD).
- Replay errors: 99.76% match at order decisions; of the 38 losing tickets 31 match the recorded row and 7 start from
  the opening state (no recorded row yet in the hour); none mismatches.
- One asset-day carrying the result: no single asset-day carries the whole-archive total; the verdict-sample stop is
  carried by one day (Aug 19, ETH and BTC) by construction of the stop. The design effect is the one the rules file
  anticipated (strikes of one asset die together).
- Fill rate depending on the outcome: yes, in the bad direction (100% of losers filled, 93% of winners).
- Markets the rule does not name: excluded before any data (stock ladders, non-24 h Up/Down, hourly ladders).

## Limitations

- The archive's receive clock (timestamp + recv_lag_ms) stands for the Mac's receive clock, and the replayed WebSocket
  book for the live program's REST poll every 5 s. The Mac in Serbia is further from London than the recorder may be.
- The archive keeps one token per market and hour; the other token's book is the mirror. Our own order's queue place
  and its effect on the book are not modelled (the paper model of the rules file, which ignores both).
- Close = gamma closedTime as shown today; the market list is today's gamma listing (closed markets included).
- 2 of 678 planned hours (2026-11-30 16 and 17 UTC) are not in the archive yet; they cannot change the decision,
  which was reached on 2026-08-19.
- Choices where the protocol leaves room are in NOTES_IMPL.md; they were written before the main run. The code was
  tested on one hour (2026-08-18T15, 4 filled tickets seen) before NOTES_IMPL.md was finished; nothing was changed
  after the main run started except speed (grouping by asset), storage (gzip of the extracts) and a rerun of the
  replay from the first hour with all five grids, which gave identical rows for the hours compared.
- Variants run: the verdict grid and the four shifted grids of the protocol (5 runs of the same code); nothing else.

## Ideas, not tested

- A fair-value filter (distance of the spot price to the strike against volatility and time left), the auditor's
  idea in resolution_bonds/audit.md: every loss here is a spot move of 0.4-5.7% through a strike in the last hour. This
  is a new idea and would need a new protocol and new data.
- The "dip / reach" and "between tails" classes had no loss (68 tickets) and XRP 1 loss in 105 tickets: subsets of a
  failed rule; by the rules file they do not reopen the lead.
- Weekend tickets (159, 4 losing, +0.13 USD) look better than weekdays: same remark.
