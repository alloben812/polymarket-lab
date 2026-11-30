# PROGRESS (nhl_repricing_follow)

Updated 2026-11-30 17:02 UTC. STATUS: FINISHED. Out-of-sample 524/524 hours, verdict FAIL; in-sample ten days done; results.md written. Nothing running.

## Done
- protocol.md sha256 checked at start (16:06 UTC): 2d921ee60081371e8a6825ce31dcd292d9cdbdea1972417addb6d4957d63b04c (matches).
- Game list: 408 NHL match-winner games 2026-09-19 .. 2026-11-19 (62 pre-season), 524 planned hours, 61 blocks.
  `data/nhl_repricing_follow/games.parquet`, `allgames.parquet`, `meta_nhl.parquet`, `planned_hours.json`; copy `out/games.csv`.
- Reproduction gate PASSED exactly: 99 events, 65 filled, +353.25 USD (re-run with final code 16:53: same).
- Main run 16:07-16:52 UTC (3 workers, stopped at 16:30 after HF 429s and restarted with 2 workers; resume skipped
  finished blocks). 0 failed hours. Event rows `data/nhl_repricing_follow/ev/`.
- Analysis: `out/summary.json`, tables `data/nhl_repricing_follow/analysis_oos/` (tables.md, cells*.csv, perday, pergame).
  Decision cell -7,340 USD, 1,506 fills, 368 games, interval [-9,107, -5,517]: FAIL.

## Running (none; finished)
- Done 16:52-17:00: in-sample ten days (secondary table), `driver.py` on `data/nhl_repricing_follow/insample/` (2 workers), log
  `data/nhl_repricing_follow/insample/driver.log`. Analysed: `out/summary_insample.json`.

## Commands
```
D=/home/user/polymarket-lab/data/nhl_repricing_follow; S=/home/user/polymarket-lab/studies/gaps/nhl_repricing_follow
python3 -I $S/gamma_games.py $D/raw/gamma
python3 -I $S/build_games.py $D/raw/gamma/gamma_nhl_events.json /home/user/polymarket-lab/data/gaps_calibration_map/listing $D/raw/espn $D $S/out
cd $D && nohup python3 -I $S/driver.py $D $S 2 > $D/driver.log 2>&1 &      # main run (resumable)
python3 -I $S/analyze.py $D $S/out && python3 -I $S/report.py $S/out/summary.json $D/analysis_oos $D/analysis_oos/tables.md
python3 -I $S/insample_setup.py $D $D/insample && (cd $D/insample && python3 -I $S/driver.py $D/insample $S 2)
python3 -I $S/analyze.py $D/insample $S/out ev insample
```
