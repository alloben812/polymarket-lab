# Lead 1 (BTC 5 minutes, favourite cheaper than the model in the last minute): archive replay

Executed 2026-11-30, 19:02-20:20 UTC, by `studies/gaps/leads_archive_replay/protocol.md` (frozen, commit 4bab15b) and the
rule of `docs/forward-tests.md` v1.3.1, section "Зацепка 1". Status: **partial** (432 of 2,520 planned hours processed,
a random sample of hours by sha1 order, all 104 archive days touched).

## Decision: ARCHIVE-FAIL

- Stop A, the 3rd losing ticket among the filled tickets of the processed hours in time order: **TRUE**. It is ticket
  94 of 115 (btc-updown-5m-1790626800, window starting 2026-09-28 20:20 UTC). Earlier losses: ticket 41 (btc-updown-5m-1788026100,
  2026-08-29) and ticket 80 (btc-updown-5m-1788696600, 2026-09-06).
- Stop B, part 1: at least 150 hours processed: **TRUE** (432).
- Stop B, part 2: the upper 90% Poisson bound of filled tickets a day is below 1.0: **FALSE** (115 filled tickets in
  432 h; bound 130.0 tickets, which is 7.22 a day).
- Replay gate, match rate >= 97%: **TRUE** (0.99988).
- The decision rule gives ARCHIVE-FAIL because stop A fired, the replay gate holds and nothing else decides. Under
  protocol.md "What each outcome means", the lead's forward paper stage stops and no money goes to it.

The positive total (+491.77 USD on 115 tickets) does not argue against the decision. 497 USD of it comes from 54 tickets
bought at 0.50-0.80 in August and the first days of September. On 2026-08-26, 08-31 and 09-03, 3 of the 41 days with
tickets, the total was +468 USD. In the 9 such cheap tickets I checked, the archive shows **no trade at all** in the
market within 10 s of the fill. The tickets at the rule's normal prices (0.90-0.98) made **-17.24 USD on 54 tickets,
with all 4 losses among them**. From 2026-09-04 onward, the rule made -10.84 USD on 39 tickets with 3 losses. Inside and
after the lead's discovery period it filled nothing (0 tickets in 39 processed hours).

## Hashes (sha256)

| file | expected | at start, 19:02 UTC | at the end, 20:19 UTC |
|---|---|---|---|
| studies/gaps/leads_archive_replay/protocol.md | e214b0801823597dc03f7be4a12ab9d6756ae1bbf4cf67b17cc1f1ab082658a2 | equal | equal |
| pmlab/fair.py | 1644485f71669e6557ac02ac84c0c2295f3c34e2fcbb9c49f8d3c34c8961dd1e | equal | equal |
| pmlab/stats.py | 7cc7da999a2f0b667679ee6ab958cfa27e3c3357b3beaab089cd0a768f318ba9 | equal | equal |

docs/forward-tests.md was not edited (sha256 at the end b2eae2e8...e587). Neither protocol.md nor the rules file was changed.

## Data

- Markets: gamma `/markets?slug=btc-updown-5m-<t0>&closed=true` for all 30,240 windows of the 2,520 hours (no
  outcome filter). Gamma returned 30,155. In the processed hours: 5,184 windows, 5,171 replayed. 12 windows are missing
  from gamma, all in 2026-11-01T06 (the hour of the US clock change). 1 window has no rows in the archive
  (btc-updown-5m-1788461700, 2026-09-03T18). Every replayed market has a 0/1 result in gamma `outcomePrices`, so 0
  markets have no 0/1 result. Fees: gamma shows `feeSchedule.rate` 0.01 today for every filled market; the verdict uses
  0.05.
- Hours: 2,520 planned, 432 processed (17.1%), in sha1(hour tag) order from the start of that order, with no gaps. That
  makes the processed set a random sample of hours spread over the whole archive (first 2026-08-18, last 2026-11-30,
  104 calendar days touched), not the first days. 1 hour is not in the archive (2026-08-18T04, listing 404). No hour
  failed to download. The other 2,087 hours were not reached in the time budget and are not processed.
- Binance: 1 s closes of BTCUSDT from the daily dumps for 2026-08-17..11-29 (`data/binance_1s`, three days fetched
  today) and from the public mirror for 2026-11-30. 0 windows have a model NaN.
- Decisions (main variant): 161. By status: filled 115, missed 46, below minimum 0, after resolution 0.
  - Windows where conditions 1-3 held on some second: 4,004.
  - Of these, "not by price" (condition 4 never held): 3,849.
  - Windows with at least one decision: 155.
- Replay match rate at decision moments: 195,576 of 195,600 = **0.99988**. There were 45 moments with no recorded
  best_bid_ask row yet; they are left out of the rate. Diagnostic at fill moments, for hours processed after 19:16 UTC
  only: 96 of 100.
- The archive's receive lags (price changes, per-hour quantiles, median over hours): p50 8 ms, p90 28 ms, p99 182 ms.
  The Binance-to-archive clock assumption therefore sits well inside the 1.15 s delivery-plus-close step. The
  per-hour maxima reach 97 s (rare stalls of the recorder).
- The stored token was "Up" in all 5,171 windows. Buying Down walks the Up bids at 1 - price.
- A first version of the replay ordered snapshots against price changes by `row_ordinal`. That gave a 71% match and 5
  false fills on the pilot hour. `row_ordinal` is numbered per event type in this archive. The replay used for every
  number here orders by venue timestamp (NOTES_IMPL.md, item 8).

## Verdict sample (filled tickets in time order up to and including the 3rd losing ticket)

| filled | clusters (markets) | calendar days | losing | total USD | mean USD / ticket | se | lower 90% | t |
|---|---|---|---|---|---|---|---|---|
| 94 | 94 | 26 | 3 | +491.10 | +5.224 | 0.526 | +4.550 | 9.93 |

Losing tickets:
- btc-updown-5m-1788026100, 2026-08-29: Down at 0.93, -10.04 USD.
- btc-updown-5m-1788696600, 2026-09-06: Down at 0.97, -10.02 USD.
- btc-updown-5m-1790626800, 2026-09-28: Down at 0.97, -10.02 USD.

The error estimate is `pmlab.stats.ratio_cluster` with cluster = market and one ticket per market. The mean is not a
measure of the rule; see "Attack on the result".

## All processed tickets (115)

| filled | clusters | calendar days | losing | total USD | mean / ticket | se | lower 90% | t |
|---|---|---|---|---|---|---|---|---|
| 115 | 115 | 41 | 4 | +491.77 | +4.276 | 0.478 | +3.664 | 8.94 |

The 4th loss: btc-updown-5m-1793058300, 2026-10-26, Up at 0.92, -10.04 USD.

- Tickets a day: 6.39 (115 in 432 h = 18.0 days). By month: Aug 24.4, Sep 6.7, Oct 2.8, Nov 0.8.
- Fill rate: 115 of 155 markets with a decision (0.742); 1.03 decisions per filled market.
- Missed markets at an assumed fill at the first decision's limit: 40 markets, +9.52 USD (+0.238 a market, 0 losing).
- Mean entry price 0.7427 against a best ask at the trigger of 0.7405 (+0.0021). Mean limit 0.9752. 14.8 shares a
  ticket. 1.07 levels walked.
- Fill rate against outcome: decisions whose favourite won were filled 70.7% (157 decisions). The 4 decisions whose
  favourite lost were all filled (4 of 4). That is the adverse-selection direction, on a tiny count.
- For information, the fee at gamma's rate (0.01 on all 115 markets): +503.61 USD.

## For-information variants of the mapping (each a full re-run; no role in the decision)

| variant | decisions | filled | losing | total USD | mean | se | lower 90% |
|---|---|---|---|---|---|---|---|
| main: delivery 0.15 s, fill +1.0 s | 161 | 115 | 4 | +491.77 | +4.276 | 0.478 | +3.664 |
| fill +0.5 s | 159 | 127 | 4 | +501.27 | +3.947 | 0.445 | +3.377 |
| fill +2.0 s | 176 (1 below min) | 106 | 3 | +498.25 | +4.700 | 0.488 | +4.075 |
| delivery 0.05 s | 159 | 116 | 4 | +491.09 | +4.234 | 0.475 | +3.625 |
| delivery 0.30 s | 154 | 115 | 3 | +501.52 | +4.361 | 0.462 | +3.768 |

Every variant carries the same August cheap-book tickets. With a longer fill delay the missed share rises (fill +2.0 s:
69 missed against 46).

## Tables (main variant)

By month:

| month | hours | windows | cond. 1-3 windows | not by price | decisions | missed | filled | losing | total USD | mean | tickets/day |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 2026-08 | 60 | 720 | 578 | 512 | 66 | 5 | 61 | 1 | +401.26 | +6.578 | 24.4 |
| 2026-09 | 125 | 1,500 | 1,164 | 1,118 | 50 | 15 | 35 | 2 | +90.53 | +2.587 | 6.72 |
| 2026-10 | 127 | 1,524 | 1,102 | 1,073 | 30 | 15 | 15 | 1 | -3.98 | -0.265 | 2.84 |
| 2026-11 | 120 | 1,440 | 1,160 | 1,146 | 15 | 11 | 4 | 0 | +3.96 | +0.991 | 0.80 |

By weekday and weekend:

| | hours | windows | cond. 1-3 | not by price | decisions | missed | filled | losing | total USD | mean | tickets/day |
|---|---|---|---|---|---|---|---|---|---|---|---|
| weekday | 302 | 3,624 | 2,990 | 2,873 | 123 | 29 | 94 | 2 | +501.80 | +5.338 | 7.47 |
| weekend | 130 | 1,560 | 1,014 | 976 | 38 | 17 | 21 | 2 | -10.02 | -0.477 | 3.88 |

By discovery period. The period is 2026-11-21..11-26, from `studies/gaps/btc5m_lockin/protocol.md`, section "Period":
windows 2026-11-21 00:00 to 11-26 23:55 UTC, tuning on 21-24 and reporting on 25-26.

| period | hours | windows | cond. 1-3 | not by price | decisions | missed | filled | losing | total USD |
|---|---|---|---|---|---|---|---|---|---|
| before (to 11-20) | 393 | 4,716 | 3,633 | 3,481 | 158 | 43 | 115 | 4 | +491.78 |
| inside (11-21..26) | 22 | 264 | 226 | 223 | 3 | 3 | 0 | 0 | 0 |
| after (11-27..30) | 17 | 204 | 145 | 145 | 0 | 0 | 0 | 0 | 0 |

By entry price (filled tickets with a result):

| entry price | tickets | losing | total USD |
|---|---|---|---|
| 0.50-0.80 | 54 | 0 | +497.27 |
| 0.80-0.90 | 7 | 0 | +11.74 |
| 0.90-0.95 | 15 | 2 | -10.46 |
| 0.95-1.00 | 39 | 2 | -6.78 |

## Attack on the result

- Look-ahead. The model uses Binance closes up to second s; condition 4 uses the book received by s + 1.15 s; the fill
  uses the book received by t_d + 1.0 s; the outcome is gamma's. No fill happened after a `market_resolved` row.
- One asset-day carrying the total: **yes**. Three days carry +468 of +492 USD:
  - 2026-08-26: +201.65 USD on 21 tickets.
  - 2026-08-31: +170.94 USD on 18 tickets.
  - 2026-09-03: +95.28 USD on 11 tickets.

  Without the best 3 days the total is +23.90 USD on 65 tickets, with 4 losses.
- Fills against orders that were not really there: **likely for the cheap tickets**. `check_trades.py` looked at the
  archive's own trade rows (`last_trade_price`) within 10 s of the fill for 14 tickets: every losing ticket, the 5
  cheapest, and 5 drawn at random (seed 1); the selection was fixed before it ran.
  - All 9 tickets with entry 0.50-0.86 (2026-08-21, 08-26, 08-31): **0 trades** in the market within 10 s.
  - All 5 tickets at 0.92-0.97: 153-251 trades within 10 s, with 1,545-9,372 shares traded at or below the ticket's
    limit.

  An ask at 0.50 on an outcome the model puts at 0.99+, sitting through the last minute with no trade at all, is either
  a stale stretch of the recording or a book that no live taker could use. The book replay matches the archive's own
  best_bid_ask rows, so the replay is faithful to the archive; the archive itself is in doubt for those stretches. I do
  not count these tickets as evidence of an edge.
- Fill rate against outcome: the 4 losing decisions were all filled; the winners were filled 71% of the time (see
  above).
- Markets the rule does not name: none. Only slugs `btc-updown-5m-<t0>` for windows inside the processed hours were
  used.
- At the rule's normal prices (0.90-0.98) the rule loses: -17.24 USD on 54 tickets, 4 losses. The rules file's break-even
  loss share is 3.9% at 0.959; here 4 of 54 is 7.4%.

## Losing tickets one by one

1. **btc-updown-5m-1788026100** (2026-08-29, window 17:55-18:00 UTC).
   - The rule bought Down at 0.93 at s = t1 - 57 s with f = 0.9990 / 1.0000. Binance EA was 22 USD below K (78,035.68).
   - BTC rose about 45 USD within 15 s and kept rising: the Binance end TWAP was 78,056.70. Officially, priceToBeat
     78,032.44 and finalPrice 78,048.19, so Up won.
   - The book had 153 trades within 10 s, 66 of them at or below the limit. A real reversal against a normal book.
2. **btc-updown-5m-1788696600** (2026-09-06).
   - Down at 0.97 at t1 - 59 s with f = 1.0000 on both clocks. EA was 21 USD below K (79,899.36).
   - BTC climbed 50 USD in the next 20 s. Binance end TWAP 79,922.46; official priceToBeat 79,900.70 and finalPrice
     79,920.56 (Up).
   - 244 trades within 10 s. A real reversal.
3. **btc-updown-5m-1790626800** (2026-09-28).
   - Down at 0.97 at t1 - 47 s with f = 0.9970 / 0.9985. EA was 22 USD below the Binance K of 83,505.88. The official
     priceToBeat was 83,463.85, 42 USD lower: the Chainlink-to-Binance basis was large in this window.
   - BTC rose about 70 USD to the end. Binance end TWAP 83,509.18; official finalPrice 83,465.43, so Up won by 1.6 USD.
   - 191 trades within 10 s. A reversal plus a basis miss: on the official scale the margin at the trigger was smaller
     than the model believed.
4. **btc-updown-5m-1793058300** (2026-10-26, after the stop).
   - Up at 0.92 (ask 0.89 at t_d) at t1 - 61 s with f = 0.9927 / 0.9942. EA was 20 USD above the Binance K of 80,142.82.
     The official priceToBeat was 80,005.53, a basis of -137 USD.
   - BTC fell 45 USD in 20 s. Binance end TWAP 80,126.48 (below K); official finalPrice 79,991.93, so Down won.
   - 251 trades within 10 s, all at or below the limit. A real reversal.

All four losses come from the same pattern: the rule buys at 0.92-0.97, about 20 USD of margin on the Binance scale, at
45-60 s before the end, and BTC moves more than that margin in the remaining time. The 18.63 USD band does not cover
moves of 45-70 USD in the last minute.

## Limitations

- Partial run: 432 of 2,520 hours (17.1%), a random sample of hours by sha1 order, all 104 days touched. The decision
  needs no more hours: stop A fired on the processed tickets in time order, and adding hours cannot remove a loss.
  Strictly, the "3rd losing ticket in time order" is counted among the sampled hours, not among all hours.
- The archive's book for the cheap August tickets may be stale (0 trades within 10 s in 9 of 9 checked). The replay
  cannot tell a stale recording from a real untouched order.
- The model is fed Binance 1 s closes from the dumps, not the live stream with the rule's closing events, the timer
  and late trades. The receive clock of the archive stands for the Mac's clock, and the Binance offset is not measured.
- The trade-row check covers 14 tickets only. It was not run on all 115 because every hour has to be downloaded again.
- Gamma shows each market's fee rate as of today (0.01 for these markets). The verdict uses the rules file's 0.05.

## Ideas, not tested

- Re-run with a filter of "trades in the last N seconds of the market" as a liveness test of the book. That is a new
  rule and would need a new protocol.
- Measure how often the archive's crypto books freeze (no price change and no trade for more than 10 s inside a live
  window) by month. The August cheap tickets suggest a recorder problem that would also affect other studies of
  August hours.
- Express the basis band on the official (Chainlink) scale: in two of the four losses the Binance-to-Chainlink start
  difference was 42 USD and 137 USD.

## What was run (counted)

- One main run of the rule plus the 4 information variants listed in the protocol, on the same 432 hours.
- One pilot of 3 hours with a faulty replay (row_ordinal order), discarded. Its 5 false fills appear in no number here.
- One trade-row check on 14 tickets.
- Nothing else.

## Files

- Code: `studies/gaps/leads_archive_replay/lead1/` (hours.py, gamma_list.py, binance_cache.py, binance_1130.py,
  fetch_hour.sh, extract.py, compute.py, driver.py, analyze.py, check_trades.py, run_checks.py); choices in
  NOTES_IMPL.md; run state in PROGRESS.md.
- Outputs: `out/summary.json`, `out/tickets.csv` (all 161 main-variant decisions), `out/report.txt`,
  `out/trade_check.json`, `out/markets_processed.csv` (small copy of the market list for the processed hours).
- Data: `data/leads_archive_replay/lead1/`:
  - `markets.jsonl` (gamma), `dec/<tag>.json` (per hour), `decisions_all.csv` (all variants), `windows.csv`;
  - `logs/status.jsonl` (per hour), `checks/`, `btc1s.npz`, `btc1s_1130.npz`.
