# Rewards yield map: implementation notes

Written by the executing agent on 2026-11-30 (start 20:48:50 UTC by `date -u`), before any reward share, fill,
markout, net or account number of this study was computed. protocol.md is not edited (sha256 checked at start and
end). Where the protocol and the weather protocol (sections 4.2-4.5) leave room, the most conservative reading is
taken and written here. The pilot (2026-11-26T00..09, shard 0 of 3) was looked at only for timings, the book quality
gate and the print side convention.

Process note: phase A of the main run (download and extraction of the archive hours; no decision of the study is
made there, rows of the candidate markets are copied unchanged) was started at 20:54:55 UTC, before this file was
written. Phase B (book replay, quoter, rewards, fills) and everything after it run after this file was written.

Second process note: s5_sim.py was run once as a code test on 2026-11-26 alone (the only built day at 21:05 UTC);
it printed per-variant numbers of that day. No definition, threshold or rule was changed after that run; later edits
are bug fixes only and are listed under "Process notes" at the end.

## Code (studies/gaps/rewards_yield_map/, data under data/rewards_yield_map/)
- `s0_snapshot.py` new reward snapshot (`/rewards/markets/multi`, order_by=rate_per_day DESC, 500 a page, 2 s between
  pages, UA research-probe/1.0). Taken 2026-11-30T20:49:19Z .. 20:53:52Z; 61 pages (cap of the script; the last page
  has rate 0 on every row, so nothing with a rate >= 20 is cut). Saved as `reward_markets_2026-11-30T204919Z.json`.
- `s1_universe.py` parameters per market and day; `s2_gamma.py` gamma facts (0.6 s between requests, gamma documents
  far higher limits); `s3_fetch_extract.py` + `driver_fetch.py` archive hours; `s4_build.py` book replay and per-minute
  quantities; `s5_sim.py` variants, marks, nets, account, map, checks; `s6_tapecheck.py` Data API comparison.

## Choices
1. Snapshots: a condition listed twice in one snapshot keeps its first row. A config is "in force on day D" when
   start_date <= D <= end_date. Rate of (m, D) = sum of rate_per_day of the configs in force in the chosen snapshot
   (new snapshot if any of its configs is in force on D, else the 27 November snapshot under the same test, else
   unknown -> out). Minimum size and band v = the market-level fields of the chosen snapshot.
2. Universe: rate >= 20 USD a day AND minimum size x (YES bid + NO bid) <= 200 USD at the first valid minute of the
   UTC day (valid = the quality gate of 4.2; YES bid = best raw YES bid, NO bid = 1 - best raw YES ask). A market-day
   without any valid minute is out. The parameters are constant over the UTC day.
3. Tokens: the first token of the reward snapshot is the "YES" side, the second the "NO" side (works for team-name
   outcomes too). Archive rows of other assets are dropped and counted.
4. Clock: book and feed rows become visible to the replay at their receive time (timestamp + recv_lag_ms) on the
   30-second grid; rows are applied in venue-timestamp order, snapshots before changes at equal times, then
   row_ordinal inside a type (row_ordinal is numbered per event type). Prints are placed by venue timestamp (time of
   the match at the exchange) into half minutes; a print in (t_m, t_m + 30 s] can fill before the reward sample.
5. Starting book: the opening_state of 2026-11-26T00 (the YES token's book; else the mirror of the NO token's).
   After that the replayed book is carried hour to hour and day to day; no later opening_state is read.
6. Quality gate: feed rows used as the reference = price_change and best_bid_ask rows (both carry best_bid/best_ask),
   mirrored to YES terms; compared only where the latest such row is newer (receive time) than the latest snapshot
   (as in the weather code). Invalid instant: no quote at an invalid t_m, no reward at an invalid sample.
7. Tick: opening_state tick_size (0.001 -> fine tick), tick_size_change rows, and a level off the 0.01 grid.
8. Half-band placement: adjusted midpoint at t_m from the book without our quotes; YES bid = (mid - v/2) rounded down
   to the tick, NO bid = YES ask at (mid + v/2) rounded up to the tick; not placed if it would cross the raw best price
   of the other side (it would trade as a taker); then the same price and band checks as k = 0, 1, 2.
9. Variants: placements {k0, k1, k2, half} x fill models {P, O}; the state machine per market runs continuously over
   26-29 November (quotes only on in-universe market-minutes); inventory left after 2026-11-29 23:59 is valued at
   settlement or the end mark, attributed to the day of each fill.
10. Settlement: gamma closed and outcomePrices exactly ["1","0"] or ["0","1"] (outcome of the first token). Otherwise
    the end mark = last valid YES mid at or before 2026-11-30 05:00 UTC from the replay (hours of 30 November
    00..04). Neither -> the fill is valued at its 120-minute mark if present, else counted as missing and valued 0
    (counted in results). Markouts at 5/30/120 minutes as weather 4.5 (mark at the first minute boundary at or after
    fill + d; invalid -> last valid mid of the preceding 10 minutes; after the market's last data row -> settlement
    if resolved; else missing).
11. Net of a market-day = reward of the UTC day after the 1-dollar rule (a market-day with less than 1 USD counts 0)
    + value of that day's fills at settlement / end mark. Mean net per market-day is over ALL universe market-days of
    the period (a market-day with no quote counts 0). Per dollar of capital-day: net / (mean capital of quoted minutes
    x share of the day quoted), summed over market-days as ratio of sums.
12. t by event: `pmlab.stats.ratio_cluster` with numerator = sum of net per event and denominator = number of
    market-days per event (cluster = gamma event id; reward snapshot event_id when gamma has none).
13. Family: `families.raw_family` on {slug, tags, family = pmlab.gamma.family(m), sportsMarketType} from gamma;
    "Ornn" in the question (case-sensitive word as written) -> `ornn-gpu` first. No merging of small families.
    Markets that gamma does not return: family "unknown".
14. Chosen placement: highest mean net per universe market-day over 26-27 November under model P. Excluded family:
    sum of net of the chosen placement under P over the family's choice-period market-days < 0 (a family with no
    choice-period market-day is not excluded).
15. Account: budget 200 USD; reserve of a held market = minimum size x 1 USD; locked cost of unpaired inventory counts
    against the budget until the market is resolved (gamma closedTime) or the end of the period. Every minute:
    (1) a held market whose market-day is out of the universe, or whose family is excluded, is dropped (unpaired
    inventory stays, cost locked); (2) free capital is filled greedily: first markets in which the account holds
    unpaired inventory and that are in the universe, then by R x share_at_t_m / reserve (share with both our quotes
    in, book at t_m, chosen placement), only markets with a positive estimate at that minute. A held market keeps its
    slot while its market-day is in the universe (also through invalid minutes). The account runs its own state
    machines (fills only while held). Reward after the 1-dollar rule per market per day. The account starts flat on
    each period (choice period for reference, reporting period for the verdict).
16. Fill model of the account: both P and O, same selection.
17. Rate classes 20-50, 50-200, > 200 USD a day; 24-hour volume class from the reward snapshot `volume_24hr` of the
    chosen snapshot (< 1k, 1k-10k, 10k-100k, >= 100k USD); minimum size as is. "Quiet pool": rate >= 100 and 24-hour
    volume < 5,000 USD.
18. Data API check: 40 universe markets drawn with random.Random(7).sample from the sorted list of condition ids in
    the universe on any day; /v2/trades?condition=<cid>&limit=1000 (taker side, newest first), paged with the cursor
    back to 2026-11-26 00:00, 1 request per 2 s, at most 40 pages per market (a market-day not reached is "not
    compared"). A market-day "misses prints" when more than 5% of its API trades have no archive print with the same
    YES price (within 0.0005) within 5 s, or when some UTC hour has API trades and no archive print.
    Amended at 21:06 UTC (date -u), before any tape was downloaded: the API timestamp is the block time, which comes after the
    match, so an archive print counts as the match of an API trade when it lies in [t_api - 60 s, t_api + 5 s]. 429 -> 90 s pause;
    if a 429 repeats at 1 request per 5 s the check stops and this is said.
19. Win rate check: YES-side fills priced 0.40-0.60 (YES bid) and NO-side fills whose YES price is 0.40-0.60, resolved
    markets only; share where the bought token won, Wilson interval.
20. Wallet line (reported for information): from public profile data of `data/r3/reward_wallets.json`, only if time
    allows; otherwise listed as not done.
21. Clock rule of the task: at minute 115 (22:43 UTC) processing stops; only complete days in the order 26, 27, 28, 29
    are analysed.

## Process notes
- 21:01 UTC: the first build start was killed by the container memory limit (3 workers x a full day in memory);
  s4_build.py now loads each shard in 4 sub-chunks of markets (same computation); restarted 21:02.
- 21:08 UTC: s5_sim.py got an environment switch RYM_CODE_TEST (account on 26 November alone) for a code test of the
  account; the main run does not set it.
- 21:27-21:29 UTC: main analysis run on the four complete days. The recording-gap check (choice 18) was then run as
  written; a diagnostic of why market-days were flagged (counts, 1-cent price tolerance) was computed afterwards and is
  reported separately; the rule itself was not changed.
