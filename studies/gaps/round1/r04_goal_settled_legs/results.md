# RND1-04. Match lines settled by a goal: results

Executor run 2026-11-30, 23:02 to 23:26 UTC. Frozen rules: `../COMMON.md` and `protocol.md` (sha256 at start and end are in the last section; unchanged).
Implementation decisions are in `NOTES_IMPL.md` (written before any deciding number). Scripts: `build_markets.py`, `fetch_all.sh` + `fetch_hour.sh`, `extract2.py`, `extio.py`,
`compute.py`, `analyze.py`, `hand_check.py`, `diag_left.py`, `espn_fetch.py`, `espn_match.py`. Small tables: `out/`.

## Verdict: KILL

Two kill conditions of the protocol fired on the pre-declared set (all events that pass the guard, replayed book, as the rule is written):

| kill condition | value | fired |
|---|---|---|
| D1 >= 0.995 (median best ask of the side at t_b + 180 s + 1 s, events that pass the guard and show any ask) | **0.999** (42 events show any ask) | **yes** |
| D2 < 20 USD (median displayed depth at asks <= 0.99 at that moment, all events that pass the guard) | **0.00 USD** (also 0.00 over the 42 events that show an ask) | **yes** |
| D4 <= 0 (net result of the 50 USD rule, losers included) | +18.03 USD over 863 events (17 fills); bootstrap over 402 matches, 5 to 95 percent: +7.03 to +32.84 | no |
| D5 < 5 USD a day (200 USD account, scaled to all 1,218 candidate hours) | 5.34 USD a day (15 orders taken, 2 skipped as capital busy; account total 16.58 USD over 40 processed hours) | no (borderline, see below) |

Other numbers the verdict rests on: D3 (events that pass the guard) = 863 (>= 50). INCONCLUSIVE conditions: no book update in the 60 s around the order moment in 22 of 863 events
(2.5 percent, limit 20 percent): not met. So the data are dense enough to trust the "no ask" finding, and the verdict is KILL, not INCONCLUSIVE.

What the numbers say in words. After a line has a best bid of 0.97 or more and stays there for 180 s, the settled side is almost never for sale: at the order moment 821 of 863 events
(95.1 percent) show no ask at all, 846 (98.0 percent) show none at or below 0.99, and only 15 (1.7 percent) show 50 USD or more of depth at or below 0.99. Where an ask exists its median is 0.999.
The 17 events that did fill are mostly not goal-settled lines: they have bid 0.97 to 0.98 and ask 0.98 to 0.99 (for example over 0.5 in a match of a strong team before a goal), they won, and that is the whole positive D4.
Four of the 17 fills (carrying 9.15 of the 18.03 USD) are against a crossed book (replayed ask at or below the best bid, stale levels) and the recorded best_bid_ask shows no ask there.
Without those four D4 = +8.89 USD and D5 = 2.86 USD a day, which would also fire the D5 condition. The verdict does not depend on this: D1 and D2 fire on every set below.

## Sample

- Archive hours: 40 of 1,218 candidate hours (the first 40 of `planned_hours.json`, see deviations), 39 groups (one pair of consecutive hours: 2026-09-06T15 and T16), no hour failed, no HTTP 429 or 403 from the archive.
  Hours: 2026-08-26T18, 08-29T23, 08-30T01, 08-31T19, 09-01T16, 09-05T21, 09-06T15, 09-06T16, 09-07T18, 09-08T01, 09-10T02, 09-12T17, 09-15T19, 09-16T23, 09-19T15, 09-19T23, 09-20T20, 09-27T14, 09-28T01, 09-29T18,
  09-30T19, 10-03T21, 10-09T20, 10-12T17, 10-12T21, 10-17T14, 10-18T05, 10-19T18, 10-23T12, 10-24T14, 10-25T02, 10-28T12, 10-28T22, 10-30T01, 11-05T14, 11-14T22, 11-20T17, 11-22T14, 11-23T21, 11-25T21.
- Classified goal-line markets in the lab listing: 55,268 (9,203 soccer events). Market x group rows looked at: event 929; no crossing of 0.97 in the window 4,532; window outside the coverage 1,456
  (the match starts at the hour end or its 3 h window ended before the hour); already settled at the start of the coverage (left censored, not an event) 1,219; no row and no opening state 264; right censored 25.
- Events (markets with a first crossing, one per market): 929 in 429 matches, on 36 calendar days (market-days 929). Pass the guard: 863 in 402 matches. Fail the guard (no trade): 66.
  Left-open events (match started before the fetched hour, first crossing after the hour start): 688; start-observed events: 241 (212 pass the guard).
- By line type, events / pass the guard: total 672 / 622, team total 145 / 135, both teams to score 112 / 106.
- Results: all 863 guard-passing events have a 0/1 result. Of the 158 classified markets without a 0/1 result in the listing, one is among the 929 events (`efa-bur5-wrk1-2026-09-19-btts`, fails the guard, no trade); it is listed and left out of D4/D5.

## Tables

### Deciding numbers by set (`out/deciding_numbers.csv`)

| set | D1 median best ask (n) | D2 median depth USD (all guard) | D3 | D4 net 50 USD (fills) | D4 bootstrap 5 / 95 | D5 USD a day |
|---|---|---|---|---|---|---|
| all events that pass the guard (declared main set) | 0.999 (42) | 0.00 | 863 | +18.03 (17) | +7.03 / +32.84 | 5.34 |
| with liveness: a book-type row in the 60 s before the order moment | 0.999 (42) | 0.00 | 857 | +18.03 (17) | +7.33 / +32.86 | 5.34 |
| start-observed events only (match start inside the fetched hour) | 0.988 (17) | 0.00 (D1 set: 873.35) | 212 | +9.88 (13) | +5.11 / +15.49 | 3.18 |
| replay equals last recorded best_bid_ask (sensitivity added after the first run) | 0.999 (37) | 0.00 | 858 | +8.89 (13) | +4.44 / +14.37 | 2.86 |

D2 is 0.00 in every set that has the declared reading (all guard-passing events). D1 is 0.988 only in the start-observed subset (17 events with an ask) which still fails D2.

### Chronological halves

Event-count halves (events sorted by t_b, `ceil(n/2)` first), cap 0.99, 50 USD:

| half | events | t_b range | net 50 USD | median best ask | median depth USD |
|---|---|---|---|---|---|
| first | 432 | 2026-08-26 to 2026-09-27 | +15.79 | 0.998 | 0.00 |
| second | 431 | 2026-09-27 to 2026-11-25 | +2.24 | 0.999 | 0.00 |

First and last 20 processed hours (`out/halves_by_processed_hours.csv`): 456 and 407 guard-passing events; net +15.79 and +2.24; D5 9.17 and 1.51 USD a day (scaled by the candidate hours of the same date range: 435 and 756); median best ask 0.9975 and 0.999; median depth 0.00 and 0.00.
D5 is below 5 in the second half; D1 and D2 are the same in both halves.

### Concentration (50 USD net, over 402 matches with a guard-passing event; `out/per_match_net_50.csv`)

Top 1 / 3 / 10 matches carry 39.9 / 59.0 / 89.4 percent of the absolute contributions and +7.19 / +10.64 / +16.12 USD of the +18.03 USD total.

### Best ask and depth at other moments (events that pass the guard, `out/timing_ask_depth.csv`; clock is t_b + k s without the 1 s delay except the order row)

| moment | events with a book | with an ask | median best ask | mean best ask | median depth USD (<= 0.99) | mean depth USD | share of events with depth < 20 USD |
|---|---|---|---|---|---|---|---|
| t_b + 90 s | 863 | 47 | 0.990 | 0.978 | 0.00 | 81.97 | 97.2 percent |
| t_b + 181 s (order) | 863 | 42 | 0.999 | 0.990 | 0.00 | 91.64 | 98.1 percent |
| t_b + 300 s | 838 | 42 | 0.9985 | 0.978 | 0.00 | 120.42 | 95.0 percent |
| t_b + 600 s | 759 | 31 | 0.999 | 0.973 | 0.00 | 130.14 | 86.4 percent |

Time-weighted mean from the order moment to 5 minutes before the market closes (closedTime of gamma), only inside the fetched coverage (median 1,626 s of the span covered): median time-weighted best ask 0.999, median time-weighted depth 0.00 USD;
the median share of the span with any ask is 0.0. The mean depth is a few heavy cases (one both-teams-to-score line with 59,241 USD at ask 0.98 and bid 0.97, which is not a settled line).
Quantiles of the best ask at the order moment (42 events): 0.87 (min), 0.979 (10 percent), 0.989 (25), 0.999 (median, 75, 90, max). Quantiles of depth: 0 up to the 90th percentile.

### Caps and order sizes (guard-passing events, `out/caps_and_sizes.csv`)

| order | cap | fills | cost USD | fees USD | net USD | bootstrap 5 / 95 |
|---|---|---|---|---|---|---|
| 50 | 0.99 | 17 | 804.45 | 0.89 | +18.03 | +7.03 / +32.84 |
| 50 | 0.995 (information) | 17 | 804.45 | 0.89 | +18.03 | +7.03 / +32.84 |
| 500 | 0.99 | 17 | 6,564.43 | 5.44 | +106.52 | +52.91 / +165.35 |
| 500 | 0.995 (information) | 17 | 6,747.15 | 5.50 | +107.74 | not computed |

The cap of 0.995 changes nothing because the asks are either at 0.999 (above both caps) or at or below 0.99. The 500 USD order fills in full (500.00 USD of cost) in 11 of the 17 fills and partly in 6 (5.00 to 452.46 USD); there are only 17 fills out of 863 events that pass the guard.

### By line type (`out/by_line_type.csv`)

| type | guard-passing | with an ask | median best ask | median depth USD | fills (50 USD) | net 50 USD | side lost among fills |
|---|---|---|---|---|---|---|---|
| total | 622 | 28 | 0.999 | 0.00 | 10 | +6.91 | 0 |
| team total | 135 | 8 | 0.9945 | 0.00 | 4 | +2.53 | 0 |
| both teams to score | 106 | 6 | 0.9935 | 0.00 | 3 | +8.60 | 0 |

### Events where the side lost (`out/losers.csv`, `out/fails_guard.csv`, `out/filled_events_50usd.csv`)

- Among the 863 events that pass the guard exactly one lost: `aze1-pfk-gab-2026-10-23-total-3pt5` (total over 3.5; the hour starts at 11:00 UTC, left-open event). The best bid first touched 0.97 for about 0.2 s at 12:23:11, was 0.99 at the guard
  (t_b + 180 s), and fell to 0.45 at 12:27:50 (279 s after t_b); the line ended Under and the other line of the match (over 2.5) won. That is the "goal overturned after the guard" trap. It cost nothing here because the book showed no ask
  (no fill). With an ask at 0.99 it would have been a full loss of 50 USD. No ESPN record covers this league.
- Events that fail the guard (66, no trade): their side won in 55, lost in 10, and has no 0/1 result in 1. So the guard kept out 10 of the 11 losing events.
- The 17 events that fill (50 USD) all won. Their asks: 0.87 (1 event, crossed book), 0.97 to 0.99 (the rest); 13 are not crossed (bid 0.970 to 0.981, ask 0.979 to 0.990).
- A line that traded at 0.97 without being settled shows up as an event that wins: five events of two Spanish matches had the settling goal 327 to 1,618 s after t_b (see the ESPN section); all won.

### ESPN goal cross-check (`out/espn_crosscheck.csv`, `out/espn_summary.json`)

No match of the sample is in `data/gaps_sports_lag/games.json` (81 soccer games of 2026-11-21 to 27) or `data/live_goals/matches.json` (from 2026-11-27); so ESPN's public endpoints were used for 40 matches of the covered leagues
(see NOTES_IMPL.md for the selection and the robots.txt remark): 39 had an ESPN game found, 1 had none (3 events). Of the 136 guard-passing events in these matches, 133 have an ESPN game; **128 (96.2 percent)** are matched to an ESPN goal that settles the line
within 5 minutes of t_b. Offset t_b minus the wallclock of the settling goal: median +21.3 s (quartiles +3.0 and +48.7 s; the market clock is after ESPN's wallclock). Unmatched with an ESPN game (5): lal-bar-ray total over 0.5, total over 1.5, both teams to score, team total home over 0.5
(final 5-2; settling goals 863, 422, 327 and 1,280 s after t_b: lines at 0.97 before settling) and lal-elc-rea total over 0.5 (final 2-3; settling goal 1,618 s after t_b); all five won. Three events have no ESPN game (match not found). The match is a small, top-league sample (39 matches, 7 leagues).
The ESPN check supports that the rule's events are goals in most cases; it says nothing about the asks.

### Replay and recording checks

- Replay at the order moment against the last recorded best_bid_ask: 863 of 863 best bids and 858 of 863 best asks equal. The 5 differences all have a replayed ask where the recorded one is empty; 4 are crossed books (listed above), one has no depth.
- Sequential (arrival-order) first-crossing search against the exact replay at t_b: 929 of 929 events have a best bid of 0.97 or more in the exact replay.
- Alive (a book snapshot, price change or best_bid_ask row of either token received in the 60 s before the order moment): 857 of 863. No such row in the 60 s around the order moment (30 s each side): 22 of 863 (2.5 percent).
- Hand check with separate naive code (`hand_check.py`, raw hours downloaded again and deleted): four events in two hours reproduce best bid, best ask and depth exactly (59,241.31 USD at 0.98 with bid 0.97; no ask; the crossed book with ask 0.97 and bid 0.99 and 970 USD; no ask).
- Stored token: the Over / Yes token had the most rows in every event market (no mirrored market among the 929).

## What would make this untrustworthy

1. **Only 40 of 1,218 candidate hours (3.3 percent).** The cap of 40 hour files is the protocol's. The events come from 402 matches on 36 days and the result (no ask) is the same in both halves, but the D5 scale-up factor (30.45) multiplies small numbers (16.58 USD) and D5 sits at 5.34 against a limit of 5: it is not a reliable second kill condition either way.
2. **Censoring from hour edges.** Matches started before the fetched hour: the first crossing is the first one after the hour start (688 of 929 events are left-open), an earlier excursion above 0.97 that fell back is not visible. 1,219 markets that were already settled at the hour start are not events. Diagnostic on exactly those markets (`out/diag_left_settled_at_g0.csv`): at the hour start 13 of 1,219 show any ask, 3 show an ask at or below 0.99, median depth 0.00 USD, 0.25 percent show 20 USD or more. Settled lines are not for sale in the sample that was left out either (a state at hour start, not at t_b + 180 s).
   25 events are right-censored (order moment after the coverage). Start-observed events (no left censoring, 212 guard-passing) give D1 0.988 and D2 0.00, and also fail.
3. **Replay artefacts.** Stale levels produce 4 crossed books in the 17 fills; they are in the main numbers (rule as written) and removed in the sensitivity row. The replay semantics are those of the football study; 858 of 863 order moments equal the recorded best bid and ask.
4. **The fills are mostly not the hypothesis.** The positive D4 comes from lines that were not goal-settled (bid 0.97 to 0.98). A fill below 0.99 on a really settled line (bid 0.99 to 0.999) happened only in crossed-book cases and in a few thin 0.99 asks of 5 to 50 USD. D4 is therefore not evidence for the settled-leg idea.
5. **A book recorded once a minute hides a short dip**: the book rows are dense here (22 events with no row in the 60 s around the order moment); trades are not used.
6. **One loser out of 863** and 17 fills: D4's bootstrap interval is over matches and excludes zero, but its top 10 matches carry 89.4 percent of the absolute contributions, so it says little about a general edge.
7. **Reading choices** (all in NOTES_IMPL.md and the deviations): first-to-score lines and per-half lines are not classified; D2 is taken over all guard-passing events (the same with the D1 set); "60 s around" is 30 s each side; the account holds cost plus fee and returns it at the listing's closedTime for all 929 markets (no market needed the 3.5 h default).
8. **No third-party code was run** (maps and tools folders were not touched); extracts hold only rows of the classified markets. ESPN data are a 39-match check, not part of any deciding number.

## Ideas, not tested

- The 15 events with at least 50 USD of depth at or below 0.99 are lines at bid 0.97 to 0.98 that had not yet settled; a rule "buy lines at bid 0.97 to 0.98 and ask at most 0.99 that a goal can still settle" is a different idea (it buys a probability, not a settled leg) and would need its own protocol and an outcome-independent definition of "can still settle" from the book alone.
- The guard (bid still >= 0.97 at t_b + 180 s) removed 10 of 11 losing events; an overturned goal still produced one loser (bid 0.99 at the guard, 0.45 at +279 s). A later guard (for example 300 s) is not tested.
- The ask side empties after a settling goal; the quantity that remains is the bid side (sell side). Whether a seller of the settled side could be filled before the move (before t_b) is the lead-time question of other tests (RND1-01 and the sports lag studies), not this one.
- Fetching the neighbour hours of the 40 hours (or the full day around them) would remove the left and right censoring; it needs the cap of 40 hour files raised.

## Deviations from the protocol (also in the structured result)

1. The raw hour files of the football study are not on disk (all 85 `raw/` folders are empty, the pickles hold only moneyline markets): 0 usable matches, so the second source applies. The 40 fetched hours are the first 40 of `planned_hours.json`, not hours beyond the football study's 85.
2. Market list from the lab listing on disk (gamma fields, closedTime, feeRate, outcomePrices) instead of a new gamma pull; sports delay 1 s fixed by the protocol, `secondsDelay` not read.
3. Classification by `sportsMarketType` and slug (the listing has no question text); first-to-score and per-half lines are excluded; "a team to score" is read as the team total line.
4. Hour-only coverage: left censoring (match started before the hour) and right censoring rules of NOTES_IMPL.md; a market already settled at the start of the coverage is not an event.
5. "No update in the 60 s around t_b + 180 s" read as no book-type row in [q - 30 s, q + 30 s]; liveness for the with / without table read as a row in [q - 60 s, q].
6. D2 over all events that pass the guard (zero depth counts as 0 USD); D1 over events with any ask, as written.
7. Storage: the first fetch wrote 2.9 GB of pickles under `data/r04_goal_settled_legs/`, above the 2 GB allowance, before I converted them (prices as integers, float32 sizes, compressed; 0.46 GB for the 40 hours). Sizes are float32 (relative error below 1e-7).
8. Added after the first run (sensitivity only, main set unchanged): the set "replay equals recorded best_bid_ask", the diagnostic on the left-censored settled markets, the hand check.
9. The ESPN endpoints answer HTTP 403 for robots.txt (no file); requests were made at one per 2.1 s with the neutral User-Agent after reading the robots.txt of www.espn.com; the endpoints themselves answered normally.
10. Session note: a first `pkill` was denied by the environment; the fetch driver of this test was stopped by killing its own process id instead.

## Hashes and time

Start (2026-11-30 23:02:19 UTC): COMMON.md 1751e69326f56dded121a7d6e128a5de1095bfd45fbae09725ff3976b11f1f38, protocol.md 9b9797185ade188835e44d5a163987376c48f1b48cc93c242d84e3a24f2c10ca.
End (Mon Nov 30 23:26:03 UTC 2026): COMMON.md and protocol.md sha256 1751e69326f56dded121a7d6e128a5de1095bfd45fbae09725ff3976b11f1f38 9b9797185ade188835e44d5a163987376c48f1b48cc93c242d84e3a24f2c10ca  (same two values as at the start, in that order); 24 minutes of the 150 used.
