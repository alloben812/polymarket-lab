# R4-02 audit (independent auditor, 2026-12-01, 05:49-05:53 UTC by `date -u`)

## Verdict: HOLDS (the frozen rule gives SHORT), with a fragile second SHORT condition

The reported verdict SHORT follows from the protocol and the data. Every deciding number reproduces to the cent with
my own code. Applying the rule in its order: INCONCLUSIVE does not fire (coverage 68.4% >= 50%), no KILL condition fires,
both SHORT conditions hold (per-collateral-hour ratio 5.106 >= 2; NET_S / NET_6 0.8229 >= 0.80). Verdict: **SHORT**.
SHORT allows no money. The second condition is met by 0.023, and every perturbation that has been examined pushes it
under 0.80 (see Findings 1-3). Read the label as "the rule says SHORT on this sample", not as evidence that the short
stay keeps 80% of the six-hour net.

## Frozen files

The working folder is a git checkout for the auditor (HEAD 6796ace). `git diff 936b901 --` on protocol.md,
round2/COMMON.md and round1/COMMON.md is empty. The sha256 of each working file matches the sha256 of its blob at
936b901: 0aee7e9f... (protocol), 127c04a6... (round2), 1751e693... (round1). The executor could not run git, but its
sha256 values match too. NOTES_IMPL.frozen.md is NOTES_IMPL.md minus the addenda section, as declared.

## What I recomputed (scripts in `audit/`, no executor function imported)

My route differs from the executor's. The executor re-ran a copy of R4-01's state machine over each stay window. I took
R4-01's whole-record per-minute machine output (`data/round4_r01_new_market_hours/rows_P.parquet`, `rows_O.parquet`:
`inc`, `cap`, `comp0`, `valid_q`, `valid_s`) and R4-01's marked fills (`fills_marked_P/O.csv`; R4-01's audit HOLDS).
On top of them I wrote my own entry, exit, window, aggregation, bootstrap and verdict code. At d = 0 the machine starts
with empty inventory at the first valid minute either way, so cutting the whole-record run at the window is exact.

| number | executor | auditor | match |
|---|---|---|---|
| coverage 0-2 h | 7,474 / 10,920 = 68.4% | 7,474 / 10,920 = 68.4% | yes |
| NET_S (d=0, P, c) | +372.99 (reward 396.59, 13 fills, -23.60, 1,489.0 ch) | +372.99 (396.59, 13, -23.60, 1,489.0) | yes |
| NET_6 | +453.25 (567.17, 67 fills, -113.92, 9,238.2 ch) | +453.25 (567.17, 67, -113.92, 9,238.2) | yes |
| per ch S / 6, ratio | 0.25050 / 0.04906, 5.106 | 0.25050 / 0.04906, 5.106 | yes |
| NET_S / NET_6 | 0.8229 | 0.8229 | yes |
| bootstrap p5 / p95 (seed 20261201) | +219.17 / +563.51 | +219.17 / +563.51 | yes |
| largest event share; top 1/3/10 | 18.3% (1461523); 18.3/46.3/80.9 | 18.3% (1461523); 18.3/46.3/80.9 | yes |
| KEEP_5 | 355.89 / 372.99 = 0.954 | 356.35 / 372.99 = 0.955 (approximation, see below) | yes within 0.5 USD |
| model O NET_S / NET_6 | +372.99 / +432.08 | +372.99 / +432.08 | yes |
| stay end reasons | 41 competitor, 23 age, 27 empty | 41 competitor, 50 age-or-empty | yes |
| paired bootstrap share ratio >= 0.80 | 61.8% | 61.75% (p5/p50/p95 0.679/0.824/0.965) | yes |
| from age 30 min: NET_S / NET_6 | +149.18 / +226.03 | +149.18 / +226.03 | yes |
| reward of the stay in age 0-30 min | 226.82 | 226.82 | yes |
| stay fills with missing exit bid at (c) | 0 of 13 | 0 of 13 | yes |

KEEP_5: I did not restart a state machine at f+5. I cut R4-01's whole-record run at f+5, so the inventory from minutes
f to f+4 carries over. That is why my value is 0.46 USD off the executor's fresh restart. Against the 0.40 threshold the
difference does not matter. The bootstrap with round 1's default seed 7, where the protocol's seed decides, gives p5 +207.56, still positive.

Entry minutes and competitor-exit minutes agree with `out/stays_d0_P.csv` in all 91 markets (0 mismatches). The numbers
in results.md agree with `out/numbers.json` and with my values.

## Findings

1. **Thin margin on SHORT 2 (size: 0.023 above the 0.80 threshold).** In the paired event bootstrap, NET_S >= 0.80 NET_6
   in only 62% of resamples. The protocol's sensitivities (theta 1: 0.754; age 60: 0.667) fall under 0.80, but they decide nothing.
   This is not an error. It limits what the label says.
2. **SHORT 2 depends on the pool being live from the first valid minute (size: from age 30 min on, the ratio is 0.66).**
   57% of the stay's reward (226.82 of 396.59) falls in market age 0-30 min. The protocol names this as a reason for distrust,
   and the record cannot show when the pool went live. The executor disclosed it, and I reproduced it.
3. **SHORT 2 rests on the 26 Nov burst (size: without the 6 burst events the ratio is 0.710).** The burst's 20 markets give
   +227.38 of NET_S +372.99 (61%). The largest single event share is 18.3%, so KILL 3 is not near. Still, by creation
   day the ratio is 0.933 for 26 Nov and 0.673 for 27 Nov. Disclosed and reproduced.
4. **Liveness rule of round1/COMMON.md not stated or split (procedural; size unknown).** NOTES_IMPL.md writes no
   liveness condition and reports no deciding numbers with and without one. It relies only on the inherited `valid_q`
   gate (rebuilt best = feed best), which R4-01 used as its liveness gate. My descriptive proxy: 48 of the 64 non-empty
   stays have no tape print at all in their window. Those 48 carry NET_S +337.10 and NET_6 +399.48; without them the
   ratio is 0.668. A new market with no trades is not proof of a frozen recording, and the minutes passed `valid_q`, so
   this decides nothing. It does show that the short stay earns its reward almost only in minutes nobody trades in. There, model P fills cannot happen by construction.
5. **Look-ahead: none found.** The exit at t uses `comp0` of t-1 (its sample is at t-1 + 30 s). Setting `comp0` of minute
   x and later to 0 moves no exit (0 of 41 changed). A fill in the exit minute counts, as written. Mark (c) at +120 min is
   the protocol's own valuation, not a decision input.
6. **Post-freeze addenda (no effect on the verdict).** The alternative reading of Table 4 (3 markets in 1 event) and
   `r3_checks.py` were added after the deciding numbers were seen. They are labelled as such, and none of them enters the verdict.
7. **Requests: none.** The scripts contain no network code, and no host was contacted by the executor or the auditor.
   Nothing under `pilot/` or R4-01's folder was touched by this audit.

## What is safe to say

- Under the frozen rule, on R4-01's 91 young markets (50 events, created 26-27 Nov), the verdict is SHORT. The numbers are exact and reproducible.
- The short stay earns about 5 times more per collateral-hour than the six-hour stay. That holds in every sensitivity
  (4.5-6.1) and without the burst (3.15). Most of the gain comes from avoiding fill losses after minute 120.
- The entry delay is cheap up to 5 minutes (KEEP_5 about 0.95).

## What is not safe to say

- That the short stay keeps at least 80% of the six-hour dollar net. That claim fails without the burst, without the first
  30 minutes, at theta 1 or age 60, and in 38% of the event resamples.
- Anything about money, about days other than 26-27 Nov, or about pools whose live time is unknown.
  The dollar net of the short stay is 18% under the six-hour stay unless the freed collateral is redeployed. Redeployment is not modelled.
