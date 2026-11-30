# Lead 1 archive replay: implementation notes

Written by the executing agent on 2026-11-30, before any ticket result was looked at (choices 1-15 were fixed at the
pilot, whose three hours gave 0 filled tickets; choices 16-19 were written while the main run was going and before
`analyze.py` was first run). protocol.md and docs/forward-tests.md are not edited.

## Code (all in this folder, data under `data/leads_archive_replay/lead1/`)
- `hours.py` the 2,520 hour tags 2026-08-18T00..2026-11-30T23 and their sha1 order.
- `gamma_list.py` gamma `/markets?slug=...&closed=true`, 40 slugs a request, every slug `btc-updown-5m-<t0>` of all
  2,520 hours, no other filter; UA `research-probe/1.0`, 0.65 s between requests.
- `binance_cache.py` the cached daily dumps (`data/binance_1s`, read with `pmlab.px._read_zip`) into one npz;
  `binance_1130.py` 2026-11-30 from the public mirror `data-api.binance.vision` (no dump yet), own UA.
- `fetch_hour.sh` one hour: listing, `opening_state` and `crypto` data files (parts `crypto.pN` read as one), one file
  at a time, 3 attempts, 429 -> 90 s, 403 final.
- `extract.py` rows of the hour's 12 markets (market column first, other columns only for row groups that hold them).
- `compute.py` the rule, the replay, the fills, the information variants. `driver.py` the main run.
- `analyze.py` everything in results.md.

## Choices where the protocol and the rules file leave room
1. Model: `pmlab.fair.fair_up(px, s, t0)` with defaults; `px.price(s)` is the close of the 1 s kline that opens at s,
   i.e. the last trade with T in [s, s+1), which is the rule's close of second s. EA: `expected_avg` copied from
   `studies/gaps/btc5m_lockin/common.py` (point 12 of that protocol) at t = s and s - 2. K = `px.twap(t0, 60)`.
2. Favourite at a second: Up when f_up >= 0.5, f = max(f_up, 1 - f_up) (as in btc5m_lockin point 10).
3. Seconds: s from t1 - 61 to t1 - 3 (s + 1 in [t1 - 60, t1 - 2]). t_d = s + 1.15 s on the receive clock
   (`timestamp + recv_lag_ms`). Conditions 1-3 use only Binance data up to the close of s; condition 4 the book as
   replayed at t_d; the fill the book at t_d + 1.0 s.
4. Ticket: 10 USD of notional (shares x price) plus the fee on top, as in the rules file's arithmetic (a loss is
   -10.02 USD at 0.959). Fee per level 0.05 x p x (1 - p) x shares. Shares are not rounded.
5. Walk: favourite's asks from the best upward while price <= limit (+1e-9 float tolerance) and notional < 10 USD,
   at most the shown size. If the favourite is the stored token: its asks; else the stored token's bids at 1 - price.
6. Status of a decision: `filled` (shares >= gamma `orderMinSize`, 5 if absent), `below_min` (some shares, fewer than
   the minimum: no trade), `missed` (nothing at or below the limit at the fill moment), `resolved` (fill moment after
   the receive time of the market's `market_resolved` row; never happened in the pilot). Only `filled` ends the market:
   after `below_min`, `missed` or `resolved` the order is repeated on the next second where all four conditions hold
   (the rule's "заявка обязательно повторяется").
7. Stored token: the token of the market with the most `price_change` rows in the hour (the other token has none in
   the pilot hours; it only has a few `book` and `best_bid_ask` rows, which are not used).
8. Book replay. `row_ordinal` is numbered per event type in this archive (pilot hour 2026-09-16T23: book rows
   7.45-7.47 M, price changes 9.8-13.2 M, best_bid_ask 0.20-0.29 M), so it cannot order a snapshot against a price
   change. The replay orders by venue `timestamp` (then row_ordinal inside a type): state at query q = the snapshot
   with the latest venue timestamp among those received by q (the hour's opening state if none), then every price
   change received by q with venue timestamp >= that snapshot's, in timestamp order; a change sets the absolute size of
   a level, so re-applying one already inside the snapshot changes nothing. The first pilot version used the
   row_ordinal order of `nhl_repricing_follow/compute.py`: 71% match and 5 fills that the corrected replay does not
   have; the main run uses only the corrected replay.
9. Replay match (protocol gate 97%): at every t_d of the main variant where conditions 1-3 held, the replayed best bid
   and best ask of the stored token against the last `best_bid_ask` row of that token received by t_d (empty side:
   bid 0, ask 1). Moments with no recorded row yet are counted apart ("no record") and left out of the rate.
10. Outcome: gamma `outcomePrices` of the bought token; markets whose prices are not exactly 0/1 are listed and left out.
11. Market list: every slug of the rule, from gamma with `closed=true`; a slug gamma does not return is a "missing
    window" (counted). No other filter.
12. Binance days: the hour's day and the day before (the npz slice [day - 1 d, day + 1 d)).
13. Fee for the verdict 0.05 on every market; gamma's `feeSchedule.rate` of each market is used for the information
    line only.
14. Information variants (each a full re-run of the rule, repeats included): fill delay 0.5 s and 2.0 s (delivery
    0.15 s), delivery 0.05 s and 0.30 s (fill delay 1.0 s).
15. Hours: sha1(tag) order (`hours.py`), processed in that order by one downloader and two workers; an hour counts as
    processed when its decision file is written. Hours not in the archive (2026-11-30 after the time of the run) or
    that fail are listed.
16. Time order and the verdict sample: lead 1 has no volume condition in the protocol, so the verdict sample is every
    filled ticket with a 0/1 outcome in the processed hours, sorted by t_d; the 3rd losing ticket in that order is the
    stop. If the stop fires, the numbers are given up to and including that ticket and for all tickets.
17. Poisson bound: the rate L with P(X <= n | L) = 0.10 for n filled tickets (bisection on the exact Poisson CDF),
    times 24 / processed hours. Processed hours = hours with a decision file whose windows had Binance data.
18. Missed tickets at an assumed fill: every market with at least one decision and no filled ticket, valued as a fill
    of 10 USD of notional at the limit of its first decision, fee 0.05, held to the result.
19. Discovery period of lead 1: 2026-11-21..2026-11-26 (`studies/gaps/btc5m_lockin/protocol.md`, section "Period":
    windows starting 2026-11-21 00:00 to 2026-11-26 23:55 UTC; tuning 21-24, reporting 25-26). Before = days up to
    2026-11-20, inside = 21-26, after = 27-30.

## Process notes (main run)
- 19:11-19:12 UTC: the first start of the main run kept the 80-330 MB extracts; stopped after 4 hours, extracts
  deleted, driver changed to delete each extract after `compute.py` (only decision files are kept). No definition changed.
- 19:15 UTC: two processed hours (2026-11-22T14, 2026-11-29T14) had no rows for their markets: from late November the
  archive puts the BTC markets into a separate file `<tag>.crypto.bitcoin.parquet`. `fetch_hour.sh` now downloads every
  `<tag>.crypto.*parquet` data file (not provenance); the run was stopped, the status lines of every hour with a
  window without rows were removed (only those two; old file kept as `logs/status_before_bitcoin_fix.jsonl`) and the
  run resumed; both hours were redone with the BTC file. `analyze.py` lists any window still without rows.
- 19:16 UTC: `compute.py` got a diagnostic only: the replay match at each fill moment of the main variant
  (`match_fill`). It changes no decision or fill; hours processed before it lack it.
- `check_trades.py` (written during the run, before the analysis): for chosen filled tickets, the archive's own trade
  rows within 10 s of the fill, to test that the fills were at prices somebody really traded at.
