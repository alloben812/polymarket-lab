# R3-02 implementation notes (every decision the protocol leaves open)

Executor: one agent, started 2026-12-01 01:14:53 UTC (`date -u`). `protocol.md` (with the coordinator's rulings), `round2/COMMON.md` and `round1/COMMON.md` are frozen at
commit 62b889f and are not edited; their sha256 and the times are in results.md. This file was written before any deciding number was computed (the
Part F archive hours were already being fetched and extracted and the universe/candidate list was built; none of that is a deciding number). A copy is saved as
`NOTES_IMPL.frozen.md` at the moment this file is complete; later changes go to "Process notes / deviations" in results.md, never into this file.

## 1. Markets, families, G, S

- Source: lab gamma listing `data/gaps_calibration_map/listing/*.jsonl.gz` (101 daily files, first 2026-08-25; the protocol period starts 08-18, the listing is what exists on disk).
  Rows with `gameStartTime` set. Family = `families.py::raw_family`; NFL = slug starts `nfl-` and sportsMarketType `moneyline` (the tape study filed it under "other").
- **Match-winner = sportsMarketType exactly `moneyline`.** The families `esports-*-ml` and `tennis-ml` of `raw_family` also contain `child_moneyline` (per-map winner,
  7,514 markets) and `tennis_completed_match` ("will the match be completed", 5,050 markets); they are not match-winner markets and are left out (counts in results.md).
- Part S markets = the markets of the 85 hour extracts `data/soccer_follow_books/add2/extract/<tag>/<tag>.cur.pkl` (families soccer-top-ml and soccer-other-ml; asset code
  2 * row + token index of `data/soccer_follow_books/markets_base.parquet`, tokens checked against the listing). The `.next.pkl` files are not used (coverage = the hour).
- Part F markets = families soccer-intl-ml, nba-ml, cfb-ml, tennis-ml, esports-dota2-ml, esports-cs2-ml, nfl-ml (reading: "other families" = every match-winner family
  that is not in Part S, so soccer-intl-ml is in Part F).
- G (protocol): soccer 105 min, NBA 130, NFL and CFB 180, tennis 60, Dota 2 and CS2 60. S = gamma gameStartTime. Gamma `closedTime` = capital return time and order end bound.
- Result of a market = gamma `outcomePrices` of the side token's index, only if the pair is exactly (0,1) or (1,0); else "no 0/1 result" (listed, left out of
  D2 and D3, counted for the INCONCLUSIVE condition).

## 2. Part F candidate hours, the 40 hours, files

- Candidate hour = UTC hour containing S + G of at least one Part F market, S + G in [2026-08-18, 2026-12-01). 2,365 hours, 26,963 markets. Ordered by sha1 hex of the tag;
  written to `out/candidate_hours_F.csv` (sha1 of that file in results.md) before any row of any hour was read. The first 40 are fetched one at a time; a failed hour is
  listed and not replaced; hours count as processed when their extract was made and the simulation ran.
- File list of the first hour (names only, 2026-09-16T23, via the archive tree API; the manifest's sub_tag table confirms): **esports (counter-strike-2, dota-2) is in
  `<tag>.esports.parquet`; college football is in `<tag>.sports.cfb.parquet`; tennis, NBA, NFL and soccer are in `<tag>.sports.parquet`**; split parts `.pN.parquet` are
  taken if the listing has them. Per hour only the category files that hold an eligible market are downloaded, plus `<tag>.opening_state.parquet`; provenance files never.
  Markets that sit in the opening state of the hour but have no row in the downloaded files are counted and reported.
- Eligible markets of a fetched Part F hour [h0, h1): S + G <= h1 and gamma closedTime > h0 (or no closedTime). A market whose S + G lies before h0 is eligible and its event
  is left-open (flagged); no lower bound on S + G. Same eligibility for Part S markets of an hour extract. One event per market over all hours of its part (the earliest by q;
  adjacent hours are not stitched: each hour is its own coverage, the hold count restarts at h0).
- Coverage of an hour = [h0, h0 + 1 h) by receive time. Rows received after h1 (timestamp inside the hour, lag over the boundary) are ignored for events; the book is not read
  beyond h1. No part of the next hour is used.
- Extract (Part F) keeps, for eligible assets: book snapshots and price_change rows only for levels with price >= 0.90 or <= 0.10 ("zone filter"; all else is irrelevant to the
  0.98 test, the 0.95 exit, the ask check and the queue at 0.99+), all best_bid_ask and last_trade_price rows, market_resolved, tick_size_change, the opening state (zone
  filter, tick_size) and the receive time of every book-type or print row (liveness). The same zone filter is applied to the Part S pickles at load. The middle zone is
  not tracked: the best ask is the lowest tracked ask (>= 0.90), "no ask" if none; a crossed book with an ask below 0.90 is not seen (reported if the recorded best_bid_ask
  shows it).

## 3. Book replay (as RND1-04 NOTES part B, one stored token)

- Stored asset a* of a market = the asset with the most price_change rows (x 1e6) + snapshots (x 1e3) + best_bid_ask rows, ties to token 0. Side token A = a*, B = the
  other token: bids of B = 1 - asks of A, asks of B = 1 - bids of A. Integer prices x 10000. Receive time = timestamp + recv_lag_ms.
- State at hour start = opening state of the hour. For event search a sequential replay in receive-time order (ties by timestamp, row_ordinal): a snapshot older by venue
  timestamp than the current one is ignored, else it replaces the state; a price change older than the current snapshot's venue timestamp is ignored, else it sets the
  absolute size of its level (size 0 removes). Book state at t0 for queue and ask = the exact `Book.at` replay (latest snapshot received by t0 by venue timestamp, else
  the opening state; then changes received by t0 with venue timestamp >= the snapshot's, in (timestamp, row_ordinal) order); the number of events where the sequential value
  differs from `Book.at` at t0 (best bid, best ask, size at p) is reported.
- Best bid of A = highest tracked bid with size > 0 (none if no tracked level >= 0.90); best bid of B = 1 - lowest tracked ask of A if that ask is <= 0.10.
- Tick in force at t0: Part F: the last tick_size_change received by t0, else the opening-state tick_size; Part S (no tick field in the pickles): 0.001 if by t0 a price that is
  not a multiple of 0.01 was seen on the market (book level, price change, print or best_bid_ask, either token, before the zone filter), 0.0001 if one that is not a multiple of
  0.001, else 0.01. For Part F the inferred tick is computed as well and the disagreement count is reported. p is placed only if p x 10000 is a multiple of tick x 10000.

## 4. Event

- Hold of token X at time t: best bid of X >= 0.980 and the book is not crossed (best bid of the other token < 0.980). Maximal runs [a, b) of one token over the replayed
  state. q = max(S + G, a + 300 s) for the first run of either token (smaller q wins) with q < b, q < receive time of the first market_resolved row of the market,
  q < h1. q is a time instant (not necessarily a message time). A run that is already true at h0 starts at h0 (left-open, flagged). Side = that token.
- Alive: >= 1 book-type row (snapshot, price_change incl. the middle zone, best_bid_ask) of either token with receive time in [q - 120 s, q]. The book-type receive times are
  obtained as allrt minus the print rows (multiset difference). Frozen-later: any print of the market (either token) with receive time in [q, order end] with no book-type row
  in the 600 s before it.
- Left-open events are in the deciding numbers (protocol), also reported separately against start-observed events.

## 5. Order and fills

- t0 = q + 1 s. Cells p in {0.990, 0.995, 0.997, 0.999} x B in {50, 200}; shares = floor(100 B / p) / 100. Conditions in the protocol order (tick, cross, capital); capital is applied in
  the account pass; tick and cross are applied per order. Cross = lowest tracked ask of the side token at t0 <= p (no ask: no cross). The order is evaluated for every event (alive
  or not); deciding numbers use alive events.
- ahead = sum of sizes at exactly p of the side bids at t0 (`Book.at`). Archive trade rows are the last_trade_price rows of both tokens: eligible = (side token, side SELL, price <= p)
  or (other token, side BUY, 1 - price <= p); receive time > t0 and <= order end (+ 1 s after a book exit); sorted by (receive time, timestamp, row_ordinal); a pair on the two
  tokens within 1 s with equal size and prices summing to 1 counts once (the earlier received; greedy). **Taker-side convention** of the `side` field is checked on 50 prints
  (seeded draw, seed 7) before use: a print with side SELL must sit at or below the replayed best bid of that token (BUY at or above the best ask); if the check says the
  field is the maker side the eligible rule is inverted, and results say so.
- Data-API tape after the coverage: `https://data-api.polymarket.com/v2/trades?condition=<cid>&taker_only=true&limit=1000&filter_amount=0` (keyset cursor, newest first), rows
  kept: side, price, size, timestamp (epoch s), token_id (no wallet or profile fields are kept); trades with block time > h1 and block time > t0. A trade counts as a trade of the
  side token or the other token by token_id. Match check on 20 markets (first 20 alive events in sha1 order of the condition id that have >= 5 archive prints inside the coverage;
  pages are fetched back to h0 for these): an API trade inside [h0, h1] matches if the archive has a print with the same token and price (or the other token at 1 - price),
  size within 1e-6 relative 1e-3, and |block time - print timestamp| <= 2 s; used if >= 90% of API trades inside the coverage match. If not usable: archive prints only, order
  end also at h1 (right-censored, counted). The API is fetched for every event that has a placed order whose end can lie after h1 (alive events first, then the rest, as the
  time budget allows; events without an API tape are reported and use archive prints only).
- Order end = earliest of: first book-type row after t0 with the side's best bid < 0.950 (from the replayed state after each snapshot / price change and from best_bid_ask rows of
  either token; trades received up to 1 s after it still fill; only inside the coverage), first market_resolved row (inside the coverage), gamma closedTime, q + 6 h; with no usable API
  tape also h1. After h1 only closedTime and q + 6 h end an order (the book is not seen).
- Filled = min(shares, max(0, cumulative eligible size - ahead)). Result: filled x (1 - p) if the side won, - filled x p if lost. Fee 0. "R09 reading" = ahead 0.
- Time to first fill = receive time of the print at which cumulative size first exceeds ahead.

## 6. Account, D1-D4, scaling

- One account of 200 USD per cell (p, B), all placed-eligible events of Parts S and F merged in order of t0 (ties by q, cid); an order reserves B at t0; unfilled part is freed at the
  order end; the filled part (cost filled x p) stays until closedTime (q + 6 h if absent), then returns filled x 1 (won) or 0. B = 200: one at a time; B = 50: up to four. An order that
  does not fit is skipped. Net per order is attributed to its part. A separate-accounts-per-part variant is printed as information. The account pass uses alive events only for the deciding
  numbers (non-alive events are not part of the account); the all-events version is printed as information.
- D3(p) = (net of Part S orders x 1218 / processed S hours / S days) + (net of Part F orders x 2365 / processed F hours / F days); S days = (last - first candidate hour of
  `planned_hours.json`)/24 h, F days likewise for the 2,365-hour list. Ruling: Part S excludes hours with < 5 matches in play (not all soccer).
- D4(p): alive events of both parts sorted by q, first ceil(n/2) vs the rest; each order's net is scaled like D3 (so the two halves sum to D3); the sign is what is judged.
- D2: alive events with a 0/1 result whose side lost / alive events with a 0/1 result, per market (pooled) and per game (gamma event: any market wrong), Wilson 95%.
- Bootstrap over games (gamma events with at least one alive event; 2,000 draws, seed 7, percentiles 5 and 95) of D3(p) at B = 50. Top 1/3/10 games' share of the net (by absolute
  contribution).
- INCONCLUSIVE conditions applied exactly as written; the "book state missing at t0" = no state of the market at t0 (no opening state and no snapshot of either token).
- Verdict logic: INCONCLUSIVE conditions first; then KILL (D3 < 1.00 for all four levels; or D2 per market > 1.0%; or for every level with D3 >= 1.00 a half with D4 <= 0);
  otherwise CANDIDATE with p* = level of the highest D3 and the selection stated. The Wilson interval is printed next to a CANDIDATE.

## 7. Requests and machine

- Hosts: huggingface.co (archive, tree API, manifest of one hour), data-api.polymarket.com. gamma only from disk. Both are on the allowed list of round2/COMMON.md (no robots check
  needed); User-Agent research-probe/1.0; >= 2.05 s between requests per host across my processes (lock file); 429: pause 90 s; 403: final for the host. Every request is logged in
  `data/r02_sports_postgame_bid/requests.log` (counts in results.md). Downloads one at a time; raw hours deleted right after extraction.
- One analysis process; the fetch driver and the tape driver run as background helpers (they hold no large data); memory kept under 2.5 GB in total.

## After the restart (second executor, started 2026-12-01 01:35 UTC; written before any deciding number was computed; NOTES_IMPL.frozen.md is unchanged)

State found: 40 Part F hours fetched and extracted, stage-1 events computed for all 85 Part S hours and the 40 Part F hours, 50-print taker-side check done
(`out/check_taker_side.csv`: 14 of 14 SELL prints with a known bid sit at the bid, none at the ask; BUY prints sit at the ask or the book was untracked, so the field is
the taker side and the eligible rule stays as in section 5), 37 data-API tapes fetched (20 validation markets first), `final.py` an unfinished draft (never run to the end; not used).
No deciding number existed. What I changed or decided:

1. **Bug found in `fetch_f.py` (a deviation of the first executor's code from section 2 of the frozen notes).** The split-part test `n[len(tag)+len(s)+2:-8].isdigit()` never matched
   `<tag>.sports.p1.parquet`, so hours whose sports file is split were extracted without their tennis/NBA/NFL/soccer rows. Three of the 40 hours were affected
   (2026-11-11T02, 2026-11-14T22, 2026-11-19T01). Fixed (offset +3), those three hours were fetched again in full, extracted again and their stage-1 events recomputed; the old
   extracts and event files are kept under `data/r02_sports_postgame_bid/superseded_split_bug/` and are not used. The other 37 hours had no split parts in their listing (checked on all 40 listings).
   All archive requests of the redo are in `requests.log`.
2. **Stage-1 code is reused unchanged** (`events.py`, `lib.py`, `net.py`). I read it against section 3-5: replay agrees with the recorded best_bid_ask at q wherever a recorded row exists
   (checked on all events: 4 disagreements in 2,621 comparisons, counted in results.md); one hour-extract of each part was re-run by hand for the frozen-later count (0 prints without a book-type row in 600 s: confirmed on three hours).
3. **Stage 2 is `sim2.py` (new)**, replacing the draft `final.py`. Rules as in sections 5-6, with these completions:
   - *Cash model of the account:* cash starts at 200; an order reserves B at t0; at the order end B - cost returns; at gamma closedTime the payout (filled shares if won, 0 if lost) returns. So free capital
     includes realised gains and losses (the draft ignored them). An order whose end is <= t0 (market closed before the order) cannot be placed: it reserves nothing and fills nothing; counted and reported.
   - *Data-API tape is fetched lazily:* a tape is requested only for an event that some account (any of the 8 cells) takes an order on and whose order can end after h1. The accounts are re-run after each fetch round until
     no taken order lacks a tape (fixpoint). Events that no account takes need no tape, so no fills are needed for them; the "all placed orders" fill statistics use archive prints inside the coverage only (labelled as such).
     The 20 validation markets are the first 20 in sha1 order of the condition id among alive events with >= 5 archive prints, recomputed on the final event set; missing tapes are fetched back to h0.
   - *Match check:* a trade matches on archive venue `timestamp` within 2 s (not receive time), same token and price or the other token at 1 - price, size within 1e-3 relative. The side of the print is compared as well and reported (not part of the 90% rule).
   - *Pairs rule* is applied to the API trades as well (block times are whole seconds; within 1 s).
   - *A tape that could not be fetched or hit the 80-page cap before reaching h1* leaves the order right-censored at the data it has; counted ("partial").
   - *D3 scaling* S: 1,218 / 85 processed hours / S days; F: 2,365 / 40 / F days (first to last candidate hour of each list), as in section 6.
4. **Information variants** (hold 120 s and 900 s, threshold 0.970 and 0.990): stage 1 is re-run with the changed constant into separate event folders; reported: events, alive events, wrong-reading rate, and D3 at 50 USD on archive prints inside the coverage only
   (order end censored at h1, no API tape), next to the same archive-only number for the base rule. They are not part of the verdict.
5. **Clock:** the budget is counted from the launch of the run (01:15 UTC), the conservative reading, not from my start: fetching and computing stop at 02:55 UTC at the latest, write-up after that.
6. Not done unless time allows (reported as not done in results.md): the account on all events including not-alive ones (information).
