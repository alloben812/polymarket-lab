# RND1-05 implementation notes

Written by the executing agent on 2026-11-30 (start 23:02:20 UTC by `date -u`), before any deciding number (D1, D2, D3), any
takeable depth, any fill value or any settlement score of this test was computed. COMMON.md and protocol.md are not edited
(sha256 at start: COMMON.md 1751e69326f56dded121a7d6e128a5de1095bfd45fbae09725ff3976b11f1f38, protocol.md
920154f2570ad4ae2e68f9b9fd68785758b8dbb55e93c70d17e3d2ac1318bb8f).

## What was looked at before this file (disclosed)

- Layout of `data/rewards_yield_map/` (schemas of ext/*.parquet, build/md_*.parquet, params.json, candidates.json, gamma.json).
- The family list and question texts of the reward universe, by family, and, in the same printouts, the gamma
  `outcomePrices` of about five weather markets, one Fear and Greed market, the AAA gas market and a few economics markets
  (the printout of the first listing carried that column; it was not used for any label, and no label was drawn from it).
- Gamma rule texts of one weather market (KLGA), the CNN Fear and Greed market and the AAA gas market (`description`,
  `resolutionSource`), read for the label rules below.
- One request to the Internet Archive availability API (a snapshot of the AAA page exists at 2026-11-28 15:13:34 UTC); the
  snapshot page itself was refused by the egress proxy ("Blocked by egress policy", HTTP 403, final). Nothing else was tried.
- The Iowa Mesonet raw METAR text of 26-30 November for nine US stations was downloaded (UA research-probe/1.0, 3 s apart,
  robots.txt read). No bucket was compared with any outcome.

## Scope of "rewarded" and of the books

- Order-level books: the extracts of the rewards yield map on disk (`ext/*.ev.s*.parquet`, `*.bk.s*.parquet`, `ext/opening.parquet`,
  hours 2026-11-26T00 .. 2026-11-30T04, 101 hours) hold every price_change, book snapshot, last_trade_price and best_bid_ask row
  of the 1,399 candidate markets (rate >= 20 USD a day on some day 26-29 Nov). Full depth. No archive hour is downloaded for this test.
  Consequence: a market whose rate is below 20 USD a day is outside the sample (the protocol's "rewarded categories only" is read
  as the extract's rewarded-market list; markets with a rate under 20 are not examined and this is a limit of the sample).
- Rewarded market-day (M, D): D is a UTC date of `params.json` for market M (reward config in force, rate >= 20, as built by the rewards
  yield map under its choice 1) and M is still open on D (D <= date of the gamma `closedTime`, if gamma has it). The 200-USD
  minimum-quote test of that study is NOT applied (it is a test of an account, not of rewards). The same counts under that test
  (`out/universe_market_days.csv`) are reported next to the main ones.
- Pool of a market-day = the `rate` of params.json for (M, D) (USD a day).
- Market closes / leaves the list: the evaluation of M stops at the earlier of the end of the last rewarded UTC day and the
  gamma `closedTime`. Markets without gamma data (12 old NYC "polyv2" markets) stop at the end of their last params day.

## Labelling (before any settlement is looked at; outcomePrices is used only to score, afterwards)

Family (i), daily highest temperature, US stations of `studies/gaps/weather_observation_gap/` only (nyc KLGA, atlanta KATL, miami
KMIA, chicago KORD, dallas KDAL, austin KAUS, houston KHOU, los-angeles KLAX, san-francisco KSFO, seattle KSEA, denver KDEN;
station and timezone map of that study's common.py). Observation series: Iowa Mesonet ASOS raw METAR text, routine reports
(`report_type=3`), the study's own endpoint; files of 26-30 Nov fetched for this test, the October-November files of that study
(`data/gaps_weather_obs/iem/`) for the old NYC markets of 28 Oct-11 Nov.
- Value of a report: T-group tenths of a degree C, else the body temperature in whole C; F = C x 9/5 + 32 rounded half-up
  (`(18 t + 3250) // 100` with t in tenths); duplicate rows at the same observation time: the last row of the file.
- Public time of a report = observation time + 300 s (the study's convention).
- Local day: the observation time converted to the station's timezone falls on the market's observation date.
- Bucket from the market question: "X°F or below" (-inf, X], "between A-B°F" [A, B], "X°F or higher" [X, +inf).
- Decided time T and label of a bucket market, using only reports with public time <= T:
  1. DEAD: the first public time at which the running maximum of the local day exceeds the bucket's upper bound: label NO (the
     NO token is the winner).
  2. CERTAIN (only for "X or higher"): the first public time at which the running maximum is >= X: label YES.
  3. DAY END: if neither happened during the day, T = max(local midnight at the end of the observation date, public time of the
     last routine report of that local day); the bucket containing the running maximum gets YES, every other bucket NO.
  The earliest of 1-3 is the decided time. A passed endDate alone is never a label.
- Not labelled (counted by family and reason): non-US cities (other stations: not a series the lab used), lowest-temperature
  markets, the bucket "official highest temperature unavailable", a US market with no routine report on its day, events whose
  bucket text cannot be parsed.

Family (ii), economics numbers: the lab's calendars (`data/gaps_econ/markets.json`, last release 2026-11-25 13:30, and the
census sample) hold no condition id of the 1,399 candidates (overlap checked: 0). Zero markets are labelled; the economics
markets of the extract (ship transits, AAA gas, rial rate, EU diesel stocks, Fear and Greed, gas hit ladders) are counted as
unlabelled with the reason "no release second and number in the lab's calendars".

Family (iii), index or price "at time T": candidates in the extract are the CNN Fear and Greed bracket markets (rule: value
shown for 27 Nov at the time CNN first shows the next trading day, which is on 30 Nov, after the last rewarded day and after
the recorded hours; CNN's page has no dated archive), the AAA gas market of 28 Nov (rule: price displayed at 10:00 ET; the one
public archive copy at 15:13:34 UTC could not be read, 403 final) and "hit" ladders (path dependent, not a value at a time).
Labelled count 0 unless a public value with a time stamp can be read; if none, family (iii) is not labelled.

Family (iv): every other family is not labelled (counted by family: market-days and pool).

## Replay of the books

- Per labelled market, all rows of the extract (hours 26T00 .. 30T04) of its condition id, both tokens, mirrored to YES terms
  (NO bid = YES ask at 1 - p; side swapped), prices as integer thousandths (rint(price x 1000)).
- Start state: opening_state of 2026-11-26T00 (YES token's book, else the NO token's mirrored); a book snapshot row replaces
  both sides entirely (levels absent from a snapshot become 0); price_change row = new absolute size of that level.
- Order: venue timestamp, snapshots before changes at equal time, then row_ordinal (as in the rewards study). A row becomes
  visible at its receive time (timestamp + recv_lag_ms), made non-decreasing in that order by a running maximum.
- Takeable ask level of the labelled winner at an evaluation time t: the level (price q <= 0.985 in winner terms; YES asks if the
  winner is YES; for NO the YES bids b with 1 - b <= 0.985, i.e. b >= 0.015) is displayed at t and was displayed without a
  zero-size interruption over (t - 5 s, t]. Depth counted = the smallest size displayed at that level during [t - 5 s, t]
  (state at t - 5 s and every change inside the window).
- Taken level memory: when a level is taken at an evaluation time, it is flagged; the flag is cleared when the level's
  displayed size becomes 0 (a change row with size 0 or an absence in a snapshot) at any moment; only then it counts again.
  Size that grows on a flagged level is not counted. All depth at the evaluation time is taken at once (no price impact
  between levels, no sizing cap; the protocol sets none).
- Evaluation times: T + 5 s, then every 60 s (T + 5 s + 60 s k); the sports delay does not apply (weather). Only evaluation
  times inside rewarded market-days (see above) count; the grid is anchored at T even where T is days before 26 Nov.
- Liveness condition (COMMON.md): an evaluation time is "live" when (a) the replayed book is known (an opening state or a snapshot
  has been seen), (b) the best bid and best ask (YES terms) of the replayed book equal the best_bid / best_ask carried by the
  latest price_change or best_bid_ask row received at or before t whenever that row is newer than the latest book snapshot
  (the rewards study's quality gate), and (c) at least one row of any type for the market has been received in the
  preceding 30 minutes OR (the book carries a snapshot received in the preceding 30 minutes). Numbers are reported with
  every evaluation time and with live evaluation times only. The headline verdict uses ALL evaluation times (the protocol
  names no liveness filter); the live-only numbers are reported next to it and a kill condition that flips between the two
  is stated.
- Band: a level is "in band" when winner-token ask minus winner-token midpoint (best bid and best ask of the winner token's
  book, mirrored) is smaller than v / 100 (v = max spread of params.json for the day, in cents); no midpoint (one side empty) =
  out of band.
- Value: fee per share = rate x q x (1 - q), weather rate 0.01 (pmlab/fees.py CURRENT["weather"]; the extract has no gamma fee
  schedule); label agrees with the settlement: size x (1 - q) - fee, else - size x q - fee. Gross taken size in USD (for D2) =
  size x q. Sizes in shares as displayed.
- Settlement (scoring only): gamma `closed` and `outcomePrices` exactly ["1","0"] or ["0","1"] (first token = YES). The twelve old NYC
  markets have no gamma record in the extract: one lookup by condition id is tried; if still absent they are listed, they count
  for D3 and for the counts, and they are left out of D1 and D2 (cannot be scored). D1 and D2 are computed on scored
  market-days only; D1 is also shown with the unscored markets' value at the label (hindsight-free reading) as information.

## Deciding numbers

- D1 = sum of net taken value (USD) over all evaluation times of scored labelled market-days with D in 26-29 Nov, divided by 4.
- D2 = share of the gross taken size (USD) that sits in market-days whose label disagrees with the settlement (scored ones).
- D3 = number of labelled rewarded market-days (D in 26-29 Nov) with at least one takeable level (an evaluation time with
  depth > 0 that was taken) x 30 / 4. Counted with and without the scoring.
- Chronological halves: 26-27 Nov and 28-29 Nov by the UTC date of the market-day. Top 1 / 3 / 10 clusters: cluster = the market's
  event (gamma event id; the reward snapshot's event id where gamma has none), share of gross taken size and of net value.
- Verdict precedence (written here because the two frozen texts do not rank the cases): a fired kill condition on the labelled
  sample gives KILL (COMMON.md: "KILL: a kill condition of the protocol fired", which is unconditional, while CANDIDATE
  requires the sample conditions); if no kill fires and fewer than two of the families (i)-(iii) were labelled, or
  order-level books are missing for more than half of the labelled market-days, the verdict is INCONCLUSIVE; else CANDIDATE.
  If a KILL rests on one family only this is stated at the top of results.md together with what the verdict would be if
  the sample condition were read as ranking first (INCONCLUSIVE). This is a deviation-class interpretation and is reported
  under deviations.

## Code

`studies/gaps/round1/r05_decided_rewarded/`: `s1_labels.py` (labels and market-day table), `s2_replay.py` (book replay, takeable
levels), `s3_tables.py` (deciding numbers and tables). Intermediate files: `data/r05_decided_rewarded/`.

## Process notes (added after the deciding numbers, no rule changed)

- 23:10 UTC labels and market-day table built (`s1_labels.py`); 23:14 first replay run; the deciding numbers were read from that run.
- 23:17-23:22 UTC: `s2_replay.py` got two additions that do not touch the deciding computation: columns `inst_levels`,
  `inst_shares`, `t_rel_s` in evals.csv, and an environment switch R05_DIAG=1 for a diagnostic pass (30 s grid from 30 minutes before to 10 minutes after
  the decided time, US markets only; pre-decision rows are hindsight, named so). The main run was repeated: same evaluation
  times, same 12 takes (files compared). `s4_diag_tables.py` writes the diagnostic tables.
- The twelve old "polyv2" NYC markets (no gamma record): gamma lookup by condition id (closed true and false) returned nothing, so
  they are unscored as written. Their rule text could not be read; the label assumes the lab's KLGA rule (flagged as an assumption).
- Liveness condition (c) was implemented as "any row of any type or snapshot received within the preceding 30 minutes".
- Lowest-temperature markets were caught by the first test of the label script (family text not matched) and are counted with
  "family not labelled" in `out/families_counted.csv` (7 markets), not under the "lowest-temperature market" reason.
