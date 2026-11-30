# Lead 3 archive replay: implementation notes and choices

Written by the executing agent on 2026-11-30, 18:15-18:30 UTC, before the main run and before any ticket result of the
main run was seen. The only results seen before these choices were fixed are the five decisions of the code test on
the single hour 2026-08-18T15 (pilot, used to check that the code runs). protocol.md and docs/forward-tests.md are not
edited.

## Code (all in this folder; data under data/leads_archive_replay/lead3/)
- `gamma_list.py` gamma events per UTC day of endDate 2026-08-17..2026-12-01, tags `multi-strikes`, `hit-price`,
  `daily`, `weekly` (the "between" ladders `<asset>-price-on-<date>` carry the tags `weekly`/`neg-risk`, not
  `multi-strikes`; `daily` carries the daily Up/Down series and `hit-price`), closed true and false. Own urllib client,
  UA `research-probe/1.0`, 0.6 s between requests, 429 -> wait max(90 s, Retry-After).
- `build_markets.py` the market list: classes by `classify()` copied from `pilot/exp_fav.py` (1.2.1) with the same
  regular expressions; the window, asset-day (ET calendar day of endDate) and planned hours. No outcome is used.
- `fetch_hour.sh` one archive hour: opening_state + `crypto.parquet` (or all `crypto.pN` parts via the listing).
- `extract.py` copy of `studies/gaps/nhl_repricing_follow/extract.py` with the market filter replaced by the hour's
  condition-id list (`hour_cids.py`).
- `driver.sh` hour by hour in time order, one download in flight, one extraction process, raw files deleted after
  extraction.
- `replay.py` the rule and the paper model; `analyze.py` the verdict and the tables.

## Choices where the protocol and the rules file leave room
1. Market classes (closest to the live program `pilot/exp_fav.py` 1.2.1): "above" = event `<asset>-above-on-<date>`
   without an hour suffix (hourly `-7pm-et` ladders excluded); "between" = event `<asset>-price-on-<date>`, markets
   `-between-` AND the two tails `-less-than-` / `-greater-than-` (the live program includes the tails; reported
   separately by type); "dip / reach" = event `what-price-will-<asset>-hit-on-<date>`; daily Up/Down = event
   `<asset>-up-or-down-on-<date>` (tag crypto-prices) or `<asset>-updown-1d-<ts>`, window 24 h (eventStartTime to
   endDate = 86400 s +- 60 s). Only markets with tag `crypto` or `crypto-prices`: the rule names crypto markets; the
   stock "above" ladders (AAPL, NVDA, ...; gamma fee 0.05) carry `multi-strikes` too and are excluded (the live
   program excludes them by their 0.05 fee). Fee 0.01 is taken as true for all crypto markets of the classes
   (protocol mapping 5); gamma's rate is stored.
2. Close = gamma `closedTime`. Window [endDate - 3600 s, closedTime). Hit-price markets that resolved (touched) before
   endDate - 3600 s have an empty window and no hours. Polls also stop at the market's `market_resolved` row (venue
   time) in the archive, and no fill counts at or after it, nor at or after closedTime.
3. Planned hours: every hour file overlapping some window. "Inside the archive": window start >= 2026-08-18 00:00 UTC
   and close <= 2026-12-01 00:00 UTC.
4. Poll grid t = 0 mod 5 s UTC from the window start; decision t_d = poll time; trigger book = book replayed at t_d on
   the receive clock; fill on the book replayed at t_d + 2 s (protocol mapping 1-2). Variants 1-4 s shift the grid.
   For a shifted grid a fill moment past the hour's end (only possible for the variants) uses the hour's last state.
5. Stored token: the archive keeps one token per market and hour; the stored token of a market in an hour is the one
   with more `best_bid_ask` rows in that hour (as `nhl_repricing_follow/compute.py`), else the token present in the
   opening state. The other token's book is the mirror (asks = 1 - stored bids, bids = 1 - stored asks), sizes in
   shares unchanged.
6. Favourite = token with the larger mid. With the mirror the favourite is the stored token iff its mid > 0.5; a mid of
   exactly 0.5 or a one-sided stored book gives no favourite (as `exp_fav.favourite()`, whose two books are then both
   one-sided).
7. Trigger order as `exp_fav.trigger()`: ask in [0.95, 0.98), ask x size at that level >= 10 USD, then the narrow book
   bid >= ask - 0.03 (compared after rounding both sides to 4 decimals, i.e. exact on the 0.001 price grid).
8. Retries (rules file 1.3.1; the live program 1.2.1 does not retry): after a decision without a fill (missed or
   below minimum) the market stays under watch; every later poll with ask in range, >= 10 USD and a narrow book is a
   new decision with limit = that poll's ask; a poll with the ask in range but a wide book is `not_by_book`; a poll
   with the ask in range but less than 10 USD at it places no order and keeps the market; a poll with the ask outside
   [0.95, 0.98) drops the market for good. Before the first decision the ask may leave and re-enter the range.
   One filled ticket per market.
9. Below minimum: shares filled < gamma `orderMinSize` (5 if absent) -> status `below_min`, no trade, treated as a
   miss for the retry. Fill walk as `exp_fav.paper_fill()`: shares per level floored to 4 decimals, budget 10 USD of
   notional, fee 0.01 x p x (1 - p) per level on top; cost = notional + fee.
10. `not_by_price` rows as `exp_fav.near()`: the favourite's ask in [0.92, 0.995) and either outside [0.95, 0.98) or
    with less than 10 USD at it; at most one row a minute per market; only while the market is under watch.
    `not_by_book`: every such poll is a row.
11. Replay check: at each decision row, the replayed best bid and best ask of the stored token against the last
    recorded `best_bid_ask` row of that token received by t_d (receive clock). Rows with no recorded row yet in the
    hour (opening state only) are counted apart. The gate (97%) is applied to the order decisions (filled, missed,
    below_min); the rate over all rows is reported too.
12. Book replay: as `nhl_repricing_follow/compute.py` (opening state, then snapshots and price changes applied once
    received), implemented incrementally in (receive time, row_ordinal) order; the share of row_ordinal pairs whose
    receive times are out of order is printed per hour (pilot hour: 97 of 426,176).
13. Calendar days of the volume condition: UTC days elapsed from the first archive day 2026-08-18 to the ticket's t_d
    day, inclusive (the paper stage counts calendar days from day 0). Asset-days: distinct (asset, ET day of endDate)
    among filled tickets. Clusters for `ratio_cluster` = asset-day.
14. Ticket result = shares x [favourite won by gamma outcomePrices] - cost. Markets without a 0/1 result are left out.
15. Assumed fill for missed tickets: 10 USD / limit shares at the limit, fee at the limit.

## Run notes (added after the run; no definition changed)
- 18:20 a first driver run started on the hours before 2026-11-16 with the market list of the then-finished listing
  days; it was stopped at 18:22 when the listing finished and restarted on all 678 hours with the full list. The
  per-hour condition-id lists of the 42 hours already extracted were identical under both lists (checked), so their
  extracts were kept.
- 18:23 replay.py was made faster (rows grouped by asset once per hour instead of a mask per market); the rows of the
  pilot hour were identical before and after. 18:25 extract.py writes gzip pickles (the uncompressed extracts of the
  15-16 UTC hours were up to 160 MB each and would have broken the 6 GB cap); replay.py reads both. The replay was
  restarted from the first hour with all five grid offsets in one process.
- Downloads 18:23-18:58 UTC, one in flight, no 429 and no 403 from Hugging Face; 2026-11-30T16 and T17 answered 404
  (not in the archive yet). data/leads_archive_replay/lead3 holds 2.2 GB at the end.
- Extra checks run after the result, all information only: check_side.py (token mapping against Binance),
  losers_underlying.py (Binance around each losing ticket).
