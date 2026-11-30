# PROGRESS (exchange_sweep_books)

Updated 2026-11-30 18:05 UTC. STATUS: finished, including the writer-bug correction (CORRECTION.md). Nothing running.

## Done
- protocol.md (13:22 UTC, frozen) + addendum 13:33.
- Main run: 240/240 hours of 20-29 Nov, all categories (data/exchange_sweep_books/hours/). 10 split-file hours and
  one crashed file re-run with the fixed code.
- meta.py, analyze.py, report.py, crosscheck.py run: out/families.json, out/summary.json, out/deepdive.json,
  out/quality.json, out/tables.md, out/crosscheck.json. results.md written (extension paragraph last).

## Correction 2026-11-30 17:04-18:05 UTC (CORRECTION.md)
- Bug (audit check 2): `pa.Table.from_pylist` dropped the stale / upper-bound / ref60 columns in files whose first
  event was not confirmed (20,420 of 41,652 confirmed events). Writer fixed in sweep.py (explicit schemas).
- Re-run with refix.py: 1,231 affected main files (all 240 hours) and 360 extension files (116 hours), downloaded again
  from HF, raw files deleted; refix_merge.py checked every new table against the old one (0 problems) before swapping
  the ev file. Three unaffected files reproduced exactly (data/exchange_sweep_books/hours_check/).
- meta.py, analyze.py (main and extension), report.py, crosscheck.py, extension_json.py re-run; correction_compare.py
  and correction_tables.py compare with the audit. New headline: UB 50 USD at 5 s 285,667 USD a week (was 131,265),
  stale stock at 5 s 20.95 M (was 9.65 M), slow screen 39 families (was 36), tradable unchanged (esports_dota2).
- results.md: dated note at the top, Tables A-C replaced; docs/coverage-map.md: section "Exact numbers after the
  writer fix" appended.

## Running (none; extension stopped after 120 hours of 2-6 Nov)
- Extension (small categories, 2-6 Nov first): run_ext.sh, outputs data/exchange_sweep_books/ext_hours/; stopped by
  touching data/exchange_sweep_books/ext_logs/STOP after 120 hours.

## To redo the analysis
```
cd studies/gaps/exchange_sweep_books
python3 -I meta.py /home/user/polymarket-lab/data/exchange_sweep_books/hours
python3 -I analyze.py /home/user/polymarket-lab/data/exchange_sweep_books/hours out
python3 -I report.py out
python3 -I crosscheck.py /home/user/polymarket-lab/data/exchange_sweep_books/hours out/crosscheck.json
# extension: meta.py and analyze.py on ext_hours (analyze into data/exchange_sweep_books/ext_out), then meta.py on
# hours again, then
python3 -I extension_json.py /home/user/polymarket-lab/data/exchange_sweep_books/ext_out out
```
