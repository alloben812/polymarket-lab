# PROGRESS (soccer_follow_books)

STATUS: FINISHED (results.md written). Started 2026-11-30 20:48:49 UTC (date -u). Budget 90 min: end 22:18:49; main run to start by 21:23:49; stop at 21:58:49.
protocol.md sha256 at start: 16661139de7a92cf9016a3143b9e71c61429a4526346c668ea41209d107f3a6d (matches the frozen value).

## State
- 20:49-20:51 market list (24,494 markets, 9,501 matches), candidate hours 1,218, gamma pull started in background (log data/soccer_follow_books/gamma_pull.log).
- 20:58 pilot of two hours OK (replay 23/23, three events checked by hand against a naive loop: same shares and cost).
- Main run restarted 21:02 UTC after an out-of-memory kill of the first hour (see NOTES_IMPL.md), 2 workers, one archive download at a time. Gamma pull finished 21:12 (24,494 / 24,494 markets answered; all matching delays 1 s, fee 0.05 except 15 markets at 0.03). 21:18: 47 hours done, about 3.5 hours a minute, no failed hour, no HTTP 429 so far. Plan: touch STOP at 21:58:49, analyse, write results.md.

- Main run 21:02-21:59 UTC, STOP touched 21:58:49, 170 of 1,218 candidate hours processed, 0 failed, no 429/403. Analysis 22:00, results.md written; protocol.md sha256 at the end: 16661139de7a92cf9016a3143b9e71c61429a4526346c668ea41209d107f3a6d (unchanged).
- Verdicts: soccer-top-ml INCONCLUSIVE (147 fills, 3 short of condition (a); total -976.8 USD, interval [-1,554, -445]); soccer-other-ml FAIL (465 fills; -1,249.3 USD, interval [-2,347, 2]).
- Nothing of this run is running. To resume the hour loop: remove data/soccer_follow_books/STOP and start driver.py as below (hours_done.jsonl is read). Files named addendum_1 / add1_* in this folder belong to another session.

## Commands (resume)
```
D=/home/user/polymarket-lab/data/soccer_follow_books; S=/home/user/polymarket-lab/studies/gaps/soccer_follow_books
python3 -I $S/build_games.py /home/user/polymarket-lab $D $S
cd $D && nohup python3 -I $S/gamma_pull.py $D > $D/gamma_pull.log 2>&1 &          # resumable
python3 -I $S/merge_gamma.py $D
cd $D && nohup python3 -I $S/driver.py $D $S 2 ev > $D/driver.log 2>&1 &          # resumable (hours_done.jsonl); stop: touch $D/STOP
python3 -I $S/analyze.py $D $S
```

- 21:47 UTC: 146 hours done, no failed hour except the first (OOM, redone), no HTTP 429. Interim analysis (79 hours): soccer-other-ml decision cell negative with interval below zero; soccer-top-ml negative, fewer than 150 fills.
