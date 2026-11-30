# Lead 1 archive replay: progress

Updated 2026-11-30 20:20 UTC by the executing agent.

## Done
- Hashes checked at start (19:02 UTC): protocol.md e214b080..., pmlab/fair.py 1644485f..., pmlab/stats.py 7cc7da99... (all as expected).
- Market list from gamma: `gamma_list.py` -> `data/leads_archive_replay/lead1/markets.jsonl` (all 30,240 slugs of the
  2,520 hours, in sha1 hour order, `closed=true`).
- Binance: `binance_cache.py` -> `data/leads_archive_replay/lead1/btc1s.npz` (dumps 2026-08-17..2026-11-29);
  `binance_1130.py` -> `btc1s_1130.npz` (2026-11-30 from the public mirror, no dump yet).
- Pilot on the first three hours of the sha1 order (2026-09-16T23, 2026-11-14T09, 2026-11-12T05): 14-22 s per hour per
  worker, download 2-5 s, replay match 1,615/1,615 decision moments. A first version that ordered book snapshots against
  price changes by `row_ordinal` gave 71% and 5 false fills; row_ordinal is numbered per event type in this archive, the
  replay now orders by venue timestamp (see NOTES_IMPL.md).

## Running in the background
- Main run started 19:11:44 UTC:
  `nohup python3 -I studies/gaps/leads_archive_replay/lead1/driver.py /home/user/polymarket-lab/data/leads_archive_replay/lead1 2520 > data/leads_archive_replay/lead1/logs/driver.log 2>&1 &`
- Status per hour: `data/leads_archive_replay/lead1/logs/status.jsonl`; per-hour decisions: `data/leads_archive_replay/lead1/dec/<tag>.json`;
  extracts: `data/leads_archive_replay/lead1/ext/<tag>.pkl` (raw files deleted after extraction).
- Stop: `touch data/leads_archive_replay/lead1/STOP` (finishes hours in progress). Resume: same command; hours with an ok status are skipped.

- 19:15 UTC fix: late-November hours keep BTC markets in `<tag>.crypto.bitcoin.parquet`; fetch now takes every
  `<tag>.crypto.*parquet`; the two affected hours were redone (NOTES_IMPL.md, process notes). Driver restarted 19:16:27 UTC
  with the same command (appending to driver.log).
- Planned stop of the main run: about 20:10 UTC (time budget), by `touch data/leads_archive_replay/lead1/STOP`.

## Next
- `python3 -I analyze.py /home/user/polymarket-lab/data/leads_archive_replay/lead1 /home/user/polymarket-lab/studies/gaps/leads_archive_replay/lead1`
  -> out/summary.json, out/tickets.csv, out/report.txt.
- `python3 -I run_checks.py <same two args>` -> out/trade_check.json (archive trade rows near chosen fills).
- results.md.

## Finished 20:20 UTC
- Main run stopped by STOP at 20:08 UTC after 433 hours of the sha1 order (432 processed, 1 not in the archive); no
  background process left. Analysis and trade check done; results.md written. Decision ARCHIVE-FAIL (stop A, 3rd losing
  ticket at ticket 94 of 115 in time order). To extend: remove STOP and rerun the driver command (skips done hours),
  then analyze.py and run_checks.py.
