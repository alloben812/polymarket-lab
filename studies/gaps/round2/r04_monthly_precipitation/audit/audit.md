# RND2-04. Monthly precipitation: independent audit

Auditor: an independent session that did not write the test code. Audit started 2026-12-01 00:53Z and ended about 01:00Z (`date -u`).
Own code: `audit/a1_labels.py` (labels from the IEM texts), `audit/a2_replay.py` (book replay, takes, D, first quotes), `audit/a3_cf6.py` (CF6 check),
`audit/a4_quote.py` (quote at one time). No executor function was imported. The inputs were the executor's raw extracts: the IEM text dumps in
`data/r04_monthly_precipitation/txt/`, the extracted archive-hour rows in `ex/*.pkl`, `legs.csv` and `markets_extract.csv` (gamma).
No request was made to any host. All 15 windows were recomputed in full, so no hash-fixed sample was needed.

## Verdict: HOLDS (INCONCLUSIVE follows from the protocol and the data)

How the verdict order of round2/COMMON.md applies:
1. Deciding number. The specification's deciding number is the total net available value over the 9 events. It cannot be computed:
   - London x3: the protocol says London is used only if the Met Office robots.txt and terms allow programs, and otherwise "left out and counted". The terms forbid automated devices.
   - NYC Nov and Seattle Nov: there is no November CLM at run time, so there is no winner label, and gamma has not settled them.
   - NYC Oct: the market closed before CLM + 10 min, so the winner window is empty.

   "A deciding number that cannot be computed gives INCONCLUSIVE and ranks above every kill condition." That gives INCONCLUSIVE.
2. Sample condition ("нет стаканов для больше чем 3 из 9 событий"). The executor reads it as "events with a label source and a book in an open window, at least 6". That reading goes beyond the literal text (finding F6). It does not decide the verdict, because step 1 already gives INCONCLUSIVE whichever reading is used.
3. Kill conditions are applied only to deciding numbers computed on a sample that meets the condition, so none of them is applied. The executor did not state a kill, which is correct.

## Frozen files

`git diff cb84c0d` is empty for round2/COMMON.md, round1/COMMON.md and protocol.md. Their sha256 equal the hashes at cb84c0d and the executor's start and end hashes:
127c04a6..., 1751e693... and 073d34a9.... The `NOTES_IMPL.frozen.md` sha256 is dda0aaa4..., as stated. The file mtime is 00:41:27Z and it was committed in 8d2e586 at 00:43:42Z, before any book was fetched (first download 00:43:51Z).
`NOTES_ADDENDUM.md` (00:43:33Z) was also written before the first download.

## What I recomputed and what matched

| Item | Executor | Auditor | Match |
|---|---|---|---|
| Dead times of all 12 rule-dead legs (CLI MONTH TO DATE >= U + 0.05, header time) | `labels.json` | same 12 times and values | yes, all 12 |
| First CLM totals NYC Sep / Seattle Sep / NYC Oct / Seattle Oct | 5.31 / 1.46 / 2.22 / 1.29 | 5.31 / 1.46 / 2.22 / 1.29 (times 10-01 14:00, 10-01 10:44, 11-02 15:40, 11-01 11:35) | yes |
| CF6 of the 1st of the next month | 5.31 / 1.46 / 2.22 / 1.29 | 5.31 / 1.46 / 2.22 / 1.29 | yes |
| Last CLI month to date (all 6 US events) | 5.31, 1.46, 2.22, 1.29, 5.70, 5.63 | same | yes |
| L: wrong labels among settled legs | 1 (Seattle Sep winner "1-1.5"", gamma "1.5-2""); dead labels wrong 0 of 5 | 1; 0 of 5 | yes |
| Evaluation times of the 8 scored windows | 1228, 864, 701, 481, 102, 1006, 272, 195 | the same 8 counts | yes |
| D (scored, all evaluation times) | -12,612.20, 114 takes, gross 12,599.82 | -12,612.20, 114 takes, gross 12,599.82 (target token read directly) | yes, to the cent |
| D if every label were right (scored takes) | +6,497.58 | +6,497.58 | yes |
| D by window | all of it in Seattle Sep "1-1.5""; every other scored window 0 | the same | yes |
| M (first winner ask at CLM + 10 min) | NYC Sep empty (1.00), Seattle Sep 0.007, Seattle Oct 0.995; median 0.995, or 0.501 without the empty one | empty, 0.007, 0.995 | yes |
| Correct winners with an ask <= 0.985 | 0 of 102, 0 of 195 | 0 of 102, 0 of 195 (lowest ask 0.995) | yes |
| Halves by decision time (4 + 4 windows) | 0.00 / -12,612.20 | 0.00 / -12,612.20 | yes |
| Top 1, 3, 10 clusters | 1.00 | 1.00 (one event) | yes |
| Hindsight quotes at 10-01 10:54 | "1.5-2"" 0.94/0.989; "1-1.5"" ask 0.007; "2-2.5"" 0.003/0.01 | the same | yes |
| Requests per host | 29 / 46 / 81 / 12, total 168 | the same counts in `requests.log` | yes |

## Findings, with size

- **F1. One wrongly labelled leg carries all of D (size: 100 % of D).** Seattle Sep "1-1.5"" carries -12,612.20 USD. Every correctly labelled window has 0 takes. The CLM-bracket rule bought the YES asks of that leg at every price up to 0.985 (median take price 0.549; 11,977 of the 12,600 gross at q >= 0.5). Meanwhile the book priced the settled bracket at 0.94/0.989. results.md discloses this.
- **F2. Most of D's size comes from hours added by deviation 1 (size: 4,882 of 12,612).** In the decision hour alone (2026-10-01T10, which the frozen greedy cover would include) D is -7,730.20; the first evaluation time alone gives -7,723.17. The round-robin extension hours (11 to 15) add -4,882.00. With either set of hours D is far below 50, so the deviation changes the size, not the direction.
- **F3. The size of D depends on which token's book is replayed (size: -12,612 vs -8,419).** Both tokens' rows are in the archive extracts, and they are not exact mirrors. Replaying the NO token and mirroring its bids gives D = -8,419.40 (64 takes). Reading the YES asks directly reproduces the executor's -12,612.20 exactly. The frozen notes pick the token with more price_change rows. I did not re-derive that count, but the result matches the direct read. D < 50 in both cases.
- **F4. Taken-level memory across hours.** My first replay reset the taken-level flags at each hour boundary and got D = -53,976 (mirror) or -58,686 (direct). The frozen text clears a flag only when the level's size becomes 0, so flags must carry over between consecutive hours. With that, the executor's figure is reproduced. The executor applied the frozen rule. I note this because the whole size of D is sensitive to the rule.
- **F5. November information line differs (unscored, used nowhere).** For the 7 November dead windows the executor reports 46 takes, gross 1,709.33 and +254.58 at the label. I get 36 takes, gross 1,308.61 and +201.42. My evaluation counts are higher for NYC Nov "<2"" (853 vs 133), because I evaluated every fetched hour in which the token had an opening state. That line is outside D and outside every condition.
- **F6. Reading of the sample condition (no effect on the verdict).** The literal text counts events with no books. The executor counts London (books never fetched because there is no label source) as missing books. Read literally, at most 3 events lack usable books (November x2, NYC Oct), so the condition would hold. In that case the INCONCLUSIVE rests on the uncomputable deciding number (round2/COMMON.md) alone. That rule is sufficient, so results.md's "three reasons, each sufficient" overstates by one.
- **F7. CLI product counts differ by 1 to 2 per event (no effect).** For the Sep and Oct events I count 63, 58, 61 and 60 parsed CLI products, against the executor's 64, 60, 62 and 62. Dead times, last values and CLM totals are identical.
- **F8. Timestamps.** Decision times use the WMO header time. The executor's listing check (13 of 14 equal; NYC Oct CLM listed 15:33 vs header 15:40, no window) was not re-requested by me. If the Seattle Sep CLM had been entered later than 10:44, the first evaluation time would move, but takes continue to 15:25 and D stays far below 50.
- **F9. Look-ahead.** Labels come only from text products before the decision time. In my replay fills use rows received at or before t, with depth equal to the minimum size over [t-5 s, t]. It reproduces the executor's takes, so no fill used depth that was not displayed. Gamma `closedTime` (known only later) bounds the window end. That is standard and does not affect fills. Outcomes from gamma are used only to score. The September and October outcomes and the Seattle Sep disagreement were seen before the notes, as disclosed. No rule was changed for them.
- **F10. Requests.** User-Agent `research-probe/1.0`. The code waits 2.05 s start to start per host. The log is written at completion with 1-second resolution, so the logged gaps of 1 s (gamma 3, HF 13, Met Office 1) cannot be resolved and are consistent with the code. Separate scripts are separate processes, and each starts its own rate state, so a gap under 2 s at a script boundary cannot be excluded from the log. The order at the Met Office was robots.txt first, then legal pages, including 5 guessed URLs that returned 404. The terms forbid automated reading, so no data file was requested. There was no 403 and no 429, and none of the forbidden hosts appear in the log. No raw parquet remains; the data folder is 226 MB.

## Safe to say

- On 2026-12-01 the test is INCONCLUSIVE. The deciding number over 9 events cannot be computed: London has no permitted label source, and November has no CLM and no settlement.
- On the 4 settled US events the frozen label rule (IEM Sea-Tac for Seattle) disagreed with settlement once: Seattle Sep, 1.46 in, "1-1.5"" against gamma's "1.5-2"". The kill "any label differs" is existential, so adding events cannot undo it. Under the frozen verdict order it is still not a verdict.
- On the computable part, correctly labelled CLM winners were already priced at 0.99 or more at CLM + 10 min. No dead-leg NO ask at or below 0.985 appeared in the fetched minutes of September.

## Not safe to say

- That the strategy is killed, or that D = -12,612 is its value. One leg with a wrong-station label carries the whole figure. Its size depends on the extension hours (F2) and on the token read (F3).
- That dead legs never offer value. Dead-leg windows are covered at only 8 to 14 % of their minutes, and the November values are unscored.
- That Seattle City Area settles differently from Sea-Tac in general. This rests on 1 of 2 settled events, plus unscored November quotes.
