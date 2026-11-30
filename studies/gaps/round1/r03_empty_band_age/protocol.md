# RND1-03. Does the empty reward band last?

Common rules: `../COMMON.md`. Registry id RND1-03 (merges round-1 numbers 13, 23, 35).

## Question

The rewards account R01 takes most of its reward from market-days where nobody else stands in the reward band
(`studies/gaps/rewards_yield_map/audit.md`: 153.2 of 189.6 USD a day). Is an empty band (A) a short window after a
reward configuration starts, (B) an effect of the US holiday days 26-29 November, or (C) a lasting feature of a market?

## Data (on disk; nothing is downloaded)

- Minute tables `data/rewards_yield_map/build/min_<day>.s<k>.parquet` of 26-29 November and the other build files
  (`md_`, `prints_`, `qc_`), as written by `studies/gaps/rewards_yield_map/s4_build.py`. For 30 November (Monday) the
  minute table is built with `s4_build.py` unchanged from the extracted hours that are on disk, for the hours present.
- Reward snapshots `data/rewards_yield_map/reward_markets_*.json` (config `start_date`, `end_date`, rate) and
  `data/rewards_yield_map/gamma.json` (`createdAt`).
- Universe: the main run's (rate at least 20 USD a day, minimum two-sided quote at most 200 USD).
- For part B the coordinator may hand over a table from the live recorder on the Mac (item 5.9) when its 24 hours
  are complete. The test does not wait for it.

## Definitions

- Others' score of a market-minute: the column the main run used for "comp = 0" (the competitors' score under the
  half-band placement it chose). Before anything else the executor reproduces from the main run's tables the audit's
  figure "comp = 0 market-days carry 1,271 of 1,979 USD of net" and stops if it cannot.
- Valid minute: a minute in which the main run could place a quote. Empty minute: valid, others' score 0. Near-empty:
  score above 0 and below 10. Contested: 10 or more.
- Class of a market-day: by the same statistic of others' score that the main run used for a market-day (named in
  NOTES_IMPL.md): empty, near-empty, contested.
- Age of a minute: the minute minus the `start_date` of the reward configuration in force (the main run's choice of
  snapshot). Second clock: the minute minus gamma `createdAt`. Age classes: 0-6 h, 6-24 h, 1-3 days, over 3 days.
- Print day: the market has at least one print on that UTC day.
- Like universe: markets in the universe with at least 600 valid minutes on each of the compared days (for 30
  November: the same hours of day on every compared day, at least 60% of them valid).

## Tables (all are reported)

- T1. Share of empty and near-empty minutes by age class, for both clocks, by day and pooled, weighted by minutes and
  by reward rate.
- T2. Configurations whose start lies inside the record: time from the start until others' score first reaches 10
  and 100 (Kaplan-Meier, censored at the end of the record); the median in hours; the number of such configurations.
- T3. Persistence: of the market-days that are empty on day d and in the universe on day d + 1, the share still empty
  on d + 1, d + 2 and d + 3; the day-to-day transition matrix between empty, near-empty and contested; unweighted and
  weighted by rate.
- T4. Empty minutes in markets with no print that day against markets with prints: shares of minutes, of reward rate,
  and of the main run's account net.
- T5. Day type, in the like universe: for 26, 27, 28, 29 and 30 November the number of universe market-minutes, the
  empty-minute share, and the share of the pool that the minimal two-sided quote takes (the main run's score share).

## Decision

A. The registry claim "fresh pools are the empty ones" decides the verdict of RND1-03.
   KILL if any of: (1) in T2, with at least 30 configurations, the median time until others' score reaches 10 is
   under 1 hour (with fewer than 30 the condition is skipped and named); (2) the empty-minute share at an age under
   24 h since the configuration start is less than twice the share at an age over 24 h; (3) at least 90% of empty
   minutes are in markets with no print that day. CANDIDATE otherwise.
B. Holiday effect, reported as CONFIRMED, REJECTED or OPEN. CONFIRMED: on 30 November, in the like universe, the
   empty-minute share is below 5% or the pool share of the minimal quote is below 3%. REJECTED: both numbers on 30
   November are within 10% (relative) of their 27-29 November average. OPEN: anything else, or under 6 hours of
   30 November data.
C. Persistence label, reported: "lasting" if at least 60% of empty market-days are still empty the next day,
   "transient" if under 30%, "mixed" between; unweighted and rate-weighted.

## What each outcome means

A KILL: new pools are not chased. A CANDIDATE: the live recorder flags new configurations and the first 24 hours are
measured on paper. B CONFIRMED: R01's figures are rescaled by the ratio of 30 November to 27-29 November before any
money decision. C transient: R01's account has to select markets by what was known the day before (a new protocol).

## Traps

`start_date` shows only the last re-configuration. 26 November has fewer universe minutes (1.08 M against 1.69-1.84 M
on the other days), so days are compared in the like universe. A market with no prints makes an empty band mean less
(T4). The reward is sampled at random minutes: all valid minutes are used, never only the scored ones.
