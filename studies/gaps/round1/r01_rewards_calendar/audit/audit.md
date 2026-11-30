# RND1-01 audit (independent auditor)

Auditor: one agent, 2026-11-30, 23:22 to 23:31 UTC (`date -u`). Own code in this folder (`a1_loss.py` .. `a5_temp_cal.py`); no
function of the executor was imported. Sources: the main run's tables (`rewards_yield_map/out/account_fills_report_*.csv`,
`account_reward_report_*.csv`, `map_market.csv`), the minute tables `data/rewards_yield_map/build/min_*.parquet`, the gamma
fields on disk `data/r01_rewards_calendar/gamma_extra.json`, the lab file `data/gaps_weather_rewards/routine_times.json`.
All dated 2026-11-30.

## Verdict: HOLDS (INCONCLUSIVE follows from the protocol and the data)

The protocol's own sentence decides it: "INCONCLUSIVE if families whose calendar exists but could not be built in this run carry
more than 25% of the fill loss". Hong Kong temperature markets (protocol group (i), temperature: the station exists, it is the
Hong Kong Observatory; the lab has no observation table for it and the protocol allows no new request except gamma fields)
carry **66.2%** of the fill loss (P, 122.60 of 185.32 USD) and **62.4%** (O, 124.66 of 199.92). COMMON.md defines INCONCLUSIVE as
"a deciding number cannot be computed (data missing)", and D1 cannot be computed here: depending on the Hong Kong calendar it lies
anywhere from 0% to 66.2% (P). Reading Hong Kong as "no calendar" is not supported by the text: group (v) "no calendar" is
"every other family", and temperature is group (i).

One statement in results.md is wrong and leans the reader towards KILL (finding 1). It does not change the verdict.

## What I recomputed and what matched

| item | executor | auditor | match |
|---|---|---|---|
| COMMON.md sha256 vs commit 8edb6db | 1751e693... | 1751e693..., `git diff` empty | yes |
| protocol.md sha256 vs commit 8edb6db | 89760bbb... | 89760bbb..., `git diff` empty | yes |
| fill loss 28-29, P / O (negative fills of the ungated account) | 185.32 / 199.92 | 185.32 / 199.92 (26 / 32 losing fills) | exact |
| Hong Kong (unbuilt) share, P / O | 66.2% / 62.4% | 66.2% (122.60) / 62.4% (124.66) | exact |
| no-calendar share, P | 33.0% (F&G 23.3, elections 6.3, geopolitics 3.3) | F&G 23.3, elections 6.3, UKMTO 3.3, gas bucket 0.9 (built) | exact |
| top 1 / 3 / 10 events, P | 62.5 / 89.5 / 100% (7 events) | 62.5 / 89.5 / 100% (7) | exact |
| fill loss by day, P | 170.14 / 15.18 | 170.14 / 15.18 | exact |
| D1 on built calendars, P and O | 0.00% | 0.00%: the only losing fill in a built-calendar market is the gas bucket (ci 1346) at 03:20 UTC 28 Nov; its window is 14:55-15:09 UTC, and the market has no valid minute after about 08:33 | exact |
| D2 numerator | 30 minutes | my own windows (10:00 ET = 15:00 UTC, [-5, +10)) on the gas "hit" market ci 144: 15 valid minutes on 28 and 15 on 29; ci 1346: none | exact |
| D2 denominator 16,167 (P) / 16,215 (O) | from the re-run account | not recomputed (needs the account re-run); D2 stays far below 15% for any denominator above 200 | not checked |
| hindsight bound, 1 window per hour | 29.8% P / 32.3% O | 29.8% / 32.3% | exact |
| hindsight bound, 2 windows per hour | 51.7% P / 48.5% O | 51.7% / 48.5% | exact |
| temperature calendars, sample (6 markets by sha256(cid) order + the 6 temperature markets of the D3 path table) | station and routine minute | same ICAO and minute for all 12; Hong Kong has no ICAO | yes |
| temperature built / not built | 164 / 18 | 165 / 17 by ICAO presence; the difference is Mexico City (MMMX), present in the lab file with no minute in >= 50% of hours, so not built by the stated rule | consistent |
| D3 (gated, (a)+(b)) P / O | +3.81 / +3.42 | **not recomputed** (a full account re-run with stresses did not fit the budget); checked only for internal consistency: 16.47 reward - 12.66 fills = 3.81; mean of daily +4.95 / +2.68 = 3.81; O (4.16 + 2.68) / 2 = 3.42 | internal only |

D3 does not decide the verdict: it would change with any Hong Kong calendar, so with Hong Kong open it cannot kill or rescue.

## Findings

1. **The bound on the open part is stated too narrowly (size: decides how the INCONCLUSIVE reads, not the label).** results.md says
   "D1 could only have reached 50% under the best possible hindsight half-hourly calendar for Hong Kong; with an hourly calendar it
   cannot". That considers at most two windows an hour. Any calendar with four or more evenly spaced observations an hour covers every
   minute with the protocol's 15-minute windows and needs no hindsight: D1 = **66.2% (P) / 62.4% (O)**, above 50% for both models
   (`a4_hk_bounds.py`). Whether the Hong Kong Observatory's routine cadence is hourly or 10-minutely was not verified (no downloads).
   With every Hong Kong minute gated, D2 = (30 + Q_HK) / 16,167: **11.6%** with the executor's 1,839 Hong Kong quoted minutes (from
   `by_family_chosen.csv`, not recomputed), and at most **20.9%** with my upper bound of 3,345 valid Hong Kong minutes on 28-29 Nov.
   So the open part can end as KILL (hourly calendar: D1 at most 29.8%; or D2 >= 15% if Q_HK is above 2,395) or pass D1 and D2 (dense
   calendar, Q_HK as the executor reports). The sentence "with Hong Kong read as no calendar the same numbers would be KILL" is true
   arithmetic but rests on a reading the protocol does not support.
2. **The Hong Kong loss is mostly not observation-timed (size: 82.60 of 122.60 USD, P).** In the Hong Kong market for 29 Nov (ci 133),
   6 of the 9 losing fills (82.60 USD, 44.6% of the whole fill loss) happened on 28 Nov 05:12-14:14 UTC, before that market's
   observation day began in Hong Kong (16:00 UTC). Only 40.00 USD (21.6%, P; 41.66, 20.8% O) of the Hong Kong loss falls inside the
   markets' own observation days. A dense calendar would put the rest "inside windows" by covering the whole hour, not by timing
   scheduled information. This is not a protocol rule; it limits what a later CANDIDATE could mean.
3. **One market and one day carry the total (size: 62.5% and 91.8%).** One market (ci 133) carries 62.5% of the fill loss (P), and
   28 Nov carries 170.14 of 185.32 USD (91.8%). 7 events, 26 losing fills: the sample is too small for any family-level statement.
4. **D3 is an allocation artefact, as the executor says (size: +20.52 of the +20.90 USD two-day difference, i.e. 10.26 of 10.44 USD/day,
   comes from temperature markets leaving the stressed account).** In `path_comparison_ab_P.csv` (two-day totals) all six temperature
   markets of the ungated stressed account have net 0 in the gated one (diffs +8.79, +13.40, -18.73, +2.20, +11.89, +2.97), while the first-order fill loss avoided in windows is 0.00
   USD/day. This fits the account's sticky greedy allocation at the first minute (00:00 UTC is inside the window of every :51-:55 and
   :00 station), but I did not re-run the account to prove that. Across widths and readings D3 runs from -13.17 to +13.54; the narrow
   width under reading B gives D3 <= 0 (-10.96 P / -13.17 O). The chosen width (default, by a six-way tie on 26-27) gives +3.81 / +3.42
   under both readings. No conclusion about the gate can rest on D3.
5. **Pre-registration times cannot be checked (size: affects the precedence rule only).** NOTES_IMPL.md was last modified at
   23:14:36 UTC, yet its post-hoc section says "written 23:16 UTC after the first full run"; `out/` got its last new entry at 23:15:30
   and every current output file is from 23:19-23:22 (re-runs). The file first entered git in a commit of another session at 23:22:24,
   so no earlier version shows what was written before the first run. The verdict does not depend on this: COMMON.md's definition of
   INCONCLUSIVE gives the same precedence as the executor's note.
6. **Choice on 26-27 carries no information (size: none).** All six width combinations give exactly -8.71 USD/day on 26-27 (the gate
   touches nothing the stressed account holds there); the default was taken by the tie rule. No look-ahead into 28-29 is possible
   through the choice. The ±15-minute start shift changes nothing (one market in the universe has a gamma start).
7. **Lab station table is one report an hour (size: none on D1; affects universe D2 and the D3 path).** `routine_times.json` has exactly
   one routine time per station-hour (e.g. Munich EDDM at :50 only, although European airports usually report half-hourly), so the
   built temperature calendars may have half the windows the protocol's "every routine observation" implies. No losing fill of the
   ungated account sits in a built-calendar temperature market, so D1 is unaffected. results.md says the file has 46 stations; it has 45.
8. **Housekeeping.** Three of my audit scripts (`a1`-`a3`) were swept into commit 2823e61 by another session while I was working; I ran
   no git commit.

## What is safe to say

- The verdict is INCONCLUSIVE under the protocol's own rule; the missing piece is the Hong Kong Observatory observation calendar
  (cadence and minutes), which carries 66.2% (P) / 62.4% (O) of the fill loss.
- On the calendars that could be built, the gate touches 30 of about 16,000 quoted minutes (two gas windows) and none of the fill loss.
- 33.0% (P) of the fill loss is in markets with no event time at all and can never be gated.
- The gate as tested contributes nothing measurable: first-order fill loss avoided 0.00 USD/day, reward lost 0.25 USD/day.

## What is not safe to say

- That the open part "would be KILL" or "could only pass with a hindsight half-hourly calendar": a calendar with 4 or more observations
  an hour passes D1 for both models without hindsight (finding 1).
- That a Hong Kong gate would work because it could cover the loss: most of that loss came before the observation day (finding 2).
- Anything from D3's sign (finding 4), or any per-family statement from 7 events and one dominant market-day (finding 3).
- That the precedence rule was fixed before any number was seen (finding 5); it is, however, the one COMMON.md implies.
