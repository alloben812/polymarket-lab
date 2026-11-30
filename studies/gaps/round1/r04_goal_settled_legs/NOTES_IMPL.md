# RND1-04: implementation notes (written before any book was read)

Executor: one agent, started 2026-11-30 23:02 UTC. protocol.md and ../COMMON.md are not edited (sha256 in results.md).
Part A is written before any book row is read; part B (format facts, replay, statistics) is written before any deciding number is computed;
the time of each part is in its header.

## Part A. Market classification rule (written 2026-11-30 23:06 UTC, no book read yet)

Source: the lab gamma listing `data/gaps_calibration_map/listing/*.jsonl.gz` (one row per cid, 481,931 markets; gamma fields slug, cid,
gameStartTime, eventStartTime, closedTime, outcomes, tokens, outcomePrices as `op`, feeRate, sportsMarketType, tags, event). Family from
`studies/gaps/exchange_sweep_tapes/families.py::raw_family`; a market is soccer when the family starts with `soccer-`.
The question text is not in the listing; the gamma `sportsMarketType` (the field that produces the question) and the slug are used instead.

| sportsMarketType | line type | side | slug pattern (check only) |
|---|---|---|---|
| totals | total | outcome 0, must be "Over" | `<event>-total-<k>pt5` |
| both_teams_to_score | btts | outcome 0, must be "Yes" | `<event>-btts` |
| soccer_team_totals | team_total ("a team to score / team total line") | outcome 0, must be "Over" | `<event>-team-total-home|away-<k>pt5` |

Classified = 55,268 markets of 9,203 soccer events (total 40,324, team_total 9,884, btts 5,060). A market whose outcome 0 is not the named
side, with no start time or no event is left out and counted (0 such markets). Result = listing `op` (gamma outcomePrices) of outcome 0, used only
when it is exactly 0/1 (158 classified markets have no 0/1 result: listed, left out of D4/D5, but they stay in D1-D3 counts).

NOT classified (listed with counts in results.md): first-half, second-half and per-half lines (first_half_totals, soccer_first_half_team_totals,
both_teams_to_score_first_half, second_half_*), spreads, exact score, halftime result, corners, anytime goalscorer, player props, moneyline,
and `soccer_first_to_score` (1,284 markets). Reading of the protocol: "a team to score" is the team total line (team total over 0.5 is "the team scores");
"first to score" is a different market (which team scores first, with a "neither" leg) and is not in the list; per-half lines are not "match lines"
(protocol "Traps": line rules, 90 minutes). These readings are the closest to the text; they are reported under deviations as interpretation choices.
Moneyline (match result) markets are not goal lines and are not used (a goal does not settle them).

Match = gamma event. Scheduled start = the earliest gameStartTime of the event's classified markets (all markets of an event agree: 0 events differ).
Matching delay: the protocol fixes 1 s for sports. Fee rate = listing feeRate (gamma) of the market (all 55,268 have one).
Resolution time for the account = listing closedTime; scheduled start + 3.5 h when absent.

## Part B. Data, replay and statistics (written 2026-11-30 23:10 UTC; hour files already downloading, no deciding number computed)

### What is on disk (checked first)
- `data/soccer_follow_books/add2/extract/<tag>/raw/` exists for the 85 hours but every `raw/` folder is EMPTY (deleted after extraction by the football study).
  The `.pkl` files beside them hold only rows of the match-result (moneyline) markets of that study, not goal lines. They cannot be used; they are not touched.
  `data/soccer_follow_books/gamma_markets.jsonl` and `markets*.parquet` hold only the moneyline family (no totals / btts / team totals).
- So the protocol's first source gives 0 usable matches (< 60) and the second source applies: hours of `planned_hours.json` in its order, at most 40 hour files.
  Because none of the 85 football-study hours exist as raw files, the 40 fetched hours are the FIRST 40 of the order (indices 0..39; 29 of the 40 are
  also among the football study's hours; irrelevant, they are re-read from the archive). This is the closest reading ("further candidate hours ... in its order").
- Hours are downloaded one at a time (file lock by sequential script), User-Agent research-probe/1.0, neutral; `fetch_hour.sh` is a copy of the football study's
  (sports.parquet + split parts + opening_state, no provenance, no cfb); 429 -> 90 s pause, 403 final. The raw hour folder is deleted right after extraction.
  The market list comes from the lab listing on disk (not a new gamma pull): same gamma fields, no extra request to gamma.
- ESPN: `data/gaps_sports_lag/games.json` (81 soccer games with goal events, epoch seconds) is matched to events by the polymarket event slug; `data/live_goals/`
  covers 2026-11-27 onward (no candidate hour). Public ESPN endpoints are only used for matches of the sample that are not on disk, at most 40 matches,
  under the limits of `studies/gaps/sports_score_lag/fetch.py` (checked before use).

### Extraction (`extract2.py`)
Both tokens of every classified market whose match can be in play in the hour (start <= hour end and start + 3 h >= hour start). Kept: price_change, best_bid_ask,
book snapshots, market_resolved, opening_state. Clock = timestamp + recv_lag_ms.

### Coverage, censoring (decided before computing)
- Group = run of consecutive fetched hours; coverage [g0, g1). Replay starts from the opening_state of the first hour of the group (state at g0).
- A market is processed in every group its window [start, start + 3 h] overlaps. One event per market over all groups (the first event found in time order).
- LEFT censoring: start < g0 (the match began before the fetched coverage). Then the first-crossing time cannot be seen for a market that is already at best bid >= 0.97
  at g0: such a market is NOT an event and is counted as `censored_left_already_settled`. A left-open market with best bid < 0.97 at g0 is kept (its t_b is the first
  crossing after g0; an earlier excursion above 0.97 that fell back below is not visible; flagged `left_open`; results are reported for all events and for
  start-observed events only). Decision numbers use ALL events (declared now, not after seeing the numbers).
- RIGHT censoring: t_b + 181 s > g1 (the order moment lies outside the coverage): NOT evaluable, counted as `censored_right`, no trade, not in D3, not in D4.
  This is an undercount of events caused by the 40-file cap and is named in results.md. A match whose window leaves the coverage can still have its event if t_b is
  early enough.
- Window upper end: min(start + 3 h, g1).

### Event, guard, trade (protocol text, with these readings)
- Side token = token0 (outcome 0 = Over / Yes, checked in build_markets.py). Stored asset a* per market = the asset with the most price_change rows (x 1e6) + snapshots
  (x 1e3) + best_bid_ask rows, ties to token0; if a* is token1 the side book is the mirror (side bids = 1 - asks of token1, side asks = 1 - bids of token1).
- Receive-clock replay of a*, as `studies/gaps/soccer_follow_books/compute.py` (state at q = latest snapshot received by q by venue timestamp, else the group's opening
  state; then price changes received by q with venue timestamp >= the snapshot's in (timestamp, row_ordinal) order, a change sets the absolute size of its level).
  For the first-crossing search a sequential arrival-order replay of the same messages is used (messages sorted by receive time; snapshots older by venue time than
  the current one and changes older than the current snapshot are ignored). At every event the exact `Book.at` replay is evaluated at t_b and the sequential value is
  compared with it (mismatches counted and reported).
- t_b = first moment t in [start, min(start + 3 h, g1)) where the best bid of the side >= 0.97 (>= 0.97 - 1e-9). If the state at max(start, g0) already has bid >= 0.97
  and start >= g0, t_b = start (that moment is inside the window).
- Guard: best bid of the side by `Book.at` at t_b + 180 s must be >= 0.97; otherwise no trade, counted `fails_guard`.
- Order moment q = t_b + 180 s + 1000 ms (1 s sports delay, fixed by the protocol; gamma secondsDelay is not pulled). Taker buy of the side against the replayed asks at q at prices
  <= 0.99 (second cap 0.995), budget B USD of cost (shares x price), B = 50 and B = 500, partial fills allowed, fee = rate x p x (1 - p) per share on top of the budget (not inside it).
  Fill uses only the replayed book at q (never the tape).
- Result = shares x [outcome 0 won per listing op] - cost - fee. Held to the result. A market without exactly-0/1 op is left out of D4/D5 and listed.
- D1: median of the best ask of the side at q over events that pass the guard and show any ask (asks above 0.99 count for D1: it is the best ask, whatever its level).
  D2: median over ALL events that pass the guard (no fill and no ask <= 0.99 count as 0 USD); D2 over the D1 set is reported next to it. Depth USD = sum price x size of
  asks <= 0.99. D3 = events that pass the guard (a count of markets). D4 = sum of net results over all events that pass the guard (events without a fill have 0), bootstrap over matches
  (gamma event) with all processed matches that have at least one event, 2,000 draws, seed 7, percentiles 5 and 95 (matches with no event add nothing, as 0). D5 below.
- Account of 200 USD: all fills of B = 50 over the processed hours merged in time order of q; an order of 50 USD is taken only if free capital >= 50 USD, the capital held = the actual
  cost + fee of the fill, returned at the market's closedTime (start + 3.5 h when absent); the net result of the order is booked then. D5 = total net of the account over processed
  hours x (1218 candidate hours / processed hours) / ((last - first candidate hour) / 24 h).
  Processed hours = the hours of the fetched groups that finished without error.
- Liveness (COMMON.md): "alive" = at least one book-type row (book snapshot, price_change or best_bid_ask of either token) of the market received in [q - 60 s, q].
  Deciding numbers are given with all events and with alive events only. The INCONCLUSIVE condition of the protocol, "no update in the 60 s around t_b + 180 s", is read as
  no book-type row of the market received in [q - 30 s, q + 30 s]; its share is taken over events that pass the guard.
- Also reported: best ask and depth at t_b + 90, 300, 600 s (clock without the delay, replayed), time-weighted mean of best ask and of depth (<= 0.99) from q to
  min(closedTime - 300 s, g1) (only inside the coverage; share of the planned span covered is reported), the 0.995 cap, B = 500, losers one by one, line-type split, ESPN goal match.
- Chronological halves: events sorted by t_b, first ceil(n/2) vs the rest. Top 1/3/10 match clusters share of the D4 total (by absolute contribution, signed share also given).

### Verdict logic as I will apply it
KILL if any kill condition fires on the numbers computed (D1 >= 0.995, D2 < 20, D4 <= 0, D5 < 5). Otherwise INCONCLUSIVE if D3 < 50 or more than 20% of guard-passing events have no
book update in the 60 s around q. Otherwise CANDIDATE. Kill conditions are evaluated even when D3 < 50 (the protocol lists them first); results.md says so and states the sample caveat.

## Process notes (kept in time order)
- 23:07-23:11 UTC first fetch run: 28 hours extracted as pickles (2.9 GB, over the 2 GB allowance). Stopped by killing my own driver process at 23:11 (the in-flight
  hour 2026-09-07T18 was re-fetched afterwards; its partial raw folder deleted). Extract format changed to `extio.py` (integer prices, float32 sizes, relative
  times, zip-compressed npz): the 28 pickles were converted (assert on shapes and price equality) and deleted, total of the 40 hours is about 0.5 GB. Replay prices
  are x/10000 (exact for 4-decimal prices); sizes are float32 (relative error < 1e-7). No decision or definition changed; no deciding number had been computed.
- 23:12 UTC the driver was restarted for the remaining hours (same order, indices 0..39, one download at a time, raw hour deleted right after extraction).
- 23:15 UTC all 40 hours extracted (first 40 of the order, 0 failed, no HTTP 429/403 from the archive). `compute.py` run 23:16 (one pass, 62 s), `analyze.py` first run 23:16.
- After the first run (decisions recorded here, they change no definition above):
  * A sensitivity set "replay equals the last recorded best_bid_ask" was added to analyze.py, after seeing that 5 guard-passing events have a replayed ask where the recorded
    best_bid_ask has none and 4 of them are crossed books (replayed ask <= best bid, stale levels in the replay). The main numbers stay those of the protocol rule on the replayed book.
  * Hand check (`hand_check.py`, naive pandas code that does not use extract2/extio/compute): 4 events in 2 re-downloaded hours (deleted after the check) reproduce best bid, best ask
    and depth of compute.py exactly, including one crossed book (the replay semantics of the football study produce it from the raw rows).
  * `diag_left.py`: state at the coverage start of the 1,219 markets that were already settled and left out (diagnostic only).
  * ESPN cross-check: no event of the sample is in `data/gaps_sports_lag/games.json` (81 soccer games of 2026-11-21..27) or in `data/live_goals/matches.json` (2026-11-27 onward), so
    the public endpoints were used for 40 matches: guard-passing-event matches of the leagues ESPN covers in sports_score_lag (epl, lal, bun, sea, fl1, ucl, uel), ordered by
    sha1 of the event slug, first 40. robots.txt of site.api.espn.com answers HTTP 403 (no file; under RFC 9309 a 4xx robots.txt means no restriction is published), so the
    requests were made at one per 2.1 s with User-Agent research-probe/1.0; the first API answer was 200, no 403 or 429 followed (about 60 requests in total). Team names come from the lab listing
    (spread rows of the event), matched to ESPN names with the similarity rule of sports_score_lag/fetch.py (>= 0.75 for both teams, kickoff within 6 h). A goal "settles" a line when the
    ESPN running score (team attribution as in sports_score_lag) first satisfies it; matched = |t_b - goal wallclock| <= 300 s.
  * D5 by halves uses the first / last 20 processed hours (other split than the event-count halves of D4), scaled by the candidate hours of the same date range.
