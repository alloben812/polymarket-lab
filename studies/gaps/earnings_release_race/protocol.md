# Protocol — company numbers as a race (earnings releases)

Written 2026-11-30 ~11:45 UTC, before any outcome-based statistic was computed. Inspected beforehand (formats and
counts only): gamma event list for tag `earnings`, one market's fields and rule text, one tape's row format, one
EDGAR submissions JSON, reachability of EDGAR / wire feeds. Frozen once saved; new ideas go to "Ideas, not tested"
in `results.md`.

## Question

When a company publishes the number that decides a Polymarket earnings market (EPS above the consensus strike), is
there a window of seconds to minutes in which stale prices can still be taken by a simple program with second-level
reaction, after the taker fee? How many such events per month, and how many dollars per month for an account of
about 200 EUR (order size 20-50 USD) and about 2,000 USD (order size 200 USD)?

## Data

- Universe (family A, primary): every closed gamma event with tag `earnings` whose `endDate` is in
  2026-08-01 .. 2026-11-29 (471 events, one binary market each: 354-ish non-GAAP EPS, 191-ish GAAP EPS beat markets,
  plus a handful of other titles; all are kept and labelled by slug). Saved to `data/gaps_earnings/events_closed.json`.
- Family B (operating numbers: "revenue above X", "deliveries", "subscribers"): found by gamma `public-search`
  (queries "revenue be above", "deliveries", "subscribers above"), closed, endDate in the same window. Descriptive
  only, executed only if time remains after family A; otherwise reported as not executed.
- Whole-market tapes: data-api v2 `trades?condition=` (taker-side rows, block time). Cached in
  `data/gaps_earnings/tapes/`.
- Outcome: the resolved winner (gamma `outcomePrices` of the closed market; data-api `tokens` as a cross-check if
  they disagree).
- Publication time from primary timestamps:
  - `T_edgar`: `acceptanceDateTime` (UTC, to the second) of the first 8-K with Item 2.02 in the company's
    data.sec.gov submissions JSON, with filingDate in [endDate - 3 d, endDate + 45 d]. Ticker -> CIK by
    `sec.gov/files/company_tickers.json` (ticker = slug prefix). No such filing (foreign filers with 6-K, ticker not
    mapped): no `T_edgar`.
  - `T_react` (the market's own first reaction, a proxy for the wire time, which cannot be fetched at scale here:
    BusinessWire and GlobeNewswire return 403, PR Newswire RSS has minute stamps and no history): let `p_pre` be the
    winner-equivalent price (see below) of the last print with match time before `T_edgar - 30 min`. `T_react` is the
    match time of the first print in [`T_edgar - 30 min`, `T_edgar + 30 min`] whose winner-equivalent price is
    >= min(0.95, `p_pre` + 0.10). If none: no `T_react`.
  - Anchor `T0 = min(T_edgar, T_react)`. Markets without `T_edgar` are excluded from the timing analysis and counted.
- Match time of a print = block time - 3 s (lab rule). Winner-equivalent price `q` of a taker print: BUY winner at p
  -> q = p; SELL loser at p -> q = 1 - p (a loser bid at p is a winner offer at 1 - p). Taker SELL of the winner and
  BUY of the loser are not offers we could take and are ignored in the fill rules (counted descriptively).

## Measurements (per market, then pooled)

1. Lags: `T_react - T_edgar` (negative = the market moved before the SEC filing was accepted); time from `T0` to the
   first print with q >= 0.95 ("price reflects the number").
2. Stale prints: prints after `T0` with q < 0.95. Dollars traded (shares x q) and taker profit (shares x (1 - q),
   before and after fee) within `T0` + 1 s, 5 s, 30 s, 2 min, 10 min (cumulative). Distinct taker wallets and the
   share of the top three wallets in that profit (within 10 min).
3. Prepared single order, perfect direction (the resolved winner; an upper bound for judgement markets): a buy of the
   winner with limit 0.97 that becomes active at `T0 + d` and takes, in time order, every winner offer revealed by
   prints with match time >= `T0 + d` and q <= 0.97, for no more than the printed size, until S USD are spent or
   10 minutes have passed. Each print we take is removed from the taker who really took it (displacement: an upper
   bound). Net = shares x 1 - cost - taker fee.
   - d in {1 s, 5 s, 30 s, 2 min} after `T0`;
   - plus the "EDGAR poller" timing: active at `T_edgar + L + 2 s`, where L is the median latency of the EDGAR
     Atom 8-K feed measured live from this sandbox today (`live_feeds.py`); if that measurement fails, L = 10 s.
   - S in {20, 50, 200} USD.
   That is 5 timings x 3 sizes = 15 variants, all reported. No other variants.
4. Mechanical vs judgement: GAAP diluted EPS vs a strike (rounded to the cent, strictly greater) is labelled
   mechanical; non-GAAP EPS (company-defined adjustments, SeekingAlpha fallback) is labelled judgement. Measured
   check: share of markets whose winner-equivalent price 10 min after `T0` is still below 0.50 (the market's first
   reading pointed the wrong way or stayed unsure), by label.
5. Readability by a program (live, today): EDGAR Atom feed first-seen minus acceptance time; data.sec.gov
   submissions JSON presence right after; PR Newswire earnings RSS first-seen minus pubDate. Historical:
   distribution of `T_react - T_edgar`.

## Fees and fills

- Taker fee per share = rate x q x (1 - q) with the market's CURRENT gamma `feeSchedule.rate` (0.01 for
  `economics_fees`, 0 for `zero_fees`), because a strategy run from now on pays today's rate. Sensitivity: every
  headline number recomputed at rate 0.04 (economics rate before 2026-11-20) and reported next to it, not as a new
  variant. Rebates 0. Makers pay nothing.
- Fills: only from printed sizes at printed prices, after the stated delay (above). No maker (resting) scenario in
  the decision; if reported at all, as a separately labelled optimistic note.

## Time split and clustering

- Early part: endDate 2026-08-01 .. 2026-09-30 (mostly the Q2 season). Late part: 2026-10-01 .. 2026-11-29 (Q3
  season). Nothing is tuned (the cap 0.97, delays and sizes are fixed above); the decision uses the late part only,
  the early part is reported beside it.
- Unit: the market (= the event here). Means per market with standard errors by market; sums with a bootstrap
  over markets (4,000 draws, 95% interval). Per-day figures = sum / number of calendar days in the part.

## Decision rule (late part)

- OPPORTUNITY (worth a live micro-test): at d = 5 s OR at the EDGAR-poller timing, with S = 50 USD, the mean net per
  market is > 0 with the bootstrap 95% lower bound of the sum > 0, at least 20 markets have a fill, and the average
  net per market with a fill is at least 0.50 USD. The micro-test is then specified for that timing.
- SPEED RACE ONLY: the rule holds only at d = 1 s (not reachable by a program with a few seconds of reaction).
- NOTHING TO TEST: neither.
- Any positive result is attacked before reporting: the reaction anchor (does `T_react` come before the wire?),
  displacement of incumbents, perfect direction, duplicate/odd prints, concentration in a few markets (result without
  the 3 best markets).

## Budget and narrowing rule

About 110 minutes in total. If tapes or EDGAR lookups cannot all be fetched by ~12:55 UTC, the sample is narrowed to
the markets already fetched, taken in order of most recent endDate first (the fetch order), and this is stated under
"Limitations".
