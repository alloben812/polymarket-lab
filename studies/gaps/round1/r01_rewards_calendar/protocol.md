# RND1-01. Rewards: no quotes around scheduled information

Common rules: `../COMMON.md`. Registry id RND1-01 (merges round-1 numbers 11 and 33).

## Question

Does most of the fill loss of the rewards account R01 fall into short windows that are known in advance, so that
pulling the quotes there leaves a positive account under the audit's stresses?

## Data (on disk)

- The main run: `studies/gaps/rewards_yield_map/` (`s5_sim.py`, `s8_tables.py`, `out/account_fills_choice_P.csv`,
  `_O.csv`, `out/account_reward_*.csv`, `out/tapecheck_md.csv`), the minute tables in `data/rewards_yield_map/build/`,
  and the audit's stress code in `studies/gaps/rewards_yield_map/audit/`.
- Calendars. (i) Temperature markets: the routine observation minutes of the market's station, from the lab's weather
  studies (`studies/gaps/weather_observation_gap/`, `studies/gaps/weather_rewards_quoting/`) and their public source.
  (ii) Economics: the release second from the lab's calendars (`studies/gaps/econ_release_lag/`,
  `studies/gaps/sched_numbers_census/`) and gamma. (iii) Esports and sports props: gamma `gameStartTime`.
  (iv) Counters and box office: the publication time named in the market's rules, where the lab already has it.
  (v) Every other family: the group "no calendar", never gated.
- New requests: only gamma fields of universe markets that are missing on disk.

## Rule

- Account: the main run's account at 200 USD, with its placement and its choice of markets, fill models P and O.
- Windows with no quote. Economics, counters, box office: [event - 5 min, event + 10 min]. Temperature: [observation
  minute - 5 min, + 10 min] for every routine observation. Esports and sports props: from the scheduled start until
  the market closes.
- Other widths, for the choice only: (-2, +5) and (-10, +20) minutes for the first two groups; the scheduled start
  minus 10 minutes for the third.
- Gated account: `s5_sim.py` is re-run with a quote mask, so that no score is earned and no fill happens in a gated
  minute and everything downstream follows the main run's logic. Deleting rows from the output tables is not enough.
- Stresses (a) "no empty bands" and (b) "a new midpoint quote gets picked off": exactly as in the audit. The executor
  quotes both definitions from the audit's code in NOTES_IMPL.md before computing. In (b) the forced losing fill is
  placed in a quoted, not gated, minute.
- Split: the widths are chosen on 26-27 November (highest gated net under (a) + (b), model P) and reported on 28-29
  November. The choice never looks at 28-29 November.

## Deciding numbers (28-29 November, chosen widths)

- D1: the share of the fill loss that lies inside windows. Fill loss = the sum of the negative fill results of the
  ungated account, valued as the main run values fills.
- D2: the share of quoted minutes that lies inside windows.
- D3: the gated account's net per day under (a) + (b), for P and for O.

KILL if D1 is below 50%, or D2 is 15% or more, or D3 is at or below 0 for P or for O. CANDIDATE if none fires.
INCONCLUSIVE if families whose calendar exists but could not be built in this run carry more than 25% of the fill loss.

## Also reported

D1-D3 by family and for each width; the gated account without stresses; the reward lost and the fill loss avoided in
USD a day; the same with gamma start times shifted by 15 minutes each way; the group "no calendar" on its own.

## What each outcome means

CANDIDATE: the gate goes into the paper quoter on live books as a second paper account. KILL: the calendar gate is
closed; placement ideas (RND1-07) are not affected.

## Traps

Windows tuned on the reporting days. Fills valued at settlement use hindsight on the price: fine for loss accounting,
never for choosing windows. The Thanksgiving universe is smaller. Gamma start times can be off. The reward is sampled
at random minutes, so windows are never picked by scored minutes.
