# R4-02 implementation notes

Written by the executing agent on 2026-12-01 (start 05:41:03 UTC by `date -u`), before any number of this test was computed (not even the
gate of step 1: this file is written first and copied to `NOTES_IMPL.frozen.md` at once). protocol.md (sha256 0aee7e9f...a833),
round2/COMMON.md (127c04a6...bbe8) and round1/COMMON.md are not edited. Before writing I read the three rule files, R4-01's NOTES_IMPL.md,
results.md, audit/audit.md, `r1_fills.py` and the first 330 lines of `r3_analyze.py`, and listed the files under
`data/round4_r01_new_market_hours/`. No request to any host is needed and none is made.

## Reuse of R4-01 (nothing in its folder is changed)
- Young set: `data/round4_r01_new_market_hours/young_ci.json` (91 markets, 50 events), gamma `createdAt` and event ids from `facts.json`
  of the same folder; minute tables `data/rewards_yield_map/build/min_<day>.s<j>.parquet` read for the young markets only; replayed
  books for marks (b) and (c): `data/round4_r01_new_market_hours/replay/*.parquet` (young markets are replayed on every day of
  the record). The state machine `step` is copied unchanged from R4-01's `r1_fills.py` (itself the yield map's `s5_sim.py`), models P and O.
  Marks (a), (b), (c): `mark_a`, `mark_bc`, `eff` copied unchanged from R4-01's `r3_analyze.py` (same fallbacks and counted flags).
- Gate (step 1): with the generic stay function below (d = 0, no competitor rule, age limit 360 minutes) my code must give R6 = 567.17,
  67 fills in age 0-6 h (model P) and NET6 at mark (c) = +453.25 (tolerance 0.01 on each USD number). If not, stop and report.

## Choices the protocol leaves open
1. Stay window of a market. First valid minute f = first row of the minute tables with `valid_q` true (the young set's definition in
   R4-01). Entry minute e = f + d (d in minutes of the grid; 0, 1, 2, 5, 15). From e on the quote is placed at every minute on which
   R4-01's rule allows it (`valid_q` and the half-band placement in band, the `cand` of `r1_fills.py`); a minute where no quote can be
   placed does not count as a standing minute and has cap 0. The state machine is started fresh at e (empty inventory) and run only over
   the rows of the stay, one machine per market. Nothing is quoted before e or after the exit; no re-entry.
2. Age of a minute = minute start (minutes since epoch) minus `createdAt` in minutes (fractional), as in R4-01. "Age 120 minutes"
   (age limit L, in minutes): the quote stands in minutes whose age is below L and is cancelled when the age reaches L. So the
   age rule leaves no standing minute with age of L or more. A market whose entry minute has age of L or more has an empty stay
   (zero minutes, zero reward, zero fills); it stays in the sample and counts as zero.
3. Others' score. The column `comp0` of the minute tables (the competitors' score at the t_m + 30 s sample of the minute, with our
   quote at the best bid), the same column R4-01 used for "others' score" in its Kaplan-Meier table. A minute is scored when the row exists,
   `valid_s` is true and `comp0` is not missing. `comph` (score with the half quote) is not used for the decision.
4. Competitor rule. For a minute t, the trigger is true when minute t-1 is scored and `comp0` of t-1 is at least theta (10;
   sensitivities 1 and 100). If t-1 is not scored (row missing, invalid sample or missing value) the trigger is false for t (strict
   reading of "the others' score of minute t-1 only": no carry-forward of older scores). The exit minute x = the first minute t >= e with the trigger true.
   The decision at the start of minute t uses minute t-1 only (the sample of t-1 is at t-1 + 30 s: past). The quote stands through minute x
   inclusive (the cancellation takes effect at the end of x, so a fill in x counts, as the protocol says), and the reward and cap of
   x count. So a stay lasts at least one minute where a quote can be placed at e. The earlier of the competitor exit and the age limit applies. The
   minute at which the age limit is reached has no quote (choice 2); the competitor-exit minute does (this asymmetry is the reading
   of "a fill in the exit minute counts" together with "age 120": the age limit is known in advance, the competitor is seen one minute late).
5. Fills and inventory. Fills are those of the state machine inside the stay, model P (deciding) and O. Result of a fill = size x
   (mark - price) for the side bought, at marks (a), (b), (c) exactly as R4-01 (every fill valued by itself, as in R4-01's F6; a bought pair is not merged at 1 USD),
   so "inventory left at the exit" is valued at the fill's own mark (c) and no fill is left unvalued. Mark (c) with a missing exit
   bid: valued at exit price 0 (loss of the price paid), counted and reported; fills at a book wider than two bands at (b) counted.
6. Formula reward and collateral. `inc` and `cap` of the state machine per minute as in R4-01 (bound C, no 1-USD rule); collateral-hours =
   sum of cap / 60 over standing minutes with cap > 0.
7. NET_S(d) = sum over the 91 young markets of reward in standing minutes + sum of fill results at mark (c) (P deciding). NET_6 = the
   six-hour stay (stay window [f, age 360), no competitor rule, d = 0) of the same markets by the same function at mark (c): it must equal R4-01's
   +453.25 (gate). NET per collateral-hour = NET / collateral-hours of the same stay.
8. Bootstrap: the 50 events of the young set resampled with replacement (events without any quoted minute count with zero net), 2,000
   resamples, `numpy.random.default_rng(20261201)`, `integers(0, 50, size=(2000, 50))`, statistic = sum of event nets of the resample, 5th percentile
   by `numpy.percentile` (linear). It is computed for NET_S at d = 0, model P, mark (c). Largest share = max positive event net over the sum of
   positive event nets (events with positive net only), same stay.
9. KEEP_5 = NET_S(d=5) / NET_S(d=0), model P, mark (c); not computed (and then reported as such) only if NET_S(d=0) is zero or negative, in which case KILL fires on NET_S.
10. Coverage (the INCONCLUSIVE condition): valid minutes (`valid_q` true) with age in [0, 120) minutes summed over the 91 young markets, divided by 120 x 91 = 10,920.
11. Verdict function exactly as the protocol table, in order: INCONCLUSIVE (coverage < 50%), then KILL (any of four conditions: NET_S <= 0; p5 <= 0;
    largest share > 50%; KEEP_5 < 0.40), then SHORT (NET_S/ch >= 2 x NET_6/ch and NET_S >= 0.80 x NET_6), else SIX. A KILL condition that cannot be
    computed would make the verdict INCONCLUSIVE; none is expected to be incomputable.
12. Table 1: for every d, models P and O: NET_S at (c), reward, fills, fill results (a), (b), (c), collateral-hours, NET at (a), (b), (c). Table 2: minutes
    stayed (standing minutes with cap > 0, and minutes from entry to exit) for d = 0, P: distribution (quantiles, histogram bins) and shares of the stays
    ended by the competitor rule, by the age rule, and the empty stays (markets with no stay); all per market, in `out/`.
13. Table 3 sensitivities (decide nothing): theta in {1, 100} with age limit 120; age limit in {60, 180} with theta 10; every d, model P, same columns.
14. Table 4 selection row: young markets with creation hour (UTC) in [22, 24) or [0, 10), whose event has at least 6 markets IN THE YOUNG SET,
    whose rate at the first valid minute is below 60 USD a day (the young set has >= 50, so 50 <= R < 60) and whose minimum size at the first valid
    minute is exactly 20. Same columns, every d, model P and O; the number of markets and events reported. The reading "event with at least 6 markets in
    the whole minute-table universe" is reported only as a count of markets next to it, no numbers attached.
15. Table 5: by creation day (UTC date of `createdAt`: 26 and 27 Nov), and without the creation burst of 26 Nov = all markets of the events that
    contain a young market created in the minutes 00:47 and 02:27 UTC of 26 Nov (R4-01 results.md names these two minutes; the number of events found is reported;
    the protocol says six). d = 0 and every d, P, mark (c).
16. Untrustworthy checks: (i) look-ahead: an independent re-implementation of the exit minute by a slow per-market scan, plus a perturbation test
    (set comp0 of t, t+1 to a huge value and check x does not change); (ii) pool live from the first valid minute: reward and net split by stay minute (first 30
    minutes, 30-60, 60+) and by whether the market's configuration start date equals its creation day (as R4-01 check 6); reward with the first 30 / 60 minutes removed
    (descriptive only); (iii) rates from later snapshots: reported as inherited from R4-01 (young set fixed by R4-01, snapshots of 27 Nov 15:40 and 30 Nov 20:49 UTC), not recomputed;
    (iv) two creation days: by-day table; (v) mark (c) on a thin book: count of fills of the stay whose exit bid is missing (valued at the price paid), fills at wide books at (b),
    and the net with those fills at (c) valued at 0 loss instead (descriptive).
17. Machine: one process, young-market rows only (a few hundred thousand), intermediates in `data/round4_r02_short_entry/`. Compute stops at 06:56 UTC (75 minutes
    after the start); hard end 07:11 UTC.

## Addenda written after the freeze (NOTES_IMPL.frozen.md is unchanged)
- 05:47 UTC, after the deciding numbers were printed: the selection row of Table 4 is EMPTY under the reading frozen in choice 14 (events with at least 6 markets counted in the young set:
  75 night-born young markets, 6 of them in such events, 0 with a rate under 60). The reading "event of at least 6 markets in the minute-table universe" gives 3 markets (one event); its
  table (`out/T4_selection_alt.csv`) was added after seeing this and is reported next to the empty one, labelled as an alternative reading. It decides nothing.
- `r3_checks.py` (cross-check of the d = 0 stays against R4-01's whole-record rewards and fills, a descriptive event bootstrap of NET_S / NET_6, the alternative selection) was written after the
  deciding numbers were known; it decides nothing.
- Nothing in the verdict logic, thresholds, windows or marks was changed after the freeze.
