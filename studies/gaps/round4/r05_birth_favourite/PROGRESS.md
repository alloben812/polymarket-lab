# PROGRESS R4-05
Start (date -u): Tue Dec  1 08:04:57 UTC 2026
sha256 protocol.md 5ad6631f407e75be38ab94179fdd2931cb96bb668ed83ee5ede2d9c1ff80a7d3
sha256 round2/COMMON.md 127c04a62d3a02612e1f2a469841832defd7fe1bbc3c6842a8d13c495071bbe8
sha256 round1/COMMON.md 1751e69326f56dded121a7d6e128a5de1095bfd45fbae09725ff3976b11f1f38
- 08:04 read the three rule files and R4-04 notes/scripts.
- 08:16 NOTES_IMPL.md + NOTES_IMPL.frozen.md saved (before any deciding number); extraction (s2_extract.py, 118 hours, deadline 10:45) running since 08:11; gamma esports records fetched (21 requests)
- 08:34 extraction restarted once (esports file now processed in 2 market batches: first run peaked at 2.26 GB resident in 30 s samples); hours 25T02..26T20 (43 hours) were done by the first run (state saved after each hour; killed right after a completed hour); first run log run_main1.log, second run_main2.log; fine memory sampler mon2.sh (0.5 s)
- 09:30 main pass finished: 117 of 118 hours; hour 2026-11-29T19 FETCH FAILED (hole). Repair pass s2b_extract_fix.py (hours 28T12..29T23, markets with nm_hour >= 28T12, fresh state, retries, hours_fix/) started 09:31; merge by market afterwards
- 09:47 repair pass finished (36 hours incl. 29T19); next: s2c_merge, s4, s5, s6, checks
- 08:11 extraction (main pass) started; 08:34 restarted once with the esports file in 2 batches (memory); 09:30 main pass finished with 117 of 118 hours (29T19 download failed); 09:31-09:47 repair pass (28T12..29T23, retries, hours_fix/); 09:47 s2c_merge (overlap check: 260/260 snapshots and 71/71 triggers identical)
- 09:48 s4_marks, s5_entries, s6_tables on all 118 hours: verdict KILL (RET -0.1106, 5th percentile -0.1280, 375 entries, 227 events); checks c1 (87/87 snapshots identical to an independent replay), c2, c3 (walks re-priced, max diff 3.6e-15)
- 10:00 scripts made independent of the absolute repo path (outputs byte-identical); results.md written by s7_report.py
- End (date -u): Tue Dec  1 10:01:37 UTC 2026; sha256 protocol.md 5ad6631f407e75be38ab94179fdd2931cb96bb668ed83ee5ede2d9c1ff80a7d3; round2/COMMON.md 127c04a62d3a02612e1f2a469841832defd7fe1bbc3c6842a8d13c495071bbe8; round1/COMMON.md 1751e69326f56dded121a7d6e128a5de1095bfd45fbae09725ff3976b11f1f38 (all three unchanged)
