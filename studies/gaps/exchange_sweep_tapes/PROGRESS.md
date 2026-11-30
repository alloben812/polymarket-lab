# PROGRESS (exchange_sweep_tapes)

Updated 2026-11-30 13:34 UTC. D=/home/user/polymarket-lab/data/exchange_sweep_tapes. Status: results.md written (partial).

Done
- s1_select.py -> $D/sample.json (12,300 markets, 82 families x top 150), $D/pilot.json, out/universe.json
- protocol.md written 13:19 UTC (frozen); Amendment 1 added 13:23 UTC (API refused, data source = lab caches)
- main download (s2_fetch.py) STOPPED 13:21 UTC after three 429 answers (76 markets in $D/raw/tapes). Do NOT restart it:
  a refusal is final for this study.
- s2b_cache.py -> $D/raw/cache_tapes (4,714 tapes, status.jsonl with source per market), $D/raw/sample_cache.json
- s3_events.py -> $D/events.jsonl.gz (979 events); s4_report.py -> out/families.json, out/summary.json, out/deepdive.json
- s5_tables.py -> out/tables.md; d1_contemporaneous.py (unplanned diagnostic) -> out/diag_left_behind.json
- results.md = scratch head + out/tables.md + scratch tail (assembled 13:33 UTC)

Nothing running in the background.

Reproduce (from studies/gaps/exchange_sweep_tapes)
- `python3 -I s2b_cache.py $D/raw/cache_tapes`
- `python3 -I s3_events.py $D/raw/sample_cache.json $D/raw/cache_tapes $D/events.jsonl.gz`
- `python3 -I s4_report.py $D/raw/sample_cache.json $D/raw/cache_tapes $D/events.jsonl.gz out`
- `python3 -I s5_tables.py out` ; `python3 -I d1_contemporaneous.py $D/events.jsonl.gz $D/raw/cache_tapes out/diag_left_behind.json`

Open
- audit.md by an independent agent (AGENTS.md rule 7).
- Unmeasured families (esports other than CS2 moneylines, MLB, NHL, MMA, F1, cricket, international soccer, props) need
  tapes the API did not let this study download.
