# Audit: soccer_follow_books (football match result, follow the jump, on recorded books)

Auditor: fresh context, own code in `audit/`, nothing imported from the author's scripts. Start `date -u`
2026-11-30 22:02:19 UTC. Audit choices were written to `audit/NOTES_IMPL.md` before any audit result was seen.

## Verdict: HOLDS

The author's negative result reproduces exactly. Both candidates lose on recorded books, after fees and a real exit.
No PASS, so no money and no live recording.

| family | corrected decision | decision cell (D5 / B50 / V_exit10) |
|---|---|---|
| soccer-top-ml | **INCONCLUSIVE by the rule** (condition a: 147 fills, 150 needed; b, c, d and e also fail) | -976.83 USD, 147 fills from 72 matches; match-bootstrap 95% [-1,601, -463]; halves -748.52 / -228.32 |
| soccer-other-ml | **FAIL** (a holds, total <= 0; candidate closed) | -1,249.26 USD, 465 fills from 349 matches; [-2,319, -53]; halves -359.74 / -889.52 |

The decisions are the author's. For soccer-top-ml, INCONCLUSIVE comes from the count alone. The sign is not in doubt:
the whole interval is below zero, both halves are negative, and so is the total without the three best matches. More hours
would most likely bring a FAIL, not a PASS. The in-sample matches (the ones the tape candidates came from) also lose on
books: -212.04 USD over 57 fills. So the tape result came from the tape method, not from matches that happened to be
favourable.

## Frozen files

- protocol.md sha256 at start: `16661139de7a92cf9016a3143b9e71c61429a4526346c668ea41209d107f3a6d`. This equals the
  committed HEAD version, and `git diff` on protocol.md is empty.
- protocol.md sha256 at end (`date -u` 22:34:19 UTC): `16661139de7a92cf9016a3143b9e71c61429a4526346c668ea41209d107f3a6d`, unchanged.
- The working tree has uncommitted changes to results.md, NOTES_IMPL.md, PROGRESS.md, results_gen.py and
  results_head.md. These are the author's write-up files, not the protocol.

## 1. Independent reproduction, event by event

The hour list was fixed before any per-event column was read (`audit/repro_hours.json`). It holds the 6 processed hours with
the smallest sha1(tag) that have at least one out-of-sample row in out/events.csv: 2026-09-16T23, 2026-10-18T05,
2026-09-19T23, 2026-08-29T23, 2026-09-19T15 and 2026-10-12T17. I downloaded them myself (`audit/fetch.sh`, UA
research-probe/1.0, one file in flight), each with the next hour (opening state, for order and exit moments past the
hour end) and the previous hour (prints only), 18 hours in total. I got no 429 and no 403. Raw files were deleted
after the replay.

`audit/repro.py` is my own code. It takes prints from last_trade_price rows of both tokens (token1 at q counts as 1-q)
on the receive clock. It applies the stable-level, start and decision-window rules from the protocol text, places the
order at t0+D+secondsDelay on its own book replay and values the exit at t0+600 s+delay. Two things differ from the
author's replay: for a moment in the next hour I use that hour's own opening state and snapshots, and the replay check
is my own.

Result (`audit/compare_out.txt`, `audit/compare_events.csv`):
- D = 5: 48 author events and 48 audit events, 48 matched on (slug, t0 to the millisecond). None is only in the author's
  set and none is only in mine.
- Direction, limit, shares, cost, entry fee, exit value, exit fee, unabsorbed shares and pnl: max abs difference
  **0.0** on all 48. The sum over these hours is -1.5088 USD for both.
- All D (1, 2, 5 and 10), against the author's per-hour event parquet: 187 of 187 rows match. Limit, shares, cost, exit
  value and exit fee differ by 0 (tolerance 1e-6). 8 filled rows have their exit in the next hour, and they match as well.
- Replay check at the 48 order moments: 48 of 48 replayed best bid and ask equal the recorded best_bid_ask.
- My first replay run disagreed on 2 fills and 5 exits. The bug was mine: dictionary keys of floats cast from decimals,
  so a level was not removed. After rounding prices to the tick, every number matched. In one case
  (kor-jeo-jej-2026-10-18-jeo) a naive direct replay confirms the author: only 26 shares were shown at 0.59, and 0.59 was
  also the recorded best ask.
- Extended reproduction: after the fixed six, the next processed hours in sha1 order that have events
  (`audit/extra_hours.txt`) were run until the clock stop, through the same code (`audit/one_hour.sh`). **32 hours in
  total** (19% of the 170 hours): **287 of 287** decision-cell event rows matched (260 out-of-sample, 171 fills), max
  abs difference 0.0 on every field. Sum of pnl over these hours: -714.99 USD for the author and the audit alike.
  Out-of-sample: other -324.08, top -252.08. Replay check: 287/287. Look-ahead: 0. Not alive: 0. Resolved before the
  order: 0. This is less than a quarter of the hours but more than a quarter of the event rows (287 of 1,121 = 26%).

## 2. Re-aggregation of out/events.csv (own code, `audit/reagg.py`, `audit/reagg.json`)

| | soccer-top-ml | soccer-other-ml | pooled |
|---|---|---|---|
| events / filled / filled matches | 210 / 147 / 72 | 838 / 465 / 349 | 1048 / 612 / 421 |
| total USD (author) | -976.83 (-976.83) | -1,249.26 (-1,249.26) | -2,226.09 |
| USD a week (x 1218/170 / 13.506) | -518.2 | -662.7 | -1,180.9 |
| bootstrap over processed matches, 2,000 | [-1,601, -463] | [-2,319, -53] | [-3,570, -850] |
| bootstrap over matches with events only | [-1,536, -481] | [-2,407, -107] | [-3,487, -905] |
| halves | -748.52 / -228.32 | -359.74 / -889.52 (author -366.55 / -882.71) | -890.76 / -1,335.33 |
| best match | bun-mai-b04 +37.04 | pol-wis-cze +313.89 | |
| without three best matches | -1,064.05 | -1,955.23 | -2,932.06 |
| without the best fill | -1,025.15 | -1,563.14 | |
| conditions a/b/c/d/e | F/F/F/F/F | T/F/F/F/F | T/F/F/F/F |
| decision | INCONCLUSIVE | FAIL | (no role) |

Smaller differences with no effect on any decision:
- My processed-match set is 176 / 3,341 against the author's 179 / 3,381, because the in-play overlap is defined
  slightly differently. This moves the halves of soccer-other-ml by about 7 USD.
- The upper bound of soccer-other-ml is -53 in my run and +1.81 in the author's (different resampling and match set).
  FAIL does not use the interval.
- Before fees the result is already negative: -755.67 (top) and -727.76 (other). Entry and exit fees add 221 and 521 USD.
- Holding every fill to the result instead of exiting gives -2,041 (top) and -725 (other).

## 3. Attacks

| attack | finding | effect |
|---|---|---|
| Anything received after t0+D used for the event or limit | My replay: the last print used is never later than t0+5,000 ms (0 of 48). The author's code takes the window with searchsorted(..., t0+D, right), and the counter shows 0. The limit is the window's extreme | clean |
| Order and exit book | The fill is taken at t0+D+delay on rows received by then. Size is capped at the shown size, and liquidity is used once per order. The exit walks the bids without a limit, and the rest is held to the gamma result | clean; reproduced exactly |
| Mirror side | A down move buys outcome 1 through outcome 0's bids at 1-bid (`levels()`, sg<0). Limit = 1 - min print. No filled row has entry_px > c_lim (0 of 612). The exit of outcome 1 sells into 1-ask | clean |
| Fees | Rate 0.05 from gamma feeSchedule on all 1,121 rows (taker only, exponent 1). Fee is charged per level on entry and on exit and never exceeds 0.05 x 0.25 x shares. No book exit has a zero exit fee | clean |
| Matching delay | gamma secondsDelay = 1 s on all 24,494 markets (from gamma, not the default) | as frozen. A longer live delay would only hurt a follower |
| Family rule | All event slugs are football leagues (98 league prefixes) and all markets are Yes/No team or draw markets. No spread, total, BTTS or other-sport slug (the 3 "top" hits are team code ZWO-TOP) | clean |
| In-sample leak | 0 out-of-sample rows belong to the 254 in-sample matches (300 markets of the two families, ranks <= 150). 115 out-of-sample rows (87 fills) come from matches whose *other* markets (totals and similar, "-more-markets" events) were in the tape sample. The protocol's parenthetical keeps them out-of-sample. Without them: top -505.69 USD on 94 fills, other -1,261.30 on 431 | clean; the sign does not change |
| Exits beyond processed hours | 171 decision-cell events (97 filled) have the exit moment in the next hour. The author reads 800 s of the next hour, and exit_missing = 0. My replay uses the next hour's own opening state, and the 8 such fills in the reproduction match exactly | clean |
| Recording gaps | Author: 3 of 3,790 in-play match-hours have no row, and 9,681 of 9,694 in-play markets have rows. Not alive: 0. Resolved before the order: 0. My replay also gives 0 and 0 | negligible |
| Fill rate depending on the future | At the same assumed full fill at the limit, filled events lose -8.62 (top) and -7.32 (other) USD per event, unfilled events -3.27 and -0.75. **Fills are adversely selected**, against the results.md sentence "fills are not selecting losers". Unfilled events would also lose, and a full fill would make the totals worse (-1,473 and -3,682) | wording to correct. It hurts the rule further; the verdict does not change |
| Hour sample | planned_hours.json `order` = candidates sorted by sha1(tag). The processed hours are exactly positions 0-169, with no gap. By month, processed share against candidates: Aug 9.4/7.5%, Sep 34.1/29.9%, Oct 34.1/36.5%, Nov 22.4/26.2% | clean random sample (14% of hours) |
| Period | Out-of-sample starts run 2026-08-25 to 2026-11-27, not 2026-08-18 to 2026-11-29, because the gamma listing begins at closings on 08-25. The author disclosed this | smaller sample, not a bias |
| Events off kick-off | 3 events before kick-off and 1 more than 135 min after (+7.87 and +100.02 USD). The protocol replays every market of the processed hour | negligible |
| Concentration | The best fill (+313.89, a late jump in pol-wis-cze) is the only large winner. Without it, other = -1,563 | no condition rests on it |
| Smallest fills | 12 fills have fewer than 5 shares (other 11, top 1) | does not affect condition a for other (465) |

## 4. What a live 50 USD order should expect

From the decision cell (mean over fills, bootstrap over matches):
- soccer-top-ml: -6.65 USD per fill [-9.71, -3.32], or -14.9% of the money spent (average fill 44.51 USD). About 78
  fills a week if every event in every match were traded, so about -518 USD a week.
- soccer-other-ml: -2.69 USD per fill [-5.07, +0.20], or -7.0% of money spent (average fill 38.22 USD). About 247 fills a
  week, so about -663 USD a week.
- Pooled: -3.64 USD per fill [-5.60, -1.31], about -1,181 USD a week at full coverage.

A trader who takes only some events loses in proportion: with 10 fills a week, about -27 to -67 USD a week. Live results
should be worse, not better. Fills are adversely selected, the recorded book is a best case for an order that arrives
after other followers, and more than 1 s of latency from detection to the venue only moves the entry later into the jump.

What would have to be shown before any money: a PASS of the frozen decision rule on out-of-sample books. That means
at least 150 fills from 40 matches, a match-bootstrap lower bound above 0, both halves positive, no match above 25% of
the total, and a positive total without the three best matches. Then, per the protocol, a live recording from the Mac
with the same rule in other code, then the owner's word and written limits. With this study none of that is reachable:
every condition but (a) fails in both families, by hundreds of dollars.

## Checked and clean

Look-ahead; fill size and shown liquidity; the mirror side; fee rate, fee formula and fees on both legs; the exit book
and exits in the next hour; family membership; in-sample separation; the sha1 hour order; recording gaps; liveness and
resolution counters; the totals, halves, bootstrap and all five conditions per family; 48/48 decision-cell events and
187/187 all-D events (first six hours) and 287/287 decision-cell events (32 hours) reproduced to the cent by independent code.

## Corrections to results.md (wording only)

1. "Fills are not selecting losers" is wrong. Under the same assumed fill, filled events lose 2.6x (top) and 9.8x
   (other) more per event than unfilled ones. The selection works against the follower, which only strengthens the
   negative verdict.
2. The 95% upper bound of soccer-other-ml depends on the resampling (+1.81 against -53 here). It is not decision-relevant.

## Run record

The audit's own downloads: 18 + 78 archive hours (sports file, plus the opening state where needed) from 2 workers sharing one download lock, so one
file was in flight at a time. HTTP 429: 0. HTTP 403: 0. Raw files are deleted (`data/soccer_follow_books/audit/` holds only
the fetch log). An earlier run of `repro.py` (the float-key bug, outputs kept in `audit/v1/`) was replaced, not merged.
The clock stop was taken at 22:34 UTC; the audit was written afterwards.
