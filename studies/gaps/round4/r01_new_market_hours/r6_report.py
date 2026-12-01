"""R4-01 step F: writes results.md from out/*. usage: python3 -I r6_report.py <start_utc> <end_utc> <sha_start_protocol> <sha_start_common2> <sha_end_protocol> <sha_end_common2>"""
import json, sys, os, pandas as pd, numpy as np
H = os.path.dirname(os.path.abspath(__file__)); O = H + "/out/"
N = json.load(open(O + "numbers.json")); X = json.load(open(O + "extra.json")); C = json.load(open(O + "checks.json")); C2 = json.load(open(O + "checks2.json"))
OD = json.load(open(O + "opening_diag.json")); AS = json.load(open(O + "T4_account_summary.json"))
t_start, t_end, ps, cs, pe, ce = sys.argv[1:7]


def md(df, fmt=None):
    fmt = fmt or {}
    cols = list(df.columns)
    out = ["| " + " | ".join(cols) + " |", "|" + "|".join("---" for _ in cols) + "|"]
    for _, r in df.iterrows():
        cells = []
        for c in cols:
            v = r[c]
            if isinstance(v, (float, np.floating)):
                f = fmt.get(c, "{:.2f}")
                cells.append("n/a" if v != v else f.format(v))
            else:
                cells.append(str(v))
        out.append("| " + " | ".join(cells) + " |")
    return "\n".join(out)


T1 = pd.read_csv(O + "T1_by_age_bucket.csv"); T2 = pd.read_csv(O + "T2_km.csv"); T3d = pd.read_csv(O + "T3_by_day.csv"); T3h = pd.read_csv(O + "T3_by_hour.csv")
T5 = pd.read_csv(O + "T5_reward_share_by_age.csv"); AP = pd.read_csv(O + "T4_account_P_by_day.csv"); AO = pd.read_csv(O + "T4_account_O_by_day.csv"); YD = pd.read_csv(O + "young_by_day.csv")
ym = pd.read_csv(O + "young_markets.csv")
fm = {"share_comp0_zero": "{:.3f}", "share_comp0_lt10": "{:.3f}", "share_comph_zero": "{:.3f}", "net_b_per_ch": "{:.5f}", "net_a_per_ch": "{:.5f}", "net_c_per_ch": "{:.5f}",
      "collateral_hours": "{:.0f}", "rows_in_tables": "{:.0f}"}
cols1 = ["bucket", "valid_minutes", "share_comp0_zero", "share_comp0_lt10", "formula_reward", "fills", "fill_result_a", "fill_result_b", "fill_result_c", "net_b", "collateral_hours", "net_b_per_ch", "net_a_per_ch", "net_c_per_ch"]
sc = lambda m, s: md(T1[(T1.model == m) & (T1.scope == s)][cols1], fm)
v = N["verdict"]
res = f"""# R4-01 First hours of new rewarded markets, recorded books of 26-29 November 2026: results

Protocol `protocol.md` (sha256 {ps} at the start, {pe} at the end), `../../round2/COMMON.md` (sha256 {cs} at the start, {ce} at the end),
`../../round1/COMMON.md` (applied, sha256 1751e69326f56dded121a7d6e128a5de1095bfd45fbae09725ff3976b11f1f38 at the start).
Start {t_start} UTC, end {t_end} UTC (both from `date -u`). Implementation decisions: `NOTES_IMPL.md` (frozen copy written before any
number: `NOTES_IMPL.frozen.md`). No host was contacted: `createdAt` was already on disk (gamma records saved by the yield map) and
all books and tables are local files.

## Verdict: {v}

The decision rule of the protocol, applied in its order (INCONCLUSIVE conditions first):

| step | condition | value | fires |
|---|---|---|---|
| INCONCLUSIVE 1 | N1 under 30 | N1 = {N['N1']} markets ({N['events_young']} events) | no |
| INCONCLUSIVE 2 | valid minutes cover under 50% of the minutes of age 0-6 h of the young set | {N['coverage_valid_minutes']:,} valid minutes of {N['coverage_den_minutes']:,} = {100*N['coverage_share']:.1f}% (see below how it splits) | no |
| INCONCLUSIVE 3 | `createdAt` missing for over 20% of the universe | {N['createdAt_missing_markets']} of {N['universe_markets']:,} universe markets = {100*N['createdAt_missing_share']:.2f}% | no |
| KILL 1 | NET6 zero or negative | NET6 = {N['NET6']:+.2f} USD (R6 {N['R6']:.2f}, F6 at mark (b) {N['F6']:+.2f}) | no |
| KILL 2 | 5th percentile of the bootstrap of NET6 over events zero or negative | p5 = {N['boot_p5']:+.2f} USD (p95 {N['boot_p95']:+.2f}; 2,000 resamples of {N['events_young']} events, seed 20261201; {100*N['boot_share_negative']:.1f}% of draws at or below 0) | no |
| KILL 3 | one event carries over 50% of the positive net | largest event {100*N['max_event_share_positive']:.1f}% of the sum of positive event nets (event {N['max_event']}) | no |
| CANDIDATE | NET6 per collateral-hour at least 3 x OLD | NET6 per collateral-hour {N['NET6_per_ch']:.5f} USD; OLD {N['OLD_per_ch']:.6f} USD; ratio {N['ratio_NET6_ch_over_OLD']:.1f} | yes |

Result: **{v}**. A CANDIDATE here permits nothing with money; it supports the live measurement of plan item 6.4, whose rules are in
`studies/gaps/rewards_live/protocol.md`.

What the verdict rests on, in plain words (all from the tables below):

- The young set is 91 markets of 50 events, all created on two days (26 Nov: 47, 27 Nov: 44; none on 28 or 29 Nov reached a rate of 50 USD a day
  inside the record). The second chronological half (28-29 Nov) therefore holds no young market: the result is two creation days, not four,
  and cannot be split out of sample.
- The reward is concentrated at the very start: the 0-2 h bucket holds {100*T5[(T5.scope=='young set')&(T5.bucket=='0-2h')].share_of_scope_total.iloc[0]:.1f}% of the young set's reward of all ages and {100*T1[(T1.model=='P')&(T1.scope=='young set')&(T1.bucket=='0-2h')].formula_reward.iloc[0]/N['R6']:.1f}% of R6; the first 30 minutes of age {100*X['R6_first_30min_share']:.1f}% of R6.
  Reward in those minutes assumes the pool was live from creation: the reward configuration carries only a start date (see untrustworthy section).
- Fills cost little at mark (b): {N['fills_6']} fills (model P) with a result of {N['F6']:+.2f} USD against {N['R6']:.2f} USD of formula reward.

## Deciding numbers (model P, the yield map's half-band placement, minimum size, both sides)

| number | value |
|---|---|
| N1 (young set) | {N['N1']} markets, {N['events_young']} events |
| R6 formula reward, age 0-6 h (bound C, no 1-USD rule) | {N['R6']:.2f} USD |
| F6 fills of those quotes at mark (b) (adjusted midpoint +24 h) | {N['F6']:+.2f} USD ({N['fills_6']} fills) |
| F6 at mark (a) (study's own: settlement or end mark) | {N['F6_a']:+.2f} USD |
| F6 at mark (c) (exit bid for the fill size at +120 min) | {N['F6_c']:+.2f} USD |
| NET6 = R6 + F6 at (b) | **{N['NET6']:+.2f} USD** |
| NET6 at (a) / at (c) (reported) | {N['NET6_a']:+.2f} / {N['NET6_c']:+.2f} USD |
| collateral-hours of those quotes | {N['collateral_hours_6']:.1f} USD-hours |
| NET6 per collateral-hour | {N['NET6_per_ch']:.5f} |
| OLD (age over 3 d, whole universe, same definitions): reward {N['OLD_reward']:.2f}, fills at (b) {N['OLD_fills_b']:+.2f} ({N['OLD_fills']} fills), collateral-hours {N['OLD_collateral_hours']:,.0f} | net {N['OLD_net']:+.2f}; per collateral-hour {N['OLD_per_ch']:.6f} |
| ratio NET6 per collateral-hour / OLD | {N['ratio_NET6_ch_over_OLD']:.1f} |
| bootstrap of NET6 over events, 5th percentile (95th) | {N['boot_p5']:+.2f} ({N['boot_p95']:+.2f}) |
| largest share of one event in the positive event nets | {100*N['max_event_share_positive']:.1f}% (top 1 / 3 / 10 events: {100*N['top1_3_10_share_positive'][0]:.1f}% / {100*N['top1_3_10_share_positive'][1]:.1f}% / {100*N['top1_3_10_share_positive'][2]:.1f}%) |
| coverage of the minutes of age 0-6 h | {100*N['coverage_share']:.1f}% ({N['coverage_valid_minutes']:,} of {N['coverage_den_minutes']:,}); {N['coverage_minutes_not_in_tables']:,} of the minutes lie in market-days that are not in the minute tables (the reward configuration starts the next day for {C2['young_first_md_day_after_created_day']} young markets, two more start their table later in the creation day), {N['coverage_rows_invalid']} rows are in the tables but invalid |
| share of `createdAt` missing in the universe | {100*N['createdAt_missing_share']:.2f}% ({N['createdAt_missing_markets']} of {N['universe_markets']:,}) |

Model O (also a trade exactly at the price), same quantities: R6 {N['O_R6']:.2f}, F6 at (b) {N['O_F6_b']:+.2f} ({N['O_fills_6']} fills), NET6 at (b) {N['O_NET6_b']:+.2f}, at (a) {N['O_NET6_a']:+.2f}, at (c) {N['O_NET6_c']:+.2f}.
Sensitivities of R6 (not deciding): one-maker bound C' {N["R6_oneMaker_C'"]:.2f}; with the 1-USD rule applied per market-day on the market-day's full-day raw sum {N['R6_after_1usd_rule_on_fullday_raw']:.2f}.

Sample sizes. Young set: {N['N1']} markets, {N['events_young']} events, 65 market-days with minutes of age 0-6 h (64 with a quoted minute), 2 creation days. Universe: {N['universe_markets']:,} markets,
4,637 market-days, 4 calendar days (26-29 Nov). Fills in the universe: 5,565 (P) and 8,674 (O), reproducing the yield map's counts exactly.

Chronological halves (NET6 by the day of the minute / fill): 26-27 Nov: R6 {N['half_h1_26_27']['R6']:.2f}, F6 {N['half_h1_26_27']['F6']:+.2f}, NET6 {N['half_h1_26_27']['NET6']:+.2f} ({N['half_h1_26_27']['fills']} fills);
28-29 Nov: no young market, nothing to report ({N['half_h2_28_29']['fills']} fills). By day of minute: see `out/young_by_day.csv`:

{md(YD)}

NET6 without the top event {X['NET6_without_top_event']:+.2f} (top event {X['top_event_net']:+.2f}); without the top 3 events {X['NET6_without_top3_events']:+.2f}. Share of R6 in the top 1 / 3 / 10 markets:
{100*X['R6_share_top1_3_10_markets'][0]:.1f}% / {100*X['R6_share_top1_3_10_markets'][1]:.1f}% / {100*X['R6_share_top1_3_10_markets'][2]:.1f}%. Of 64 young markets with a quoted minute in age 0-6 h, {X['n_markets_net_positive']} have a positive and {X['n_markets_net_negative']} a negative NET6 (`out/young_market_net6.csv`).

## Table 1. By age bucket (model P)

Valid minutes = rows of the yield map's minute tables with `valid_q`; shares of minutes with the competitors' score (column `comp0`, at the t_m + 30 s sample, our quote at the best
bid) equal to zero and under 10 are over scored minutes (`valid_s`, `comp0` not missing). Fill results are in USD at marks (a), (b), (c); net = formula reward + fill result at (b);
collateral-hours = sum of the quote's capital in use / 60. Whole universe (all markets with a `createdAt`):

{sc('P', 'universe')}

Young set only:

{sc('P', 'young set')}

Model O (fills also at the price), young set only:

{sc('O', 'young set')}

Model O, whole universe:

{sc('O', 'universe')}

(`out/T1_by_age_bucket.csv` also has the rows in tables, the share of `comph` zero and the same for both models.)

## Table 2. Time from creation to the first scored minute with the competitors' score at least 10 and at least 100 (Kaplan-Meier, young set)

Origin = `createdAt`. Time = minute - `createdAt`; for the 25 markets whose table starts a day later it is an upper bound. Every market reached both thresholds inside the record, so nothing is censored. q25 / median / q75 = the first time
the survival curve is at or below 0.75 / 0.5 / 0.25, in hours.

{md(T2, {'q25_h_time_S_le_0_75': '{:.2f}', 'median_h': '{:.2f}', 'q75_h_time_S_le_0_25': '{:.2f}'})}

## Table 3. Young markets created per day and per UTC hour (rate at least 50 USD a day at the first valid minute), sum of their rates

By day:

{md(T3d, {'rate_sum': '{:.0f}'})}

By UTC hour of creation (`out/T3_by_day_hour.csv` has day x hour):

{md(T3h, {'rate_sum': '{:.0f}'})}

## Table 4. A 200 USD account that re-picks young markets every full hour (no look-ahead)

Rules in NOTES_IMPL.md choice 13: at each full hour the candidates are young markets of age 0-6 h with a quoted minute in the previous hour, ranked by that hour's formula reward per
collateral-hour, minimum quotes, markets with unpaired inventory first and no re-entry on a filled side, budget 200 USD, no compounding. The account held markets only on 26 and 27 Nov (no young market of age under 6 h afterwards), so the
daily mean over 4 days halves what a day with young markets gives. Model P:

{md(AP, {'collateral_hours': '{:.0f}'})}

Model O:

{md(AO, {'collateral_hours': '{:.0f}'})}

Mean per day over the 4 days (P): reward {AS['P']['reward']:.2f}, fills at (a) / (b) / (c) {AS['P']['fill_a']:+.2f} / {AS['P']['fill_b']:+.2f} / {AS['P']['fill_c']:+.2f}, net at (a) / (b) / (c) {AS['P']['net_a']:+.2f} / {AS['P']['net_b']:+.2f} / {AS['P']['net_c']:+.2f} USD
({AS['P']['hours_with_a_market']} hours with at least one market held, {AS['P']['market_hours']} market-hours, mean budget used while holding {AS['P']['mean_budget_used_when_held']:.0f} USD).
Model O: reward {AS['O']['reward']:.2f}, net at (a) / (b) / (c) {AS['O']['net_a']:+.2f} / {AS['O']['net_b']:+.2f} / {AS['O']['net_c']:+.2f} USD. Reward after the 1-USD rule (per market-day) {AS['P']['reward_after_1usd_rule']:.2f} (P).
No verdict is attached. Fills of the account: `data/round4_r01_new_market_hours/account_fills_*.csv` (git-ignored).

## Table 5. Share of the total formula reward of the minimal quote by age bucket (model P)

{md(T5, {'share_of_scope_total': '{:.3f}'})}

The paper night of the other window put 95% of its reward in markets created less than six hours before the window; here, in the recorded days, the markets of age under 6 h hold
{100*T5[(T5.scope=='universe')&(T5.bucket.isin(['0-2h','2-6h']))].share_of_scope_total.sum():.1f}% of the universe's formula reward (the universe reward is dominated by the very many older market-minutes) and
{100*T5[(T5.scope=='young set')&(T5.bucket.isin(['0-2h','2-6h']))].share_of_scope_total.sum():.1f}% of the young set's reward over all of its ages.

## Table 6. What a visible quote would change and the record cannot show

The books are recorded without our quote, so the competitors' score of the formula is a bound taken from other people's resting orders; a quote that is visible changes what others do
(a market maker arriving in the first minutes may join or stay away, and at the start of a market a resting quote may be picked off by informed or fast takers more often than the
through-trade rule of models P and O lets it be), the queue position is not recorded, and the first minutes of a market are exactly when the recorded book is thinnest, so the share
under bound C is closest to 1 where it is least testable. The record also cannot show whether the quote could have been placed within minutes of creation (the model quotes at the first valid
minute, median 0.05 h after `createdAt`), whether the reward pool was actually live in the first hours of the day of its start date, and whether a small new account is paid as configured. Only a
funded live measurement can read those; this test provides no number for them.

## What would make this untrustworthy (checks done)

1. Look-ahead in the choice of markets or sides. Sides and prices at minute t use the book at t (the yield map's code, reproduced to the fill: 5,565 fills for halfP and 8,674 for halfO, same totals of reward and fill result as `variants.csv`).
   Table 4 ranks by the previous hour only. The young set itself is chosen with reward rates read from the snapshots of 27 Nov 15:40 and 30 Nov 20:49 UTC, i.e. after the window: a market that never got a reward, got one under 50 USD, or
   closed before 30 Nov 20:49 is not in the set. A live quoter would see the pool of a market at creation through the API, so the rate is not hindsight, but which markets kept a pool is, and markets whose pool was removed early are invisible (survivorship).
2. `createdAt` later than the first recorded book: 0 young markets and 0 universe markets have a valid minute before `createdAt`; {C['rows_negative_age_universe']:,} table rows have a negative age (all invalid and unquoted: valid {C['rows_negative_age_valid_q']}, quoted {C['rows_negative_age_quoted']}).
   Median first valid minute of a young market is {C['young_first_valid_age_hours_quantiles'][3]:.2f} h after `createdAt`; {C['young_first_valid_age_lt_6h']} of 91 young markets have their first valid minute inside age 6 h (the other {91-C['young_first_valid_age_lt_6h']} have a later first valid minute, {C2['young_first_md_day_after_created_day']} of them because the table starts the next day).
   The snapshot's own `created_at` was compared for {X['snapshot_created_at_compared']} young markets (the others are not in the 30 Nov snapshot): {X['snapshot_created_at_diff_gt_60s']} differ by more than a minute, all by more than an hour; median difference -1.9 s. Those markets are used as given.
3. Frozen recordings (liveness rule of the yield map = the quality gate `valid_q`: rebuilt best prices equal the feed's). {N['coverage_rows_invalid']} of {N['coverage_rows_in_tables_0_6h']:,} young rows of age 0-6 h are invalid (no quote, no reward there). The gate cannot tell a frozen book from a quiet one: {C['young_markets_with_zero_prints_in_0_6h_rows']} of the {C['young_markets_with_rows_0_6h']} young markets with rows in age 0-6 h have no print at all in those hours.
   NET6 over the {X['n_markets_with_prints']} young markets with at least one print in age 0-6 h: {X['NET6_markets_with_prints_in_0_6h']:+.2f} USD, {X['NET6_per_ch_markets_with_prints']:.5f} per collateral-hour (still {X['NET6_per_ch_markets_with_prints']/N['OLD_per_ch']:.0f} x OLD). The yield map's own tape check found no sampled market-day with fewer archive prints than API trades.
4. One day or one event carrying the total. Two creation days: NET6 {YD.NET6.iloc[0]:+.2f} (26 Nov) and {YD.NET6.iloc[1]:+.2f} (27 Nov), the larger day is {100*N['max_day_share_of_NET6']:.1f}% of NET6. The top event is {100*N['max_event_share_positive']:.1f}% of the positive net; NET6 stays positive without the top 3 events ({X['NET6_without_top3_events']:+.2f}).
   Twenty of the 91 young markets, the ones with the largest pools (rates 360, 400 and 960 USD a day), were created in two minutes of 26 Nov (00:47: 6 markets at 400; 02:27: 7 at 360 and 7 at 960, in two events), so the set is clustered in time and in kind; the event bootstrap treats events, not those minutes, as independent.
5. Fills marked at a midpoint of a book wider than two bands: {N['fills6_wide']} of {N['fills_6']} young fills in age 0-6 h at mark (b); net without them {N['NET6_b_without_wide']:+.2f} (the two fills together {N['F6_b_wide_only']:+.2f}); sensitivity only. In the whole universe {N['fills_all_wide']:,} of {N['fills_all']:,} fills (P) are marked at such a book.
   Marks that could not be computed: young fills at (b) not replayed {N['fills6_norep_b']}, without any valid book {N['fills6_nobook_b']}, at (c) without a valid exit book {N['fills6_missing_c']}, short horizon ({N['fills6_short_horizon']} young; {N['fills_all_short']:,} of {N['fills_all']:,} universe fills used the last recorded midpoint because the record ends at 30 Nov 05:00); universe: (b) no valid book {N['fills_all_nobook_b']}, (c) missing {N['fills_all_missing_c']} (valued at the loss of the price paid).
6. The reward configuration has a date, not a time. For {C2['young_config_start_vs_created_day']['start_eq_created_day']} of 91 young markets the configuration's `start_date` equals the creation day (the pool is taken as live from 00:00 of that day by the yield map's rule), for {C2['young_config_start_vs_created_day']['start_gt_created_day']} it is a later day (they have no minutes of age 0-6 h in the tables), none earlier.
   Whether the pool was really live in the first minutes cannot be read from the record. A descriptive check, not a variant of the verdict: NET6 from age 30 min on {X['NET6_age_ge_30min']:+.2f} ({X['NET6_per_ch_age_ge_30min']:.4f} per collateral-hour), from age 60 min on {X['NET6_age_ge_60min']:+.2f} ({X['NET6_per_ch_age_ge_60min']:.4f}); both would still exceed 3 x OLD ({3*N['OLD_per_ch']:.5f}).
   Also: of the {C2['window_created_candidates']} candidate markets created in the window, {C2['window_candidates_by_status']['in_tables_rate_ge50']} have a rate of at least 50 at the first valid minute, {C2['window_candidates_by_status']['in_tables_rate_lt50']} are below 50; none was lost to the 200-USD cost test.
7. Replay of the books for marks (b) and (c). The minute tables hold no adjusted midpoint, so it was rebuilt with `s4_build.py`'s replay code (`r2_replay.py`). Agreement with the yield map's tables on {X['consistency_rows_compared']:,} compared rows: valid flag {100*X['valid_agree_share']:.2f}%, best bid {100*X['bb_agree_share_where_both_valid']:.2f}%, best ask {100*X['ba_agree_share_where_both_valid']:.2f}% where both are valid.
   The disagreements ({X['valid_table_not_valid_replay']:,} rows, valid in the table and not in the replay) are all on 26 Nov in markets that existed before the record: the file `ext/opening.parquet` has book as-of times from 2026-11-26 22:46 to 2026-11-27 12:00 UTC (not the start of 26 Nov) and was rewritten at 21:04:34 UTC on 30 Nov, after the day-26 build; the day-26 table was therefore built from an
   earlier version that is not on disk. For markets created inside the record I start the 26 Nov replay from an empty book (a market cannot have a book before it exists); then the young markets agree with the table on 100% of their day-26 valid flags. For older markets the current opening file is used and day-26 marks (c) of {OD['fills_P_c_mark_on_day26_in_opening_markets']} fills are exposed (valued {OD['pnl_c_of_those']:.0f} USD of the {OD['pnl_c_all']:,.0f} USD total (c) result of the universe; {OD['of_which_young']} of them are young-market fills, which are not affected after the empty start).
   Mark (b) of day-26 fills falls on 27 Nov or later and is not affected. The deciding numbers were identical before and after this fix (`out/numbers_first_run.json` against `out/numbers.json`).
8. Fill model. Models P and O bracket the queue; with 67 / 96 young fills the fill result is noisy. The reward share uses the pessimistic bound C (no competitor orders that I cannot see).

## Ideas, not tested

- Detect the new market through the market-creation feed and quote inside the first minute; the record starts our quote at the first valid minute after creation (median 3 minutes), the first 30 minutes hold {100*X['R6_first_30min_share']:.0f}% of R6.
- A rule that only quotes where the competitors' score is zero at the sample and leaves when it passes 10 (the Kaplan-Meier median for 10 is {T2.median_h.iloc[0]:.1f} h, for 100 {T2.median_h.iloc[1]:.1f} h).
- Whether the rate of a market at creation predicts the time to the first competitor (rates of 960 versus 50).
- Re-run the test once markets created on 28 Nov - 6 Dec are in the record (the present record has none above 50 USD a day after 27 Nov), and once the reward configuration times are read live.
- Read the reward configuration's creation time from the API at creation in the paper quoter, to close the date-only start gap.

## Files

Scripts (order): `r1_fills.py` (fills and per-minute reward rebuilt with the yield map's state machine), `r2a_worklist.py`, `r2_replay.py` (books for marks), `r3_analyze.py` (marks, deciding numbers, Tables 1-5), `r4_checks.py`, `r5_extra.py`,
`r5b_diag.py` / `r5c_open.py` (replay versus table), `r6_report.py` (this file). `explore1.py` is the pre-notes counting. Tables in `out/`: `numbers.json`, `T1_by_age_bucket.csv`, `T2_km.csv`, `T3_*.csv`, `T4_*`, `T5_reward_share_by_age.csv`,
`young_markets.csv` (one row per young market), `young_fills_P.csv` and `young_fills_O.csv` (one row per fill of young markets, all ages; `age_min` between 0 and 360 are the age 0-6 h fills), `events_young.csv`, `young_by_day.csv`, `young_market_net6.csv`, `checks*.json`, `extra.json`, `opening_diag.json`.
Large intermediates (fills with all marks, per-row rewards, replayed books): `data/round4_r01_new_market_hours/` (git-ignored).
"""
open(H + "/results.md", "w").write(res)
print(len(res))
