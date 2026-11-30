# RND1-01 implementation notes (written before any deciding number)

Written by the executing agent on 2026-11-30. Start 23:02:22 UTC (`date -u`). sha256 at start:
COMMON.md 1751e69326f56dded121a7d6e128a5de1095bfd45fbae09725ff3976b11f1f38,
protocol.md 89760bbbefb68b0864dbce1c7d73769fd16f88ea7d4bc219693f7921bc778302.
Neither file is edited. Before this file was written I read the main run's code and tables (`s5_sim.py`, `NOTES_IMPL.md`,
`results.md`, the audit's `a8_account.py`, `audit.md`), listed which markets the main run's account held (names, families,
fill counts and the sign of fill results, to know which calendars matter), and downloaded extra gamma fields
(`c1_gamma_extra.py`, 1,387 of the 1,399 candidate markets; the other 12 are the markets gamma does not return, family
"unknown"). No D1, D2 or D3 number, and no gated account, had been computed.

## Fixed from the main run (not chosen here)
- Account: placement half band, fill models P and O, budget 200 USD, reserve = minimum size x 1 USD, greedy fill by
  R x share / reserve, 1-USD rule per market per day, excluded families = the main run's three (mentions, ornn-gpu,
  soccer-other-futures; read from `rewards_yield_map/out/verdict.json`, not recomputed). The eight variants are not
  re-run: the protocol fixes the main run's placement and choice of markets.
- `c3_account.py` is a copy of the account part of `s5_sim.py` (functions `step`, `mark_fills`, `account`, the market facts
  `M`, the loading of the minute tables) with three additions: a quote mask, stress (a), stress (b). Only the columns
  the account uses are read. Check: with no mask and no stress it must reproduce `out/account.json` of the main run
  (P +163.65 / O +162.05 USD a day on 28-29 Nov, P +103.12 / O +101.32 on 26-27). The check is printed before any gated result.
- Fills are valued as the main run values them (`mark_fills`: settlement, else the end mark at 2026-11-30 05:00 UTC, else
  the 120-minute mark). Fill result of a day = sum of that day's fills.

## Windows (minute rule)
- A window is half-open [lo, hi) in seconds. A quote minute m (row `minute`, covering [60m, 60m+60)) is gated when
  60m < hi and 60m+60 > lo. For an event at second s: lo = s - 300, hi = s + 600 (15 minutes, or 16 when s is not on a
  minute boundary). Temperature, observation at minute k of the hour: gated minutes k-5 .. k+9 (15 minutes).
- A gated minute: the market-minute is removed from the account's universe for that minute. This is the main run's own
  rule (1) "a held market whose market-day is out of the universe is dropped": a held market in a gated minute is dropped
  and its slot is freed; unpaired inventory stays, its cost stays locked, and the market is picked first when it returns
  (rule in the main code). No reward is earned, no fill happens, no quote exists in the minute. This differs from an
  invalid book minute (where the main run keeps the slot); I take the gate to mean "quote withdrawn", which frees capital.
- Widths for the choice: symmetric groups (temperature, economics, counters/box office) take one common width from
  {(-2,+5), (-5,+10) default, (-10,+20)} minutes; the start group takes {start, start - 10 min} independently. All 3 x 2 = 6
  combinations are run on 26-27 November, stress (a)+(b), model P; the one with the highest gated net per day is chosen
  (tie: the default). "Gated net per day" = mean over the two days of reward after the 1-USD rule + fill result.
  The choice never reads 28-29 November output.

## Calendars (built from material the lab has plus public gamma fields; list of what is not built is in results.md)
- Family of a market: the main run's `fam` (`universe_markets.json`/`map_market.csv`), including its "unknown" family.
- Group T, temperature: family `weather-temperature`. Station = the ICAO in the market's gamma `resolutionSource`
  (`aviationweather.gov/api/data/metar?ids=<ICAO>`). Routine observation minutes of the station = minutes of the hour
  that carry a routine (report_type=3) report in at least 50% of the hours of the lab's file
  `data/gaps_weather_rewards/routine_times.json` (Iowa Mesonet archive, 2026-09-30 .. 10-13, 46 stations). The pattern
  of the minute of the hour is carried to 26-29 November (observation times of a station are fixed by convention; a
  check of the pattern's stability is a limitation, not tested). Every hour of every day has the windows.
  Not built (calendar exists, the lab has no table): markets with no ICAO in `resolutionSource` (Hong Kong: rules name the
  Hong Kong Observatory "Daily Extract"), and stations absent from the lab file (Tel Aviv LLBG, Moscow UUWW). No new
  request for observation tables: the protocol allows only new gamma fields.
- Group E, economics, and group C, counters and box office: families `economics` and `counters`. Event times, in order:
  (1) lab release calendar rows (`econ_release_lag/release_calendar.py`, slug regex on the gamma event slug) with a time
  in 25 Nov - 30 Nov (none expected; the match count is reported); (2) the market's gamma `endDate`, accepted as the event
  second only if the market's rules text (gamma `description`) contains an explicit clock time "H:MM AM/PM ET" equal to
  that endDate in New York time (UTC-5; this covers noon-ET tweet counters, 8:30-ET releases, the 10:00-ET gas price on
  the last date); (3) daily events for rules of the form "Each date's price is the price displayed at H:MM AM/PM ET on
  that date" in a market whose rules count any date ("for any date"; AAA gas "hit" markets; amended 23:12 UTC before any
  deciding number, a one-date bucket market gets only its own endDate event): one event a day at that clock time (New York time), on every date of 26-29 November.
  Markets of these two families without such a time (ship transit counts, Fear & Greed, box office weekends whose
  endDate is a placeholder such as 12:00Z or 04:59Z, month-long counts) have no event second in the lab or gamma:
  they are "no calendar" (group V below), listed with their fill-loss share. Where the rules name a clock time that my
  parser does not map to an event inside 26-29 November the market is not gated and is listed as "not built".
- Group S, esports and sports props: markets with a gamma `gameStartTime`; window from the start to the end of
  the horizon (the market closes; a closed market has no quote minutes). Narrow option = from the start, wide option =
  start - 10 min. Markets of esports/sports families with no `gameStartTime` have no calendar in gamma: group V.
  Shift check: start +15 and -15 minutes at the chosen widths.
- Group V "no calendar": every other market (and the markets listed above). Never gated.
- Category U ("calendar exists, could not be built in this run") for the INCONCLUSIVE rule: temperature markets without
  a station table (Hong Kong, Tel Aviv, Moscow, markets with no ICAO), economics/counters markets whose rules name a clock
  time not mapped by (2)/(3) above, and esports/sports-prop markets for which the sport has a gameStartTime in gamma but
  the field is missing for this market. Everything else without a time is V, not U.

## Stresses, exactly as in `audit/a8_account.py`
- (a) "no empty bands": a market-day is not eligible (no quote that day) when its median competitors' score `comp_med`
  of `out/universe_market_days.csv` (main run, ungated) is below 10; a missing `comp_med` counts as below 10 (audit: the
  comparison with NaN is False). Mode `no_thin` of the audit.
- (b) "a new midpoint quote gets picked off": mode `adverse` of the audit. In the account, in a market that is flat
  (no net inventory) at a quoted minute of a market-day that has not yet had a forced fill, and whose final YES value
  (settlement or end mark, `M[ci]["vf"]`) is known, the losing side is filled at once at our own price with the minimum
  size: side = bid if (bid price - final YES value) >= (NO bid price - (1 - final YES value)), else the NO side. No reward
  is earned in that minute (the audit `continue`s). One forced fill per market-day. The minute is one in which the
  market is quoted and not gated (gated minutes are removed before the account sees them). The forced fill enters the
  account's state (unpaired inventory, only the lacking side is quoted afterwards) exactly like a real fill, and is valued
  by `mark_fills` like any fill. The audit also ran a second definition judged by the 120-minute mid (`adv120`); the
  decision uses `adverse` (settlement or end mark, the audit's headline for the combined stress). The `adv120` figure may be
  reported as a sensitivity; it decides nothing.

## Deciding numbers (28-29 November, chosen widths)
- D1 = (sum of the negative fill results of the UNGATED account, model P, no stress, whose fill falls in a gated minute) /
  (sum of all its negative fill results). The fill result is the per-fill value `pnl` of `mark_fills`; positive fills are not
  netted. A fill is "inside a window" when its quote-row minute is a gated minute under the chosen widths. D1 for model O is
  reported next to it.
- D2 = (quoted market-minutes of the UNGATED account, model P, no stress, in gated minutes) / (all its quoted market-minutes).
  A quoted market-minute = a minute in which the account's quoter had a non-zero quote (capital > 0 in `step`). The
  universe-wide version (the half-band quoter over all universe market-minutes) is reported next to it.
- D3 = net per day (reward after the 1-USD rule + fill result valued as the main run) of the GATED account under stress (a)+(b),
  for P and for O, mean over 28-29 November.
- Verdict precedence (the protocol does not state one): (1) D2 >= 15% is a KILL (adding windows can only raise D2, so
  unbuilt calendars cannot rescue it); (2) otherwise if category U carries more than 25% of the fill loss of the ungated
  account (model P, 28-29 Nov; the 26-27 value and model O are also printed) the verdict is INCONCLUSIVE; (3) otherwise KILL if
  D1 < 50% or D3 <= 0 for P or for O; (4) otherwise CANDIDATE. D1 and D2 for the verdict are model P; if model O would put
  D1 on the other side of 50% it is flagged. Any of these choices that I made is reported under deviations.
- Also reported: D1-D3 by family and for each of the 6 width combinations (28-29); gated account without stresses;
  reward lost and fill loss avoided in USD a day (first-order: the ungated account's reward and fill losses that fall in
  gated minutes, no reallocation; and the difference of the two accounts); the shift of start times by +-15 minutes; the group V on
  its own; halves (28 and 29 November separately); top 1/3/10 gamma-event shares of the fill loss; a bootstrap of D1 over
  events (2,000 draws, seed 7, percentiles 5 and 95) as information.
- Liveness (COMMON.md): the main run's quote requires `valid_q` (the quality gate: rebuilt best prices equal the feed's), and
  fills come only from archive prints, so no fill or score comes from a frozen book. As an extra, D1 and D2 are also
  reported restricted to market-minutes in which the market had at least one archive print in the preceding 6 hours
  (`nprint` of the minute table). D3 is not re-run under this extra condition (it would be a new account); that is said
  in the results.

## Limits
Budget 120 minutes (until 01:02 UTC), computing stops at 110 minutes (00:52 UTC). One process, rows read by column.

## Post-hoc additions (written 23:16 UTC after the first full run `c4_run.py`; they decide nothing)
First run result in one line: the gate touches 30 of 16,167 quoted minutes of the account (only the gas markets); the
fill loss sits in Hong Kong temperature (calendar not built) and in a Fear & Greed market (no calendar). I then saw that
the "drop the held market in a gated minute" reading above moves the gas market's slot to another market for the rest of
the run (gated no-stress net 138 against 164 ungated, with 0.19% of minutes gated), i.e. it adds path noise. As a
labelled post-hoc sensitivity (reading B, "hold") the gated minute is treated like an invalid book minute: the slot is
kept, no quote, no score, no fill (`hold=True` in `c3_account.account`). Reading A (drop) stays the one that is pre-written
and is the one the verdict uses; reading B is reported next to it. Also post-hoc and descriptive only: (1) the
minute-of-hour histogram of the fill loss of the markets whose calendar is not built, with the hindsight maximum a window
rule of the protocol's shape could capture (an upper bound, not a variant); (2) the by-market comparison of the ungated and
gated accounts under (a)+(b). Script `c5_diag.py`.
