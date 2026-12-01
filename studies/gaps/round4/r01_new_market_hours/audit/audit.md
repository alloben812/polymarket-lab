# R4-01 independent audit

Auditor: a fresh-context session that did not write the study. Start 2026-12-01 05:16:44 UTC, writing from 05:21 UTC (both
from `date -u`). Own code: `audit/a1_recompute.py` (full recomputation from the yield map's minute tables, mid grids, gamma and
candidates; nothing imported from the executor), `audit/a2_compare.py` (fill-by-fill comparison with the executor's outputs),
`audit/a3_sens.py`, `audit/a4_misc.py`. Outputs: `audit/a1_numbers.json`, `a2_compare.json`, `a3_sens.json`, `a4_misc.json`,
`audit/fills_P.csv`, `audit/fills_O.csv`, `audit/event_net_*.csv`. No network request was made.

## Verdict: HOLDS (protocol verdict CANDIDATE)

The executor's verdict CANDIDATE follows from the frozen rule and the data. I recomputed every input of the decision rule myself.
No INCONCLUSIVE condition fires and no KILL condition fires. NET6 per collateral-hour is about 180 times OLD. The threshold is 3.
Each finding below changes a deciding number by a few percent at most, and none comes near a threshold.

| step | condition | executor | auditor (own code) | fires |
|---|---|---|---|---|
| INCONCLUSIVE 1 | N1 < 30 | 91 (50 events) | 91 (50 events; 47 created 26 Nov, 44 on 27 Nov) | no |
| INCONCLUSIVE 2 | coverage of age 0-6 h < 50% | 22,834 / 32,760 = 69.7% | 22,834 / 32,760 = 69.7% | no |
| INCONCLUSIVE 3 | createdAt missing > 20% of universe | 8 / 1,383 = 0.58% | 8 / 1,383 = 0.58% | no |
| KILL 1 | NET6 <= 0 | +520.82 | +523.65 (mark (b) approximated by the plain mid, see 3) | no |
| KILL 2 | bootstrap p5 <= 0 | +336.84 | +341.41 on own event nets; +336.84 exactly on the executor's event nets | no |
| KILL 3 | one event > 50% of positive net | 14.0% | 13.9% | no |
| CANDIDATE | NET6/ch >= 3 x OLD | 0.05638 vs 0.000310 (181.8x) | 0.05668 vs 0.000303 (186.8x) | yes |

## What I recomputed and what matched

1. **Frozen files.** `protocol.md`, `round2/COMMON.md` and `round1/COMMON.md` match commit 12303e3 byte for byte. Their sha256
   values (a3f1638a…, 127c04a6…, 1751e693…) are the same in the working tree and at 12303e3. No commit after 12303e3 touches them.
2. **Universe, createdAt, young set and coverage: exact match.** Age is minute minus gamma `createdAt`, taken from
   `data/rewards_yield_map/gamma.json`. The reward configuration's start date plays no part in it. The young set is createdAt in
   [26 Nov 00:00, 29 Nov 18:00) and R at the market's first `valid_q` minute >= 50. It gives the same 91 markets and the same
   50 events. No market has a valid minute before its createdAt. 23,400 young rows of age 0-6 h are in the tables and 22,834 of
   them are valid.
3. **Fills and reward: exact match.** I wrote my own state machine from the model description: the half-band quote, both sides,
   model P a strict through-trade, model O also a trade at the price, and only the opposite side quoted while inventory is
   unpaired. It gives 5,565 (P) and 8,674 (O) fills over the universe and 1,143 fills over the young markets at all ages. It also
   gives the same 67 fills in age 0-6 h, matched one to one by market, minute, side and half-minute, with identical prices and
   sizes. Nothing is dropped and nothing is added. R6 = 567.166, against 567.166. Collateral-hours = 9,238.2, against 9,238.2.
   Model O: R6 560.00, 96 fills. Fills use only prints strictly after the quote instant t_m (the slot index is
   ceil((ts - day0)/30 s) - 1) and strictly through the quote price under P.
4. **Mark (b).** I did not re-replay the books for the size-thresholded adjusted midpoint. Instead I valued all 67 fills, not a
   sample, at the plain midpoint grid of the yield map at minute + 1 + 1440, with a 10-minute lookback and capped at the record
   end. F6 = -43.52, against the executor's -46.35. Three fills differ by more than 0.5 USD, at most 4.25 USD (market 782, a wide
   book). No young fill needed the shorter horizon (0 of 67). Over the universe, 1,155 fills by my count and 1,158 by the
   executor's fall back to the last recorded midpoint. The mark cannot matter for the verdict: NET6 is still +381.71 at the
   worst reported mark, (a).
5. **OLD.** I used the same definitions over age >= 3 d. Reward is 4,758.88 (exact match), with 2,223 fills (exact match). The
   fill result is -2,305.70 at the plain mid, against the executor's -2,252.02. Collateral-hours are 8,083,876. OLD = 0.000303,
   against the executor's 0.000310.
6. **Bootstrap and concentration.** My code resamples the 50 events (14 of them have zero net because they have no table rows in
   age 0-6 h) with `default_rng(20261201)` and 2,000 draws. On the executor's event nets it reproduces p5 336.84 and p95 743.13
   exactly. With the round-1 seed 7, which the protocol overrides, p5 is 326.67. The top 1/3/10 events hold 13.9/37.2/75.2% of
   the positive event nets. NET6 by day of the minute is 26 Nov +282.31 and 27 Nov +241.34. The larger day holds 54%.
7. **results.md against the tables.** The deciding numbers, Table 1 (P, universe and young set), the halves and the
   untrustworthiness checks in `results.md` match `out/numbers.json`, `out/T1_by_age_bucket.csv` and my recomputation within
   rounding.
8. **Table 4 look-ahead (code read).** At each full hour, the ranking uses only the standalone reward and collateral from
   [h-60, h). Candidacy uses age at h from createdAt. The reserve uses the first minute of the hour. Fills are simulated only
   inside the held hour. I found no look-ahead other than the selection survivorship described in finding C.
9. **Requests.** None of the executor's scripts contains HTTP or request code. The results say no host was contacted. This is
   consistent with round2/COMMON.md.

## Findings (with size)

A. **Collateral definition, small and not decisive.** The protocol defines collateral as price x minimum size, both sides. The
   executor uses the yield map's `cap`: live legs plus the cost of unpaired inventory, over quoted minutes only. Counting every
   minute where a two-sided half quote can be placed, under the strict protocol definition, gives 9,961 collateral-hours
   instead of 9,238 (+7.8%). NET6/ch is then about 0.052, still more than 160 times OLD.

B. **Reward clock, the main substantive limit, disclosed.** The reward configuration carries a date, not a time. For 66 of the
   young markets the pool is assumed live from 00:00 of the creation day, and so from the moment of creation. Age 0-2 h holds
   79.5% of R6 (my own figure: 79.47%), and the first 30 minutes hold 40.6% (the executor's figure, not recomputed). If the
   pools actually opened later, R6 shrinks a lot. The executor's descriptive NET6 from age 60 min on is +180.28 (0.0230/ch,
   still more than 3x OLD). It is not a variant and decides nothing.

C. **Survivorship in the young set, disclosed.** The rates come from snapshots taken on 27 Nov 15:40 and 30 Nov 20:49 UTC. A
   market whose pool was removed, or that closed before 30 Nov 20:49, cannot be in the set. The frozen protocol defines the set
   this way, so the verdict is not affected, but the direction of the bias is upward.

D. **Concentration in time and in kind.** 20 of the 91 markets were created in two minutes of 26 Nov (00:47 and 02:27). They
   belong to 6 events and carry R6 253.8 (44.7%) and NET6 249.7 (48%). Without those 6 events NET6 is +273.9, still positive.
   There are only two creation days. The second chronological half (28-29 Nov) contains no young market, so no out-of-sample
   split exists. The event bootstrap treats the events of one creation burst as independent, so p5 overstates certainty.

E. **Liveness reporting, minor gap.** round1/COMMON.md asks for the deciding numbers with and without the liveness condition.
   The executor's liveness condition is the yield map's `valid_q` gate, the rule the protocol points to, and it is always
   applied. A "without" number is not given, and quoting on minutes the gate marks invalid is not meaningful. In its place the
   executor reports a prints-based sensitivity. 15 of the 65 young markets with rows in age 0-6 h have no print there (my count
   agrees). NET6 over the other 50 is +384.62 (the executor's per-market table, summed by my code).

F. **Marks (a) and (c), wide books and the opening file were not recomputed.** These are reported only. The executor's
   deviation 3 (the `ext/opening.parquet` rewrite) exposes about 289-317 day-26 (c) marks of older markets and none of (b). The
   executor counts 2 young fills marked at a book wider than two bands, worth +0.81 together. I did not recompute that count.
   None of these feeds the decision.

## What is safe to say and what is not

Safe to say:
- Under the frozen rule, R4-01 is CANDIDATE. The decision numbers are reproducible from the yield map's inputs with
  independent code, and the fills and reward match exactly.
- On the recorded 26-27 Nov creations, the minimal half-band quote's formula reward in the first six hours exceeds its fill
  losses at every reported mark: NET6 is +381.7 at (a), +520.8 at (b) and +453.2 at (c).
- Per collateral-hour, that result is two orders of magnitude above the same quote in markets older than 3 days.

Not safe to say:
- That the reward would actually be paid from the minute of creation. Configuration times are unknown, and 40% of R6 sits in
  the first 30 minutes.
- That the result generalises beyond two creation days, half of whose value comes from one burst of 20 markets in 6 events.
- That a visible quote would get the same fills or the same share. Bound C assumes no unseen competitors, and arriving makers
  are not modelled.
- Anything about money. The protocol says a CANDIDATE permits nothing with money; the next step is the live measurement of
  plan item 6.4 under its own protocol.
