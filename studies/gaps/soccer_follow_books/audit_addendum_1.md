# Audit of addendum 1 (buyer with a signal, by delay and order size)

**Verdict: HOLDS.** Every number checked reproduces. Within the scope the addendum set itself, no attack moves a headline number. Two cells are fragile and one label is wrong (details below). The scope matters for the owner's question. Every delay measured starts 5 s or more after the first print of the move. So the addendum measures a signal that arrives after the market has started moving. It does not measure a signal that arrives before the move.

**Corrected headline.** On 519 out-of-sample football events, the addendum's own definitions give these results. A buyer without a signal loses at every delay and size (5 s, 50 USD: -2.7k USD/week, interval -3.6k to -1.8k). An oracle that knows the move still holds 10 minutes later earns only +3.7 cents per dollar at 50 USD and 5 s (+0.6k/week). That small total depends on a few matches: without the 5 best of 217 it is +0.2k/week. At 500 USD the +0.4k/week becomes -1.9k without the 5 best matches. At 5,000 USD the oracle loses. Knowing the final result is worth +16k to +1,010k/week, but that is a ceiling, not a signal. The value of being ahead of the market lies before the first print. In the 21 events of the 4 audit hours, a buyer 10 s before the first print would make +55 cents per dollar (50 USD). A buyer 1 ms before it already loses 11 cents. The addendum does not measure this window.

Clock (`date -u`): audit started 2026-11-30 22:04:58 UTC. Computation ended at 22:10 UTC and this file was written at 22:11 UTC (same source).

## 1. Frozen files

- sha256 `addendum_1.md` at the start: `b5c61a2a1856c622025a1296475fdcb4e9c961a9e96f60113a473718999ed3d2`. This equals the frozen value. The end value is in section 7.
- The file is committed in 528a254. `git diff` on `addendum_1.md` and `protocol.md` is empty. `protocol.md` sha256 is `16661139de7a92cf9016a3143b9e71c61429a4526346c668ea41209d107f3a6d`, which equals the value the addendum quotes.
- The working tree also carries uncommitted edits to the main study's `results.md`, `results_gen.py`, `results_head.md` and `add1_analyze.py`. They are not part of the addendum's frozen files. This audit edited none of them.

## 2. Independent reproduction, row by row (own code, `audit_add1/repro.py`)

- **Hour list.** I fixed it before reading any row (`audit_add1/pick_hours.py` → `picked_hours.json`). The rule: the 4 processed hours with the smallest sha1(tag) and at least 3 sent orders. That gives 2026-09-16T23, 2026-10-18T05, 2026-09-19T23 and 2026-08-29T23. The author's hand check used the first three. The fourth was not on disk. I downloaded it once with the study's `fetch_hour.sh`, under the machine-wide download lock: one file at a time, UA research-probe/1.0, no 429 and no 403. I extracted it with the main study's `extract.py` into `data/soccer_follow_books/audit_add1/extract/` (`cur` and `next` hours).
- **Book rebuild (my code).** For each market, the stored token is the one with more rows. For each order moment, I took all snapshots and changes received by that moment and applied them in venue-timestamp order (then sequence); a snapshot replaces the book. When the stored token is outcome 1, the outcome-0 book is its mirror (1 - p, with bids and asks swapped). The rest is recomputed: the walk up to best ask + 0.02 (S2 also no higher than 0.97) and the fee rate·p·(1-p) per share. The S1 condition comes from the mid of **my** book at t0 + 600 s (bid > 0, ask < 1, spread ≤ 0.10), not from the recorded best bid/ask stream the author used. The S2 side comes from `result0`. The exit sells into my book at t0 + 600 s + matching delay, and the hold value comes from the official result.
- **Comparison** (`audit_add1/compare.py` → `compare_out.json`): 330 placed orders across B0, S1 and S2, delays 5, 30 and 120 s, sizes 50 and 5,000 USD. Every row matches: 330/330, none missing on either side. Best ask, dollars filled, shares, fee, hold value and exit value all differ by at most **0.0**. The real-move flag disagrees in 0 cases, even though the mid came from a different source.
- Across all 73 hours, the author's own consistency check (rebuilt book against the recorded best bid/ask) passes on 2,838 of 2,840 order moments.

## 3. Re-aggregation of `out/addendum_orders.csv` (own code, `audit_add1/agg.py`, `fam.py` → `agg_out.json`, `fam_out.json`)

- The file has 22,440 orders: 519 out-of-sample events, 49 in-sample. Weekly scale = 1,218 candidate hours / 79 processed hours / 13.506 weeks = 1.1416 per sample USD.
- **Scaling by 79, not 73, is correct.** The 6 hours missing from `hours_done.jsonl` were run by the main study and had 0 events (logs, for example 2026-09-29T18: `events: 0`). All 79 hours are in the candidate list.
- The following match the report to the shown precision:
  - B0 at 5 s, exit: -2,682 / -19,828 / -89,416 USD/week. Per USD: -0.104 / -0.129 / -0.164.
  - B0 at 120 s, 5,000 USD: exit -281.6k, hold +28.7k.
  - S1 at 5 s, exit: +608 / +426 / -13,603. Hold: +1,521 / +3,259 / -10,183.
  - S1 at 120 s, 5,000 USD: hold +123.8k.
  - S2 at 5 s: +16.2k / +80.4k / +224.5k. S2 at 120 s: +22.0k at 50 USD, +1,009.6k at 5,000 USD.
  - Fill shares: B0 at 5 s 86.8% / 52.0% / 18.5%; B0 at 120 s, 5,000 USD 57.7%. Slippage at 5 s: +0.44 / +0.81 / +1.10 cents.
  - Families: B0 at 5 s, top-ml -383 / -4,877 / -26,825; S2 at 120 s, other-ml +16.3k / +127.6k / +669.4k.
  - Phase split, B0 per USD: -0.070 / -0.110 / -0.137. S1 per USD: +0.007 / +0.036 / +0.080.
  - Share of real moves: 0.620.
- **Bootstrap.** I resampled over the 314 out-of-sample matches that have orders, with my own seed. The author resampled over 1,859 processed matches, zeros included. The intervals are close. B0 at 5 s, 50 USD: [-3.63k, -1.78k] here against [-3.6k, -1.7k] in the report. S2 at 5 s, 50 USD: [+13.8k, +18.9k] here against [+13.3k, +19.4k].
- **Break-even precision** (B0 gain on real moves and loss on the others, exit). All cells match:
  - 5 s: 0.905 (50 USD), 0.989 (500 USD), 1.111 (5,000 USD).
  - 30 s: 0.913 / 1.042 / 1.185.
  - 120 s: 0.933 / 1.009 / 1.152.
  - Hold: 0.772 / 0.903 / 1.090 at 5 s; 0.737 / 0.713 / 0.636 at 120 s.
- **Wrong label.** The in-sample figures are weekly-scaled numbers, but they are presented as event totals. The raw totals are: B0 at 5 s, 50 USD exit -108 USD; S2 at 5 s, 50 USD +1,131; S2 at 120 s, 500 USD +13,846. The report's -124 / +1,291 / +15,805 are exactly 1.1416 times these. The in-sample figures carry no role, so nothing else changes.

## 4. Attacks (`audit_add1/attacks.py`, `stale.py` → `attacks_out.json`, `data/.../audit_add1/stale.jsonl`)

- **Oracle leakage.** In code, the S1 selection uses only the mid at t0 + 600 s, or the result when the market resolved by then (0 such events). S2 uses only `result0`. The hold valuation uses the result for every buyer, which is valuation, not selection.
  - One leak exists: shares the exit book cannot absorb are valued at the official result. Its size is 0 USD at 5 s for every cell, and at most +435 USD/week (B0 and S1 at 120 s, 5,000 USD, against -281.6k and -64.9k). Negligible.
  - By construction, S1 knows the region of its own exit price. Even so, it earns only +3.7 cents per USD at 5 s. This bound is generous to the signal, not harsh.
- **Mirror side.** It was rebuilt independently, and all rows match whether the bought token is stored or mirrored.
- **5,000 USD against depth that was not there.** The top of book agrees with the recorded best bid/ask on 2,838 of 2,840 order moments. The walk is capped at best ask + 0.02, so it never sweeps deep. In the audit hours, other takers' prints in the 2 s after the order moment total 72 USD, against 16,982 USD filled by B0 at 5,000 USD and 5 s. The constraint is a thin book, not competition for the same orders. What a recorded book cannot show is how makers react to a 5,000 USD taker. The addendum says so.
- **Same resting orders used by several orders of one event or market.** There are 0 cases of a second event in the same market within 600 s (the protocol forbids it). The delays and sizes are alternative strategies, not cumulative orders. Separately, 107 of 519 events follow another market of the same match within 60 s. These use different books, but the outcomes are correlated. The bootstrap resamples matches, so the intervals already account for this.
- **Exits beyond the extracted hours.** `exit_missing_window` is 0 in all 73 hours. A next-hour file was loaded whenever an exit reached into it.
- **Dead recordings.** In the audit hours, the last message before the exit moment is a median of 0.38 s old (maximum 6.6 s). The exit book received a median of 921 messages in the minute before the exit. There are no stale exit books.
- **Scaling to a week.** This is a linear extrapolation from 79 random hours. The intervals resample matches, not hours, so the hour-to-hour variance is not in them. The author says so.
- **A few matches carrying a total** (out-of-sample, without the 5 most positive matches):
  - B0 at 5 s, 50 USD: -2.7k becomes -3.1k.
  - S2 at 5 s, 50 USD: +16.2k becomes +14.1k. Robust.
  - S2 at 120 s, 5,000 USD: +1,010k becomes +861k.
  - S1 at 5 s, 50 USD exit: +0.61k becomes **+0.23k**.
  - S1 at 5 s, 500 USD exit: +0.43k becomes **-1.87k**.
  - S1 at 120 s, 5,000 USD hold: +124k becomes +74k.
  - **B0 at 120 s, 5,000 USD hold: +28.7k, of which +28.6k is one match** (sea-fio-fro-2026-08-29). Without its 5 best matches it is -40.7k. That cell is noise, not a hint.
- **Missing mid counted as "not real"** (58 events in the rows; the report says 59 of 568 including in-sample). If those events are dropped, the loss on the others rises from 0.354 to 0.427 per USD (5 s, 50 USD), and break-even precision moves from 0.905 to 0.920. The conclusion does not move.

## 5. What a real signal would have to be

- **If the signal arrives 5 s or more after the market's first print** (the addendum's grid):
  - Exiting at 10 minutes, it must be right more than 90% of the time at 50 USD orders (≈ +0.6k/week at best) and 99% at 500 USD. At 5,000 USD no precision is enough: the book fills only 18-19% within the + 0.02 cap, and even the real moves lose 3.9 cents per USD.
  - Holding to the result, it must be right 77% / 90% / never (5 s). At 120 s the figures are 74% / 71% / 64%. That 120 s hold edge comes from soccer-other-ml at 5,000 USD (+135.7k, interval +55k to +217k). It depends on the official result, not on the 10-minute signal, and a later goal can reverse it.
- **If the signal arrives before the market moves.** This is the owner's thesis, and the addendum does not measure it. In the 21 out-of-sample events of the 4 audit hours (`audit_add1/repro_early.py`, `early_out.txt`):
  - Buying the side of the coming move 10 s before the first print would make +55 cents per USD at 50 USD and +37 cents at 5,000 USD (31k filled of 105k sent), measured at exit.
  - At 1 ms before the first print (receive clock), the same buyer already loses 11 cents per USD at 50 USD. Quotes move before the first print.
  - So a usable signal has to arrive before the market makers react, which is before the first trade. In football that means being faster than the data feeds that market makers already use.
  - These are only 21 events and one oracle: a sign, not a measurement. The data to measure this on all 519 events is the same archive. A delay grid at -30, -10, -3 and -1 s against the first print would answer it. It needs the hours downloaded again, because the extracts were deleted.
- **Weakest places in the data:**
  - The S1 cells at 50-500 USD are small totals carried by a few matches.
  - Any number at 5,000 USD depends on how makers would react, which recorded books cannot show.
  - The weekly scale rests on 79 hours with no hour-level interval.
  - "Move holds 10 minutes" is not "the goal stands".
  - The pre-print window, where the value is, is outside the measurement.

## 6. Files

- Code: `audit_add1/pick_hours.py`, `repro.py`, `repro_early.py`, `compare.py`, `agg.py`, `fam.py`, `attacks.py`, `stale.py`, `early_sum.py`, `fetch4.sh`.
- Outputs: `audit_add1/picked_hours.json`, `compare_out.json`, `agg_out.json`, `fam_out.json`, `attacks_out.json`, `early_out.txt`.
- Data: `data/soccer_follow_books/audit_add1/` (repro_*.csv, early/, stale.jsonl, extract/2026-08-29T23/, fetch4.log).

## 7. End check

sha256 `addendum_1.md` at the end: see the line below, written from `sha256sum` after this file was saved.
`b5c61a2a1856c622025a1296475fdcb4e9c961a9e96f60113a473718999ed3d2` (taken at 22:11:12 UTC by `date -u`; equal to the start value: yes).
