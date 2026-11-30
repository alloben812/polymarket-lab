# Lead 2 archive replay: progress

Updated 2026-11-30 19:19 UTC. Finished.

## Done
- Hashes checked at start (protocol.md, pmlab/fair.py, pmlab/stats.py all match).
- Market list from gamma: `gamma_list.py` -> `data/leads_archive_replay/lead2/meta/{events_raw.json,markets.json}`
  (2,743 markets, 235 events, windows inside the archive 2026-08-18T00..2026-11-30T05). Copy of the list in `out/markets.csv`.
- Category discovery on 4 hours (`where.py`): mention markets sit in pop-culture, tech, politics, finance and sports.
- Pilot: first 6 hours (2026-08-18T06..11), timing about 1-6 s an hour.

## Finished (19:16 UTC)
- Main run stopped by the clock at 19:10 UTC after 838 of 911 hours; the remaining 73 hours were run at 19:13-19:17
  (log run3.log): 911 of 911 planned hours processed, no failed hour.
- Analysis done: `python3 -I analyze.py /home/user/polymarket-lab/data/leads_archive_replay/lead2 .` -> ARCHIVE-FAIL at
  the 210-ticket checkpoint; see results.md. No background process left running.
