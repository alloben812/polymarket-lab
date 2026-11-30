# Audit: lead 1 (BTC 5 minutes) archive replay

Auditor: an independent agent with a fresh context, 2026-11-30, 20:05-20:30 UTC. Checked against `docs/audit-checklist.md`,
`studies/gaps/leads_archive_replay/protocol.md` and section "Зацепка 1" of `docs/forward-tests.md` v1.3.1. I did not edit
the author's files. My code is in `audit/`, my data in `data/leads_archive_replay/lead1/audit/` (41 MB; raw hours deleted
after each replay).

## Verdict: HOLDS. The decision stays ARCHIVE-FAIL

**Corrected headline (same numbers as the author's):** ARCHIVE-FAIL by stop A. The 3rd losing ticket is ticket 94 of 115
filled tickets in time order (btc-updown-5m-1790626800, 2026-09-28). The sample is 432 of 2,520 hours, taken by sha1 order
with no gaps, and touches 104 days. Earlier losses are ticket 41 (2026-08-29) and ticket 80 (2026-09-06), and a 4th
follows at ticket 108 (2026-10-26).

I rebuilt 18 archive hours from fresh downloads with my own code and got 21 of 21 decisions identical: same second,
limit, status, shares, cost, fee and result. That includes all 4 losing tickets.

The replay gate passes on my own replay too. My replay applies events in receive order (the author orders them by
venue time) and matches the recorded best_bid_ask rows at 7,959 of 8,018 decision moments (99.3%) and at 21 of 21 fill
moments.

All 115 filled outcomes match my own gamma pull. Stop B does not fire: the upper 90% Poisson bound is 130.0 tickets,
7.22 a day. The decision does not depend on the doubtful cheap August tickets: all of them won.

The +491.77 USD total (mean +4.28, se 0.48) is not a measure of the rule. Three further facts point the same way:

- At entry prices of 0.90 or more the rule made -17.24 USD on 54 tickets with 4 losses.
- From 2026-09-04 it made -10.84 USD on 39 tickets: mean -0.28 USD, se 0.46, 3 losses. That is a 7.7% loss share
  against a break-even of about 5%.
- It filled 0 tickets in the 39 processed hours from 2026-11-21 to 11-30.

The decision is robust in both directions:

- Drop any one of the 4 losses (for example loss 3, which has the thinnest trade confirmation) and the 3rd loss
  becomes ticket 108: still ARCHIVE-FAIL.
- Every for-information mapping variant of the author has at least 3 losses.
- The sampled hours are a subset of all hours. Each market has at most one ticket and the hours do not overlap, so
  the full archive holds at least these 4 losses and stop A would fire there as well.
- Lead 1 has no ARCHIVE-PASS branch in the protocol. The only alternative would be INCONCLUSIVE, and that needs the
  stop to be invalid or the gate to fail. Neither happened.

## Checks

### 0. Frozen files
`sha256sum` at 20:24 UTC:

| file | sha256 | result |
|---|---|---|
| protocol.md | e214b080...658a2 | as frozen; `git show 4bab15b:...protocol.md \| sha256sum` gives the same hash, and no later commit touches the file |
| pmlab/fair.py | 1644485f... | as the protocol says |
| pmlab/stats.py | 7cc7da99... | as the protocol says |
| docs/forward-tests.md | b2eae2e8...e587 | as reported by the author |

### 1. Independent reproduction (checklist 6)
**Hour selection.** I fixed the selection before opening any per-hour result of the author. I took the author's
processed hours in sha1 order and kept the 12 with the smallest sha1 that hold at least one main decision, using only
the `tag` column of tickets.csv:

> 2026-11-14T09, 09-19T23, 08-29T23, 09-28T21, 09-03T04, 10-12T17, 08-20T13, 09-06T15, 09-08T01, 10-02T02, 10-24T14,
> 09-20T20

I added the 2 smallest-sha1 hours with no decision (2026-09-16T23 and 11-12T05) to look for decisions the author
missed. I also added the 4 hours that hold the losing tickets (08-29T17, 09-06T12, 09-28T20, 10-26T23), because the
decision rests on them. That makes 18 hours in total.

**Code.** All of it is my own and none of it imports the author's code:

- `afetch.sh` downloads one file at a time with UA `research-probe/1.0`.
- `abin.py` downloads the Binance 1 s dumps again for 29 days.
- `gamma_pull.py` pulls the market list from gamma.
- `ahour.py` is the replay. It reimplements the frozen formula of `pmlab/fair.py`: K is the mean close over
  (t0-60, t0]; sigma is the rms of the 900 log returns ending at s, times 1.3; the averaging window is 60 s; EA is the
  same mean. The book is applied in receive order, and a snapshot replaces the token's book.
- `cmp_dec.py` compares my decisions with the author's.

Every process that read data ran as `python3 -I`.

**Result** (`cmp_dec.txt`):

- My decisions 21, the author's 21, identical 21 of 21.
- Seconds where conditions 1-3 held, counted on the 202 windows with no fill: 7,916 against 7,916, with no window
  different.
- The two zero-decision hours give 0 decisions in my replay too.
- On this sample I reproduce the losing tickets exactly: 08-29 Down at 0.93 for -10.04, 09-06 Down at 0.97 for -10.02,
  09-28 Down at 0.97 for -10.02, 10-26 Up at 0.92 for -10.04.

**Replay match.**

- My replay against the recorded best_bid_ask rows: 7,959 of 8,018 decision moments (99.26%). All 59 misses fall in
  one hour, 2026-09-20T20, where the receive-order and venue-order constructions differ. The decision in that hour is
  still identical.
- At fill moments: 21 of 21.
- The author's own rate is 0.99988. The gate of 97% passes on both replays.

### 2. Re-aggregation of the whole tickets table and the decision rule
`reagg.py` reads `out/tickets.csv` (161 main decisions: 115 filled, 46 missed).

- The result arithmetic of every ticket recomputes with 0 mismatches. The fee is 0.05·p(1-p) per share.
- The losing tickets in t_d order are numbers 41, 80, 94 and 108, so stop A fires at 94 of 115.
- Verdict sample up to the stop: n 94, +491.10 USD, mean +5.225, se 0.526, lower 90% bound +4.55.
- All 115 tickets: +491.77 USD, mean +4.276, se 0.478, lower 90% bound +3.664.
- Poisson upper 90% bound: 130.0 tickets in 432 h, which is 7.222 a day. The threshold is 1.0, so stop B is FALSE.
- With 432 hours the minimum of 150 hours is met. The protocol has no volume conditions or checkpoint for lead 1, so
  only stops A and B apply.
- Every by-band, by-day and by-month figure of results.md reproduces:
  - 0.50-0.80: 54 tickets, 0 losses, +497.27 USD.
  - 0.90 and above: 54 tickets, 4 losses, -17.24 USD.
  - The top 3 days carry +468.4 USD; the rest makes +23.9 USD.
  - The 40 missed markets, at an assumed fill at the limit, would have made +9.52 USD with 0 losses.

### 3. Market list
- My gamma pull covers 11 days spread over the period: 08-19, 08-29, 09-08, 09-18, 09-28, 10-08, 10-18, 10-28, 11-07,
  11-17, 11-27. To these I added every window of the 18 audit hours and every ticket market, 3,453 slugs in all.
- Gamma returned all 3,453. Against the author's `markets.jsonl` (`cmp_list.py`) I found 0 differences in conditionId,
  tokens, outcomes, outcomePrices and orderMinSize, 0 missing slugs and 0 results other than 0/1.
- The list holds only slugs `btc-updown-5m-<t0>`. It is built from every t0 of the hour with `closed=true` and no
  filter on the outcome. Nothing about the outcome was used to build it.
- The author lists 12 windows missing from gamma (2026-11-01T06, the US clock change) and 1 window with no archive
  rows. None of them is in my sample.

### 4. Look-ahead (checklist 1)
- **Model inputs.** The model is called with t = s and uses only Binance closes of seconds up to s. In `fair_up`,
  `px.price(s)` is the close of second [s, s+1), sigma uses the returns ending at s, and `mean_between` covers
  (t0+240, s]. The second input is the same model at s-2. Condition 1 holds the second to [t1-61, t1-3]. My
  reimplementation gives the same values and identical decisions.
- **Decision clock.** t_d = s + 1.15 s on the archive receive clock (`timestamp + recv_lag_ms`), so second s is closed
  0.15 s before the decision. The recorder's median lag is 8 ms (author's figure); I did not measure the
  Binance-to-archive clock offset. The live rule's timer (s+1.25) and its "late trade" handling are not modelled
  because the dumps carry closes only. This is a mapping limitation the protocol accepts, and it cannot add a loss.
- **Order of data.** The decision book is the book received by t_d, and the fill book is the book received by
  t_d + 1.0 s. In the author's `Book.at` both snapshots and changes are filtered on receive time. My receive-order
  replay gives the same fills.
- **Limit.** The limit is min(f_s, f_{s-2}) - 0.02, as the rule says, and the ask must be at least 0.50.
- **Resolution.** No fill happened after a `market_resolved` row. Every fill moment is at or before t1 - 0.85 s.

### 5. Fills (checklist 2)
For each of my 21 decisions I counted the archive's `last_trade_price` prints of the market within ±10 s of the fill.
A print counts as "at or better" when the favourite traded at or below our limit, or the other token at or above
1 - limit.

**Losing tickets.**

| loss | prints within ±10 s | at or better | at or better after the fill | shares at or better |
|---|---|---|---|---|
| 1 | 153 | 66 | 44 | 1,545 |
| 2 | 244 | 222 | 197 | 6,383 |
| 3 | 191 | 48 | 7 | 2,136 |
| 4 | 251 | 251 | 172 | 7,115 |

The book was live and others traded through our price. Loss 3 has the thinnest confirmation after the fill. Without
it, stop A still fires at ticket 108.

**Winners at normal prices (0.90-0.97).** They have 86-710 prints each, so the fills are confirmed.

**Cheap tickets.** In my sample, the Down ticket at 0.64 in btc-updown-5m-1787234100 (2026-08-20) has 0 prints of any
kind within 10 s. That corroborates the author's stale-book finding (9 of 9 in their check). The 0.80 ticket of the
same hour has 305 prints, so not every cheap ticket is stale. These tickets only add to the positive total and play no
role in the decision.

**Outcome dependence.** All 4 decisions whose favourite lost were filled. Decisions whose favourite won were filled
70.7% of the time, and the missed markets would have made +9.52 USD with 0 losses. The filter is adverse (losers fill
more easily, because sellers pour in on a reversal). It does not flatter the rule. A live program faces the same thing.

### 6. Outcomes
All 115 filled tickets, the 4 losing ones included, match `outcomePrices` in my own gamma pull (0 mismatches). For the
losses, the author also quotes gamma's priceToBeat and finalPrice, and both are consistent with the result.

### 7. Departures and choices made after seeing results
- **Ticket size.** NOTES_IMPL item 4 buys 10 USD of notional and adds the fee on top; the rule spends 10 USD
  including the fee. The difference is under 0.05 USD a ticket and does not change the stop.
- **Fee rate.** The fee is 0.05 everywhere, as the rules file says. Gamma shows 0.01 today; at that rate the total is
  +503.61 USD, for information only.
- **When the choices were made.** Items 1-15 were fixed at a pilot with 0 filled tickets, and items 16-19 before
  `analyze.py` ran. The two mid-run fixes do not use outcomes: the `crypto.bitcoin` file for late November, and
  deleting extracts to save disk.
- **Discarded pilot.** The row_ordinal pilot (71% match) was discarded and is counted.
- **Variants.** Only the 4 for-information variants named in the protocol were run.
- **Hours.** The sha1 order is verified: the 433 hours attempted are exactly the first 433 of the order with no gap;
  one hour is not in the archive.
- I found no choice that favours the decision.

### 8. Discovery-period split
- The discovery period is 2026-11-21..26.
- Before it: 393 hours, 115 filled tickets, 4 losses, +491.78 USD.
- Inside: 22 hours, 3 decisions, 0 filled.
- After: 17 hours, 0 decisions.
- The two parts differ completely. The tape study's 2.5 qualifying markets a day did not show up as fillable book
  liquidity in November: 0.8 tickets a day across November, none from the 21st on. The monthly fill rate falls from
  24.4 tickets a day in August (largely stale cheap books) to 6.7 in September, 2.8 in October and 0.8 in November.

## What a live program would get (about 200 EUR, 10 USD tickets)

From 2026-09-04, after the stale-looking August books, the replay gives:

- 2.6 tickets a day (39 in 360 h), down to 1.85 a day from October and 0.8 a day in November.
- A mean of -0.28 USD a ticket.
- An average win of +0.53 USD against losses of -10.02 to -10.04 USD.

A ticket ties up 10 USD for under a minute, so capital is not the constraint. Variance is: one loss wipes out about
19 wins.

Hundreds of other takers print in the same 10 seconds as each loss, so the cheap ask is visible to everyone. When it
survives our 1 s delay, it usually does so because the price is turning against us.

At 2.6 tickets a day and -0.28 USD each, the expectation is about -0.7 USD a day, about -5 USD a week. The noise is
±10 USD a week. My honest expectation is zero or negative.

## To trade this live you would need
You would need a new rule tested under a new protocol, not this one:

- A basis band on the official Chainlink scale. Two of the four losses had a Binance-to-Chainlink start gap of 42 USD
  and 137 USD.
- A margin that covers the 45-70 USD last-minute moves behind all four losses.
- A liveness test of the book.

Such a rule would then have to show a loss share clearly below about 4-5% on several hundred out-of-sample fills
before any money. Under the protocol the ARCHIVE-FAIL closes lead 1, and a positive-looking subset (cheap August
tickets, weekdays) does not reopen it.

## What is checked and clean, and what is not
- **Clean:** the frozen hashes; the hour selection; 21 of 21 decisions on 18 rebuilt hours; the conditions 1-3 counts;
  the replay match; the market list on 11 days plus the audit hours; all 115 outcomes; all of the table's arithmetic;
  the stops; the absence of look-ahead in the model and the book; the robustness of stop A to dropping any one loss.
- **Not checked:** the 2,088 unprocessed hours, which cannot remove the stop; the Binance live-stream timer and late
  trades; the Mac clock offset; why the August books go stale (a recorder question for other studies of August hours).
