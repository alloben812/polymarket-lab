# Protocol: the three forward-test leads replayed on recorded order books

Written by the coordinator session on 2026-11-30 before any hour of the archive was read for these rules. From the
commit that carries this file the protocol is frozen: no changed thresholds, no added variants, no changed decision
rule. Ideas that come up later go to a section "Ideas, not tested" in each results.md.

## Why

Leads 1, 2 and 3 of `docs/forward-tests.md` (version 1.3.1, commit `7042a1c`) were found on trade tapes: the price at
which somebody else traded. Their rules for the forward paper stage are frozen in that file, and the paper stage needs
10 weeks to 5 months of calendar time. The archive of recorded order books used for the whole-exchange sweep covers
2026-08-18..2026-11-30 (105 days). Replaying the frozen rules on those books answers now, without money and without
waiting, the question the tape could not answer: was the price there for us, at our delay, and what did the rule make.

This is not the forward stage and does not replace it. It can close a lead early, and it tells where to look first.

## What is fixed elsewhere and only referred to here

- The rules: sections "Правило (все пороги)", "Модель исполнения" and "Бумажная стадия" of leads 1, 2 and 3 and the
  common sections "Модель бумажного исполнения (одна на всех)" and "Как выносится вердикт" in `docs/forward-tests.md`
  as of commit `7042a1c`. Nothing in them is changed. Where the archive cannot give what the live program would have
  (our own receive times, the REST poll, the Binance stream), the mapping below says what is used instead.
- The model of lead 1: `pmlab/fair.py`, sha256 `1644485f71669e6557ac02ac84c0c2295f3c34e2fcbb9c49f8d3c34c8961dd1e`.
  The error estimate: `pmlab.stats.ratio_cluster` in `pmlab/stats.py`, sha256
  `7cc7da999a2f0b667679ee6ab958cfa27e3c3357b3beaab089cd0a768f318ba9`. Both hashes are checked before the run and
  reported.

## Data

- Source: HF dataset `chitoyuuri/polymarket-l2-v3-1-archive` (PendulumFlow V3.1, CC BY-NC, research only; raw files
  are not kept and never go to git). Hour files `v3.1/<day>/<HH>/<day>T<HH>.<category>*.parquet` and the hour's
  `opening_state` file. Format notes and pitfalls: `studies/gaps/exchange_sweep_books/` (`sweep.py`, `audit.md`,
  `CORRECTION.md`) and `studies/gaps/nhl_repricing_follow/NOTES_IMPL.md`. Tables are written with an explicit schema.
- Clock: the receive time of the recording (`timestamp + recv_lag_ms`) stands for "local receive time" of the rules.
- Book: best bid, best ask and depth of the token, replayed from snapshots and price changes on the receive clock.
  The replayed best prices are checked against the recorded `best_bid_ask` rows at decision times; the match rate is
  reported (the gate is 97%; below it the lead's result is reported as not trustworthy and the verdict is
  INCONCLUSIVE).
- Market lists, fee fields, outcomes: gamma (closed markets included). Outcome of a market: `outcomePrices`.
- Binance (lead 1 only): 1-second closes of BTCUSDT from the public daily dumps (`pmlab/px.py`).
- Requests: neutral User-Agent `research-probe/1.0` everywhere (not `pmlab.http`'s default if it differs); at most
  one archive download in flight per agent; a 429 means pause 90 s and continue at the same or a lower rate; a 403 is
  final. Hours that cannot be downloaded after three polite attempts are listed in results.md.

## Mapping of the live rules to the archive (the same for the verdict of every lead)

1. Polling. Lead 2 polls every 60 s and lead 3 every 5 s. In the replay a poll at time t sees the book as replayed at
   t on the receive clock. The verdict uses the grid t = 0 mod 60 s (lead 2) and t = 0 mod 5 s (lead 3) of UTC. For
   information only: the grids shifted by 30 s (lead 2) and by 1, 2, 3, 4 s (lead 3).
2. Decision time t_d is the poll time (leads 2 and 3). The fill is computed on the book as replayed at t_d + 2 s.
3. Lead 1. Second s is taken as closed at s + 1.15 s (1 s plus 0.15 s for the delivery of the Binance trade that
   closes it; the Mac measured a median of 0.14 s on 2026-11-30). t_d = s + 1.15 s on the receive clock. "The last
   received book" is the book as replayed at t_d. The fill is computed on the book as replayed at t_d + 1.0 s (the
   rule's floor for the delay). For information only: fill delays 0.5 s and 2.0 s, and delivery 0.05 s and 0.30 s.
   The Binance clock and the archive clock are both taken as UTC; the size of that assumption is reported from the
   archive's own receive lags.
4. Fill: the common paper model of the rules file. A fill-and-kill buy for a 10 USD ticket walks the asks of the
   bought token from the best upward while the price is not above the rule's limit and the ticket is not spent
   (buying the other outcome through the token's bids at 1 - price where the archive stores one token per market).
   Fee per level: rate x p x (1 - p) x shares. Fewer shares than the market's minimum order size (gamma
   `orderMinSize`, 5 if absent) is "below minimum", not a trade. No fill at all is "missed". Both are counted.
5. Fee rate: the rates of the rules file, which are today's: 0.05 for lead 1, 0.01 for leads 2 and 3. Where gamma
   shows another rate for a market, the result with that rate is reported for information. Lead 3's market condition
   "fee rate 0.01" is taken as true for every market of its four classes: gamma does not show what an old market
   charged at the time.
6. Lead 2, `startTime`: the value gamma shows today (the value at decision time is not recorded anywhere). Events
   whose `startTime` is later than the close of their first market are flagged and shown separately; they stay in
   the verdict, as the rule says.
7. Ticket result: shares x [the bought token won] - cost, held to resolution. Markets without a 0/1 result are
   listed and left out; their number is reported.

## Samples

- Lead 3: every market of the rule's four classes whose window [endDate - 3600 s, close) lies inside the archive.
  All hours that such windows touch are processed.
- Lead 2: every event of the rule (tag `mention-markets`, types "live" and `earnings`) whose entry window
  [start - 6 h, start - 5 min] lies inside the archive. All hours that such windows touch are processed.
- Lead 1: BTC 5-minute markets. The full set is 2,520 hours and does not fit the run. Hours are taken in the order of
  sha1(hour tag) and processed in that order until the time budget ends; a partial run is then a random sample of
  hours. At least 150 hours must be processed for any verdict other than INCONCLUSIVE.
- Order: tickets are taken in the order of t_d from the first archive day. For leads 2 and 3 the verdict sample is the
  tickets from the first one until all volume conditions of the lead's paper stage hold (lead 2: 420 filled tickets,
  100 events, 42 calendar days; lead 3: 270 filled tickets, 120 asset-days, 42 calendar days), with the lead's stops
  and checkpoint applied in that order. Everything after that point is reported for information.
- Each lead's discovery period (the days its own study used) is taken from the study's files and reported; every
  table is also split into "before the discovery period", "inside" and "after". The split has no role in the verdict.

## Decision rule (one per lead, nothing else decides)

- ARCHIVE-FAIL:
  - lead 3: the 4th losing ticket in the verdict sample; or the volume conditions hold and the pass conditions of
    the paper stage do not (at most 3 losing tickets, mean result at least +0.135 USD a ticket, no filled decision
    that breaks the rule);
  - lead 2: at the checkpoint of the first 210 tickets with known outcomes the mean result is zero or negative; or
    the volume conditions hold and the pass conditions do not (mean at least +0.344 USD a ticket and the lower 90%
    bound of `ratio_cluster`, cluster = event, above zero);
  - lead 1: the 3rd losing ticket among the filled tickets of the processed hours taken in time order; or at least
    150 hours are processed and the upper 90% Poisson bound of filled tickets a day is below 1.0, which is the rules
    file's "too rare" threshold of 30 tickets in 30 days. The bound: the rate at which seeing this many filled
    tickets or fewer in the processed hours has probability 0.10, times 24 / processed hours.
- ARCHIVE-PASS: leads 2 and 3 only: the volume conditions hold and the pass conditions hold.
- INCONCLUSIVE: anything else (the archive ends before the volume is reached and no stop fired; the replay gate
  fails; lead 1 without a stop).

## What each outcome means

- ARCHIVE-FAIL closes the lead: its forward paper stage is stopped and no money goes to it. A subset that looks
  positive does not reopen it; that would be a new idea with a new protocol.
- ARCHIVE-PASS allows no money and changes no money rule of `docs/forward-tests.md`. The forward paper stage goes on
  as written; the lead goes first in the queue for the live execution measurement after the owner's word and a funded
  account.
- INCONCLUSIVE changes nothing: the forward paper stage goes on.

## Reported for every lead (all are reported; nothing else is run)

Counts by status (filled, missed, below minimum, not by price, for lead 3 not by book); filled tickets, clusters and
calendar days; losing tickets with their markets; mean result a ticket, standard error, lower 90% bound, t; every
pass condition and stop with its value; tickets a day; the fill rate and what the missed tickets would have made at
an assumed fill at the limit; mean entry price against the price at the trigger; the for-information variants of the
mapping; per-month and weekday/weekend tables; the split by discovery period; the replay match rate; the list of
hours not processed.

## What would make a result untrustworthy (to be checked and reported)

Look-ahead: any use of data received after t_d for the decision or after the fill moment for the fill. Fills against
orders that were not in the book at that moment (replay errors). A market list built with knowledge of the outcome,
or a rule applied to markets the rule does not name. One event or one asset-day carrying the total. A fill rate that
depends on the outcome. Outcomes taken from anything but the official result. Any difference between this file, the
rules file and the code.
