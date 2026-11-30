# Audit of addendum 2 (football: what a signal before the market's first move is worth)

Independent audit, written on 2026-11-30. Clock from `date -u`: start 22:40:42 UTC, computing stopped 22:51:54 UTC, file written after that.
Code and small outputs: `audit_add2/` (pick.py, repro.py, compare.py, agg.py, reltq.py, reltq2.py and their *_out files).
Rows of the reproduction: `data/soccer_follow_books/audit_add2/` (not in git). Nothing was downloaded: the 4 hours (plus one previous hour) were already extracted under `data/soccer_follow_books/add2/extract/`.

## Verdict: WEAKENED

The numbers are true. Every recomputed order line and every tq of the 4 audited hours is identical to the author's, and all table cells re-aggregated from the CSV match.
What is weakened is the headline. "+14.6k / +108k / +362k USD a week at 120 s before the first print" is a buyer who knows about a goal about two minutes before
it happens: the quotes themselves move a median 5 s before the print, so 120 s before the print is on average about 115 s before the market's own first reaction.
No feed or scout gives that. Measured against the moment the quotes start to move (tq), which is the race a real source is in, the prize is a tenth to a third of the headline.

Corrected headline: The numbers reproduce exactly. A buyer who knows the direction of the move earns, by exit, cap +0.02, out-of-sample:
1 s ahead of the market's first quote move: +4.7k / +17.8k / +38.0k USD a week (50 / 500 / 5,000 USD orders).
3 s ahead: +7.8k / +34.5k / +75.5k. 10 s ahead: +12.4k / +79.7k / +213.3k.
At the quote move itself it is about zero: +1.4k / +2.4k / -5.6k.
These are lower bounds from a 7-point lead grid. The 120 s figures (+14.6k / +108k / +362k) are true but mean knowing about the goal in advance.

## 1. Frozen files

- `addendum_2.md` sha256 at the start: `e1bdc0a30fee1a37ae8503a71368cf42e47b5f1ce82a503000d80d1ce6d75332` (equal to the frozen value). At the end: see the last line of this file.
- `git diff --stat HEAD` on protocol.md, addendum_1.md, addendum_2.md, results.md, audit.md, addendum_1_results.md and audit_addendum_1.md is empty.
  addendum_2.md was committed in 4f948db at 2026-11-30T22:13:52+00:00. The only modified tracked file in the tree is `docs/strategy-pool.md`, which is outside the study.
- Hygiene, no effect on the numbers: `add2_compute.py` (and the other add2 scripts except add2_report.py) went into git in commit 6849132 (22:21:42 UTC), whose message is about the rewards map.
  Another session swept them into its commit. The working copy is equal to HEAD.

## 2. Independent reproduction (own code, `audit_add2/repro.py`, nothing imported from add2_*)

- Hour list fixed before any rows were read (`pick.py`): among the 73 processed hours, the 4 with the smallest sha1(hour tag) that have at least 3 D = 5 events are
  2026-09-16T23 (5 events), 2026-09-19T23 (9), 2026-08-29T23 (6) and 2026-09-19T15 (21, some of which need the previous hour). That is 41 events.
- Own book rebuild: for the stored token, the last received snapshot by venue ts, then every received price change with venue ts at or after it, applied in (venue ts, seq) order.
  The token that is not stored is mirrored (1 - p, bids and asks swapped). Own tq: the moments are every receive time of any row of the token in the window, a superset of the author's.
  Also own: liveness, fill walk, exit sale, real-move flag and E2 payer.
- Leads 30 s, 3 s and 1 ms; sizes 50 and 5,000 USD; both caps; E0, E1 and E2. Result: **1,476 of 1,476 order lines SAME** (placed, filled, shares, result by exit, result by hold).
  The largest absolute difference is 4e-12. **tq 41 of 41 identical**, and the real-move flag 41 of 41 (`compare_out.txt`).
- tq as written: a strict reading (a run of "ask >= ask(t0-120s) + 0.02" only, or a run of "empty" only, instead of a run that mixes the two) gives the same tq in 41 of 41 events.
  The author's choice of the state up to t0 - 1 ms is a reasonable reading of "until t0".

## 3. Re-aggregation of out/addendum2_orders.csv (own code, `agg.py`)

- 62,832 rows (57,120 out-of-sample); 568 events (519 out-of-sample, 322 real).
- tq, out-of-sample: median 5.045 s, Q1 0.921, Q3 27.091. Zero in 4.8%. Above 1 / 3 / 10 / 60 s: 74.2 / 58.8 / 37.8 / 11.9%. Same as reported.
- Prize by lead (E0, exit, cap +0.02), point values identical to the author's. Examples, in cents per USD; thousand USD a week [own bootstrap over matches with events, seed 7]; w/o 5 best matches:
  - 50 USD at 120 s: +52.6c; +14.6 [+11.4, +18.2]; +12.1.
  - 500 USD at 120 s: +44.4c; +107.8 [+80.9, +138.3]; +86.3.
  - 5,000 USD at 120 s: +22.7c; +361.5 [+217.7, +531.8]; +242.9.
  - 5,000 USD at 10 s: +16.2c; +165.4 [+62.9, +277.1]; +91.5.
  - 5,000 USD at 3 s: +4.6c; +20.3 [-30.7, +70.4]; -16.7.
  - 500 USD at 1 s: +8.4c; +8.9 [-0.4, +19.6]; -0.5.
  - 50 USD at 1 ms: -8.5c; -2.0 [-3.1, -0.9].
  - 5,000 USD at 1 ms with cap 0.10: -17.1c; -237.8.

  Other buyers: E0 by hold, 5,000 USD at 120 s: +771.6. E1 50 USD at 1 ms: +1.0 [+0.4, +1.6]. E1 5,000 USD at 120 s: +510.8. E2 5,000 USD at 120 s: +1,650.6. E2 50 USD at 1 ms: +17.1.
  My intervals differ from the author's only in the second digit. My universe is the matches with events; the author also counts processed matches with no events as zero.
- Precision table (break-even, E0 exit cap 0.02) identical: 50 USD -0.07 / -0.44 / -0.27 / -0.02 / 0.15 / 0.41 / 0.85; 500 USD 0.08 / 0.02 / 0.10 / 0.16 / 0.33 / 0.50 / 0.90; 5,000 USD 0.37 / 0.38 / 0.35 / 0.42 / 0.55 / 0.64 / 1.05. Share real 0.620.

## 4. Attacks

1. **Look-ahead beyond the direction: none found.** In `add2_compute.py` the order moment is q = t0 - X. The cap is best ask(q) + cap, the levels are those of the book at q, and the size is fixed.
   The direction (oracle by design) and the real-move flag (E1 only) are the only future inputs. The exit moment t0 + 600 s + delay is the same for every lead. My own code, written from the text, gives the same rows.
2. **Lead measured against the wrong clock: this is what weakens the headline.** The value lives before the quotes move, not before the print (`reltq.py`).
   E0 50 USD orders matched before tq earn +35c (0-1 s ahead of tq), +56c (1-3 s), +63c (3-10 s) and +60c (more than 30 s ahead) per USD. Orders matched after tq earn +2.2c (n = 1,564; 500 USD -2.4c; 5,000 USD -6.9c).
   At the 1 s lead, 385 of 519 orders already come after the quotes moved; they earn +1.6c. The 134 orders before tq earn +48c.
   A source that is Y s ahead of the market's first quote move is modelled per event by the largest grid lead X with X <= (t0 - tq) + Y. The order then lands at or after tq - Y, so these are lower bounds (`reltq2.py`).
   Values are thousand USD a week [bootstrap] / w/o 5 best matches; cents per USD; fill; break-even precision:

   | Ahead of tq | 50 USD | 500 USD | 5,000 USD |
   |---|---|---|---|
   | 0 s | +1.4 [+0.1, +2.7] / +0.5; +6.6c; fill 75%; 0.53 | +2.4 [-3.6, +8.0] / -1.4; +2.3c; 37%; 0.61 | -5.6 [-31, +18] / -18.9; -1.8c; 11%; 0.70 |
   | 1 s | +4.7 [+2.8, +6.7] / +3.2; +21.5c; 74%; 0.30 | +17.8 [+7.2, +30.3] / +8.3; +15.9c; 38%; 0.38 | +38.0 [+2.4, +76.4] / +8.2; +11.0c; 12%; 0.44 |
   | 3 s | +7.8 [+5.4, +10.5] / +5.8; +33.6c; 79%; 0.12 | +34.5 [+19.7, +51.1] / +21.6; +25.4c; 46%; 0.27 | +75.5 [+24.5, +129.4] / +34.2; +14.5c; 18%; 0.43 |
   | 10 s | +12.4 [+9.1, +16.0] / +9.7; +48.3c; 86%; -0.03 | +79.7 [+55.4, +104.5] / +61.8; +40.5c; 66%; 0.14 | +213.3 [+103.5, +321.7] / +138.6; +19.5c; 37%; 0.38 |

3. **Stale or empty books: not a problem.** In the 41 audited events, the age of the newest row of the market at the order moment is at most 1.19 s (30 s lead), 0.75 s (3 s) and 0.13 s (1 ms). None is above 10 s.
   On all hours, the replayed best prices equal the recorded best-quote stream at 99.8-100% of order moments for leads of 3 s or more, and at 98.9% at 1 ms. All 3,976 E0 orders passed liveness.
   The one 120 s order without a fill has an empty ask side (the 0.88 draw market).
4. **Several markets of one match: no double count of the same orders, but fewer independent bets than events.** The 519 out-of-sample events are 412 "goals" (same match, t0 within 60 s).
   320 goals move one market, 77 move two and 15 move three. Each market has its own book, so the weekly sum across markets is not a double count of resting orders, and the bootstrap is by match.
   Per goal, E0 at 120 s makes +31 / +229 / +769 USD (50 / 500 / 5,000 USD). With only one market per goal (the median market of the goal), 120 s gives +10.5k / +75.9k / +233.5k a week instead of +14.6k / +107.8k / +361.5k.
5. **5,000 USD orders against thin depth.** Fills are capped by the recorded depth within the cap, so per-dollar results are real for what was there. A 5,000 USD order at 120 s fills a median 2,584 USD; 33% fill completely and 25% fill less than 500 USD.
   At 10 s the median fill is 685 USD and 47% fill less than 500; at 1 s the median is 77 USD and 80% fill less than 500. The 5,000 USD column is mostly a few deep books.
   At 120 s the 10 best orders carry 31% of the result, and at 10 s 60%. At 1 s the 10 best orders carry 319% of the result: the rest of the orders lose.
6. **Weekly scale.** 79 processed hours out of 1,218 planned; 73 of them have events, spread over 2026-08 (8), 09 (26), 10 (27) and 11 (12). The scale is x15.42 / 13.506 weeks, as in addendum 1.
   The interval covers resampling of matches only, not the choice of hours.
7. **A handful of matches.** E0 5,000 USD at 120 s: 314 matches; the best one (ucl-spo-mnu-2026-11-25) gives 42.6k of 316.7k raw USD and the top 5 give 33%.
   At 3 s and 1 s for 5,000 USD and at 1 s for 500 USD the top 5 carry more than 100% of the result: without them the result is negative. The author reports this correctly through "without the five best matches".

## 5. What a source must deliver in football

- The race is against the market's own first quote move, not against the first trade. The quotes move a median 5 s before the first print (1.3 s in top leagues, 6.0 s in others).
  A source that only beats the first print by 1-3 s has, in most events, already lost to the market makers.
- To pay, the source must give the direction of the move **at least 1 s, better 3-10 s, before the quotes move**, which is roughly 6-15 s before the first trade in a typical event.
  It must also be right more often than the break-even precision above.
  - 1 s ahead: 30% (50 USD), 38% (500 USD), 44% (5,000 USD).
  - 3 s ahead: 12% / 27% / 43%.
  - At the quote move itself: 53-70%, for about nothing.
- Dollars a week, with the direction always right, by exit, cap +0.02, lower bounds:
  - 1 s ahead of tq: about +5k / +18k / +38k (50 / 500 / 5,000 USD).
  - 3 s ahead: about +8k / +35k / +76k.
  - 10 s ahead: about +12k / +80k / +213k.
  - Orders of about 500 USD are the sweet spot. At 5,000 USD only 12-18% of the dollars fill at 1-3 s, and the top five matches carry most of the result.
- Safe to say: the replay, the tq and the order walks are reproduced exactly. The prize sits before the quote move and is about zero after it. Orders of 50-500 USD at 1-10 s ahead of tq have intervals above zero, with and without the five best matches.
- Not safe to say: any figure at 30-120 s before the print as something a real source earns (that is foreknowledge of the goal). The 5,000 USD weekly figures at short leads, which rest on a few matches.
  That market makers would leave the same depth when a real informed order arrives (a recorded book cannot show this). The weekly scale beyond 79 sampled hours. Precision against false alarms on non-events, which is not priced.
  Whether any source actually has a lead over the quotes: the data does not hold the moment of the goal.

addendum_2.md sha256 at the end: `e1bdc0a30fee1a37ae8503a71368cf42e47b5f1ce82a503000d80d1ce6d75332` (equal to the start value)
