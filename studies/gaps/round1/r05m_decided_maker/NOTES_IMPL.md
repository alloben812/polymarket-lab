# RND1-05M implementation notes

Written by the executing agent on 2026-11-30, start 23:37:58 UTC by `date -u`, before any deciding number (D1-D4), any
reward share, any fill, any settlement value or any book-derived count of this test was computed. COMMON.md and protocol.md
are not edited. sha256 at start: COMMON.md `1751e69326f56dded121a7d6e128a5de1095bfd45fbae09725ff3976b11f1f38`, protocol.md
`3e045b99a9a85119214a26fc3e8c67e473bc0f3874d519347dc4ca356e54d998`. A copy of this file is saved as `NOTES_IMPL.frozen.md`
the moment this file is complete (before the first run of the replay script).

## What was looked at before this file (disclosed)

- COMMON.md, protocol.md, the parent test (NOTES_IMPL.md, results.md, audit.md, `s2_replay.py`, the head of `s1_labels.py`,
  `out/labelled_marketdays.csv`, `out/label_vs_settlement.csv` header), the rewards study NOTES_IMPL.md, `s4_build.py`, the first 330
  lines of `s5_sim.py`.
- Parent files `data/r05_decided_rewarded/labels.json` (one entry) and `mdays.csv` (columns, counts by date: 93 labelled
  post-decision market-days, all msz 20, all v 4.5), the parquet schemas of the ext extracts.
- No book of any labelled market was read for this test; no price level, tick, crossing, print or fill count was computed.

## Sample

- Market-days: rows of the parent's `mdays.csv` with labelled = 1, open_on_day = 1, post_decision_in_day = 1; "scored" = US
  station market with a settlement (gamma outcomePrices exactly 0/1) in `out/label_vs_settlement.csv` (the 12 old "polyv2" NYC
  markets have none and are not scored; they are listed and left out of all deciding numbers). UTC dates 27, 28, 29 Nov (26 Nov
  has no scored market-day; the 3 days of D1 are 27-29).
- Window of a market-day (D): [max(start of D, T + 60 s), min(end of D, gamma closedTime)), T = the parent's `T_ms` (public time =
  observation + 300 s). Removal from the reward list inside a day is not observable; the day lists of `params.json` end the
  market-day (already encoded in open_on_day). Also run with T + 600 s as the start ("also reported").
- Rate R (USD a day), minimum size (20 shares), band v (4.5 cents = 45 thousandths) come from the parent's mdays.csv (= params.json).
- "Has book data in its window": at least one recorded row of the market (snapshot, price_change, last trade, best_bid_ask)
  with receive time inside the window, and a known replayed book at the window start. Count of such scored market-days gives
  the INCONCLUSIVE test (under 30). The count with only a known book is reported next to it.

## Replay (reuse, not new code)

- Book replay: the logic of the parent's `s2_replay.py` (opening state of 2026-11-26T00, snapshot replaces both sides, price_change
  sets a level, order by venue timestamp / snapshots first / row_ordinal, visible at receive time made non-decreasing, YES terms in
  integer thousandths, NO token mirrored). Extracts: `data/rewards_yield_map/ext` hours 26T00..30T04. Clock = receive time for
  books, quotes and prints (COMMON.md); the main run used venue time for prints, here prints are placed by receive time
  (`rts`), a deviation from the main run's convention in line with COMMON.md.
- Minute grid: quote times t_k = window start + 60 s k (anchored at T + 60 s as in the parent), for t_k < window end. The quote
  is placed on the book visible at t_k (rts <= t_k) and lives until t_k + 60 s.
- Tick: the recorded book's tick as in `s4_build.py`: opening tick < 0.005 gives tick 0.001; a level off the 0.01 grid anywhere in the
  replayed book sets tick 0.001 from then on (sticky); a tick_size_change row (et = 2) with new tick < 0.005 sets 0.001, a larger
  one sets 0.01 unless an off-grid level is on the book. Otherwise tick 0.01.

## Our quote

- label_yes = 0 (dead): bid YES at 1 tick, ask YES at 1 tick + w. label_yes = 1 (certain): ask YES at 1 - 1 tick, bid YES at
  1 - 1 tick - w. w = floor(min(v*10, 30) / tick_units) * tick_units (thousandths), at least 2 ticks (v 4.5 gives min = 30; tick 10
  gives w = 30, tick 1 gives w = 30). Size = minimum size (20 shares) on each side.
- Crossing: as in `s4_build.py` (choice 8), an order that would trade as a taker (bid >= best raw ask of the replayed book, ask <= best
  raw bid) is NOT placed that minute (no taker action ever; nothing is bought or sold at the book). The number of such minutes is
  reported by side. A one-sided quote earns nothing at a midpoint outside 0.10-0.90 (two-sided requirement), and no
  alternative price is tried (no added variants).
- Prices outside 1..999 thousandths are not placed.

## Score and reward (the main run's functions copied verbatim)

- `side_score` and `shares` of `s4_build.py` are copied unchanged into `m1_run.py` (diff-able by name). Our two orders are added by
  `shares` through the adjusted midpoint (amb = max(best bid with size >= msz, our bid), ama = min(best ask with size >= msz, our
  ask)); our score is msz x ((v - s)/v)^2 per live side with the two-sided requirement outside 0.10-0.90 (the function's `inner`
  rule: otherwise the minimum of the two sides); the others' score c_cons is computed from the recorded book without our orders at
  that adjusted midpoint. Share = qu / (qu + c_cons) (the "conservative" one, `sh`; `sh1` one-maker variant is not used; outside
  0.10-0.90 they are the same). The book holds sizes per price level (the extracts carry no per-order ids), as in the main run.
- Sample instant for the reward: t_k + 30 s on the book visible then (as the main run's odd half minutes). A side that has a
  qualifying fill in (t_k, t_k + 30 s] is not live at the sample; a partial fill leaves less than the minimum size, so the side
  is also dead. Minute reward = R / 1440 x share. A minute counts only if t_k + 30 s <= window end.
- Validity: the main run requires a two-sided raw book (bb >= 1, ba <= 999). The protocol here adds our orders to the book, so
  that condition is replaced by: known book and the main run's quality gate (replayed best bid/ask equal the feed's
  best_bid / best_ask whenever a feed row newer than the last snapshot exists). This is the only change to `valid`.
- Reward of a market-day = sum of minute rewards, then the main run's 1-USD rule (a market-day under 1 USD counts 0). The raw
  sum is reported next to it. D1 uses the market-day reward after the 1-USD rule (conservative); the verdict is checked with
  both and a flip is stated.
- Where our share cannot be computed (invalid minute, crossing leaving one side) the minute earns 0 and stays in the denominator
  of the window share.

## Fills

- A print (last_trade_price row) is placed by its receive time and by the YES price (NO token mirrored, as `s4_build.py`: bidside
  = print where the taker sold into YES bids). Our bid fills on a bidside print at a YES price <= our bid ("at or through", model
  O of the main run); our ask fills on a non-bidside print at a YES price >= our ask. Fill quantity of an order in a minute
  = min(our size, sum of the qualifying print sizes in (t_k, t_k + 60 s]). A filled order is placed again at the next minute (no
  inventory rule, no side switching). No queue position is modelled (an upper bound on fills).
- Fills happen at our price, makers pay no fee. Value of a fill: label value L = label_yes (1 if its Yes wins, else 0):
  bid: (L - p) x size, ask: (p - L) x size, p = our YES price. At settlement: the same with L replaced by the gamma settlement of the
  YES token. D4 = sum of the settlement value of all fills in scored market-days of 27-29 Nov / 3. Fills are also summed by side
  and bucket type.

## Deciding numbers

- D1 = (sum of market-day rewards of scored market-days of 27-29 Nov, after the 1-USD rule) / 3.
- D2a = median over scored windows (market-days) of window share = sum of minute rewards (before the 1-USD rule) / sum of the
  minute pools (R/1440 for every counted minute of the window, whether or not we quoted). D2b = share of counted window
  minutes where the others' score c_cons (formula, two-sided requirement applied at the adjusted midpoint) is 0. Also reported:
  the share of minutes where no other level is in band on either side (c on the one-sided sum); D2a restricted to minutes where
  both of our quotes were placed.
- D3 = D1 / peak collateral. Collateral per market while its window is open = minimum size in USD (20 shares = 20 USD, the set
  split once). Peak = the maximum over all minutes of 27-29 Nov of the sum over scored market windows open at that minute. Also reported:
  the sum of all scored windows, and the average over the day. A stricter count (bid cash reserve at msz x bid price and the
  replenishment after ask fills) is reported as information only.
- D4 as above.
- Verdict: KILL if D1 < 5, D2a < 5%, D3 < 0.02, or D1 + D4 <= 0 (the protocol's list; each with its value). INCONCLUSIVE if fewer than
  30 scored market-days have book data in their window (COMMON.md ranks a failed sample condition or an uncomputable number
  first: INCONCLUSIVE takes precedence over KILL). CANDIDATE otherwise. If a deciding number cannot be computed it is INCONCLUSIVE.
- Liveness (COMMON.md): a quote minute is "live" when the book is known, the quality gate holds (rep_ok) and at least one row of any type
  (or a snapshot) for the market was received in the preceding 30 minutes (the parent's definition). The headline uses all minutes
  (the protocol names no liveness filter); every deciding number is also given for live minutes only (minutes that are not
  live earn 0 reward and make no fill; the denominators are unchanged), and a flip is stated.
- Chronological halves: 27 Nov vs 28-29 Nov by UTC date of the market-day (27 alone is the first half: it holds 16 market-days
  of 93 of the parent sample; halves are reported as the file allows). Top 1/3/10 clusters: cluster = the market's event (gamma
  event id) over the reward USD and over fills. Bootstrap: not asked by the protocol, not done.

## Also reported

By station (icao) and bucket type (dead / certain); others' score (c_cons at the raw midpoint, no orders of ours) by time relative to T
(-30 to -5 min, -5 to 0, 1 to 10, 10 to 60, in minutes; pre-T values are hindsight with the label known) and the same for
the window starting at T + 600 s; share of the day's rate that is left in the windows (sum of pool-minutes / sum of daily rates);
number of fills by side; cost of one wrong label = collateral of that market (20 USD) and the loss at a wrong label measured on
the quotes' fills (0 wrong labels exist: the parent's 38 scored markets agree with the settlement); the T + 600 s windows
with D1-D4. The old "polyv2" markets are not run.

## Code

`studies/gaps/round1/r05m_decided_maker/m1_run.py` (replay, quotes, reward, fills; writes `data/r05m_decided_maker/minutes.csv`
and `windows.csv`), `m2_tables.py` (deciding numbers and tables; writes `out/`, `results.md` numbers).

## Addendum written at the time shown by `date -u` below, before the first run of m1_run.py (NOTES_IMPL.frozen.md is the copy before it)

- D2b: the others' score used is c_adj (at the adjusted midpoint with our orders) where it exists (both our quotes placed and the sample
  valid), else c_raw (the same formula at the raw midpoint of the sample book, levels with size >= minimum size, no orders of ours; zero
  when the raw book has no mid because a side is empty). Both columns are in minutes.csv; the table also gives D2b with c_raw alone.
- Both start offsets (T + 60 s, deciding; T + 600 s, reported) are produced by the same run (`tag` column). A window shorter than
  30 s yields no minute and is listed with 0 minutes.
Mon Nov 30 23:42:51 UTC 2026

## Process notes (after the numbers; no rule changed)

- First run of `m1_run.py` 23:42:51-23:44:46 UTC (`date -u`), `m2_tables.py` first run 23:46 UTC, all deciding numbers read from it. Then only the
  root path of the three scripts was changed (relative to the script file instead of an absolute path); `m1_run.py` was run again
  and its `minutes.csv` has the identical sha256 (checked with `sha256sum -c`); `m2_tables.py` and `chk_feed.py` were run again, same numbers.
- `chk_feed.py` (added after the first run, information only) recomputes the crossing flags from the feed's own best_bid / best_ask fields
  without the book replay: same flags in all 12,178 minutes.
- A first draft of `m2_tables.py` had a column `pl2` with a constant 0 (unused, harmless); no number depends on it.
