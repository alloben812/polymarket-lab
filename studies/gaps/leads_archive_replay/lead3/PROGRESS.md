# Lead 3 archive replay: progress

Updated 2026-11-30 19:05 UTC by the executing agent. **Finished.** Decision: ARCHIVE-FAIL (see results.md).

## Done
- Hashes at start (18:11) and end (19:00-19:05 UTC) equal to the protocol.
- Gamma listing (data/leads_archive_replay/lead3/gamma/events.jsonl.gz), market list (markets.parquet, 15,199
  markets), planned hours (hours.txt, 678).
- Main run 18:23-18:58 UTC: 676 of 678 hours downloaded, extracted (ext/<hour>.pkl, gzip pickles) and replayed
  (res/tickets_off0..4.parquet). 2026-11-30T16/T17: 404, not in the archive yet.
- Analysis: out/summary.json, out/tickets.csv (order decisions only; all rows in
  data/leads_archive_replay/lead3/tickets_all_off0.{parquet,csv}), results.md.

## Nothing runs in the background.

## Commands (to reproduce from the extracts)
- `python3 -I replay.py data/leads_archive_replay/lead3/markets.parquet data/leads_archive_replay/lead3/ext data/leads_archive_replay/lead3/hours.txt data/leads_archive_replay/lead3/res 100000 0,1,2,3,4`
- `python3 -I analyze.py data/leads_archive_replay/lead3/res data/leads_archive_replay/lead3/markets.parquet data/leads_archive_replay/lead3/hours.txt studies/gaps/leads_archive_replay/lead3/out data/leads_archive_replay/lead3`
- `python3 -I check_side.py data/leads_archive_replay/lead3/tickets_all_off0.parquet data/leads_archive_replay/lead3/markets.parquet data/leads_archive_replay/lead3/binance`
- `python3 -I losers_underlying.py studies/gaps/leads_archive_replay/lead3/out/summary.json data/leads_archive_replay/lead3/binance`
- From scratch: `gamma_list.py`, `build_markets.py`, then `driver.sh hours.txt markets.parquet` (about 35 min).
