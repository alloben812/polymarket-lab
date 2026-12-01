# RND2-01 audit (independent)

Auditor run 2026-12-01, 00:36–00:42 UTC by `date -u`. Own code: `audit/audit_recompute.py`, `audit/audit_extra.py` (nothing imported from the executor's scripts). Own outputs: `audit/audit_numbers.json`, `audit/audit_ladders.csv`.

## Verdict: HOLDS

The executor's verdict is KILL, and KILL follows from the frozen rules. The sample condition holds: 43 usable ladders, and 24 are needed. Every deciding number could be computed, so under the verdict order of `round2/COMMON.md` no INCONCLUSIVE condition applies and the kill conditions decide. K2 and K4 fire under every reading and every entry day I tested. K3 does fire under the executor's reading, but that firing depends on the reading and on the entry day, so it should not be cited as a reason for the kill. K1 does not fire under the frozen definition.

## Frozen files

The following three files are byte-identical to commit cb84c0d. `git diff cb84c0d` is empty for each, and the sha256 of each matches `git show cb84c0d:<file>`.
- `round2/COMMON.md` 127c04a6…bbe8
- `round1/COMMON.md` 1751e693…1f38
- `r01_era5_gistemp/protocol.md` 54723c8d…2b33

`NOTES_IMPL.md` is identical to `NOTES_IMPL.frozen.md`.

## What I recomputed and what matched

This was a full recomputation, not a sample. It covers all 43 ladders and 226 markets. Inputs: `ladders.csv`, `prices.jsonl`, the ERA5 monthly CSV, the two GISTEMP copies and the ERA5 daily CSV. My code does the OLS fit on the 120 previous months, gives each bucket a normal probability with ±0.005 rounding, computes rank-ladder probabilities from the sorted values of earlier years, takes the last price at or before 7th 12:00 UTC, computes Brier scores and applies the trade rule, fee and bootstrap.

| number | executor | auditor |
|---|---|---|
| usable ladders / months | 43 / 26 | 43 / 26 |
| K1 mean in-sample s (max) | 0.0577 (0.0586) | 0.0577 (0.0586) |
| K2 model Brier < market, normalised (raw) | 7 (6) of 43 | 7 (6) of 43 |
| mean Brier model / market norm / raw | 0.4988 / 0.0740 / 0.0875 | 0.4988 / 0.0740 / 0.0875 |
| K3 realised price ≥ 0.8, ladders | 33/43 = 76.7% | 33/43 = 76.7% |
| K3 by month (every ladder of the month hits) | 17/26 | 17/26 |
| K4 total net / per ladder | −1289.51 / −29.99 | −1289.51 / −29.99 |
| bootstrap 5th / 95th | −35.69 / −24.00 | −35.70 / −24.42 (RNG draw scheme differs; immaterial) |
| trades / ladders with a trade / wins / fees | 67 / 34 / 2 / 12.82 | 67 / 34 / 2 / 12.82 |
| wins by type (temp, rank) | 0/59, 2/8 | 0/59, 2/8 |
| mean trade price / model | 0.043 / 0.282 | 0.0433 / 0.2817 |
| halves (2024-09..2025-12 / 2026) net, K2 wins | −671.76, 3 / −617.75, 4 | −671.76, 3 / −617.75, 4 |
| top 1 / 3 / 10 share of abs. net | 4.5 / 13.6 / 45.4% | 4.5 / 13.6 / 45.4% |
| positive ladders | +14.88, +8.29 | +14.88, +8.29 |
| max staleness of the entry print | 8 h | 7.98 h |
| Part B: YTD sum, record, needed Dec GISS / ERA5 | 12.68, 1.28 (2024), 0.908 / 0.325 | 12.68, 1.28 (2024), 0.91 / 0.325 (arithmetic) |

Per ladder, against `out/ladders_summary.csv`: model Brier, both market Brier columns, s, mu and the realised price agree exactly on all 43 ladders. Net agrees within 0.005 USD, and the trade counts are the same. The numbers in `results.md` T3 and the verdict table match `out/verdict_numbers.json`.

## Findings

1. **K3 is applied per ladder, but the frozen text counts months.** The text is «середина рынка уже ставит ≥ 0,8 на реализованную корзину в ≥ 70% **месяцев**» ("in ≥ 70% of months"). NOTES_IMPL replaced the unit with ladders. Deviation 7 in results.md says the decision rule is applied as written, and this change is not listed among the deviations.
   - Size: per ladder, 33/43 = 76.7%, which fires. Per month, the result depends on how a month is defined. If every ladder of the month must hit: 17/26 = 65.4%, no. If only the temperature ladders count: 18/26 = 69.2%, no. If any one ladder is enough: 23/26 = 88.5%, yes.
   - Effect on the verdict: none, because K2 and K4 fire regardless. The executor does report the by-month number openly.
2. **The entry day decides K3, but not K2 or K4.** The entry is the 7th at 12:00 UTC: a proxy GISS date of the 10th, minus 3 days. That is a reasonable reading of the frozen fallback. The observed resolution days of the markets fall on the 8th–14th, so in some months the actual GISS date was before the 10th. I re-ran the same frozen rule at three other entry times, from the executor's own price windows:
   - 5th, 12:00: market Brier 0.274 (against 0.074 on the 7th). K2 wins 11/43, which fires. K3 24/43 = 55.8%, which does not fire. K4 −598.49, which fires. Bootstrap 5th/95th: −28.31 / +5.08.
   - 3rd, 12:00: K2 wins 13, which fires. K3 44%, which does not fire. K4 −488.06, which fires.
   - min(observed resolution day, 10th) minus 3 days (13 ladders move earlier): K2 wins 8, K3 33/43, K4 −1269.30.

   The market gets much sharper between the 5th and the 7th. K2 and K4 stay robust across all of these, so the verdict stands. K3's firing does not.
3. **Look-ahead.** No price print falls after the entry time. All 226 entry timestamps equal the 7th at 12:00 UTC of the following month. Every market closed after its entry: the earliest close was the 8th, 18:08 UTC.
   - The fit and the rank thresholds use one revised copy of the GISS table, taken around 2026-11-15, as if it had been known earlier. This is stated by the executor. In 7 of the 29 temperature ladders the revised value lies outside the bucket that resolved.
   - This biases K1 (in-sample s 0.0577 against 0.0626 on the true-to-date midpoints and an out-of-sample RMSE of 0.0696). It also favours the model, not the market, on K2 and K4. So it cannot have produced the kill.
   - ERA5 of the target month is assumed to be published by the 7th, which is unverified. This also favours the model.
   - The winner is not used anywhere outside the evaluation.
4. **No single event carries the result.** The largest ladder is 4.5% of absolute net. Both halves lose by about the same amount. 41 of 43 ladders are zero or negative, and no temperature-ladder trade won (0 of 59).
5. **Tape prices.** The prices are prints from `prices-history`, not asks. Four ladders have price sums far from 1: 0.38, 0.67, 0.80 and 1.12. The executor shows that dropping those four still gives −1087.59. A real ask is usually above the print, which would make K4 worse, not better.
6. **Requests (round2/COMMON.md).**
   - The code throttle is at least 2.0 s per host on a monotonic clock. The 1 s gaps in the gamma log come from logging at whole-second resolution after each response.
   - `climate.copernicus.eu` is absent from `request_log.tsv`. The modification times of the saved files are spaced 16–50 s apart, which is consistent with the 10 s crawl-delay.
   - `api.github.com`: the request table lists two requests, both 403. The prose says the first path got a 403 and the host was "then never requested again". The hand log reads "200? … and 403 tree call". These three accounts do not agree. If the first answer was a 403, the second request broke the "403 is final" rule. The size is one request at most, refused by the proxy, and nothing was used from that host.
   - No forbidden host appears.
   - The GitHub Acceptable Use Policies allow research use on condition that resulting publications are open access. The executor flags this and did not assess it, and it is left to the coordinator.
   - The third-party repository's pseudonymous handle is named in results.md and NOTES_IMPL.md as provenance. The coordinator should review it against the "no personal data" rule. I do not repeat it here.
7. **Part B.** The arithmetic recomputes: needed December GISS 0.91, needed ERA5 0.325, record 1.28. P(rank 1) = 1.0000 rests on a November ERA5 estimate of 1.15. That estimate covers 28 days, the last of them preliminary. It is far above any earlier month in the file, where the record is 0.90 in October 2026, and it is fed through a fit with s = 0.058. The probability excludes data-source risk and the AIRS-drift note that the specification lists as a trap. Part B is not a trade and does not decide the verdict.
8. **Minor.** The bootstrap 95th percentile differs by 0.4 USD because of a different RNG draw scheme. The halves are 22/21 at the year boundary, not "equal". No change to anything that decides.

## What is safe to say

- RND2-01 is KILL.
- With the frozen rule and a tape price at the 7th, 12:00 UTC, the one-variable ERA5 fit loses to the market midpoint on Brier in 36 of 43 ladders.
- The trading rule loses money after fees: −1289.51 USD on 1340 USD spent, in both halves and across ladders.
- The kill rests on K2 and K4, which survive entries on the 3rd and 5th and a resolution-day proxy.

## What is not safe to say

- That K3 fired as frozen. The frozen unit is months, and under two of the three month readings, or at an entry on the 5th, it does not fire.
- That the residual SD is below 0.06 in any sense that holds up. The in-sample SD on revised data is 0.0577, but the out-of-sample and true-to-date measures exceed 0.06.
- Anything about fills, depth or ask prices, since this is a tape result.
- Anything about entries before the C3S bulletin, which were not tested.
- That Part B's 1.0000 against the market's 0.93 is an edge.
