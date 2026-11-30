# RND1-03 implementation notes

Written by the executing agent on 2026-11-30 (start 23:02:19 UTC by `date -u`), before any deciding number of this test was
computed. COMMON.md and protocol.md are frozen and not edited (sha256 in results.md). Before this file was written I read the
protocol, COMMON.md, `studies/gaps/rewards_yield_map/{NOTES_IMPL.md,s4_build.py,s1_universe.py,s5_sim.py}`, listed the
data folders, and ran one reproduction of the audit figure from `out/universe_market_days.csv` (see 1). I also counted, in the
reward snapshots, how many configs are in force per market-day (always exactly one; 4,943 of 4,943 candidate market-days) and
how the start dates are distributed. No age class, share, persistence, KM or day-type number had been computed.

## Where the code and data live
- Scripts in this folder: `r1_prep.py` (reproduction gate, config starts, build of the market-minute frame), `r2_build30.py`
  (copy of s4_build.py for 30 November, see 12), `r3_tables.py` (T1-T5, decision, checks). Large intermediate files:
  `data/r03_empty_band_age/` (git-ignored). Small tables: `out/*.csv`.

## Choices

1. **Column "others' score".** The main run's market-day statistic is, in `s5_sim.py` (the `compS` block that makes
   `comp_med` of `out/universe_market_days.csv`), the column `comp0` of the minute tables: the competitors' score at the
   t_m + 30 s sample with our quote at the best bid / ask (placement k = 0), taken over rows with `valid_s` true and `comp0`
   not NaN. The protocol text names it as "the column the main run used for comp = 0" and adds in parentheses "under the
   half-band placement it chose". The two readings differ (the minute tables also have `comph`). I use `comp0`, because it
   is the column the main run actually used and it is the one that reproduces the audit figure (gate 2). `comph` is run as a
   sensitivity only (not deciding) and its gate value is reported. **Reported as a deviation from the parenthetical.**
2. **Reproduction gate.** Reporting period 28-29 November, universe market-days of `universe_market_days.csv`, sum of
   `net__halfP` (chosen placement halfP, fill model P) over market-days with `comp_med == 0`, against the sum over all. Must be
   1,271 of 1,979 USD (rounded). Done before anything else (result in results.md).
3. **Valid minute** = a row of the minute table (in-universe market-day) with `valid_s` true and `comp0` not NaN (exactly the
   rows the main run's statistic used; `comp0` is NaN when the replay has no two-sided book with minimum size or the quality gate
   fails). **Empty** = `comp0 == 0`; **near-empty** = `0 < comp0 < 10`; **contested** = `comp0 >= 10`. Sensitivity (not
   deciding): "placeable" = `valid_q` and `in_both0` additionally.
4. **Class of a market-day** = by the median of `comp0` over its valid minutes (the main run's statistic, which I recompute from
   the tables and compare with `comp_med` of the csv for every market-day): median == 0 empty; 0 < median < 10 near-empty;
   median >= 10 contested. A market-day with no valid minute has no class and is left out of T3.
5. **Configuration in force and its start.** Exactly the main run's snapshot choice (`params.json` field `src`: new snapshot
   `reward_markets_2026-11-30T204919Z.json` if any of its configs is in force on the day, else the 27 November snapshot
   `data/r3/reward_markets_all.json`); a config is in force on D when `start_date[:10] <= D <= end_date[:10]`. One config is
   always in force (checked), so its `start_date` is the start. `start_date` carries a date only, so the start is taken as
   00:00 UTC of that date; ages are therefore age since 00:00 of the start date and a config that really started later in the
   day has a true age younger than measured. Age of a minute = minute - start (always >= 0 because start date <= day).
   Age classes: [0, 6 h), [6 h, 24 h), [24 h, 72 h), [72 h, inf); boundaries belong to the upper class.
6. **Second clock** = minute - gamma `createdAt` (`data/rewards_yield_map/gamma.json`); the 12 candidate markets gamma did not
   return are left out of the second clock only (counted).
7. **T1** shares = empty (or near-empty) valid minutes / valid minutes in the class, weighted by minutes and by the rate R of the
   market-day (sum R x indicator / sum R). By day 26, 27, 28, 29 and pooled 26-29; 30 November (partial, see 12) appears as an
   extra row and is never in a pooled deciding number.
8. **T2 configurations.** A configuration = (market, start_date) with start_date in 26-29 November and with the market in the
   universe on its start date (at least one valid minute that day). Its observation window = the consecutive-or-not market-days
   (26-29) on which the chosen config has this start_date. Time origin = 00:00 UTC of the start date. Event = first valid minute
   in the window with `comp0 >= theta` (theta = 10 and 100) at or after the origin; time = minute - origin (so the time includes
   the hours before the first valid minute; an upper bound of the real time because the start date has no clock time).
   Censoring: at the last valid minute of the window (inside the record, which ends 2026-11-29 23:59). Kaplan-Meier with minute
   ties; median = first time with S <= 0.5, else "not reached". Condition (1) is evaluated at theta = 10 with all such configs
   and needs >= 30 of them. Sensitivity (reported, not deciding): configs whose market is absent from the 27 November snapshot or
   whose old config started the same day ("first-ever", i.e. not a re-configuration of an existing reward), and starts 27-29 only.
9. **Decision A numbers** (all on days 26-29, clock 1 = start_date): (2) minute-weighted empty share at age < 24 h
   (classes 0-6 h and 6-24 h together) against age >= 24 h; KILL if young < 2 x old. The rate-weighted version and the per-day
   versions are reported next to it; if they disagree with the minute-weighted one this is named, but the minute-weighted pooled
   number decides. (3) share of empty valid minutes in market-days with zero prints that day (sum of `nprint` of the market-day
   equals 0), minute-weighted, pooled; KILL if >= 90%. Cross-check of "print day" against the `prints_*` files.
10. **T3.** Market-days of days 26-29 with a class (4). For every pair (d, d+k), k = 1, 2, 3: base = market-days empty on d AND
    with a class on d+k (in the universe with a valid minute); share = fraction of the base that is empty on d+k. Each k has its
    own base. The label C uses k = 1 pooled over d = 26, 27, 28 (60% / 30% thresholds), unweighted and weighted by R of day d;
    "lasting" at >= 60%, "transient" < 30%, "mixed" between. Transition matrix d -> d+1 pooled and by pair, 3x3, row shares,
    unweighted and R-weighted.
11. **T4.** Empty valid minutes split by market-day print status (sum of `nprint` > 0). Shares of minutes, of R (sum of R of
    the empty minutes), and of the main run's account net: account = `out/account_reward_report_{P,O}.csv` (`reward`, after the
    1-dollar rule) + `pnl` of `out/account_fills_report_{P,O}.csv` per (market, day), reporting period 28-29 only (the account
    runs only there for the verdict; the choice period account is shown for reference). The account net of a market-day has no
    per-minute split, so the net is split by the class and print status of the market-day: (empty class vs other) x (print vs
    no print), plus the all-market-day split by print status.
12. **30 November minute table.** `s4_build.py` unchanged cannot write a minute table for 30 November: it builds
    `p = params[cid][date] if in_day else None` with `in_day = date <= "2026-11-29"` and `params.json` has no entry for 30
    November, so it only wrote `mid_`/`prints_`/`qc_`/an empty `md_` for that day. Extracted hours on disk for 30 November:
    00, 01, 02, 03, 04 (5 hours; `ext/2026-11-30T0[0-4].done.json`; `build/qc_2026-11-30.s*.json` say `hours: 5`). No download.
    I make `r2_build30.py` = a copy of `s4_build.py` with exactly these edits: (a) parameters of 30 November added to params by
    the same rule as `s1_universe.py` (new snapshot config in force on 2026-11-30, else the old one; market-level min size and
    band from the chosen snapshot; rate >= 20 kept in the build as s4_build does), (b) `in_day = True`, (c) input state from
    `build/state/2026-11-29.s*.pkl` and outputs to `data/r03_empty_band_age/build30/` (the main run's files are not touched).
    The computation is otherwise unchanged. Minutes at or after 05:00 (index >= 300) of that table are carried-forward book
    without data and are dropped. **This is a deviation from "s4_build.py unchanged"** and is reported. The 30 November
    universe is limited to the 1,399 candidate markets (rate >= 20 on some day 26-29); markets whose reward starts on 30
    November are not in the extracted hours. This does not matter for the like universe (must be in the universe on 26-29).
13. **Like universe.** Markets with a market-day in the universe on each of 26, 27, 28, 29 with >= 600 valid minutes each
    and, on 30 November, in the universe with >= 60% valid among minutes 0-299 (the hours 00:00-04:59 that exist). T5 reports
    per day (26-30): number of market-minutes (rows) of the like universe, valid minutes, empty share, pool share. Because 30
    November has only the hours 00-04, the decision B comparison uses the same hours of day (minutes 0-299 UTC) on every day, and
    the full-day numbers of 26-29 are shown next to it for reference. Pool share = mean of `sh_bothh` (chosen placement halfP,
    liveness bound C, the share the main run reported as `share_med`) over minutes with `valid_s` and `in_bothh`; minute-weighted,
    rate-weighted also shown. "27-29 average" = the mean of the three daily values. B: with fewer than 6 hours of 30 November
    data the protocol says OPEN; I follow that (5 hours), and also report what the numbers alone would say.
14. **Liveness (COMMON.md).** A valid minute is "live" when the pair (best bid, best ask) of the replayed book changed, or a print
    occurred, at least once in the 120 minutes up to and including that minute (trailing only, no look-ahead), counted along each
    market's rows over days 26-29 in time order (the first 120 minutes of a market's first row are taken as live; days without
    rows break nothing: the window is in minutes of the table). Every deciding number is reported with all valid minutes
    ("without liveness") and with live valid minutes only. For T2 events and T3 classes the subset is used inside the same
    definitions. The primary verdict is the one without the liveness filter (the protocol does not mention it); if the two differ
    in the verdict the difference is named.
15. **Concentration and halves.** Deciding numbers are also given for the halves 26-27 and 28-29 (T2 uses configs starting
    26-27 and 28-29 respectively; B has no halves). Top 1, 3, 10 clusters = gamma events (`event` of the csv, snapshot event id when
    gamma has none) by their share of the empty minutes and of the young empty minutes. The protocol asks for no bootstrap.
16. **Hours or markets not processed:** listed from `qc_*.json` (hours present per day) in results.md; markets with all-NaN
    `comp0` on a day have no class.
17. **Memory:** minute tables read by columns and by file, one day at a time; one process; no new file above 1 GB.
18. **Stop rule:** 100 minutes from 23:02 UTC; at 00:32 UTC computing stops and the write-up starts.

## Process notes
- 23:09-23:11 UTC: `r3_tables.py` first run stopped at T5 on a code error (`A.mod` is a pandas method; fixed to `A["mod"]`), rerun.
- 23:11 UTC, after the first full run had printed the deciding numbers: the sensitivity `placeable_h` (valid minute = `valid_s`, `comph` not NaN and
  `in_bothh`, i.e. the minute in which the chosen half-band quote could be placed, with `comph`) was added next to `placeable` (k = 0, written in 3
  before computing). Reason: `placeable` (k = 0) turned out to cut the empty minutes by 92%, and the protocol's "could place a quote" can also be read for
  the chosen placement. It is a sensitivity, it does not decide; the base definition of 3 is unchanged. `r3_tables.py` was run again with it (no other change).
- The liveness filter of 14 removes almost nothing (1,340 of 1.69 M valid minutes on 29 November, 0 on 26-28): the replayed best bid/ask or a print
  changes within every 120 minutes in nearly every market-minute; it is reported but is not informative.
- `r0_params30.py` (30 November parameters, first run as an inline command, saved as a script afterwards and re-run with identical output; hard-coded home paths in the scripts were replaced by a path computed from the script location, outputs re-run and identical).
- `r4_checks.py` (diagnostics, not deciding) was written after the numbers above; its post-hoc conditional KM (configs not contested at the first valid minute) is
  labelled post hoc in results.md.
