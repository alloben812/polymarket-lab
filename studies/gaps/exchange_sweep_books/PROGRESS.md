# PROGRESS (exchange_sweep_books)

Updated 2026-11-30 15:18 UTC. STATUS: finished (main run, analysis, extension 2-6 Nov, results.md). Nothing running.

## Done
- protocol.md (13:22 UTC, frozen) + addendum 13:33.
- Main run: 240/240 hours of 20-29 Nov, all categories (data/exchange_sweep_books/hours/). 10 split-file hours and
  one crashed file re-run with the fixed code.
- meta.py, analyze.py, report.py, crosscheck.py run: out/families.json, out/summary.json, out/deepdive.json,
  out/quality.json, out/tables.md, out/crosscheck.json. results.md written (extension paragraph last).

## Running (none; extension stopped after 120 hours of 2-6 Nov)
- Extension (small categories, 2-6 Nov first): run_ext.sh, outputs data/exchange_sweep_books/ext_hours/; stopped by
  touching data/exchange_sweep_books/ext_logs/STOP after 120 hours.

## To redo the analysis
```
cd studies/gaps/exchange_sweep_books
python3 -I meta.py /home/user/polymarket-lab/data/exchange_sweep_books/hours
python3 -I analyze.py /home/user/polymarket-lab/data/exchange_sweep_books/hours out
python3 -I report.py out
```
