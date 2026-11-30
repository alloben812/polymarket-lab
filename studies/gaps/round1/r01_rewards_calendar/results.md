# RND1-01. Rewards: no quotes around scheduled information. Results

Executor: one agent, 2026-11-30, 23:02 UTC to the time of the end hashes at the bottom (all clock times from `date -u`).
Frozen rules: `../COMMON.md` and `protocol.md` (sha256 at start and at end are at the bottom; neither was edited).
Implementation choices: `NOTES_IMPL.md` (written before any D1, D2 or D3 number; one amendment at 23:12 UTC before the first
deciding number, and a labelled post-hoc section at 23:16 UTC after the first full run). Code: `c1_gamma_extra.py` (extra gamma
fields), `c2_calendars.py` (calendars), `c3_account.py` (the account of `rewards_yield_map/s5_sim.py` with a quote mask and
the two audit stresses), `c4_run.py` (checks, choice, deciding numbers, tables), `c5_diag.py` (post-hoc diagnostics),
`c6_tables.py`. Small tables: `out/*.csv`, `out/all_results.json`.

## Verdict: INCONCLUSIVE

Under the protocol's own rule the calendars of 66.2% of the fill loss (model P; 62.4% model O) could not be built in this run,
and 25% is the limit. That loss is one market family with a station-less calendar: the Hong Kong lowest-temperature buckets
(resolved on the Hong Kong Observatory, no ICAO station in `resolutionSource`, no observation table in the lab).
On the calendars that could be built, one kill condition fires and two do not. They are listed here, each with its value.

| condition (28-29 November, chosen widths `default / start`, ties on 26-27) | value | fires |
|---|---|---|
| D1, share of the fill loss inside windows (KILL if below 50%), model P | **0.00%** (0.00 of 185.32 USD of negative fills); model O 0.00% (0.00 of 199.92) | **yes** |
| D2, share of quoted minutes inside windows (KILL if 15% or more), model P | **0.19%** (30 of 16,167 quoted market-minutes); model O 0.19% (30 of 16,215) | no |
| D3, gated account net per day under (a)+(b) (KILL if at or below 0), P | **+3.81 USD** a day | no |
| D3, same, O | **+3.42 USD** a day | no |
| INCONCLUSIVE: calendar exists but not built, share of fill loss (limit 25%), P | **66.2%** (122.60 of 185.32 USD); O 62.4% | **yes** |

Which label wins is a reading, and I say it: the protocol states no precedence. I put in NOTES_IMPL before computing:
D2 at 15% or more would be a KILL regardless (more calendars can only add windows); otherwise an unbuilt share above 25%
makes the verdict INCONCLUSIVE; only then D1 and D3 can kill. D1 = 0% is a KILL on the built calendars but it is not
a reading of "the calendar gate fails", because the largest loss sits where no calendar exists in the lab. If a reader
instead counts the Hong Kong market as "no calendar" (never gated), the same numbers give **KILL on D1** (0.00% against 50%).
Why I do not read it that way: the protocol names the station's routine observation minutes as the calendar for temperature,
the station exists (Hong Kong Observatory), only the lab's table is missing.

What bounds the open part, with hindsight, from the actual fills (`out/unbuilt_fill_loss_by_minute_P.csv`, `c5_diag.py`
output; descriptive, not a variant, no rule chosen from it): the 12 losing fills of the unbuilt markets fall on 12 different
minutes of the hour. The best one 15-minute window per hour captures at most 29.8% of the whole account fill loss (P; 32.3% O);
the best two windows per hour at most 51.7% (P; 48.5% O). The part of the loss in markets without any calendar (rules name no
time: a Fear and Greed index market 23.3%, elections 6.3%, geopolitics 3.3%) is 33.0% (P) and can never be inside a window.
So D1 could only have reached 50% under the best possible hindsight half-hourly calendar for Hong Kong; with an hourly
calendar it cannot.

Secondary labels: `D1-on-built-calendars: fires (0%)`; `D2: passes (0.19%)`; `D3: positive but not attributable to the gate`
(see "What would make this untrustworthy", item 2); `INCONCLUSIVE rule: fired by Hong Kong temperature`; `sample: 10 markets, 7 events
with fill loss, 2 calendar days, 48 (P) / 61 (O) fills`.

## Sample

| item | value |
|---|---|
| universe (main run, 26-29 Nov) | 1,383 markets, 4,637 market-days, 448 events; 28-29 Nov: 2,539 market-days, 427 events |
| the account, 28-29 Nov, ungated, no stress (reproduces the main run: P +163.65, O +162.05 USD a day) | 10 markets, 16 market-days, 2 calendar days, 48 (P) / 61 (O) fills |
| gamma events with a negative fill (28-29, P) | 7; the biggest carries 62.5% of the fill loss, top 3 89.5%, top 10 100% (only 7 exist) |
| calendar coverage of the 1,383 markets (`out/calendar_markets.csv`) | temperature: 164 built, 18 not built; economics: 7 built, 144 no event time; counters/box office: 17 built, 32 no event time; esports/sports props with a gamma start: 1 built; all other families: 1,000, no calendar |
| not processed | 8 universe markets absent from the extra gamma pull (family "unknown", never quoted by the account); no archive hour was re-read (the main run's minute tables are used) |

Reproduction check before any gated number (`out/repro_check.csv`): the ungated account of `c3_account.py` equals
`rewards_yield_map/out/account.json` on every line (P/O, 26-27 and 28-29: USD a day, reward, fill result, fills, markets, market-days).

## Calendars

Built from the lab's `routine_times.json` (46 stations, minute pattern of the hour; the same pattern holds on the nine US stations of
`gaps_weather_obs` for 20-28 November, checked), the lab's release calendar (no row falls in 26-29 November, 0 hits), and gamma fields
(`endDate` equal to a clock time that the rules name, daily 10:00 ET for the AAA gas "any date" markets, `gameStartTime`).

| family (main run's name) | markets | calendar built | not built (status U) | no event time (status V) | share of the fill loss, 28-29, P (O) |
|---|---|---|---|---|---|
| weather-temperature | 182 | 164 (stations with a lab table) | 18: Hong Kong 10, Tel Aviv 4, Moscow 3, Mexico City 1 | 0 | built 0.0%; **not built 66.2% (62.4%)**, all of it Hong Kong |
| economics | 151 | 7 (gas "any date" markets and one-date gas buckets, Core PCE, Fed odds) | 0 | 144 (ship transit counts, Fear and Greed, rates, ...) | built 0.9% (0.8%); no event time 23.3% (21.6%), mostly the Fear and Greed market |
| counters | 49 | 17 (Elon Musk and Trump post counters, noon ET) | 0 | 32 (box office weekends with a placeholder end date, MrBeast, month counts) | 0.0% |
| esports / sports props (gamma `gameStartTime`) | 1 market in the whole universe (a chess game) | 1 | 0 | all the esports and futures markets have no gamma start | 0.0% |
| every other family | 1,000 | none by protocol | n/a | n/a | elections 6.3%, geopolitics 3.3% |

Families whose calendar exists but I could not build (category U for the 25% rule): temperature markets without a lab station table,
listed above. Families with no event second in the lab or gamma (category V, not U): economics/counters markets named in the table,
and every esports market (gamma has no start for them). The classification of the Fear and Greed market as V and of Hong Kong as U is
my reading. Moving the Fear and Greed market into U as well would only raise the U share (to 89.5%); it cannot lower it.

Windows as run: minute rule of NOTES_IMPL (a minute is gated when it overlaps [event - 5 min, event + 10 min); an hourly :51 station
gates minutes :46 to :00, 15 of 60). Example checks: the gas market `144` is gated 14:55-15:09 UTC on each of the four days; the New York
airport station (:51) is gated on minutes 46-60 of every hour (`c2_calendars.py`, direct print).

## The choice, 26-27 November (model P, stress (a)+(b)), `out/choice_26_27.csv`

| widths: symmetric groups / start group | net per day under (a)+(b), P | reward a day | fill result a day | fills | market-days |
|---|---|---|---|---|---|
| narrow (-2,+5) / start | -8.71 | 2.00 | -10.71 | 25 | 16 |
| narrow / start - 10 min | -8.71 | 2.00 | -10.71 | 25 | 16 |
| default (-5,+10) / start | -8.71 | 2.00 | -10.71 | 25 | 16 |
| default / start - 10 min | -8.71 | 2.00 | -10.71 | 25 | 16 |
| wide (-10,+20) / start | -8.71 | 2.00 | -10.71 | 25 | 16 |
| wide / start - 10 min | -8.71 | 2.00 | -10.71 | 25 | 16 |
| ungated, same stresses | -8.71 | | | | |

All six tie exactly: on 26-27 November the account under (a)+(b) holds no market that a built calendar touches (its eight markets are geopolitics questions "will Trump speak to X" and one about a Crimean Bridge strike, a Democratic 2028 odds bucket, a finance and a culture question: all of them "no calendar"). The tie goes to the default, `default / start`. The choice step
therefore carries no information about window width. Nothing from 28-29 November was read before the choice.

## Deciding numbers by width, 28-29 November (`out/widths_28_29.csv`)

Report only: the chosen row is `default / start`.

| widths (sym / start) | D1 P | D1 O | D2 P | D2 O | D3 P | D3 O | gated, no stress P | gated, no stress O | raw reward inside windows USD/day (ungated P) | fill loss avoided USD/day (ungated P) | D2 over all quotable universe minutes |
|---|---|---|---|---|---|---|---|---|---|---|---|
| narrow / start | 0.00% | 0.00% | 0.09% | 0.09% | +0.23 | +13.54 | 143.87 | 143.99 | 0.12 | 0.00 | 1.29% |
| narrow / start-10 | 0.00% | 0.00% | 0.09% | 0.09% | +0.23 | +13.54 | 143.87 | 143.99 | 0.12 | 0.00 | 1.29% |
| **default / start (chosen)** | **0.00%** | **0.00%** | **0.19%** | **0.19%** | **+3.81** | **+3.42** | 138.48 | 138.59 | 0.25 | 0.00 | 2.76% |
| default / start-10 | 0.00% | 0.00% | 0.19% | 0.19% | +3.81 | +3.42 | 138.48 | 138.59 | 0.25 | 0.00 | 2.76% |
| wide / start | 0.00% | 0.00% | 0.37% | 0.37% | +3.81 | +3.42 | 138.53 | 138.65 | 0.51 | 0.00 | 5.53% |
| wide / start-10 | 0.00% | 0.00% | 0.37% | 0.37% | +3.81 | +3.42 | 138.53 | 138.65 | 0.51 | 0.00 | 5.53% |

The ungated account for reference (28-29, USD a day, P / O): no stress +163.65 / +162.05; stress (a) alone +66.28 / +54.30; stress (b)
alone +15.15 / +16.09; (a)+(b) **-6.63 / -4.61** (the audit's -6.6 / -4.5). Gated (chosen widths): (a) alone +93.68 / +90.89;
(b) alone +17.96 / +17.57; (a)+(b) +3.81 / +3.42; no stress +138.48 / +138.59.
The start-group widths and the +-15 minute shift of start times change nothing (one market in the universe has a gamma start;
the account never holds it): D1/D2/D3 at shift -15, 0, +15 are identical (`out/start_shift.csv`).

### Reward lost and fill loss avoided (USD a day, 28-29, chosen widths)

- First order, from the ungated account (no reallocation): raw reward earned in gated minutes 0.25 a day (P and O); fill loss in gated
  minutes **0.00** a day (nothing was filled in a gated minute). The gate would have cost 0.25 USD a day and avoided 0 USD a day.
- Difference of the two accounts (gated minus ungated, no stress, with the reallocation the account's own logic does):
  net -25.17 (P) / -23.45 (O); reward -20.94 (P) / -19.52 (O); fill result -4.23 (P) / -3.93 (O). This is mostly path noise:
  the gas market is dropped at 14:55 on each day and its slot is taken by another market (reading A of NOTES_IMPL). With the slot kept
  through the gated minutes (reading B, post-hoc, `out/reading_B_hold.csv`) the gated no-stress net is 163.40 (P) / 161.80 (O),
  i.e. -0.25 against ungated, which is the first-order figure.

### By family, 28-29, chosen widths, model P unless said (`out/by_family_chosen.csv`)

| family | quoted minutes | D2 | fill loss USD | inside windows USD | D1 | ungated net USD a day (P) | D3 USD a day P | D3 USD a day O |
|---|---|---|---|---|---|---|---|---|
| economics | 6,361 | 0.47% | 44.84 | 0.00 | 0.0% | +82.16 | +4.35 | +3.47 |
| elections | 7,701 | 0.00% | 11.68 | 0.00 | 0.0% | +73.70 | -0.92 | -0.43 |
| geopolitics | 266 | 0.00% | 6.20 | 0.00 | 0.0% | +3.45 | 0.00 | 0.00 |
| weather-temperature (calendar not built, hence never gated) | 1,839 | 0.00% | 122.60 | 0.00 | 0.0% | +4.34 | 0.00 | 0.00 |
| culture-other, finance-earnings | 0 (not held in the ungated account) | | | | | 0.00 | +0.78 / -0.40 | +0.78 / -0.40 |

The group "no calendar" on its own (never gated; `out/by_group_ungated.csv`, ungated, P): 11,198 quoted minutes, fill loss 61.08 USD (33.0%
of the total), reward after the 1-USD rule 241.43 USD over the two days. Built economics markets: 3,130 quoted minutes, fill loss 1.64,
reward 111.20. Not-built temperature: 1,839 minutes, fill loss 122.60, reward 26.56.

### Halves (`out/halves.csv`)

| day | model | D1 | fill loss USD | D2 | quoted minutes | D3 (a)+(b) USD a day |
|---|---|---|---|---|---|---|
| 28 Nov | P | 0.00% | 170.14 | 0.19% | 7,913 | +4.95 |
| 29 Nov | P | 0.00% | 15.18 | 0.18% | 8,254 | +2.68 |
| 28 Nov | O | 0.00% | 174.58 | 0.19% | 7,893 | +4.16 |
| 29 Nov | O | 0.00% | 25.34 | 0.18% | 8,322 | +2.68 |

91.8% of the P fill loss (170.14 of 185.32) is on 28 November.

### Concentration and interval

Share of the fill loss by gamma event: top 1 62.5%, top 3 89.5%, top 10 100% (7 events with a negative fill). Bootstrap of D1 over events (2,000 draws,
seed 7, percentiles 5 and 95): [0%, 0%] (degenerate: no event has any loss in a window). Not asked by the protocol; information only.

### Liveness (COMMON.md)

The main run's quote needs `valid_q`; fills come only from archive prints. Extra restriction to market-minutes with at least one archive print
in the preceding 6 hours: D2 0.14% (P), D1 0.00% (P). D3 was not re-run under this restriction (it would be a different account).

## What would make this untrustworthy

1. **Reproduction.** Checked: ungated `c3_account.py` equals the main run's account to the cent on all four lines. The two audit stresses
   reproduce the audit's ungated figures: (a) alone P +66.28 / O +54.30 (audit +66.2 / +54.4); (b) with the settlement/end-mark side P +15.15 / O +16.09
   (audit +15.2 / +16.1); (a)+(b) -6.63 / -4.61 (audit -6.6 / -4.5).
2. **D3 does not measure the gate.** The gate touches 30 of 16,167 quoted minutes (the gas markets only), yet D3 moves from -6.63 / -4.61 (ungated) to
   +3.81 / +3.42 (gated), and across widths and readings it ranges from -13.17 to +13.54 (`out/widths_28_29.csv`, `out/reading_B_hold.csv`). The cause, from
   `out/path_comparison_ab_P.csv`: under (a)+(b) the ungated account holds six temperature markets: five lose 8.79, 13.40, 2.20, 11.89 and 2.97 USD (39.25 in total) and one gains 18.73; with the gate, those markets are gated every hour, are not candidates at the first minute of the run (the capital is allocated
   once, no eviction in the main logic), and other markets take the capital. D3 positive here means "a different set of ten markets", not "the gate
   avoided losses". D1 = 0% says the same in the right unit: no loss fell in a window.
3. **Where the loss is.** 66.2% of the P fill loss is one Hong Kong lowest-temperature bucket (17 fills) on 28-29 November, 12 losing fills of the not-built
   markets; the Fear and Greed market adds 23.3%. The sample is 7 events. A different two days would give a different D1.
4. **Calendar rules are mine where the protocol is silent** (NOTES_IMPL): routine minutes = minutes with a report in at least 50% of the hours of the lab file
   (14 days of October; stability checked on 9 US stations for 20-28 November, identical); event second = gamma `endDate` only when the rules name that
   clock time; box office weekends and ship counts have no event second in the lab or gamma and are never gated. With a calendar for them the D1 numerator could
   only rise, but 23.3% (Fear and Greed) plus 9.6% (elections, geopolitics) of the loss is in markets for which I know of no scheduled information time at all.
5. **Fills valued with hindsight.** The loss per fill is valued at settlement or the end mark, as in the main run (fine for loss accounting, never used to choose
   windows; the choice step uses only 26-27 and ties).
6. **Inherited from the main run and its audit:** model upper bound, stale rates on markets no longer on the reward list, queue position, empty bands.
   The audit's expectation for the live account is about +10 USD a day, not +160; the gated account here is no better than that.
7. **Single process, no external request except gamma** (UA `research-probe/1.0`, 0.6 s between requests, about 140 requests (70 pages, closed false and true), no 429, no 403, no error line in the log). Nothing downloaded from the archive.

## Deviations from the protocol, and readings

- Verdict precedence (D2 first, then the unbuilt share, then D1 and D3): my reading; D1 = 0% alone would read as KILL.
- D1 and D2 are taken for model P (the choice model), O is printed next to them; both sides of every threshold agree.
- Gated minute = the market leaves the account's universe for that minute (a held market is dropped, its inventory locked, picked first on return). A "hold the
  slot" reading was run after the first result as a labelled sensitivity (D3 identical at default and wide widths, different at narrow).
- Stress (b) uses the audit's settlement/end-mark side (`adverse`), not the 120-minute side (`adv120`), which was not run.
- Widths are chosen as one common symmetric width for the three symmetric groups and one start width; all six combinations tie on 26-27.
- Daily gas events only for markets whose rules say "for any date" (amended before the first deciding number).
- Category U for the 25% rule = temperature markets with no station table; everything else without an event time is category V.
- NOTES_IMPL gained a post-hoc section after the first full run; it decides nothing.

## Ideas, not tested

- Build the Hong Kong Observatory calendar (hourly readings, daily extract timing) from the public source and re-run D1: the only family on which the question can still turn.
  Hindsight bound above: one window per hour cannot reach 50%, two per hour barely can.
- A universe-level D1: run the half-band quoter over every universe market-day (not only the 10-market account) and take the fill loss inside windows;
  the 10-market account is too small to answer the question the title asks.
- Calendars for the box office weekends (Monday actuals), the weekly ship-transit counts, the Fear and Greed close, earnings releases (the lab has `earnings_release_race`).
- Replace "gate at a scheduled second" by "gate after a large mid move" (the Hong Kong fills cluster on a few hours): a different protocol.
- Re-run the account with hourly re-selection (eviction) so that a gated market can come back to its slot.

## Hashes and clock

- Start (23:02:22 UTC): COMMON.md 1751e69326f56dded121a7d6e128a5de1095bfd45fbae09725ff3976b11f1f38; protocol.md 89760bbbefb68b0864dbce1c7d73769fd16f88ea7d4bc219693f7921bc778302.
- End: see the line appended below by the executor from `sha256sum` and `date -u`.
- End (Mon Nov 30 23:22:26 UTC 2026): COMMON.md 1751e69326f56dded121a7d6e128a5de1095bfd45fbae09725ff3976b11f1f38; protocol.md 89760bbbefb68b0864dbce1c7d73769fd16f88ea7d4bc219693f7921bc778302. Both equal the start hashes.
- Time spent: about 21 minutes of the 120. After the last edit (paths made relative to the script) `c2`, `c4_run` and `c5_diag` were re-run; `widths_28_29.csv` and `calendar_markets.csv` are byte-identical to the first run.
