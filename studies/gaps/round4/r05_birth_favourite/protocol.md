# R4-05 (registry B15). The expensive side at the birth of a market: follow the first buyer at 0.70-0.90

Written by the coordinator on 2026-12-01 before any number of this test was computed. Frozen by the commit that adds
this file. `studies/gaps/round2/COMMON.md` and `studies/gaps/round1/COMMON.md` apply in full (requests, hosts,
verdict order with INCONCLUSIVE first, no thresholds changed after the fact, no variants added).

## Where the hypothesis comes from, and why the sample is new

R4-04 (census of first trades, births of 20-23 November, NEUTRAL, audit HOLDS) reports in a descriptive table,
without intervals, that the result of a first trade depends strongly on the price paid: tokens bought under 0.30 lost
46-51% within 24 hours, tokens bought at 0.70-0.90 gained 8.2% (162 thousand USD), tokens bought above 0.90 gained
2.4%. That table was read after the numbers existed, so it is a hypothesis and nothing more. This test states a
tradable rule in advance and runs it on births that R4-04 did not read.

## Data

- The recorded hours of the whole venue from 2026-11-25T02 to 2026-11-29T23 UTC (the 118 hours of the exchange sweep
  that R4-04 did not process), read with R4-04's extraction code, copied unchanged into this folder except for the
  hour list (`studies/gaps/round4/r04_first_takers/`: its `NOTES_IMPL.md`, scripts and `audit.md` say what the code
  does; the pre-print book state is taken 100 ms before the print, as R4-04 established on its 50-print check).
- Market creation time, event membership, scheduled end date, category and outcomes: the public market records, as
  in R4-04 (copies on disk first; requests only for what is missing, under the COMMON rules).
- Fees: the taker fee by the formula and the rates of the venue's documentation in `data/pm_docs/` for the market's
  category, on the buy and on the sale. Where the rate of a category cannot be established, the highest documented
  rate is used and the entries are counted.

## Sample

Births (R4-04's definition: creation inside the record, first book or print within one hour of creation) created in
[2026-11-25 02:00, 2026-11-28 18:00) UTC, so that every entry has 24 hours of record after it. Classes L and S of
R4-04. Excluded from the deciding numbers and reported apart: sports, esports, and every market whose scheduled life
(scheduled end minus creation) is under 25 hours.

## Rule F (fixed here)

- Trigger: the first taker buy of a token at market age 0-6 hours with a price paid from 0.70 to 0.90 inclusive.
- Entry: 60 seconds after the trigger, buy 20 USD of the same token at the displayed asks of that moment, walking the
  book, never above 0.90. A partial fill counts with what was filled; no ask at or under 0.90 means no entry. One
  entry per market: its first trigger.
- Exit for the decision: 24 hours after the entry, sell the position into the displayed bids of that moment, walking
  the book. What the bids cannot absorb is valued at the outcome if the market has settled inside the record, and at
  zero otherwise; such remainders are counted.
- Reported next to it: the adjusted midpoint at +24 hours; holding to the outcome where it is known (no sale fee).

## Deciding numbers

- N entries, events, USD spent including fees.
- RET = (sale proceeds after fees at the decision exit minus cost including fees) / cost, pooled.
- Bootstrap of RET over events, 2,000 resamples, seed 20261201: the 5th percentile.
- The largest share of one event in the sum of positive entry results; the largest share of one creation day.

## Verdict (INCONCLUSIVE first)

| Verdict | Condition |
|---|---|
| INCONCLUSIVE | under 100 entries; or under 30 events; or the decision exit is taken from displayed bids for under 60% of the USD entered |
| KILL | RET is zero or negative; or the 5th percentile is zero or negative; or one event carries over 30% of the positive results; or one creation day carries over 70% |
| CANDIDATE | not KILL, and RET is at least +0.03 |
| WEAK | everything else |

A CANDIDATE permits nothing with money. It would be followed by a paper run on live books.

## Tables to report (no verdict attached)

1. RET at the three marks (exit bids, midpoint, outcome) by class, by category, by creation day, by price paid
   (0.70-0.80, 0.80-0.90), by market age at the trigger (0-1 h, 1-6 h), with event-bootstrap intervals.
2. Replication of R4-04's table of first trades by price paid on this sample: under 0.10, 0.10-0.30, 0.30-0.70,
   0.70-0.90, over 0.90; buys and sells; result at +24 hours and at the outcome; with event-bootstrap intervals.
3. Two mirror rules, same entry mechanics: (G) follow the first buyer under 0.30; (H) after the first buy under
   0.30, buy the other token of the market at its asks if they are at 0.70-0.90.
4. The excluded classes apart: markets with a scheduled life under 25 hours, esports (age from creation where a
   creation time exists), sports if read.
5. Depth: USD offered at or under 0.90 at the entry moment and USD bid at the exit moment, medians; share of entries
   filled in full.
6. Sensitivities that decide nothing: entry 5 s and 300 s after the trigger; entry size 5 and 100 USD; without fees.

## What would make the result untrustworthy (check and report)

Side mislabelling; look-ahead in the entry (the book must be the one displayed 60 s after the trigger, not a later
one); an exit taken from a midpoint instead of bids; outcomes of one week moving together (crypto and weather
ladders: report by event family and by day); frozen recordings; memory: the extraction must stay under 2.5 GB, as
the final pass of R4-04 did; every downloaded hour is deleted right after extraction.
