# Audit: NHL match winner, follow the repricing (out-of-sample test)

Auditor: an independent agent with a fresh context, 2026-11-30, about 75 minutes. Checklist: `docs/audit-checklist.md`.
The study's files were not edited. Own code is in `audit/`. None of it imports the study's code. Data (not in git) is in
`data/nhl_repricing_follow/audit_work/`.

## Verdict: HOLDS. The corrected decision is still FAIL.

The study's FAIL reproduces from raw archive hours that I downloaded again and processed with my own code. On the
39 out-of-sample hours I recomputed, which hold 163 events in 55 games, my code found the same 163 events as the
study and the same 113 fills (one fill differs in size). Event by event, the decision valuation sums to -289.2 USD in
my run and -288.6 USD in the study's. The gate hours match to the cent (+353.25 USD at V_mid10). My own aggregation of
the study's 2,296 event rows gives the headline exactly: -7,340 USD, 1,506 fills, 368 games. I found no look-ahead and
no replay errors that matter. The family is complete: my gamma list has 408 games and the study's has 408, with
nothing missing on either side. The loss is broad: it holds in both halves, in 9 of 10 calendar weeks, in pre-season
and regular season, and at every delay and budget. It still holds with fees set to zero. The few issues below are
reporting slips and do not change any number in the decision.

**Corrected headline (unchanged in substance):** in the decision cell (D = 5 s, B = 50 USD, V_exit10), the rule lost
7,340 USD on 408 NHL match-winner games of 2026-09-19..11-19: 2,296 events, 1,506 filled, 368 games with a fill. The 95%
game-bootstrap interval is about [-9,150, -5,550] USD (study [-9,107, -5,517]; my own resampling gives [-9,158, -5,577]).
That is about -855 USD a week. All 30 protocol cells are negative. By the protocol's rule, (a) holds and the total is
below zero, so the decision is **FAIL**. The lead is closed.

**Realistic result for a 200 EUR account: zero. Do not trade it.** At 20 USD orders the same rule loses about 2,980 USD
in 8.6 weeks, about -347 USD a week, which is more than the whole account each week.

## Hours recomputed and how they were chosen

- Gate hours (5): 2026-11-20T01, 11-22T01, 11-26T02, 11-27T20, 11-27T22.
- Out-of-sample hours: the 524 planned hours were sorted by the sha1 of the hour tag. The 12 required hours are the
  first 12 in that order whose study event file has at least one row. I chose them by row count only, before reading
  any per-hour result: 11-12T05, 09-19T23, 11-17T03, 10-12T17, 11-14T22, 10-02T02, 11-11T02, 10-02T01, 11-19T01, 11-19T05,
  10-25T02, 10-30T01. Then I kept going down the same sha1 order, empty hours included, until time ran out. In total I
  processed **39 out-of-sample hours**, 23 of them with events. The sha1 order is fixed in advance, so this is a
  pseudo-random sample. It is only 7% of the 524 hours, not the quarter the checklist asks for. To make up for the
  shortfall, I re-aggregated all 2,296 of the study's event rows with my own code (`audit/agg.py`).
- Commands:
  ```
  python3 -I audit/gamma_nhl.py data/nhl_repricing_follow/audit_work/gamma_nhl.json           # own family list
  xargs -P 2 -n 1 audit/run_one.sh < audit_work/hours.txt     # fetch.sh -> arecomp.py -> delete raw (2 parallel)
  python3 -I audit/compare.py <audit_work> data/nhl_repricing_follow <audit_work>/compare.json # event by event
  python3 -I audit/prints.py  <audit_work> out/games.csv                                      # prints, replay, exit
  python3 -I audit/agg.py data/nhl_repricing_follow out/games.csv <audit_work>/agg.json        # own aggregation
  ```
  Small copies of the outputs are in `audit/compare.json` and `audit/agg.json`. Hugging Face returned no 429 and no 403.
  The raw files were deleted after extraction, and `data/nhl_repricing_follow/audit_raw/` is empty.

## Check 6. Independent reproduction (event by event)

| sample | events, mine / study / matched | filled, mine / study | V_exit10 net, mine / study | V_mid10 | V_hold | D=1 V_exit10 | D=30 V_exit10 | full fill V_exit10 |
|---|---|---|---|---|---|---|---|---|
| gate, 5 h | 105 / 105 / 105 | 68 / 68 | +146.78 / +146.78 | +353.25 / +353.25 (99 with a value) | +400.12 / +400.12 | +134.96 / +134.96 | +250.19 / +250.16 | +69.3 / +73.4 |
| out of sample, 39 h | 163 / 163 / 163 | 113 / 113 | -289.19 / -288.64 | -76.60 / -76.73 (151) | -258.34 / -273.55 | -174.19 / -173.14 | -66.00 / -66.00 | -495.7 / -494.3 |

- In six events (about one per busy hour) my detection row is 9 ms to 1 s off the study's. The cause is a
  floating-point tie: I compare "spread at most 0.10" and "move at least 0.05" with a 1e-9 tolerance, and the study
  uses a strict float comparison. After matching on the same token within 2 s, every event pairs up, with no unmatched
  event on either side.
- One out-of-sample fill differs in size: 2026-10-21T02, token …39848520, I get 81.3 shares and the study 40.0. My
  replay applies messages in receive-time order, and the study (like the reference code) applies them in row-ordinal
  order and skips rows that have not arrived yet. This one event explains the 15 USD gap in V_hold and the 0.55 USD gap
  in V_exit10. The full-fill column differs on 5 events by under 4 USD each, from the same tie and order effects.
- The gate was reproduced exactly: 99 events with a 10-minute mid, 65 filled, +353.25 USD.

## Check 1. Look-ahead

- The event uses only best-price rows up to t_det. The state "5 s earlier" and the 30 s window both lie before t_det.
  I read this in `compute.py` (`detect`) and reimplemented it in `arecomp.py`.
- The limit is the best ask at detection + 0.01 for an up move. For a down move it is the best bid at detection - 0.01,
  so the cost of the other outcome is at most 1 - best bid + 0.01. In both codes and on my events, the entry VWAP never
  exceeds the limit.
- The taker delay is applied: the order moment is t_det + D + 1 s, and gamma `secondsDelay` = 1 on all 557 NHL
  moneyline markets.
- Detection runs on the venue clock and the book on the receive clock. A detection row received after the order moment
  occurs 0 times in my 268 events; the study found 2 of 2,296, worth +2.2 and -3.2 USD. Nothing material.
- V_hold uses the final result. It is a valuation only and never feeds a decision.

## Check 2. Execution

- Replay against the recorded best prices (receive clock, at t_det and at the order moment): in my run, 354 of 354
  checks out of sample and 211 of 214 in the gate. The study reports 99.56% of 4,592 checks.
- Fills never exceed the shown size, and no fill comes after resolution.
- Trade prints within 10 s of the order moment, out-of-sample fills: 98 of 113 have a print, and 88 have a print inside
  the limit band before the order moment (the repricing trades themselves). **In 61 of 113 fills (54%), another print
  inside our limit band follows within 10 s after the order moment.** Other takers are buying the same levels at the
  same time. The study takes the whole shown size as ours, so its fills are optimistic, and the result is negative
  even so.
- Fills depend on the outcome. At an assumed full fill at the limit, the study's numbers are -9.57 USD per filled event
  and +3.25 per unfilled event, and my aggregation of its rows gives the same. In my own out-of-sample recomputation:
  filled -768.7 USD over 113 events (-6.8 each) and unfilled +273.0 over 50 (+5.5 each). In the gate hours the sign is
  the same (-274 / +344). Ten minutes after detection the move had continued in 60.2% of filled events and 86.6% of
  unfilled ones. Liquidity at the detection price is still there 6 s later mainly when the move fades. This adverse
  selection is the real reason for the loss.

## Check 3. Fees and the exit

- The fee is 0.05 · p · (1-p) per share on entry and exit. I checked it by hand on my events: for example, 2026-11-12T05,
  270.47 shares at a cost of 0.1849 gives an entry fee of 2.04 USD. Entry fees total 1,506.6 USD and exit fees 1,242.9.
- The rate is gamma's current one (0.05, `takerOnly`, all 557 markets). The archive's own fee field was not used.
  The conclusion does not depend on it. **With zero fees**, V_exit10 is -7,340 + 1,507 + 1,243 = -4,590 USD and V_mid10
  is -2,713 + 1,507 = -1,206 USD. Both are still negative.
- V_exit10 sells into the book replayed at t_det + 601 s. Bids are walked from the best price down, or for the other
  outcome the asks at 1 - ask. The exit fee is paid, and shares the book cannot absorb are held to the result. My
  independent exit code gives the same values on every matched event. The book was too thin to sell everything in 69
  of 1,506 fills (4.6%), which left 10.6% of shares held to the result. In my sample it was 4 of 113. One exit fell into
  the next hour file.
- Direction of accounting: a down move buys the other outcome and is valued at 1 - token value. I checked this in both
  codes.

## Check 4. Statistics

- My aggregation of the study's rows gives: total -7,339.86; halves -3,882.4 and -3,457.5 (204 games each); without
  the three best games -7,930; best game +245.7 (nhl-dal-pit-2026-10-10); 102 games positive and 266 negative.
  Bootstrap over games (4,000 resamples, games without events counted as 0): [-9,158, -5,577]. **By ISO week:** W38
  +17 (partial week), then W39-W47: -1,337, -387, -940, -1,131, -1,094, -301, -833, -1,038, -296. That is 9 of 10 weeks
  negative.
- Cells: 30 run and 30 reported, plus the secondary tables the protocol lists. I found no unlisted variant.
- The out-of-sample period does not overlap the in-sample days: the last game starts 2026-11-19 02:00 UTC, and events of
  later games that trade in the same hours are dropped.
- The run is complete (524 of 524 hours), so no partial-sample bias is possible.
- Blind comparison: the fade control (the same events, the opposite side) loses more (-15,811). Both sides pay two fees
  and a spread, and the follow side loses less only because it is filled less often.
- In-sample with the same code, all 87 hours of 11-20..29: V_exit10 -933 and V_mid10 +53. The audit's +353 came from
  picking the five busiest hours and valuing at the mid. The study states this, and it is consistent with my gate
  reproduction.

## Check 5. Data and the family

- Family: my own gamma pull (`tag_slug=nhl`, closed and open, research-probe UA) holds 557 NHL markets with
  `sportsMarketType` = moneyline. 408 of them start between 2026-09-19 and 2026-11-19, and they are **the same 408
  condition ids** as the study's `games.csv` (0 missing, 0 extra). Each event (game) has exactly one moneyline market.
  The 4 NHL markets with no `sportsMarketType` are division and conference futures, correctly left out. There are no
  totals, spreads or props.
- Double counting: each market and hour keeps one canonical token. Primary windows (t0 in [40 s, 3,000 s)) do not
  overlap between hours. The study found 0 events within 60 s of an event on the other token, and its event rows have
  no duplicate (token, t_det) pairs. Both teams of a game are the two tokens of one market, so they cannot be counted
  twice.
- Pre-season: 62 games, -1,320. The regular season alone loses -6,020.
- One fill or one game carrying the total: the total is negative. The best fill is +157.85, and without it the total is
  -7,498.

## Issues found (none changes the decision)

1. **Reporting slip (nit).** results.md says the five gate hours "valued with V_exit10" make +249.7 USD. That figure
   covers only the 99 events with a 10-minute mid. All 105 primary events give +146.8, computed from the study's own
   `gate_final` rows and matched by my code. It is secondary, with no role in the verdict.
2. **Week count (nit).** NOTES_IMPL item 14 says 8.72 weeks, while results.md and analyze.py use 8.59. Per-week figures
   change by 1.5%.
3. **Floating-point tie (nit).** The strict comparison at a spread of exactly 0.10 or a move of exactly 0.05 shifts
   about 1 detection per busy hour by up to 1 s. Values are unchanged (check 6).
4. **Replay order (nit).** Row-ordinal order with late-row skipping versus receive-time order changes 1 of 113 fills in
   my sample. The effect is under 1 USD on V_exit10.
5. **Process (self-reported).** Three early gamma requests went out with pmlab's browser-like User-Agent. This has no
   effect on the numbers.

## What a live program would really get

The backtest already gives each order the full shown size at a 6-second reaction, and it still loses. A live program
on a Mac in Serbia or in eu-west-1 would do worse:
- In 54% of fills, other takers print inside our limit band within 10 s, so the levels we "take" are contested.
- The only fills left to a slow taker are the ones the market lets it have: the reverting moves.
- At most 9 positions are open at once, so about 450 USD of capital at 50 USD orders, or about 180 USD at 20 USD orders,
  which is the whole account.
- About 1,500 taker round trips in two months, each paying two fees and the spread at the exit.

Expected weekly result for a 200 EUR account with 20-50 USD orders: **zero. Do not trade.** Run as specified, it
loses about 350 USD a week at 20 USD orders and about 855 at 50 USD.

## To trade this live you would need

A different edge, not this rule. The loss comes from adverse selection: a follower that reacts after a few seconds
gets filled when the move reverses and misses the moves that continue. Fees (about 2,750 USD) and the spread at the
exit (about 3,200 USD) only make it worse, and even with zero fees and a mid-price exit it loses. Making it work would
take sub-second reaction or advance knowledge of the cause (the goal), which is the race the owner's set-up cannot
enter. Alternatively, a maker version that rests at the pre-jump price would need queue-position data that this
archive does not have. That idea is untested and is listed under "Ideas, not tested" in results.md. The protocol says
no forward log and no money after a FAIL, and this audit agrees.

## Checked and clean

Protocol sha256 is `2d921ee60081371e8a6825ce31dcd292d9cdbdea1972417addb6d4957d63b04c`, both on disk and in commit
`f3a6962`, with no working-tree diff. The gate was run before the out-of-sample hours: `compute.py` was last modified at
16:05:56 and the main run started at 16:06:58 per PROGRESS and the driver log. Other clean items:
- event detection, limit price and taker delay
- replay against recorded rows
- fill caps
- fees by hand
- exit walk and unabsorbed shares
- resolution handling
- family completeness
- no duplicate events
- bootstrap, halves and weeks
- 30 cells reported
- complete run
