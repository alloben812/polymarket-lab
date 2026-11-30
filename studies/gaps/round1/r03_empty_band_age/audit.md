# RND1-03 audit

Independent auditor, 2026-11-30, 23:17-23:23 UTC (`date -u`). Own code in `audit/` (`a1_recompute.py`, `a2_b_and_comph.py`, `a3_t2_created.py`;
outputs `audit/a1_numbers.json`, `a2_numbers.json`, `a3_numbers.json`). No function of the executor was imported. Peak memory of the largest run 2.07 GB, one process.

## Verdict: HOLDS

The reported verdict **KILL** follows from the protocol and the data. Kill condition (1) fires and is robust to every reading I tried. Conditions (2) and (3)
do not fire, with the numbers reported. B = OPEN is mechanical (5 hours of 30 November, under the 6-hour rule). C = mixed is reproduced.

## Frozen files

`COMMON.md` sha256 1751e693...1f38 and `protocol.md` sha256 5049a6f9...f55d equal the versions in commit 8edb6db (`git show 8edb6db:<file> | sha256sum`);
`git diff 8edb6db` on both files is empty, and neither file appears in `git status`.

## What I recomputed, and what matched

Full recomputation (not a sample), from the main run's minute tables `data/rewards_yield_map/build/min_<day>.s<k>.parquet`, `params.json`, the two reward snapshots,
`gamma.json` and `out/universe_market_days.csv`. Config starts were rebuilt from `params.json` (the executor read them from its own `params30.json`); the results are identical.

| Number | Executor | Audit | Match |
|---|---|---|---|
| Gate: comp_med = 0 market-days 28-29 Nov, net halfP | 185 md, 1,271.33 of 1,978.59 USD (2,539 md) | 185, 1,271.33 of 1,978.59 (2,539) | yes |
| Minute-table market-days against the csv | 4,637 | 4,637, symmetric difference 0 | yes |
| Configs in force per market-day | exactly one | exactly one for all (0 exceptions) | yes |
| Valid minutes 26/27/28/29 | 1,081,976 / 1,838,447 / 1,820,414 / 1,687,805 | same | yes |
| (1) T2 theta 10: configs, events, median, S(1 h), contested at first valid minute | 1,220, 1,214, 0.0 h, 0.287, 66.2% | 1,220, 1,214, 0.0 h, 0.2869, 66.23% | yes |
| T2 theta 100 | 1,192 events, 0.0 h, 0.359 | 1,192, 0.0 h, 0.3590 | yes |
| (2) young / old empty share, ratio | 235,234/1,641,980 = 14.33%; 321,145/4,786,662 = 6.71%; 2.135 | identical; 2.1353 | yes |
| (2) rate-weighted ratio | 2.78 | 2.782 | yes |
| (2) by day 26/27/28/29 | 0.49 / 11.27 / 2.27 / 1.67 | 0.494 / 11.27 / 2.271 / 1.674 | yes |
| (3) no-print share of empty minutes | 22.76% of 556,379 (rate 23.10%) | 126,646 of 556,379 = 22.76% (23.10%) | yes |
| Market-day classes E / N / C | 364 / 210 / 4,063 | 364 / 210 / 4,063 | yes |
| C: k = 1 | 116 of 268 = 43.3%, rate 36.8% | 116 of 268, 43.28%, 36.77% | yes |
| k = 2, k = 3 | 25.9% (162), 15.4% (26) | 42/162 = 25.9%, 4/26 = 15.4% | yes |
| B hours of 30 Nov | 00-04, 5 hours | qc files `hours: 5` (3 shards); `ext/` done files 00-04 only | yes |
| B like universe | 325 (26-30), 730 (26-29) | 325, 730 | yes |
| B empty share 30 Nov vs 27-29 avg | 0.966% vs 2.208%, -56.2% | 0.966% vs 2.208%, -56.2% | yes |
| B pool share | 1.761% vs 3.502%, -49.7% | 1.761% vs 3.502%, -49.7% | yes |

The numbers in `results.md` that I checked against `out/T1_age_shares_base.csv`, `T3_persistence_base.csv` and `T4_print_base.csv` agree with those tables.

Not recomputed: the 30 November minute table itself (I used the executor's `build30` output; `diff s4_build.py r2_build30.py` shows only the edits listed in the deviations plus the
path change), the liveness, `comph`, `placeable` and `placeable_h` sensitivities, and the T4 account-net split. None of these decides the verdict.

## Findings

1. **Condition (1) is robust (supports the verdict).** Median 0.0 h under the protocol's origin. With the origin at the first valid minute instead of 00:00: median 0.0 h,
   S(1 h) 0.18. Configs starting 27-29 Nov whose market was not in the universe the day before (619): median 0.0 h, 53% contested at the first valid minute. Only 58 configs
   starting 27-29 had their market in the universe the day before.
2. **On markets that were themselves new, the margin is thin (post hoc, not part of the rule).** For the 373 configs whose market was created by gamma `createdAt` at most
   24 h before 00:00 of the start date, the median time to a score of 10 is 5.45 h measured from 00:00 of the start date (the protocol's origin, which can be before the
   market existed) and 0.67 h measured from max(createdAt, 00:00). The 847 others: 0.0 h. So condition (1) is carried by configurations on markets that already existed
   and were already quoted at 00:00. For new markets the result depends on the origin and is under 1 h only on the creation clock, by 0.33 h.
3. **"Condition (2) did not fire" rests on one day.** Without 27 Nov the ratio is 0.69 (it would fire). Without 26 Nov it is 3.52, without 28 Nov 2.51, without 29 Nov 2.26.
   Dropping the 10 markets with the most young empty minutes gives 2.04. The young class is 94% days 26-27. One market carries at most 1.2% of the young empty minutes
   (top 10: 6.7% over 593 markets), so no single market drives it. This does not change the verdict, because any one condition is enough for KILL.
4. **Deviation 1 (comp0 rather than the parenthetical half-band column) is justified.** The protocol tells the executor to reproduce 1,271 of 1,979 USD and stop if it cannot.
   `comp0` reproduces it exactly. The executor reports that `comph` gives 1,082.59 USD, and per the executor `comph` gives the same verdict. I did not recompute `comph`.
5. **Look-ahead.** Config starts come from the 30 Nov 20:49 snapshot when one of its configs is in force (the main run's choice, which the protocol prescribes). That is a
   hindsight label of which config was in force, not a decision that uses future data. Liveness uses only the trailing 120 minutes. I found no choice made on the reporting days.
   The `placeable_h` sensitivity was added after the first numbers were seen, but it is logged as such and decides nothing.
6. **B.** OPEN by the 6-hour rule, correctly. The executor's remark that the CONFIRMED thresholds do not discriminate is correct: the 27-29 empty share (2.2%) is itself below 5%.
7. **Minor, wording.** The time origin of T2 (00:00 of the start date) can be earlier than the market existed (finding 2). `results.md` calls the time an "upper bound". That holds
   only relative to the true config start, not as a measure of when others arrive after the market opens.

## What is safe to say

- RND1-03 is KILLED under its frozen rule: reward configurations that start inside the record are contested (others' score at least 10) at a median of 0.0 h. Two thirds are
  contested at their first valid minute. 1,220 configurations, reproduced exactly.
- The empty-minute share at an age under 24 h since configuration start is 2.1 times the share after 24 h (pooled). It is not stable by day: 0.49 to 11.3, and 0.69 without 27 Nov.
- Empty minutes are mostly in markets with prints that day (77%). Empty market-days stay empty the next day 43% of the time (unweighted) or 37% (rate-weighted): mixed.

## What is not safe to say

- "New markets are not empty." On the market-creation clock, empty shares are 52% at 0-6 h against 5.5% after 3 days. For markets created within a day of their config start,
  the time to contestation is 0.67-5.45 h depending on the origin. This is a separate claim and needs its own protocol (the executor says the same).
- "The holiday explains the empty band" or "it does not". B is OPEN on 5 early-morning hours of one Monday.
- "Condition (2) shows that age does not matter." It passes at 2.135 only because of 27 November.
