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

## Part B. Data, replay and statistics (written 2026-11-30 23:20 UTC, before any deciding number)
(see below; appended before computing)
