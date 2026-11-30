# Implementation notes (do not touch any definition of protocol.md)

Written by the executing agent, 2026-11-30. protocol.md is not edited (sha256 checked at start and end, see results.md).

## Code
- `gamma_games.py` gamma NHL series events (series id 10346, closed and open), own urllib client, UA `research-probe/1.0`,
  0.6 s between requests. `build_games.py` game list, family rule, pre-season flag, planned hours and block order.
- `fetch_hour.sh` one archive hour (opening_state + `sports.parquet` / `sports.pN.parquet`; not `sports.cfb`, not
  provenance), 3 attempts, 90 s pause on 429, a 403 is final.
- `extract.py` NHL match-winner rows of one hour, read as `audit/recompute.py` lines 55-118 (all non-opening,
  non-provenance data files of the hour read as one file). The market column is read first; other columns only for row
  groups that hold family rows (same rows as reading everything).
- `compute.py` event detection and follower, a line-by-line port of `audit/recompute.py` lines 120-268 (canonical
  token = most `best_bid_ask` rows in the hour; opening state at t = -1; same event conditions, same Book replay, same
  fill walk), extended with the protocol's other delays, budgets and valuations.
- `driver.py` main run (3 worker processes, blocks in sha1 order of the first hour tag, hour by hour inside a block).
- `analyze.py` the 30 cells, decision rule, secondary tables, checks, live-program numbers.
- `insample_setup.py` the in-sample ten days (secondary table "in-sample ten days with the same code").

## Choices where the protocol leaves room (none changes a definition)
1. Clock. The reference detects events on the recorded `best_bid_ask` rows at their venue `timestamp` and replays the
   book on the receive clock (`timestamp + recv_lag_ms`, row_ordinal order). The protocol says the rule is identical to
   the reference, and the gate reproduces it exactly, so this is kept. Look-ahead guard: for every event I count
   whether the detection row was received after the order moment (t_det + D + L); reported in results.md.
2. Replay check. At event moments the replayed best prices match the recorded rows 98-100% when the recorded rows are
   also placed at their receive time (the protocol's clock), but only about 48% on the venue clock, because the book
   moves faster than the receive lag at a repricing. At random moments both clocks give 100%. The reported match rate
   is the receive-clock one; the venue-clock number is reported next to it.
3. V_mid10: mid of the recorded best prices at t_det + 600 s if the book is two-sided with spread <= 0.10 (the
   reference's `ref_at`), or the resolution value if resolved by then. When the moment falls beyond the hour, the next
   hour is read (the reference returned "no value" there; the gate uses the reference version, column `mid10_ref`).
   When the book is one-sided or wider than 0.10, V_mid10 has no value and the event is left out of the V_mid10 cells
   only (count reported).
4. V_exit10: book replayed at t_det + 600 s + L (next hour if beyond; if the next hour stores the other token, the
   book is mirrored). Long token: sell into bids from the best down. Long other outcome: sell into the token's asks
   (proceeds 1 - ask) from the lowest ask up. Exit fee rate x p x (1 - p) at each level. Unabsorbed shares are valued at
   the market result. Resolved before the exit moment: resolution value, no fee. Resolution = `market_resolved` row in
   hour k or k+1.
5. "No order if the market has resolved by then": order time compared with the `market_resolved` row of hour k or k+1.
6. V_hold uses the gamma result (`outcomePrices`) of the token; all 408 games have a 0/1 result.
7. Planned hours: the hour files that overlap [scheduled start - 1 h, scheduled start + 4 h). A game starting at 23:00
   has hours 22..02 (5 files), one starting at 23:30 has 22..03 (6 files). If the last hour of a block leaves an exit
   or mid beyond it on an unresolved market, the next hour is fetched as an extra hour (only for that purpose).
8. Events are counted in every NHL match-winner market traded in a processed hour (the protocol's sample is "every
   such market" in those hours), then restricted to the 408 out-of-sample games (events in markets of games after
   2026-11-19 that trade in the same hours are dropped).
9. Pre-season flag: ESPN scoreboard `season.type` (1 = preseason) by date; the first regular-season date there is
   2026-09-29 (game date in ET = the gamma slug date). 62 of 408 games are pre-season.
10. Fee rate and taker delay: gamma `feeSchedule.rate` = 0.05 and `secondsDelay` = 1 for all 408 markets.
11. All-times events (secondary): the hour's recorded rows stitched to the previous hour's last 120 s when the previous
    hour is in the same block (else the opening state, as the reference), any t0.
12. Fade control: same events, opposite side, same delays, budgets, limits (best price of that side at detection
    +/- 0.01) and valuations.
13. Assumed full fill: B / c_lim shares at the limit price c_lim (best ask + 0.01, or 1 - (best bid - 0.01)), entry fee
    at c_lim, same valuations (the exit walks the real exit book for that share count).
14. Statistics: bootstrap over all processed games (games without events contribute 0), 2,000 resamples, fixed seed.
    Halves: processed games sorted by scheduled start, the first ceil(n/2) games against the rest. USD a week = total /
    (days from the first to the last out-of-sample game start / 7) = 8.72 weeks.
15. Storage: per-hour extracts (about 70 MB) are deleted when their block is done; event rows are kept in
    `data/nhl_repricing_follow/ev/`.

## Process notes
- Three gamma requests at the very start went through `pmlab.http.get_json`, whose User-Agent is browser-like and
  names the lab. All later requests (gamma, ESPN, HF) use `research-probe/1.0`. Recorded as a slip.
- `analyze.py` was debugged on the output of the first three blocks (24 hours) while the main run continued. Nothing
  in compute.py or the definitions was changed after the main run started.

## Run notes
- Main run 16:07-16:52 UTC. Hugging Face returned 429 sixteen times in the first 23 minutes (each retried after 90 s,
  all succeeded); the run was stopped cleanly at 16:30 (STOP file) and resumed with 2 workers instead of 3. Four more
  429s followed, all retried successfully. 524 of 524 hours processed, no extra hour needed.
- In-sample ten days (secondary): same code on the 87 planned hours of the 83 games of 2026-11-20..29, 2 workers,
  16:52-17:00 UTC.
