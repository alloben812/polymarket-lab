# PROGRESS R4-04
Start (date -u): Tue Dec  1 05:41:05 UTC 2026
sha256 protocol.md 3328c51bf3b00b975d56afd50f76a25ecd67e4e0650355e4747a19843846f7af
sha256 round2/COMMON.md 127c04a62d3a02612e1f2a469841832defd7fe1bbc3c6842a8d13c495071bbe8
sha256 round1/COMMON.md 1751e69326f56dded121a7d6e128a5de1095bfd45fbae09725ff3976b11f1f38
- step 1 (data search) started 05:41; read the three rules.
- 06:02 NOTES_IMPL.md + NOTES_IMPL.frozen.md saved; side check 50/50 (out/side_check_50.csv); extraction running (s2_extract.py)
- 06:19 memory breach found and fixed: the first runs reached RSS 4.6-6.9 GB on crypto hours (13.6M candidate rows incl. short-crypto price_change rows), killed; code changed (print-only for short crypto slugs, chunked event loop, system allocator + malloc_trim, abort on any file error); full rerun from scratch started 06:19 (run_main4.log). Deviation to report: peak RSS above 2.5 GB for about 15 minutes before the kill.
- 06:38 addenda to NOTES_IMPL.md (frozen copy unchanged)
- 06:19-07:50 extraction pass (s2_extract.py) after memory fixes; two further crashes/restarts (elections hour with zero events at 06:56, weather memory 3.8 GB at 06:44), all hours rewritten; deadline 07:50 stopped it after 122 hours (2026-11-20T00 .. 2026-11-25T01), no fetch failures.
- 07:51 s4_marks.py, s5_tables.py, s6_sports.py ran on the 122 hours: verdict NEUTRAL (D1 175,023 USD/day, D2 -0.0169, bootstrap -0.0503/+0.0190, D3 -0.0365).
- 07:55 s8_meta.py, s7_report.py wrote out/run_meta.json and results.md. Finished.
- End (date -u): Tue Dec  1 07:54:38 UTC 2026; sha256 protocol.md 3328c51bf3b00b975d56afd50f76a25ecd67e4e0650355e4747a19843846f7af; round2/COMMON.md 127c04a62d3a02612e1f2a469841832defd7fe1bbc3c6842a8d13c495071bbe8; round1/COMMON.md 1751e69326f56dded121a7d6e128a5de1095bfd45fbae09725ff3976b11f1f38 (all three unchanged)
