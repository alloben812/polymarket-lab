# R4-04 (registry RND3-04, decides B14). Census of the first takers of a new market

Written by the coordinator on 2026-12-01 before any number of this test was computed. Frozen by the commit that adds
this file. `studies/gaps/round2/COMMON.md` and `studies/gaps/round1/COMMON.md` apply in full (requests, hosts,
verdict order with INCONCLUSIVE first, no thresholds changed after the fact, no variants added).

## Why

Synthesis round 3 produced several ideas about the price at the birth of a market (opening prices without an
anchor, resting offers that the first buyers lift, the previous cycle of a series as an anchor). All of them need a
counterparty: somebody who trades in the first hours at the opening prices. This census measures that flow and what
those first trades were worth later. One census decides the whole family.

## Data

- Prints: the recorded hour files of the whole venue that the lab already extracted (the exchange sweep, 20-29
  November 2026) and the tape files of the 12,300 markets (`data/exchange_sweep_books`, `data/exchange_sweep_tapes`
  and the notes of `studies/gaps/` studies that built them; find what exists before computing). Prices for marks:
  the recorded books (adjusted midpoint as in the yield map; where no book exists, the last print before the mark
  time, flagged).
- Market creation time and event membership: the public market records. Use copies already on disk first; request
  the public market API only for markets without one, under the COMMON rules (one request per 2 s, User-Agent
  research-probe/1.0, several ids per request where the API allows).
- Outcomes: the public market records of closed markets (already on disk where earlier studies saved them).

## Definitions

- A birth: a market whose creation time lies inside the recorded period and whose first recorded book or print is
  within one hour after creation.
- A first trade: a print at market age 0-6 hours. The taker's side is established on a check of 50 prints against
  the book before any deciding number is computed (the convention must hold on at least 95% of them).
- A taker buy: the taker bought an outcome token (Yes or No) from a resting offer. A taker sell: the taker sold into
  a resting bid.
- Value of a first trade for the taker: (mark - price) x size for a buy, (price - mark) x size for a sell, with the
  mark of the same token at +24 hours (the decision mark), and separately at +7 days and at the outcome where known.
- Classes of births, fixed here: (L) markets of events with at least three markets created within the same hour
  (ladders and multi-outcome events); (S) all other births; sports and short crypto markets (lifetime under 24 hours)
  are reported apart and excluded from the deciding numbers.

## Deciding numbers (class L and class S together, sports and short crypto excluded)

- D1 = USD of taker buys at age 0-6 h per recorded day.
- D2 = result of those taker buys at the +24 h mark, per USD bought (negative means the resting sellers won).
- D3 = the same for taker sells (negative means the resting buyers won).
- Bootstrap of D2 and D3 over events, 2,000 resamples, seed 20261201: 5th and 95th percentiles.
- The largest share of one event in D1.

## Verdict (INCONCLUSIVE first)

| Verdict | Condition |
|---|---|
| INCONCLUSIVE | under 20 events with a birth; or the taker-side check fails; or the +24 h mark is missing for over 30% of the USD of first trades |
| EMPTY | D1 under 50 USD a day: nobody trades at the opening prices; the price-at-birth family is closed |
| SELLERS | D1 at least 50, D2 at most -0.05 and the 95th percentile of D2 below zero: resting offers at birth were paid; one event carries at most 50% |
| BUYERS | D1 at least 50, D2 at least +0.05 and the 5th percentile of D2 above zero: taking the opening offers was paid; one event carries at most 50% |
| NEUTRAL | everything else |

SELLERS or BUYERS permits nothing with money: it names the side for a pre-registered trading rule to be written
next. The same reading is reported for taker sells (D3) without a verdict.

## Tables to report (no verdict attached)

1. By class (L, S, sports, short crypto) and by age bucket (0-1 h, 1-6 h, 6-24 h): number of births, prints, USD of
   taker buys and sells, result per USD at +24 h, +7 d and at the outcome.
2. By opening price of the bought token (under 0.10, 0.10-0.30, 0.30-0.70, 0.70-0.90, over 0.90).
3. Class L: sum of the first-hour midpoints over the markets of an event against 1 (how far the ladder is from
   adding up), and the same at +24 h.
4. Births per day and per UTC hour by class.
5. Size of the resting book at age 1 h: USD within 5 cents of the midpoint on each side, median by class.

## What would make the result untrustworthy (check and report)

Side mislabelling; price history used instead of prints (do not use it); frozen recordings (apply the liveness rule
of the yield map); augmented negative-risk "Other" markets (flag them, report with and without); one event or one day
carrying the total; marks from a last print instead of a book (count them).
