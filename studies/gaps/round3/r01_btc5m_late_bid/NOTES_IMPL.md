# R3-01 late resting bid, BTC 5m: implementation notes

Written by the executing agent on 2026-12-01, started 01:14 UTC (`date -u`), before any deciding number was computed.
protocol.md (with the coordinator's rulings), round2/COMMON.md and round1/COMMON.md are read and are not edited.
A copy of this file is saved as `NOTES_IMPL.frozen.md` before the first fill is computed. Anything added after that copy
is in a section called "Addendum" with its time, and none of it changes a threshold.

## Sample: the 40 hour tags, ranks 434-473 of `lead1/hours.py ordered_tags()` (written before the first download)
Rank 434..473 in this order:
2026-10-16T18, 2026-09-11T12, 2026-11-05T02, 2026-09-06T20, 2026-09-12T16, 2026-09-25T19, 2026-09-28T08, 2026-09-03T19,
2026-09-06T19, 2026-09-11T20, 2026-11-09T01, 2026-09-28T11, 2026-08-30T03, 2026-11-06T03, 2026-09-13T22, 2026-08-21T08,
2026-08-25T13, 2026-10-02T21, 2026-11-26T05, 2026-11-10T19, 2026-08-25T06, 2026-09-30T09, 2026-11-09T16, 2026-11-11T16,
2026-11-28T08, 2026-11-22T03, 2026-11-21T04, 2026-11-12T00, 2026-11-30T20, 2026-08-19T19, 2026-11-01T12, 2026-10-08T02,
2026-11-30T01, 2026-10-25T00, 2026-11-04T14, 2026-08-31T21, 2026-10-22T11, 2026-11-21T00, 2026-11-17T04, 2026-09-07T16.
Known before the first download: `btc1s_1130.npz` ends at 2026-11-30 19:09:59 UTC, so hour 2026-11-30T20 has no Binance
closes on disk; every input of the rule would be NaN (a close call). The protocol names `btc1s.npz` and `btc1s_1130.npz`
as the Binance source and says an hour that cannot be processed is listed, not replaced. Decision: 2026-11-30T20 is
not processed (reason "no Binance closes after 2026-11-30 19:09:59 on disk"), is not downloaded, and is not in the hours
count of D1. All other 39 hours are processed if they exist in the archive and download.

## Where things live
- Scripts in this folder: `driver.py` (fetch, extract, compute per hour; one download in flight), `fetch_hour.sh`,
  `hours.py` (copies of lead1's, unchanged except the folder of the data), `extract3.py` (lead1 `extract.py` plus the
  `last_trade_price` rows and any other event type of the markets), `sim.py` (one hour: checks, replay, orders, fills),
  `analyze.py` (capital pass, tables, results.md numbers).
- Big files: `data/r01_btc5m_late_bid/` (raw hours deleted right after extraction; extracts are deleted after `sim.py`
  has written its per-hour record; the per-hour record keeps every order and fill row).
- The `op` (outcomePrices) field is stripped from the market rows handed to `sim.py`: orders, queue and fills are computed
  without any outcome. `analyze.py` joins the outcomes from `data/leads_archive_replay/lead1/markets.jsonl` afterwards.
  `priceToBeat` and `finalPrice` are read only in `analyze.py`, only for the table "K vs priceToBeat at losing fills".
- The data folder name is `r01_btc5m_late_bid` as the task says (the protocol text says `r3_01_btc5m_late_bid`; same
  purpose, git-ignored either way).

## Decisions the protocol leaves open
1. Clock. Receive time of a row = `timestamp + recv_lag_ms` (ms). All order times T are absolute seconds on that clock,
   rows "received at or before T" are rows with receive time <= T (ms). t0 from the slug; t1 = t0 + 300.
2. Stored token. As lead1 item 7: the token of the market with the most `price_change` rows in the hour (else most
   `best_bid_ask`). It is mapped to Up/Down with the gamma token list. If it is not the Up token the window gets status
   `stored_not_up` (counted under check (1)) and nothing is placed (the protocol says the archive stores Up; lead1 saw Up
   in 5,171 of 5,171). Liveness rows, trades and the book are those of the stored token.
3. Book replay = lead1 `Book` (item 8 of its NOTES_IMPL: snapshot with the latest venue timestamp among those received
   by q, opening state if none, then every price change received by q with venue timestamp >= the snapshot's, in
   (timestamp, row_ordinal) order). Copied into `sim.py` with an incremental variant that gives the same states (used only
   to evaluate many query times for the `side` check; it falls back to the full rebuild whenever a newly received change
   has a venue timestamp earlier than one already applied, so the result is identical to the full replay).
4. Leader. K = `PX.twap(t0, 60)`. s* = floor(T - 1.15) in seconds. E = `expected_avg(PX, s*, t0)` (lead1 copy of the
   btc5m_lockin formula, which equals `fair.py`'s mean: S for s* <= t1 - 60, else (e/60) x mean_between + (r/60) x S) for
   s* < t1, and `PX.twap(t1, 60)` for s* >= t1. G = (E - K)/K x 1e4. z = `fair.gap_in_sigmas(PX, s*, t0)` (+-8 for s* >= t1,
   NaN propagates). Up leads if G >= m and z >= +3.0; Down leads if G <= -m and z <= -3.0 with m = 5.0 (main), margins
   2 and 10 as information (z threshold 3.0 in all). Any NaN in K, E, G, z gives a close call. `PX` for an hour is built
   from the npz slice [day - 1 d, day + 1 d) as in lead1 (both npz files).
5. Statuses, one per (window, T), in this order: (0) `T beyond the hour's data` (T later than the end of the archive hour,
   which happens only for the (c) time of the last window of an hour), (1) `no_rows` (no row of any type for the market in
   the hour) or `stored_not_up`, (2) `resolved` (a `market_resolved` row of the market received at or before T), (3)
   `not_live`, (4) `close_call`. For each cell further (5) `tick_unproven` (price 0.991, 0.995, 0.999 only), (6) `cross`,
   (7) `capital`, (8) `hour_edge`. The status of a window at T for the counts is the first failing check of 0-4;
   per-cell statuses for 5-8 are counted per cell. "Windows passing (1)-(4) at T = (b)" counts windows with no failure
   in 1-4 at T = t1 - 10 s (check 0 cannot fail there).
6. Check (3) liveness: a `price_change` or `book` row of the stored token with receive time in [T - 10 s, T] and a
   `last_trade_price` row of the stored token with receive time in [T - 60 s, T].
7. Check (5) tick: for 0.991 / 0.995 / 0.999 a cell is placed only if by T (receive <= T) the market shows a price that is
   not a multiple of 0.01 (tolerance 1e-6 on price x 100): a `tick_size_change` row to 0.001 (event type found on the first
   hour; if the archive has none the second clause alone applies), or any level of the opening state or of any `book`
   snapshot, any `price_change` price, or any trade price of this market (either token) received by T. 0.990 needs no
   proof. Gamma `tick` is not used.
8. Check (6) cross, Up leader: not placed if the Up best ask (replayed, at T) <= p. Down leader at p: Up bid replayed
   best bid >= 1 - p (rounded to 4 decimals) means no placement. An empty ask side never crosses, an empty bid side never
   crosses.
9. Queue. Up bid at p: Q = size of the Up bid level at p (rounded to 4 decimals) in the replayed book at T, 0 if there is
   no such level. Down bid at p: Q = size of the Up ask level at 1 - p. Shares = floor(100 x USD / p) / 100, notional =
   shares x p, USD in {50, 200}, one order per window per cell.
10. Fills (main). Trades are `last_trade_price` rows of the stored token with receive time > T (ms) and < the cancel
    time, in order (receive time, venue timestamp, row_ordinal). Only trades of the right taker side count (Up bid:
    taker sold Up; Down bid: taker bought Up), with the meaning of `side` fixed on the first hour (addendum). Up bid at p:
    a trade at price p (|diff| < 1e-6) first reduces Q, the remainder fills; a trade at price < p fills the whole trade
    size (and sets Q = 0). Down bid at p: a trade (taker bought Up) at price 1 - p reduces Q, the remainder fills; at a price
    > 1 - p the whole trade fills. Fill = min(remainder, unfilled shares). A trade priced through our level on the
    wrong side of it (e.g. a taker sell at a price above p) never fills us.
11. Cancel time = min(time of the full fill, receive time of the first `market_resolved` row of the market, t1 + 120 s).
    Fills need receive time strictly before the cancel time. Status counted: `full`, `resolved`, `timeout`.
12. Check (8) `hour_edge` (not in the protocol; the data of one hour ends at the hour boundary): an order is not placed
    if its latest possible cancel moment t1 + 120 s is later than the end of the archive hour, because fills after the
    end of the data are unobservable and keeping only the orders that happen to fill early would be a selection. That
    removes the last window of each hour (t0 = hour + 55 min) from every cell. It is applied after checks 1-7, so it does
    not touch the INCONCLUSIVE count of windows passing (1)-(4). It lowers D1 by about 1/12 against a rule with data
    past the hour; the hours count of D1 is not reduced.
13. Capital, per cell and per variant a separate account, windows in time order of T over all processed hours. An order
    passing 0-6 and 8 is placed if 200 - committed >= notional, where committed at T = sum over earlier placed orders of
    notional while T < their cancel time, then filled cost (filled shares x p) until their payout time. Payout time =
    receive time of `market_resolved` + 60 s, or t1 + 600 s if none. Orders rejected for capital commit nothing.
14. Result of a filled share: 1 - p if the bought side wins by gamma `outcomePrices` (Up wins if Up price is 1), -p if
    it loses. Markets whose outcomePrices are not exactly 0/1 are listed and left out of the results (their orders stay in
    the placed counts and are listed as `no_outcome`).
15. D1 = sum of results of placed orders (check 3 included) / (processed hours / 24). D2 = filled markets, losing filled
    markets, losing shares / filled shares. D3 = placed orders with any fill / placed orders; filled shares / ordered
    shares. Total result = sum of the results.
16. Replay match: at every T of every window that passes checks (0)-(3) (leader not needed), the replayed best bid
    and best ask of the stored token against the last `best_bid_ask` row of the stored token received by T (empty side:
    bid 0, ask 1; equal within 1e-6 on both). T with no recorded row yet are counted apart and left out of the rate (as
    lead1). Also reported for all T passing check (1).
17. `side` check: for every `last_trade_price` row of the stored token in the processed hours (all times, not only near
    T): the replayed best bid and best ask at receive time minus 1 ms; for the hypothesis "side is the taker side" the
    check is: rows marked SELL have price equal to the best bid (|diff| < 1e-6), rows marked BUY equal to the best ask;
    the alternative hypothesis "side is the resting side" swaps the two. Rows with an empty relevant side of the book are
    left out of the rate and counted. The hypothesis is chosen on the first hour from the rates of both (the higher one;
    if neither reaches 95% on the first hour, I report it and use the higher one for the run, the INCONCLUSIVE
    condition then decides on the whole sample). The deciding rate is the share over all processed hours of trades
    consistent with the chosen hypothesis, counted over BUY and SELL rows together.
18. INCONCLUSIVE conditions (applied first, in the protocol's order): processed hours < 30; windows passing 1-4 at (b)
    < 300; replay match < 97%; side check < 95%; "fewer than 30 placed orders in every 0.990 cell" is read as: in each of
    the six 0.990 cells (3 times x 2 sizes) placed orders < 30. The reading "in at least one 0.990 cell" is also computed
    and shown, not used.
19. Kill conditions per cell: D1 < 1.00, or total <= 0, or a (c) cell with any losing filled market. A cell with no placed
    order has D1 = 0 and is killed. KILL if all 24 cells are killed; otherwise CANDIDATE (if no INCONCLUSIVE condition held).
    The CANDIDATE cell for the second run is the one with the highest bootstrap p5 of D1 among the not-killed cells.
20. Bootstrap: 2,000 draws, numpy `RandomState(7)`, resampling all processed windows (markets) with replacement,
    D1 of the resample = sum of their results / (processed hours / 24); p5 and p95 are the 5th and 95th percentiles.
    Windows that are not placed count as 0. Top 1 / 3 / 10 share = largest absolute window results over the total of
    absolute window results and over the net total (both given).
21. Halves: processed hours sorted by time, the earlier half (ceil of n/2 hours) and the later half; month = month of t0.
22. Variants (information only, each its own placement and capital pass where it changes who is placed):
    - without liveness (3): the same orders with check (3) skipped (all else equal);
    - in-life: main orders kept only if no gap longer than 10 s without any row of the market (any type, any token, in
      the extract) lies in [T, cancel time], gaps measured including T and the cancel time as end points;
    - optimistic queue: Q reduced by the cancels ahead: extra(t) = running maximum of max(0, S_dec(t) - S_trade(t)),
      evaluated at each price_change of the level and each trade, where S_dec = sum of size decreases of the displayed
      level (our level, our side) after T and S_trade = trade volume at the level (taker side matching) after T; a
      fill from a trade at our price = max(0, remainder after Q - extra);
    - cancel variant: for s' = s*+1, s*+2, ..., the same leader test with half the margin (G of the right sign and >=
      m/2, z of the right sign and >= 1.5); the first failing s' (NaN counts as failing) cancels the order at receive time
      (s' + 1.15 + 0.5) s; fills need receive time < that;
    - margins 2 and 10 bp (z >= 3.0 unchanged), full rerun with capital;
    - the 0.990 vs 0.991 queue table over placed orders of the main rule.
23. Outcome-side checks only after all orders and fills are written: by-cell results, top-k, halves, months, Wilson
    (95%) of the loss share of filled shares, K vs priceToBeat at losing fills in bp = (K - priceToBeat)/priceToBeat x 1e4
    where K is Binance TWAP and priceToBeat the gamma value.
24. Requests: only the Hugging Face archive host (allowed without further check by round2/COMMON.md). Nothing else is
    requested: markets and Binance closes are on disk. One download in flight, one request per 2 s (a pause of 2 s between
    two requests of the same hour, the listing and each data file), UA `research-probe/1.0`, 429 pause 90 s, 403 final.
    Hours that fail 3 attempts are listed, not replaced.
25. Limits: wall clock 120 min from 01:14:51 UTC; at 100 min (02:54:51) fetching and computing stop. One process (the
    driver runs hours one after another; no threads), at most 2.5 GB RAM, at most 1.5 GB new files.

## Addendum A, 2026-12-01 01:27 UTC, after the first hour (2026-10-16T18) was downloaded and extracted, before any fill result was looked at
Looked at on that hour: the parquet schema, the event types, the `side` field. Nothing else.
- Event types in the crypto file: price_change, best_bid_ask, book, last_trade_price, tick_size_change (columns
  `old_tick_size`, `new_tick_size`; a row counts as proof when `new_tick_size` is 0.001), market_resolved, new_market. In
  this October hour the crypto data file is `<tag>.crypto.parquet` (late November: `<tag>.crypto.bitcoin.parquet`; the
  fetch script takes every `<tag>.crypto*.parquet` that is not provenance).
- `last_trade_price` rows exist for BOTH tokens of a market (10,952 rows on the stored token, 10,140 on the other one in
  that hour), independent rows, not mirror copies (pairing by time: price sum 1 in 26%, side flipped in 28%). The
  protocol says fills come from the rows of the stored token; that is what the main rule does. The other token's rows are
  not used. Orders that hit the book through the other token (e.g. a taker buying Down at 0.01 against our Up bid at 0.99)
  are therefore not counted as fills. This is reported in results.md as a limit; nothing is computed from those rows
  except the descriptive counts named there.
- Meaning of `side` (the archive notes were not consulted for it; no format note exists, as the ruling says): the
  first-hour check at the replayed best bid/ask of the stored token at receive time minus 1 ms. Hypothesis "side = taker
  side" (BUY = taker bought, hits the ask; SELL = taker sold, hits the bid): exact match to the best 80.25% (BUY 7,135 of
  9,050 with a non-empty ask side = 78.8%; SELL 1,642 of 1,887 = 87.0%). Hypothesis "side = resting side" (swapped):
  684 of 10,720 = 6.4%. The same on the venue timestamp minus 1 ms instead of the receive time: 79.2%. Chosen: side = taker
  side. The misses are mostly prints 1-2 ticks inside the replayed spread (BUY below the best ask: 1,118 + 337 + 139 of
  9,065; displayed best bid/ask agree with the `best_bid_ask` rows there), i.e. matches at prices that the displayed
  book of the stored token does not show.
- The 95% check as frozen in item 17 (exact match to the best at receive time minus 1 ms) is therefore below 95% already
  on the first hour (80.25%). Per the protocol this is an INCONCLUSIVE condition, and it ranks above every kill
  condition. I do not change the definition to make it pass. The run goes on and every number is computed, so that the
  tables exist; the verdict follows the rule. Two weaker readings are reported next to it for information only, with
  nothing decided by them: "within one tick of the best" and "not on the wrong side of the opposite best".
- `sim.py` computes the side check on every stored-token trade of every processed hour (counts in the per-hour record).
- The hour 2026-10-16T18 is processed with the same code as all others (it is not a pilot; its numbers stay in).
- Order of the data: all markets' trades are sorted by (receive time, venue timestamp, row_ordinal). The extract keeps all
  rows of the 12 markets; price_change rows of the stored token only are in the book replay (the other token has none).

## Addendum B, 2026-12-01 01:38 UTC (before any deciding number was computed)
- Time label of Addendum A: it was written at 01:25 UTC (`date -u`), not 01:27.
- After 4 hours had been processed, `sim.py` got one addition that changes no decision, check, order or fill: per window it
  also stores the rows of the OTHER token of the market near the decided prices (price in Up terms >= 0.98 or <= 0.02, in
  [t1 - 31 s, t1 + 125 s]) with the side turned into the taker side in Up terms. They are used only for the descriptive
  count "shares that other-token rows would add" (no profit figure, no verdict use). The driver was stopped and the 4 hours
  processed again with the final `sim.py` (the first hour was downloaded a second time). All processed hours use the same
  code. The first-start outputs are kept, not deleted, in `data/r01_btc5m_late_bid/superseded_first_start/` and are not
  read by `analyze.py`; the status log of the first start is `logs/status_before_other_tc_restart.jsonl`.
- The driver processes hours one after the other (one process); an hour takes about 30 s (about 9 s of download with the
  2 s pauses, 12 s extract, 10 s sim); the extract is deleted after `sim.py`.

## Addendum C, correction of time labels (clock from `date -u`)
Addendum A was written at 01:25 UTC, Addendum B at about 01:28 UTC (its label "01:38" is wrong; I had not read the clock).
Neither the labels nor anything else in them changes content. The restarted run began at 01:28 UTC.

## After the restart (second executor; clock from `date -u`)
Nothing below changes a threshold, a check, an order or a fill of the frozen notes. `NOTES_IMPL.frozen.md` is not edited
(its content ends with Addendum A; Addenda B and C above are in NOTES_IMPL.md only and were written by the first executor).

- 01:35 UTC takeover. `date -u` at the start 01:35:11; sha256 of `protocol.md` `ceec7eddcf723c4cfeac2de15c60ec16d7125ce6b332eb5a3af89d62695650fb`,
  of `round2/COMMON.md` `127c04a62d3a02612e1f2a469841832defd7fe1bbc3c6842a8d13c495071bbe8`.
- State found: 10 hours with an `ok` status line and a complete per-hour record in `dec/` (the record is written with
  write-to-temp and rename, so a record is whole or absent). The 11th hour (2026-11-09T01) had a finished extract
  (`ext/*.pkl`, written with temp and rename) but no `ok` status line, i.e. its sim step was cut by the restart; the extract was
  deleted and the hour was downloaded and processed again from the start (reading no half-written file). The first executor's
  `out/*` tables, `summary.json` and `analysis.pkl` (written 01:30 from the first 4 hours) are not used; `analyze.py` overwrites
  them when the whole run is done.
- I read `driver.py`, `fetch_hour.sh`, `hours.py`, `hour_markets.py`, `extract3.py`, `book.py`, `sim.py`, `analyze.py` against the
  protocol and items 1-25 above before reusing them. No decision differs from the frozen notes. Things checked on the stored
  data of the 10 finished hours and on one extract (2026-09-28T11, copied before its deletion): every placed order so far has
  an EMPTY displayed ask side of the leader (recorded `best_ask` = 1.0 = empty, as the replay shows), the displayed bid queue Q at
  0.990 is 3,000-200,000 shares, and the volume of SELL prints at <= 0.99 after T is a few thousand shares at most; so "no
  fill" is what the rule gives with a queue, not a bug of the fill code (one independent look at the tape of that hour agrees:
  the largest sum of SELL prints at <= 0.99 in [t1 - 30 s, t1 + 20 s] of a window was 2,368 shares, against queues of 20,000+).
  The final numbers are what `analyze.py` gives; this paragraph is not a result.
- Info-only addition to `sim.py` at 01:38 UTC, effective for hours processed after that moment (the in-flight hour at 01:38:35
  may be either): the side check also keeps the counters `zone_*` = the same exact-match test on stored-token trades received in
  [t1 - 30 s, t1 + 120 s] at price >= 0.98 or <= 0.02 (the trades that can fill our orders). The decision counters (`taker_*`,
  `resting_*`) are computed by the same code as before and unchanged. The hours without the `zone_*` counters are listed in
  results.md; the zone rate is information only and decides nothing. The previous `sim.py` is not kept in the study folder.
  The 95% condition stays as frozen in item 17 (all stored-token trades, all processed hours).
- Memory: a sampler logs the total RSS of driver, extract and sim every 3 s in `data/r01_btc5m_late_bid/logs/rss.log`;
  the highest value seen is reported in results.md (limit 2.5 GB). Downloads: only hours of the sample, one at a time; the
  first-start copies in `superseded_first_start/` stay where they are and are not read.
- Second info-only addition to `sim.py` at 01:41 UTC: per placed order `hit_vol` = taker-side volume at or through our price in
  [T, planned cancel) (the same trade filter as the fills; no change to fills). Present for the 21 hours processed after
  01:41:27; `extra_tables.py` writes `out/queue_vs_hit_volume_200usd.csv` from them. Both additions were compiled and used
  by the driver without a failed hour (0 `process_failed` lines in `logs/status.jsonl`).
- The driver ran the remaining 28 hours plus the redone 2026-11-09T01 (29 archive hours, one at a time, 01:36-01:54 UTC);
  `analyze.py` ran at 01:54 UTC on 39 processed hours (the 40th tag, 2026-11-30T20, is `no_binance` as decided before the
  first download). Highest RSS of the sampled process tree (driver, extract3, sim): 2,331 MB at 01:41:33 (limit 2.5 GB).
- Audit at 01:55-01:59 UTC: 4 archive hours were downloaded again for `audit_fills.py` (2026-08-25T06, 2026-10-22T11,
  2026-11-01T12, 2026-11-09T16; they are the hours of the 5 filled orders; each extracted with `extract3.py`, raw hour
  deleted right after extraction, extracts deleted after the audit). My downloads in total: 29 + 4 = 33 archive hours.
  The audit extracts were not RSS-sampled (extract3 alone, as in the driver); the four audit extracts together were about
  1.2 GB on disk at their peak (limit 1.5 GB of new files).
- Cosmetic edit at 02:00 UTC: absolute repository paths in `analyze.py`, `driver.py`, `sim.py` replaced by paths relative to
  the script; `analyze.py` re-run gave a byte-identical `summary.json`.
- `results.md` is generated by `make_results.py` from `out/`, `analysis.pkl` and the audit outputs; `extra_tables.py` and
  `audit_fills.py` are the two extra scripts. Requests: only `huggingface.co` (tree listing and file resolve) and its
  redirect target `us.aws.cdn.hf.co` (archive host, on the allowed list of round2/COMMON.md); no robots.txt needed for it by
  that list; no 403, no 429 seen in the second executor's downloads.
- End of work: `date -u` 2026-12-01 02:03:47 UTC; sha256 of protocol.md `ceec7eddcf723c4cfeac2de15c60ec16d7125ce6b332eb5a3af89d62695650fb` and of round2/COMMON.md `127c04a62d3a02612e1f2a469841832defd7fe1bbc3c6842a8d13c495071bbe8` (both equal to the values at the start, 01:35:11). Total wall clock of the run from 01:14:51 UTC: about 50 minutes; the second executor from 01:35.
