# RND1-05 audit (independent auditor)

Audit run 2026-11-30, 23:29 to 23:40 UTC (`date -u`). Own code in this folder (`a1_labels.py`, `a2_replay.py`,
`a3_old_levels.py`, `a4_tables.py`); nothing of the executor's scripts is imported. Executor files and frozen files were not edited.

## Verdict: WEAKENED

The numbers hold: every deciding number and every table I checked reproduces exactly with my own code, on the full
sample. Nothing was sampled: all 61 labels and all 49 markets with a post-decision window were replayed. The scored
sample has no takeable depth at all after the decided time: D1 = 0.00 USD a day and D3 = 0 a month.

The verdict label is what is weakened. KILL depends on a precedence rule the executor added: a fired kill condition
ranks above the protocol's sample condition. That condition fails here: only family (i) of (i)-(iii) could be labelled.
COMMON.md defines INCONCLUSIVE as "a deciding number cannot be computed (data missing, **sample condition not met**,
recording gaps)". That wording treats a failed sample condition as a case where the deciding numbers do not count, so no
kill condition can be said to have fired on them. On my reading of the frozen texts, the verdict that follows is
**INCONCLUSIVE**. Its content: family (i), US daily highest temperature, shows a clean zero, which is KILL-level evidence
for that family only. Families (ii) and (iii) are untested.

I could not check that the precedence was written before the numbers. NOTES_IMPL.md first entered git in commit 76844f5
at 23:22:24 UTC. The executor's own process note says the deciding numbers were read from the 23:14 run.

## Frozen files

COMMON.md sha256 1751e693...1f38 and protocol.md 920154f2...8f. Both are identical to the copies in commit 8edb6db, the
commit that carries them, and to HEAD. `git diff` against both commits is empty.

## What I recomputed and what matched

| item | executor | auditor | match |
|---|---|---|---|
| rewarded open market-days 26-29 Nov | 4,824 | 4,824 | yes |
| labelled markets (US highest, °F) | 61 | 61 | yes |
| labels (decided time T, label, reason) | - | 60 of 61 identical; 1 old unscored market (NYC 5 Nov) differs by 2 min in T, because my file pattern also read type-4 (special) reports; label is the same | yes |
| label vs settlement (gamma outcomePrices) | 50 of 50 | 50 of 50 | yes |
| labelled market-days with a post-decision window | 93 (49 scored on 38 US markets, 44 on 11 old markets) | 93 / 49 / 38 / 44 | yes |
| labelled market-days without book rows | 16 (4 old markets) | 4 old markets with 0 rows = 16 md | yes |
| scored markets with any winner ask at or below 0.985 after T (instant replay, without the 5 s rule, a superset of the protocol's depth) | 0 | 0 of 38. The feed's own best bid and ask fields agree: winner ask never at or below 0.985 in any window | yes |
| D1 scored | 0.00 | 0.00 | yes |
| D2 | not computable | not computable (0 gross) | yes |
| D3 scored | 0.0 | 0.0 | yes |
| takeable levels on old markets | 12 levels, 6 markets, at 26 Nov 00:00:05 | same 12 prices (930/931, 936/937, 941/942, 975, 930), never disappear, no new level appears 26-30 Nov | yes |
| gross / net-if-label-right of the 12 | 124,968.05 / 8,307.77 (2,076.94 a day) | 124,968.05 / 8,307.77 / 2,076.94 | yes |
| top 1/3/10 event shares of the 12 | 18.0 / 54.1 / 100% | 18.04 / 54.10 / 100% | yes |
| listed after decision | 93 md, 23.25 a day, 1,097.75 USD a day; US 49 md, 457.75 | identical, per day 640 / 816 / 1,714 / 1,221 | yes |
| dead buckets: depth gone before T | median 265 s (13 of 16 within 30 min) | median 251 s, using the last instant with depth, without a grid; 16 of 16 have depth before T, none after | consistent (information only) |

Look-ahead: none found. The labels use only routine METAR reports with public time = observation + 300 s. Settlement is
used only to score. Fills happen only against replayed displayed depth. One caveat: the IEM text was fetched on 30 Nov,
so later corrections are already applied; 50 of 50 agreement makes any effect small. The windows stop at the gamma
closedTime and at the end of the last rewarded day, as the protocol says.

## Findings

1. **Precedence (verdict-level).** See the verdict section. Size: KILL becomes INCONCLUSIVE. The executor states both
   readings at the top of results.md, which is to its credit. Its reasons for ranking KILL first contradict COMMON.md's
   own definition of INCONCLUSIVE.
2. **Live-only D3 for the set that includes unscored markets is wrong (0.0 reported).** The six old markets that have
   depth are live at many evaluation times: 608 to 5,661 of 5,760 each (ci 17: 5,661), and the stale levels are on
   display at every one of those times. Every one of the 24 market-days has live evaluation times with depth: 26 Nov
   counts 30 to 1,436 per market. The executor's "live only: 0" comes from filtering the 12 takes made at the first
   (non-live) evaluation time. It is not a fresh live-only computation. A live-only recount gives 6 md = 45 a month
   under the take-memory rule, or 24 md = 180 a month as displayed depth. That is the same as the all-times figure, not
   0. results.md also calls these books "frozen". They are not: 88 to 2,247 rows arrive per market inside the window.
   Only the levels at or below 0.985 never change. The effect on the scored numbers and on the verdict is nil.
3. **D3 on the set that includes unscored markets depends on the reading.** Under the take-memory reading it is 45 a
   month, under the displayed reading 180 a month. 180 would not fire the D3 kill. This is immaterial: the scored D3 is
   0 and D1 = 0 fires on the scored set. The old markets have no settlement, their rule text was not read and their
   labels are assumed.
4. **One market type carries every take.** All 12 levels are in 6 "polyv2" NYC markets decided 2 to 4 weeks earlier,
   with an assumed rule and no settlement. Every positive-looking number (D3 = 45 or 180, 2,077 USD a day at the label)
   rests on them. The executor states this correctly.
5. **Pre-registration timing cannot be verified** (git first sees NOTES_IMPL.md 8 min after the numbers were read). It
   matters only for finding 1.
6. **Minor.** NOTES_IMPL.md lists 11 stations; only 9 occur in the sample (no Denver or Seattle markets), so "9 stations"
   in results.md is right. "Size that grows on a flagged level is not counted" is the executor's addition; the protocol
   is silent. It does not affect the scored numbers.

## Safe to say

- In rewarded markets (rate of 20 USD a day or more) for US daily highest temperature, 26-29 Nov, 38 markets and 49
  market-days: after the decided time (public time = observation + 300 s), the labelled winner was never offered at or
  below 0.985. D1 = 0 and D3 = 0, both recomputed independently.
- On dead buckets, the bids for the dead outcome disappear about 4 minutes before the lab's public time, which is about
  1 minute after the observation. Any stale-quote window lies before the public time.
- The labelled pool still listed after the decision is 1,097.75 USD a day (457.75 USD a day for the US markets).

## Not safe to say

- That RND1-05 is killed as a hypothesis: families (ii) and (iii) were never labelled, and COMMON.md makes that
  INCONCLUSIVE.
- That the old "polyv2" markets show takeable profit: no settlement, rule unread, labels assumed.
- That their books are frozen: they are live at many evaluation times, but their low levels are static.
- Anything about markets with rewards under 20 USD a day, non-US stations or lowest-temperature markets (not examined).
