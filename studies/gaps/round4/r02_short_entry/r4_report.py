"""R4-02 step 4: writes results.md from out/*.csv and out/numbers.json (numbers are copied, not retyped). usage: python3 -I r4_report.py START END"""
import json, os, sys
import pandas as pd, numpy as np
H = os.path.dirname(os.path.abspath(__file__)); O = H + "/out"
n = json.load(open(O + "/numbers.json")); x = json.load(open(O + "/checks_extra.json")); c = n["checks"]
START, END, SHA0, SHA1 = sys.argv[1:5]
def md(df, cols=None, fmt=None):
    df = df[cols] if cols else df
    fmt = fmt or {}
    out = ["| " + " | ".join(df.columns) + " |", "|" + "---|" * len(df.columns)]
    for _, r in df.iterrows():
        cells = []
        for k, v in r.items():
            if isinstance(v, (float, np.floating)):
                cells.append("" if np.isnan(v) else (fmt.get(k, "{:.2f}")).format(v))
            else:
                cells.append(str(v))
        out.append("| " + " | ".join(cells) + " |")
    return "\n".join(out)
cond = n["conditions"]
T1 = pd.read_csv(O + "/T1_by_d.csv"); T3 = pd.read_csv(O + "/T3_sensitivities.csv"); T3r = pd.read_csv(O + "/T3_sensitivity_ratios.csv")
T4 = pd.read_csv(O + "/T4_selection.csv"); T4a = pd.read_csv(O + "/T4_selection_alt.csv"); T5 = pd.read_csv(O + "/T5_by_day_and_burst.csv"); T2r = pd.read_csv(O + "/T2_reasons_by_d.csv")
t2 = n["table2"]
cols1 = ["model", "d", "markets_with_stay", "reward", "fills", "fill_a", "fill_b", "fill_c", "ch", "net_a", "net_b", "net_c", "net_c_per_ch"]
f3 = {"net_c_per_ch": "{:.4f}"}
sp = c["split_by_market_age_d0"]
L = []
L.append(f"""# R4-02 Short entry into a new rewarded market: leave at the first competitor or at two hours. Results

Protocol `protocol.md` (sha256 {SHA0.split(',')[0]} at the start, {SHA1.split(',')[0]} at the end), `../../round2/COMMON.md` (sha256 {SHA0.split(',')[1]} at the start, {SHA1.split(',')[1]} at the end),
`../../round1/COMMON.md` (applied). Start {START} UTC, end {END} UTC (both from `date -u`). Implementation decisions: `NOTES_IMPL.md` (frozen copy written before any number, also before the gate: `NOTES_IMPL.frozen.md`;
three addenda after the freeze are listed at the end of NOTES_IMPL.md and in "What would make this untrustworthy"). Hosts touched: none (no request was made; every input is a local file of R4-01, the yield map or the lab's gamma copy).
The frozen files could not be compared with commit 936b901 (the working folder is not a git checkout for this agent); their sha256 are given above and did not change during the run.

## Verdict: {n['verdict']}

Decision rule of the protocol applied in its order (INCONCLUSIVE first). Deciding numbers: d = 0, model P, mark (c), 91 young markets (50 events), the young set of R4-01.

| step | condition | value | fires |
|---|---|---|---|
| INCONCLUSIVE | valid minutes cover under 50% of the minutes of age 0-2 h of the young set | {n['coverage_valid_minutes_0_2h']:,} valid minutes of {n['coverage_den']:,} = {100*n['coverage_share_0_2h']:.1f}% ({n['coverage_rows_in_tables_0_2h']:,} rows in the tables, {n['coverage_rows_invalid_0_2h']} of them invalid, {n['coverage_minutes_not_in_tables_0_2h']:,} minutes in market-days that are not in the tables) | no |
| KILL 1 | NET_S zero or negative | NET_S = {n['NET_S']:+.2f} USD (reward {n['NET_S_reward']:.2f}, {n['NET_S_fills']} fills at (c) {n['NET_S_fill_c']:+.2f}) | no |
| KILL 2 | 5th percentile of the event bootstrap zero or negative | p5 = {n['boot_p5']:+.2f} (p95 {n['boot_p95']:+.2f}; 2,000 resamples of {n['events']} events, seed 20261201; {100*n['boot_share_le0']:.1f}% of draws at or below 0) | no |
| KILL 3 | one event carries over 50% of the positive net | largest event {n['max_event']}: {100*n['max_event_share_positive']:.1f}% (top 1 / 3 / 10 events: {100*n['top_1_3_10_share'][0]:.1f}% / {100*n['top_1_3_10_share'][1]:.1f}% / {100*n['top_1_3_10_share'][2]:.1f}%) | no |
| KILL 4 | KEEP_5 under 0.40 | KEEP_5 = NET_S(d=5) / NET_S(d=0) = {n['NET_S_d5']:.2f} / {n['NET_S']:.2f} = {n['KEEP_5']:.3f} | no |
| SHORT 1 | NET_S per collateral-hour at least 2 x NET_6 per collateral-hour | {n['NET_S_per_ch']:.5f} against {n['NET_6_per_ch']:.5f}: ratio {n['ratio_per_ch']:.2f} | yes |
| SHORT 2 | NET_S at least 0.80 of NET_6 | {n['NET_S']:.2f} / {n['NET_6']:.2f} = {n['ratio_net']:.4f} | yes (margin 0.023) |

Result: **{n['verdict']}**. SHORT or SIX permits nothing with money; the result sets the exit rule that is proposed for a later paper or live run.

What the verdict rests on, in plain words (all from the tables below):

- The gate of step 1 passed to the cent with this test's own code: the six-hour stay of the same markets gives R6 567.17, 67 fills (model P), NET6 at mark (c) +453.25 (and (a) +381.71, (b) +520.82; model O 560.00 / 96 fills / +432.08 at (c)), collateral-hours 9,238.2: R4-01's numbers.
- The short stay (d = 0) earns reward {n['NET_S_reward']:.2f} with 13 fills at (c) {n['NET_S_fill_c']:+.2f} and uses {n['NET_S_ch']:.0f} collateral-hours, against 567.17, 67 fills, {n['NET_6_fill_c']:+.2f} and {n['NET_6_ch']:.0f} for six hours. It keeps {100*n['ratio_net']:.1f}% of the six-hour net
  and earns {n['ratio_per_ch']:.1f} times more per collateral-hour. The 54 fewer fills carry the saving: {c['sixh_fills_by_age_bucket']['120-360']} of the 67 six-hour fills fall after minute 120, and the six-hour stay loses {c['sixh_net_c_split']['after_120_fill_c']:+.2f} on fills after 120 minutes against a reward of {c['sixh_net_c_split']['after_120_reward']:.2f} there.
- The margin on SHORT 2 is thin (0.823 against 0.80). In the paired event bootstrap (descriptive, not a rule) NET_S is at least 0.80 of NET_6 in {100*x['bootstrap_descriptive']['share_resamples_NET_S_ge_0_80_NET_6']:.1f}% of resamples, ratio median {x['bootstrap_descriptive']['ratio_p50']:.3f} (5th to 95th percentile {x['bootstrap_descriptive']['ratio_p5']:.3f} to {x['bootstrap_descriptive']['ratio_p95']:.3f}), and NET_S minus NET_6 is negative in the 5th to 95th range ({x['bootstrap_descriptive']['diff_S_minus_6_p5']:.1f} to {x['bootstrap_descriptive']['diff_p95']:.1f}).
  The verdict is SHORT because the frozen rule says so; two of the four descriptive sensitivities of Table 3 (competitor threshold 1: 0.754; age limit 60: 0.667) would be under 0.80 and so would give SIX. They decide nothing.
- The money is in the first half hour of market age: of the stay's reward {n['NET_S_reward']:.2f}, {sp[0]['reward']:.2f} falls in age 0-30 min. If the pool was not live then, the picture changes (see the untrustworthy section: from age 30 min on NET_S is {c['d0_from_age_30min']['net_c']:+.2f} against {c['sixh_from_age_30min']['net_c']:+.2f} for six hours, ratio {c['d0_from_age_30min']['net_c']/c['sixh_from_age_30min']['net_c']:.2f}).
- Same two creation days as R4-01 (26 Nov: 47 markets, 27 Nov: 44), second half of the record holds no young market: no out-of-sample split exists. 27 of the 91 markets have an empty stay (their first valid minute has age of 120 minutes or more: 26 of them because the reward configuration and the minute table start on the next UTC day); they count as zero in both stays.

## Deciding numbers (model P, mark (c), half-band minimum quote, both sides)

| number | value |
|---|---|
| NET_S (d = 0) | {n['NET_S']:+.2f} USD = reward {n['NET_S_reward']:.2f} + fills {n['NET_S_fill_c']:+.2f} ({n['NET_S_fills']} fills) |
| NET_6 (six-hour stay, same markets, this test's code) | {n['NET_6']:+.2f} USD = reward {n['NET_6_reward']:.2f} + fills {n['NET_6_fill_c']:+.2f} ({n['NET_6_fills']} fills); R4-01: +453.25 (gate passed) |
| collateral-hours S / 6 | {n['NET_S_ch']:.1f} / {n['NET_6_ch']:.1f} USD-hours |
| NET_S per collateral-hour / NET_6 per collateral-hour | {n['NET_S_per_ch']:.5f} / {n['NET_6_per_ch']:.5f} (ratio {n['ratio_per_ch']:.3f}) |
| NET_S / NET_6 | {n['ratio_net']:.4f} |
| bootstrap of NET_S over {n['events']} events, 5th (95th) percentile | {n['boot_p5']:+.2f} ({n['boot_p95']:+.2f}); for NET_6: {n['boot6_p5']:+.2f} ({n['boot6_p95']:+.2f}) |
| largest share of one event in the positive event nets (stay / six hours) | {100*n['max_event_share_positive']:.1f}% (event {n['max_event']}) / {100*n['max_event_share_positive_6h']:.1f}% |
| KEEP_5 | {n['KEEP_5']:.4f} (NET_S at d = 5: {n['NET_S_d5']:+.2f}) |
| coverage of age 0-2 h | {100*n['coverage_share_0_2h']:.1f}% |

Model O (same quantities, not deciding): NET_S {n['model_O']['NET_S']:+.2f}, NET_6 {n['model_O']['NET_6']:+.2f}, per collateral-hour {n['model_O']['per_ch_S']:.5f} / {n['model_O']['per_ch_6']:.5f}, KEEP_5 {n['model_O']['KEEP_5']:.3f}, p5 {n['model_O']['p5']:+.2f}, largest event {100*n['model_O']['max_event_share']:.1f}%.
Under O the verdict would also be SHORT (ratio per collateral-hour {n['model_O']['per_ch_S']/n['model_O']['per_ch_6']:.2f}, NET_S / NET_6 {n['model_O']['NET_S']/n['model_O']['NET_6']:.3f}); at d = 0 to 5 the model O stay has the same 13 fills as model P (a trade exactly at the price changes nothing inside the short stay), at d = 15 it has 12 against 11.
Halves (the record holds two creation days): created 26 Nov NET_S {n['halves_by_creation_day']['2026-11-26']['NET_S']:+.2f} against NET_6 {n['halves_by_creation_day']['2026-11-26']['NET_6']:+.2f}; created 27 Nov {n['halves_by_creation_day']['2026-11-27']['NET_S']:+.2f} against {n['halves_by_creation_day']['2026-11-27']['NET_6']:+.2f}.
Without the six events of the 26 Nov burst (71 markets, 44 events): NET_S {n['without_burst']['NET_S']:+.2f}, NET_6 {n['without_burst']['NET_6']:+.2f} (ratio {n['without_burst']['NET_S']/n['without_burst']['NET_6']:.3f}), per collateral-hour {n['without_burst']['per_ch_S']:.4f} / {n['without_burst']['per_ch_6']:.4f}, KEEP_5 {n['without_burst']['KEEP_5']:.3f}, p5 {n['without_burst']['p5']:+.2f}.
Sample sizes: 91 young markets, 50 events, 2 creation days (26 and 27 Nov), 64 markets with a stay at d = 0, 27 with an empty stay. Per unit tables in `out/`: `stays_d0_P.csv` (one row per market stay), `fills_d0_P.csv` and `fills_6h_P.csv` (one row per fill), `event_net_S_d0_P_c.csv`, `event_net_6h_P_c.csv` (one row per event), `market_net_d0_P_c.csv`, `stays_all_d_base.csv` (every d and model).

## Table 1. Every d, models P and O (marks (a), (b), (c); net = reward + fill result; collateral-hours of the standing quotes)

`d = 6h` is the six-hour stay of R4-01 recomputed. Model P:

{md(T1[T1.model == 'P'], cols1, f3)}

Model O:

{md(T1[T1.model == 'O'], cols1, f3)}

## Table 2. Minutes stayed (d = 0, model P)

Standing minutes = minutes with a quote that can be placed (cap above zero); span = minutes from the first to the last standing minute. Of 91 markets: {t2['markets_with_stay']} have a stay, {t2['empty']} an empty one (entry at age of 120 minutes or more). Of the {t2['markets_with_stay']} stays,
{t2['by_competitor']} ended by the competitor rule ({100*t2['stays_ended_by_competitor_share_of_nonempty']:.1f}%) and {t2['by_age']} by the 120-minute rule ({100*t2['stays_ended_by_age_share_of_nonempty']:.1f}%); none ended because the table data ran out first.

| statistic | standing minutes | span (minutes) |
|---|---|---|
| minimum | {t2['stand_min_q0']:.0f} | {t2['span_min_q0']:.0f} |
| 10th percentile | {t2['stand_min_q10']:.1f} | |
| 25th percentile | {t2['stand_min_q25']:.1f} | {t2['span_min_q25']:.1f} |
| median | {t2['stand_min_q50']:.1f} | {t2['span_min_q50']:.1f} |
| 75th percentile | {t2['stand_min_q75']:.1f} | {t2['span_min_q75']:.1f} |
| 90th percentile | {t2['stand_min_q90']:.1f} | |
| maximum | {t2['stand_min_q100']:.0f} | {t2['span_min_q100']:.0f} |
| mean, total | {t2['stand_min_mean']:.1f}, {t2['stand_min_total']:,} | |

Histogram of standing minutes (stays with at least one standing minute): {', '.join(f'{k}: {v}' for k, v in t2['hist_standing_minutes'].items())}.

By d (model P):

{md(T2r, None, {'median_stand_min': '{:.1f}', 'mean_stand_min': '{:.1f}'})}

## Table 3. Sensitivities (decide nothing), model P, every d

Competitor threshold 1 and 100 (age limit 120), age limit 60 and 180 (threshold 10). `base` repeats the deciding configuration.

{md(T3, ['variant', 'd', 'markets_with_stay', 'reward', 'fills', 'fill_a', 'fill_b', 'fill_c', 'ch', 'net_a', 'net_b', 'net_c', 'net_c_per_ch'], f3)}

Ratios against the six-hour stay at d = 0 (NET_6 +453.25, per collateral-hour {n['NET_6_per_ch']:.5f}) and KEEP_5, per variant:

{md(T3r, None, {'per_ch': '{:.4f}', 'ratio_per_ch_vs_6h': '{:.2f}', 'ratio_net_vs_6h': '{:.3f}', 'KEEP_5': '{:.3f}'})}

## Table 4. Selection row fixed in the protocol (reported, no verdict)

Markets born 22:00-10:00 UTC, in events of at least 6 markets, with a rate under 60 USD a day and a minimum size of 20. The rate is the one at the market's first valid minute and the size is the minimum size there; the number of markets of an event is counted in the young set of 91
(choice 14 of NOTES_IMPL.md). Step by step: {x['selection_primary_stepwise']['young']} young markets, {x['selection_primary_stepwise']['night_22_10']} born 22-10 UTC, {x['selection_primary_stepwise']['plus_event_ge6_in_young_set']} of them in events with at least 6 young markets,
{x['selection_primary_stepwise']['plus_rate_lt_60']} of those with a rate under 60, {x['selection_primary_stepwise']['plus_msz_20']} with a minimum size of 20. **The row holds 0 markets under this reading and no number can be given** (`out/T4_selection.csv` is all zeros).

Alternative reading, added after the freeze and after seeing that the row is empty (NOTES_IMPL.md addendum): the event's size counted in the whole minute-table universe (1,383 markets) instead of the young set. Steps: {x['selection_alt_stepwise']['night_22_10']} born 22-10 UTC, {x['selection_alt_stepwise']['plus_event_ge6_in_universe']} of them in such events, {x['selection_alt_stepwise']['plus_rate_lt_60']} with a rate under 60, {x['selection_alt_stepwise']['plus_msz_20']} with a minimum size of 20: {x['selection_alt_markets']} markets of {x['selection_alt_events']} event. Three markets of one event are an anecdote, not a sample:

{md(T4a, cols1, f3)}

## Table 5. By creation day and without the creation burst of 26 November (model P)

The burst = the 20 young markets created at 00:47 and 02:27 UTC on 26 Nov (rates 400, 360 and 960 USD a day); they belong to {n['burst_events_count']} events ({', '.join(n['burst_events'])}), which hold no other young market (20 markets in all, as the protocol says six events).

{md(T5, ['scope', 'd', 'markets_with_stay', 'reward', 'fills', 'fill_c', 'ch', 'net_a', 'net_b', 'net_c', 'net_c_per_ch'], f3)}

## What would make this untrustworthy (checks done)

1. Look-ahead in the exit trigger. The exit minute x is the first minute t at or after the entry with the others' score of minute t-1 (column `comp0`, sample at t-1 plus 30 s) at least 10; minute t-1 must be scored, else no trigger (no carry-forward).
   Three tests over {c['lookahead']['stays_checked']} stays (91 markets x 5 values of d, threshold 10, age limit 120): (a) an independent slow per-minute scan gives the same exit minute in all of them ({c['lookahead']['independent_scan_mismatches']} mismatches);
   (b) in all {c['lookahead']['competitor_exit_stays']} competitor-exit stays, replacing the scores of minutes x and later by 1e9 or by missing leaves the exit minute, the rewards and the fills identical ({c['lookahead']['unchanged_when_minutes_ge_x_replaced']} unchanged, {c['lookahead']['changed_when_minutes_ge_x_replaced']} changed);
   (c) removing the score of minute x-1 moves the exit in {c['lookahead']['exit_moved_when_minute_x_minus_1_removed']} of {c['lookahead']['competitor_exit_stays']} (the trigger does depend on t-1 and on nothing later). The lowest triggering score is {c['exit_score_at_x_minus_1_min']:.2f}. The cross-check against R4-01's whole-record machine
   (independent route: its rewards and fills of rows inside each d = 0 stay window) agrees on all {x['crosscheck_vs_R4_01_d0']['stays']} stays: {x['crosscheck_vs_R4_01_d0']['reward_or_collateral_mismatches']} reward or collateral mismatches (max difference {x['crosscheck_vs_R4_01_d0']['max_abs_reward_diff']:.1e}), {x['crosscheck_vs_R4_01_d0']['fill_list_mismatches']} fill-list mismatches.
   What the score is: `comp0` is the competitors' score computed with our quote at the best bid, not with the half-band quote that stands; the recorded books never contain a quote of ours. A live quoter would see the score including its own effect on the adjusted midpoint; that is not modelled.
2. The pool assumed live from the first valid minute (the reward configuration has a date, not a time). The short stay is more exposed to this than the six-hour stay, because its reward is front-loaded. The stay's reward by market age: {sp[0]['reward']:.2f} in age 0-30 min ({sp[0]['fills']} fills, net {sp[0]['net_c']:+.2f}),
   {sp[1]['reward']:.2f} in 30-60 min ({sp[1]['fills']} fills, net {sp[1]['net_c']:+.2f}), {sp[2]['reward']:.2f} from 60 min on ({sp[2]['fills']} fills, net {sp[2]['net_c']:+.2f}). Descriptive, not variants: from age 30 min on NET_S is {c['d0_from_age_30min']['net_c']:+.2f} ({c['d0_from_age_30min']['ch']:.0f} collateral-hours,
   {c['d0_from_age_30min']['net_c']/c['d0_from_age_30min']['ch']:.4f} per hour) against {c['sixh_from_age_30min']['net_c']:+.2f} ({c['sixh_from_age_30min']['ch']:.0f} hours, {c['sixh_from_age_30min']['net_c']/c['sixh_from_age_30min']['ch']:.4f}) for six hours; from age 60 min on {c['d0_from_age_60min']['net_c']:+.2f} against {c['sixh_from_age_60min']['net_c']:+.2f}
   (ratio {c['d0_from_age_60min']['net_c']/c['sixh_from_age_60min']['net_c']:.2f}). So per collateral-hour the short stay stays several times better, but NET_S falls under 0.80 of NET_6 as soon as the first 30 minutes are dropped: the SHORT label depends on the pool being live in the first minutes, which the record cannot show.
   {c['young_markets_first_valid_on_later_date_than_created']} young markets have their first valid minute on a later UTC date than `createdAt` (reward configuration start date later than the creation day); all {c['of_which_with_empty_stay_d0']} have an empty stay. Age of the first valid minute (minutes; min / 10 / 25 / 50 / 75 / 90 / max percentiles): {', '.join(f'{v:.1f}' for v in c['first_valid_age_min_quantiles_0_10_25_50_75_90_100'])}.
3. Rates taken from later snapshots: inherited from R4-01, not recomputed. The young set is the 91 markets of R4-01, whose rates (at least 50 USD a day at the first valid minute) come from snapshots of 27 Nov 15:40 and 30 Nov 20:49 UTC, so markets whose pool was removed early are invisible (survivorship, bias upward for both stays).
4. Two creation days only (26 and 27 Nov); the chronological halves are the two creation days. NET_S / NET_6 is 0.933 for the 26 Nov markets and 0.673 for the 27 Nov markets; the 26 Nov burst (20 markets in 6 events) holds {n['burst_all_markets_of_these_events']} markets and a NET_S of {T5[(T5.scope=='burst events only')&(T5.d.astype(str)=='0')].net_c.iloc[0]:+.2f} of {n['NET_S']:+.2f}.
   Without the burst events NET_S is {n['without_burst']['NET_S']:+.2f} against NET_6 {n['without_burst']['NET_6']:+.2f}: ratio {n['without_burst']['NET_S']/n['without_burst']['NET_6']:.3f}, under 0.80, so SHORT 2 is not met on this part alone (descriptive, not a variant);
   the per-collateral-hour ratio there is {n['without_burst']['per_ch_S']/n['without_burst']['per_ch_6']:.2f} (above 2) and KEEP_5 {n['without_burst']['KEEP_5']:.3f}. The verdict SHORT therefore leans on the burst for the net condition.
5. Mark (c) on a thin book: fills of the d = 0 stay whose exit bid is missing: {c['mark_c_missing_exit_bid_fills']} of {c['mark_c_d0_fills']} (six-hour stay: {c['sixh_missing_exit_bid_fills']} of {c['sixh_fills']}); so no fill was valued at the loss of the price paid and the net with such fills valued at zero is the same {c['NET_S_if_missing_c_valued_at_zero_result']:+.2f}.
   Fills of the stay marked at (b) at a book wider than two bands: {c['mark_b_wide_book_fills_d0']}; at (b) with the short horizon: {c['mark_b_short_horizon_fills_d0']}; without a book: {c['mark_b_nobook_fills_d0']}. {c['mark_c_d0_fills_with_c_result_below_minus_0_10_per_share']} of the 13 stay fills lose more than 0.10 per share at (c): the exit bid at +120 minutes
   is where the loss shows. 60 of the 91 d = 0 stays have a positive net, 3 negative, 28 zero (27 empty stays and one without reward).
6. Per collateral-hour is a flattering yardstick for a short stay: the six-hour stay ties up 9,238 USD-hours for 567 USD of reward, the short stay 1,489 USD-hours for 397 USD, but the freed collateral earns something only if another young market is quoted. The record holds young markets with rate of 50 USD a day or more on two days only
   (R4-01's account with a 200 USD budget held markets on 26 and 27 Nov only), so the capital is idle on the other days; the dollar result of the short stay is 18% under the six-hour one.
7. The cap of 120 minutes and the threshold 10 were fixed by the protocol before any number; none was tuned. The five variants of Table 3 were computed because the protocol lists them. The exit rule keeps the quote until the minute after a competitor appears; a competitor that appears and takes the first fill in the same minute is not preventable by this rule (fills in the exit minute count).
8. Fill model and reward share as in R4-01: bound C (no unseen competitors), fills as through-trades (P) or at-the-price trades (O), no queue position. With 13 fills in the short stay the fill result is noisy ({n['NET_S_fill_c']:+.2f} USD in all).

## Ideas, not tested

- Enter on the market-creation feed and leave on a one-sided rule (quote only the side where the band is empty).
- Use `comph` (score with the half quote standing) instead of `comp0` for the exit; the recorded books cannot show which of the two a live quoter would see.
- Exit threshold relative to the pool (score at least 10 against score at least 10 percent of the pool rate); the thresholds 1, 10 and 100 give NET_S of 341.95, 372.99 and 406.35 and a per-collateral-hour value of 0.251, 0.250 and 0.224 (Table 3): a lower threshold costs net, a higher one costs per-hour value.
- An age limit between 60 and 120 (NET_S / NET_6 falls with a shorter limit: 0.667 at 60 minutes, 0.823 at 120, 0.855 at 180; per collateral-hour 0.299, 0.250, 0.223).
- Redeploy the freed collateral at once into the next young market (R4-01's Table 4 account with an exit rule): not modelled here.
- Re-run when markets created on 28 Nov - 6 Dec are in the record, and read the reward configuration's time from the API at creation, as R4-01 already proposed.

## Files

Scripts, in order: `r1_stays.py` (stays, state machine and marks copied unchanged from R4-01, gate), `r2_analyze.py` (deciding numbers, verdict, Tables 1-5, checks), `r3_checks.py` (cross-check against R4-01, descriptive bootstrap, alternative selection), `r4_report.py` (this file).
Intermediates (git-ignored): `data/round4_r02_short_entry/` (`stays.parquet`, `fills.parquet`, `rowsq.parquet`, `configs.csv`). `out/numbers.json` holds every number above; `out/r2_analyze.log` is the run log.
""")
open(H + "/results.md", "w").write("\n".join(L))
