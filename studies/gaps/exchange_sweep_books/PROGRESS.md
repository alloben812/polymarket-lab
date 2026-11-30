# PROGRESS (exchange_sweep_books)

Updated 2026-11-30 13:32 UTC.

## Done
- protocol.md saved 13:22 UTC (frozen) + addendum 13:33 (book rows at receive time, no fills after resolution,
  replay check, exploratory ref60 diagnostic). First launch (13:23-13:28) stopped and deleted.
- Code: sweep.py (one hour), pilot_run.py, run_main.sh (240 hours, even hours first, 3 workers), meta.py (families,
  fees, delays, event keys), gamma_meta.py + gamma_loop.sh (gamma metadata, 100 ids/request), analyze.py
  (families.json, summary.json, deepdive.json), report.py (tables.md), crosscheck.py (20 markets vs Data API).
- Pilot hour 2026-11-19T20 (outputs in data/exchange_sweep_books/pilot_hours and pilot_out; not used in results).

## Running (background)
- Main run restarted 13:29 UTC: `nohup studies/gaps/exchange_sweep_books/run_main.sh &` (pid file
  data/exchange_sweep_books/run_main.pid). Logs data/exchange_sweep_books/logs/<hour>.log; outputs
  data/exchange_sweep_books/hours/. Finished when data/exchange_sweep_books/logs/main.done exists. Resume: re-run
  run_main.sh (hours with <hour>.done.json are skipped).
- gamma_loop.sh (pid file gamma_loop.pid): metadata to data/exchange_sweep_books/meta/gamma.jsonl.

## After the run
```
cd studies/gaps/exchange_sweep_books
python3 -I meta.py /home/user/polymarket-lab/data/exchange_sweep_books/hours
python3 -I analyze.py /home/user/polymarket-lab/data/exchange_sweep_books/hours out
python3 -I report.py out
python3 -I crosscheck.py /home/user/polymarket-lab/data/exchange_sweep_books/hours out/crosscheck.json
```
then results.md.
