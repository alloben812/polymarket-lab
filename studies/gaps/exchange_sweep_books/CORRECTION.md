# Correction: event-table writer bug in the book sweep (2026-11-30)

Written 2026-11-30, after the independent audit (`audit.md`, check 2). Protocol, thresholds, definitions and variants
are unchanged; only the code that writes the per-event tables was fixed, and the affected hour files were computed
again from the raw archive.

## What was wrong

`sweep.py` wrote the per-event rows of each (hour, category) file with `pa.Table.from_pylist(ev)`. That call takes the
column list from the FIRST row only. Rows of reverted events and of events without a 10-minute reference carry no
stale, upper-bound or ref60 keys (and rows without a reference also carry no `chk`, `ref60`, `conf60`). So:

- in every file whose first event was not confirmed, the stale-money columns (`sh_*`, `usd_*`, `pg_*`, `pf_*`,
  `rm_*`, `tk_*`) and the upper-bound columns (`ubg*`, `ubf*`) of ALL events were dropped;
- in every file whose first event had no confirmation against the 60 s reference (or no reference), the exploratory
  ref60 columns (`xg_*`, `xf_*`, `xubg50_*`, `xubf50_*`) of all events were dropped; with a no-reference first row
  also `chk`, `ref60` and `conf60`.

`analyze.py` then filled the missing values with 0. Scan of the old tables (own scan, criterion wider than the
audit's `pg_5` test):

| sample | event files | files without stale / UB columns (confirmed events in them) | files missing only ref60 / chk columns | files re-run |
|---|---|---|---|---|
| main, 20-29 Nov | 2,976 | 962 (20,420 of 41,652 confirmed, 49%; same as the audit) | 269 (5,182 confirmed) | 1,231 in 240 hours |
| extension, 2-6 Nov | 1,104 | 272 | 88 | 360 in 116 hours |

The real-time rule (`rt` files) was not affected: all its rows carry the same keys. Event counts, confirmation,
clusters and triggers were not affected either.

## The fix (only the writer)

Tables are now built column by column from fixed schemas: the same 284 event columns in every file (all three taker
delay variants L0 / L0.25 / L1; a value a row does not have is null), the same 98 trigger columns, the same 5
new-market columns; a row key outside the schema raises an error instead of being dropped. `analyze.py` already
treats null like a missing column (it picks the L column of each market only where it is not null), so nothing else
changed. Diff of `sweep.py`:

```diff
@@ -39,6 +39,56 @@
             "unknown": 0.05, "crypto": 0.01, "crypto.bitcoin": 0.01}
 
 
+# ---- output schemas (fix 2026-11-30, CORRECTION.md): every file gets the same columns, whatever its first row ----
+# pa.Table.from_pylist takes the columns from the first row only, so files whose first event was reverted or had no
+# reference lost the stale / upper-bound / ref60 columns of every event. Tables are now built column by column from
+# these fixed lists; a key missing in a row is written as null. L = taker-delay variants of all categories.
+ALL_L = [0.0, 0.25, 1.0]
+_F, _I, _S, _B = pa.float64(), pa.int64(), pa.string(), pa.bool_()
+
+
+def _ev_schema():
+    f = [("cid", _S), ("t0", _I), ("tdet", _I), ("m0", _F), ("sgn", _F), ("dmove", _F), ("ref", _F), ("ref_src", _S),
+         ("conf", _B), ("chk", _I), ("ref60", _F), ("conf60", _B)]
+    for dl in (0, 1, 2, 5, 10, 30):
+        f += [(f"xg_{dl}", _F), (f"xf_{dl}", _F)]
+    for Lx in ALL_L:
+        for dl in (1, 2, 5, 10, 30):
+            f += [(f"xubg50_{dl}_L{Lx:g}", _F), (f"xubf50_{dl}_L{Lx:g}", _F)]
+    for dl in DELAYS:
+        f += [(f"sh_{dl:g}", _F), (f"usd_{dl:g}", _F), (f"pg_{dl:g}", _F), (f"pf_{dl:g}", _F)]
+        if dl in (1, 5, 60):
+            f += [(f"rm_{dl:g}", _F), (f"tk_{dl:g}", _F)]
+    for Lx in ALL_L:
+        for dl in DELAYS[1:]:
+            for S in UB_SIZES:
+                f += [(f"ubg{S}_{dl:g}_L{Lx:g}", _F), (f"ubf{S}_{dl:g}_L{Lx:g}", _F)]
+    return pa.schema(f)
+
+
+def _rt_schema():
+    f = [("cid", _S), ("tau", _I), ("m0", _F), ("sgn", _F), ("ptrig", _F), ("mark", _F), ("mark_src", _S), ("res", _F)]
+    for Lx in ALL_L:
+        for dl in RT_DELAYS:
+            for S in RT_SIZES:
+                k = f"{S}_{dl}_L{Lx:g}"
+                f += [("sh" + k, _F), ("cost" + k, _F), ("ff" + k, _F)]
+    return pa.schema(f)
+
+
+EV_SCHEMA, RT_SCHEMA = _ev_schema(), _rt_schema()
+NM_SCHEMA = pa.schema([("cid", _S), ("slug", _S), ("question", _S), ("outcomes", _S), ("assets", _S)])
+
+
+def rows_to_table(rows, schema):
+    """build a table column by column with a fixed schema; keys absent from a row become null; unknown keys fail"""
+    names = set(schema.names)
+    extra = {k for r in rows for k in r} - names
+    if extra:
+        raise ValueError(f"row keys not in schema: {sorted(extra)[:5]}")
+    return pa.table({fld.name: pa.array([r.get(fld.name) for r in rows], type=fld.type) for fld in schema}, schema=schema)
+
+
 def curl(url, path, tries=4):
     for a in range(tries):
         r = subprocess.run(["curl", "-s", "-L", "--fail", "-A", UA, "--max-time", "900", "-o", path, url])
@@ -618,14 +668,14 @@
         res["file"] = fn
         base = f"{outd}/{tag}.{cat}"
         if ev:
-            pq.write_table(pa.Table.from_pylist(ev), base + ".ev.parquet")
+            pq.write_table(rows_to_table(ev, EV_SCHEMA), base + ".ev.parquet")
         if rt:
-            pq.write_table(pa.Table.from_pylist(rt), base + ".rt.parquet")
+            pq.write_table(rows_to_table(rt, RT_SCHEMA), base + ".rt.parquet")
         pq.write_table(pa.table({"cid": list(mk.keys()), "ntr": [v[0] for v in mk.values()], "usd": [v[1] for v in mk.values()],
                                  "canon": [v[2] for v in mk.values()], "resv": [v[3] for v in mk.values()]}), base + ".mk.parquet")
         nmr = res.pop("new_markets", [])
         if nmr:
-            pq.write_table(pa.Table.from_pylist(nmr), base + ".nm.parquet")
+            pq.write_table(rows_to_table(nmr, NM_SCHEMA), base + ".nm.parquet")
         summary["files"].append(res)
         print(tag, cat, json.dumps(res), flush=True)
     for f in os.listdir(tmp):
```

Re-run code: `refix.py` (downloads only the listed (hour, category) files from HF
`chitoyuuri/polymarket-l2-v3-1-archive` into `data/exchange_sweep_books/raw/fix/`, two downloads and two processing
workers at most, runs `sweep.process_file` and the fixed writer, deletes the raw files) and `refix_merge.py` (checks
each new table against the old one and only then swaps the event file; old event files kept in
`data/exchange_sweep_books/hours_old_ev/` and `ext_hours_old_ev/`).

## What was re-run

- Main sample: all 1,231 affected (hour, category) files in all 240 hours (no hour was free of the bug), downloaded
  again from HF on 2026-11-30 17:05-17:42 UTC (user agent "research-probe/1.0", two downloads at a time, no 429 and no
  403), processed with the fixed code, raw files deleted. 1,745 unaffected event files were kept as they were.
- Extension (2-6 Nov): all 360 affected files in 116 hours, 17:42-17:46 UTC. The 19 Nov hours in `ext_hours_nov19/`
  (6 affected files) are not part of any reported number and were not re-run.
- Check of every re-run file before it replaced the old one (`refix_merge.py`, report in
  `data/exchange_sweep_books/fix_logs/merge_main.json` and `merge_ext.json`): same rows, equal values in every column
  the old file had, and the re-computed trigger (`rt`) and market (`mk`) tables equal to the old ones. 1,231 of 1,231
  and 360 of 360 passed; 0 problems. A rescan of all 2,976 main and 1,104 extension event files finds no file without
  the stale, upper-bound or ref60 columns.
- Reproduction on three UNAFFECTED files (2026-11-25T01 crypto, 2026-11-25T01 weather, 2026-11-25T09 esports;
  output in `data/exchange_sweep_books/hours_check/`): event, trigger and market tables equal to the old ones in all
  old columns (26, 29 and 51 events; 214, 144 and 214 columns); the added columns are the L variants the category
  does not use and are null everywhere.
- Then `meta.py` (extension, then main), `analyze.py` (extension into `data/exchange_sweep_books/ext_out/`, main into
  `out/`), `report.py`, `crosscheck.py` and `extension_json.py` (rebuilds `out/extension.json` and the extension,
  cross-check and verdict blocks of `out/summary.json`, which analyze.py does not write) were run;
  `correction_compare.py` and `correction_tables.py` produced the comparisons below
  (`data/exchange_sweep_books/fix_logs/correction_compare.json`).
- `meta.py` re-run: the metadata of every market with an event or a trigger is identical to the published one. The
  gamma cache had grown during the extension's lookups, so 2,695 markets that never traded and never repriced moved
  from `<category>_noslug` to their named families; only the "markets" counts of those families change in Table A.
- `crosscheck.py`: identical output (13 of 13 markets within 5%, median ratio 1.000).

## Headline numbers, old and new (USD a week, all families, 240 hours of 20-29 Nov)

| measure | old (results.md before the fix) | audit's scaled estimate | new (exact) | new / old |
|---|---|---|---|---|
| stale stock standing at 0 s | 8,604,450 | 18,184,165 | 18,440,162 | 2.14 |
| stale stock standing at 1 s | 8,158,283 | - | 17,539,434 | 2.15 |
| stale stock standing at 5 s | 9,653,889 | 20,991,854 | 20,954,616 | 2.17 |
| stale stock standing at 60 s | 14,650,378 | 31,679,157 | 32,065,495 | 2.19 |
| upper bound, 50 USD order at 5 s, 600 s reference | 131,265 | 278,125 | 285,667 | 2.18 |
| upper bound, 50 USD order at 5 s, 60 s reference (exploratory) | 21,854 | 45,893 | 45,436 | 2.08 |
| change from the 600 s to the 60 s reference | -83% | -83% | -84% | |
| upper bound, 20 USD order at 5 s | 55,470 | - | 120,469 | 2.17 |
| families passing the slow screen (of 97) | 36 | 44 (audit's own screen; 43 before) | 39 | |
| families passing the tradable test | 1 (esports_dota2) | unchanged (rule not affected) | 1 (esports_dota2) | |
| real-time rule, 50 USD at 5 s (not affected) | -8,949 | - | -8,949 | |
| replay check, events checked / full match | 73,765 / 98.4% | - | 83,861 / 98.4% | |
| events / confirmed / triggers (not affected) | 97,731 / 41,652 / 10,248 | - | 97,731 / 41,652 / 10,248 | |

Extension (2-6 Nov, small categories, labelled, not pooled):

| measure | old | new |
|---|---|---|
| stale stock at 0 s | 1,147,767 | 1,983,252 |
| stale stock at 5 s | 733,497 | 1,385,716 |
| stale stock at 60 s | 947,448 | 1,891,546 |
| upper bound 50 USD at 5 s | 23,750 | 40,247 |
| ref60 upper bound 50 USD at 5 s | 5,060 | 7,905 |
| real-time rule 50 USD at 5 s | -2,868 | -2,868 |
| elections_other: stale at 5 s / UB 50 USD at 5 s / gone in 1 s | 37,299 / 2,395 / 36% | 60,740 / 3,997 / 34% |
| esports_cs2: stale at 5 s / UB 50 USD at 5 s / gone in 1 s | 503,517 / 12,954 / 15% | 915,504 / 23,892 / 14% |
| esports_dota2: stale at 5 s / UB 50 USD at 5 s / gone in 1 s | 90,119 / 2,705 / 19% | 150,179 / 3,920 / 18% |

## Per family, old and new (USD a week; families with at least one confirmed event)

| family | stale at 5 s old / new | UB 50 USD at 5 s old / new | early old / new | late old / new | ref60 UB old / new | gone 1 s old / new | slow old / new | tradable old / new |
|---|---|---|---|---|---|---|---|---|
| sports_tennis_moneyline | 4,136,990 / 8,821,140 | 11,401 / 26,307 | 12,096 / 25,853 | 10,707 / 26,762 | 2,406 / 6,004 | -36% / -35% | YES / YES | no / no |
| crypto_updown_5m_btc | 1,188,135 / 2,116,163 | 7,497 / 13,242 | 6,018 / 12,316 | 8,976 / 14,168 | 1,917 / 3,399 | -1% / -1% | YES / YES | no / no |
| sports_soccer_other_moneyline | 573,113 / 1,546,869 | 22,075 / 51,715 | 22,776 / 48,457 | 21,374 / 54,973 | 2,192 / 5,517 | 44% / 40% | YES / YES | no / no |
| crypto_updown_5m_alt | 575,655 / 1,213,648 | 13,435 / 27,012 | 13,079 / 26,191 | 13,791 / 27,833 | 2,291 / 4,660 | 4% / 4% | YES / YES | no / no |
| esports_cs2 | 495,529 / 945,515 | 11,848 / 22,338 | 12,969 / 22,071 | 10,726 / 22,604 | 2,478 / 3,826 | 19% / 18% | YES / YES | no / no |
| sports_nfl_moneyline | 273,608 / 841,988 | 387 / 1,110 | 123 / 390 | 651 / 1,831 | 31.8 / 126 | 28% / 26% | YES / YES | no / no |
| sports_cbb_moneyline | 384,893 / 829,679 | 6,095 / 12,241 | 4,361 / 9,209 | 7,828 / 15,273 | 1,250 / 2,520 | -13% / -7% | YES / YES | no / no |
| sports_cfb_moneyline | 230,871 / 719,761 | 1,247 / 4,251 | 933 / 4,080 | 1,561 / 4,422 | 211 / 651 | 23% / 14% | YES / YES | no / no |
| sports_soccer_other_total | 229,580 / 531,368 | 8,967 / 21,659 | 9,526 / 24,094 | 8,408 / 19,225 | 812 / 2,204 | 37% / 38% | YES / YES | no / no |
| sports_nba_moneyline | 221,490 / 514,429 | 613 / 1,549 | 506 / 1,457 | 719 / 1,641 | 241 / 412 | 17% / 2% | YES / YES | no / no |
| esports_dota2 | 240,892 / 460,260 | 3,207 / 6,155 | 3,355 / 5,918 | 3,059 / 6,392 | 518 / 880 | 18% / 17% | YES / YES | YES / YES |
| sports_nba_spread | 158,301 / 397,931 | 4,952 / 12,435 | 5,614 / 12,430 | 4,291 / 12,440 | 1,125 / 1,949 | 19% / 16% | YES / YES | no / no |
| crypto_updown_15m_btc | 130,021 / 303,250 | 2,523 / 5,423 | 1,746 / 3,405 | 3,300 / 7,441 | 1,072 / 1,713 | -4% / -5% | YES / YES | no / no |
| sports_nba_total | 122,633 / 273,567 | 3,395 / 7,732 | 4,317 / 9,714 | 2,473 / 5,749 | 535 / 1,063 | 11% / 9% | YES / YES | no / no |
| sports_nfl_spread | 91,197 / 256,299 | 2,198 / 6,157 | 1,283 / 7,264 | 3,112 / 5,050 | 288 / 1,074 | 48% / 37% | YES / YES | no / no |
| sports_soccer_other_spread | 103,079 / 252,939 | 4,227 / 10,697 | 5,728 / 13,256 | 2,725 / 8,139 | 186 / 679 | 49% / 48% | YES / YES | no / no |
| sports_cfb_spread | 100,516 / 133,710 | 1,656 / 2,672 | 2,075 / 3,068 | 1,236 / 2,275 | 91.0 / 256 | 28% / 33% | no / no | no / no |
| sports_cbb_spread | 74,087 / 120,562 | 4,284 / 7,474 | 2,150 / 3,404 | 6,418 / 11,544 | 596 / 1,157 | 5% / 2% | YES / YES | no / no |
| sports_nfl_total | 39,435 / 106,075 | 1,001 / 1,936 | 404 / 1,731 | 1,598 / 2,141 | 93.2 / 272 | 42% / 37% | YES / YES | no / no |
| crypto_updown_15m_alt | 42,745 / 95,145 | 4,212 / 9,334 | 4,879 / 9,974 | 3,545 / 8,695 | 597 / 1,501 | 2% / 6% | YES / YES | no / no |
| sports_nhl_moneyline | 49,894 / 85,401 | 647 / 1,646 | 407 / 1,347 | 886 / 1,944 | 105 / 242 | 27% / 35% | YES / YES | no / no |
| sports_cbb_total | 48,945 / 80,678 | 2,766 / 5,162 | 981 / 1,701 | 4,550 / 8,623 | 317 / 746 | -17% / -12% | YES / YES | no / no |
| crypto_updown_1h | 24,776 / 57,990 | 3,111 / 7,218 | 2,412 / 4,561 | 3,809 / 9,876 | 634 / 1,367 | -1% / -7% | YES / YES | no / no |
| sports_nhl_total | 21,431 / 46,947 | 1,219 / 3,105 | 1,161 / 3,519 | 1,277 / 2,691 | 146 / 332 | 4% / 22% | YES / YES | no / no |
| sports_nhl_spread | 18,172 / 38,338 | 678 / 2,213 | 632 / 2,758 | 724 / 1,669 | 130 / 279 | 36% / 35% | YES / YES | no / no |
| crypto_hit | 6,110 / 31,860 | 202 / 756 | 285 / 1,073 | 119 / 438 | 176 / 235 | 10% / 11% | YES / YES | no / no |
| sports_cfb_total | 17,356 / 21,553 | 314 / 456 | 328 / 401 | 300 / 511 | 10.1 / 20.8 | 14% / 36% | YES / YES | no / no |
| crypto_updown_4h | 12,465 / 20,608 | 1,105 / 2,339 | 1,016 / 2,158 | 1,193 / 2,520 | 134 / 399 | -15% / -17% | YES / YES | no / no |
| sports_cricket | 8,038 / 19,800 | 219 / 431 | 72.1 / 217 | 366 / 645 | 4.4 / 59.8 | -16% / -5% | no / YES | no / no |
| sports_soccer_other_prop | 4,938 / 17,234 | 472 / 1,336 | 742 / 2,092 | 202 / 579 | 104 / 214 | 74% / 68% | YES / YES | no / no |
| commodity_updown | 6,981 / 12,647 | 1,905 / 4,001 | 2,599 / 4,993 | 1,212 / 3,009 | 552 / 737 | -41% / -35% | YES / YES | no / no |
| elections_other | 312 / 6,893 | 70.5 / 226 | 26.4 / 26.4 | 115 / 425 | 14.6 / 29.9 | 66% / 60% | no / no | no / no |
| crypto_above | 1,998 / 6,736 | 509 / 1,158 | 464 / 1,124 | 554 / 1,192 | 126 / 247 | -5% / 6% | YES / YES | no / no |
| esports_valorant | 3,532 / 5,871 | 659 / 1,179 | 407 / 458 | 910 / 1,900 | 37.4 / 61.4 | 41% / 46% | YES / YES | no / no |
| culture_post_counts | 4,186 / 4,497 | 476 / 530 | 678 / 719 | 275 / 341 | 90.9 / 126 | 24% / 25% | YES / YES | no / no |
| crypto_range | 1,590 / 3,052 | 146 / 231 | 65.5 / 141 | 226 / 321 | 40.3 / 41.3 | -129% / -71% | no / no | no / no |
| crypto_other | 1,938 / 2,947 | 80.4 / 116 | 126 / 157 | 34.3 / 74.8 | 6.3 / 40.5 | 18% / -13% | no / YES | no / no |
| culture_other | 1,429 / 1,460 | 106 / 123 | 108 / 136 | 105 / 111 | 12.5 / 21.4 | 8% / 14% | no / no | no / no |
| sports_golf_motor | 640 / 1,443 | 16.3 / 76.2 | 32.7 / 63.1 | 0.0 / 89.2 | 0.0 / 2.2 | -4% / -1% | no / no | no / no |
| finance_levels | 821 / 1,327 | 68.5 / 135 | 61.9 / 192 | 75.2 / 78.0 | 0.7 / 0.7 | 19% / 11% | no / YES | no / no |
| finance_updown | 994 / 1,178 | 57.7 / 67.4 | 28.0 / 42.6 | 87.3 / 92.2 | 4.0 / 4.0 | -1% / -5% | no / no | no / no |
| weather_temp_high | 772 / 1,121 | 548 / 824 | 408 / 619 | 689 / 1,029 | 127 / 157 | 98% / 98% | YES / YES | no / no |
| economy_macro | 1,055 / 1,119 | 168 / 201 | 240 / 259 | 95.6 / 143 | 22.2 / 31.6 | 38% / 38% | YES / YES | no / no |
| ai | 774 / 816 | 204 / 230 | 259 / 291 | 150 / 170 | 63.3 / 75.4 | 96% / 96% | YES / YES | no / no |
| sports_futures | 274 / 795 | 25.6 / 53.5 | 25.2 / 47.7 | 26.0 / 59.4 | 0.5 / 6.7 | 30% / 44% | no / no | no / no |
| world | 261 / 451 | 40.1 / 102 | 25.6 / 27.1 | 54.5 / 176 | 11.3 / 14.1 | 63% / 60% | no / no | no / no |
| culture_movies | 287 / 303 | 45.6 / 54.4 | 67.8 / 67.8 | 23.5 / 40.9 | 0.8 / 0.8 | 44% / 45% | no / no | no / no |
| sports_combat | 284 / 284 | 11.2 / 11.2 | 22.5 / 22.5 | 0.0 / 0.0 | 1.6 / 7.7 | -0% / -0% | no / no | no / no |
| finance_other | 223 / 236 | 18.4 / 28.9 | 24.7 / 44.4 | 12.0 / 13.3 | 1.4 / 1.4 | -68% / -48% | no / no | no / no |
| tech | 204 / 209 | 21.4 / 25.1 | 41.9 / 43.3 | 0.9 / 6.9 | 8.7 / 8.7 | 60% / 63% | no / no | no / no |
| politics | 188 / 188 | 40.9 / 40.9 | 35.1 / 35.1 | 46.8 / 46.8 | 24.8 / 26.9 | 41% / 43% | no / no | no / no |
| other | 93.4 / 122 | 10.9 / 15.6 | 21.9 / 22.1 | 0.0 / 9.1 | 0.0 / 0.0 | -46% / -22% | no / no | no / no |
| geopolitics | 98.2 / 99.5 | 34.0 / 35.3 | 17.6 / 18.4 | 50.4 / 52.1 | 6.3 / 15.7 | 79% / 81% | no / no | no / no |
| weather_temp_low | 40.1 / 90.3 | 38.8 / 86.8 | 23.9 / 40.6 | 53.7 / 133 | 6.3 / 13.5 | 97% / 94% | YES / YES | no / no |
| mentions | 13.1 / 13.1 | 3.9 / 3.9 | 4.1 / 4.1 | 3.8 / 3.8 | 2.5 / 2.5 | 66% / 66% | no / no | no / no |
| sports_tennis_spread | 0.4 / 4.8 | 0.4 / 4.8 | 0.8 / 4.3 | 0.0 / 5.4 | 0.2 / 3.7 | 46% / -10% | no / no | no / no |
| business | 4.5 / 4.5 | 2.5 / 2.5 | 5.0 / 5.0 | 0.0 / 0.0 | 0.0 / 0.0 | 22% / 25% | no / no | no / no |
| earnings | 4.2 / 4.2 | 4.2 / 4.2 | 8.3 / 8.3 | 0.0 / 0.0 | 0.0 / 0.0 | -0% / -0% | no / no | no / no |
| economy_fed | 0.5 / 0.5 | 0.5 / 0.5 | 1.0 / 1.0 | 0.0 / 0.0 | 0.5 / 0.5 | 90% / 90% | no / no | no / no |
| sports_tennis_total | 0.0 / 0.5 | 0.0 / 0.5 | 0.0 / 1.0 | 0.0 / 0.0 | 0.0 / 1.0 | - / -293% | no / no | no / no |
| science | 0.4 / 0.4 | 0.4 / 0.4 | 0.0 / 0.0 | 0.7 / 0.7 | 0.0 / 0.0 | 99% / 99% | no / no | no / no |
| crypto_launch | 0.0 / 0.0 | 0.0 / 0.0 | 0.0 / 0.0 | 0.0 / 0.0 | 0.0 / 0.0 | -326% / 87% | no / no | no / no |
| esports_other | 0.0 / 0.0 | 0.0 / 0.0 | 0.0 / 0.0 | 0.0 / 0.0 | 0.0 / 0.0 | 100% / 96% | no / no | no / no |
| sports_nba_prop | 0.0 / 0.0 | 0.0 / 0.0 | 0.0 / 0.0 | 0.0 / 0.0 | 0.0 / 0.0 | 0% / 0% | no / no | no / no |
| sports_nfl_prop | 0.0 / 0.0 | 0.0 / 0.0 | 0.0 / 0.0 | 0.0 / 0.0 | 0.0 / 0.0 | - / - | no / no | no / no |
| weather_other | 0.0 / 0.0 | 0.0 / 0.0 | 0.0 / 0.0 | 0.0 / 0.0 | 0.0 / 0.0 | 58% / 73% | no / no | no / no |

## Families whose flag changed

- Slow screen (protocol section 9, 50 USD at 5 s >= 20 USD a week in both halves from >= 10 clusters, top cluster
  <= 50%): 36 -> 39 families. Added: `crypto_other` (early 157 / late 75 USD a week, 14 / 12 positive clusters; before
  8 / 6 clusters), `finance_levels` (192 / 78, 16 / 11 clusters; before 9 / 9), `sports_cricket` (217 / 645, 22 / 25
  clusters, top cluster 14% / 17%; before 7 clusters early). None removed.
- `geopolitics`, which the audit's estimate expected to pass, does not: its early part has 6 positive clusters (needs 10)
  and a top-cluster share of 48%. The audit applied its own version of the screen (43 families before the fix, against
  the author's 36), so its flag list differs from the protocol's (`crypto_range`, `elections_other`,
  `sports_cfb_spread` (early top cluster 51%) and `world` pass there and not here).
- Tradable test: unchanged, one family (`esports_dota2`, late part), because it rests on the real-time rule, which the
  bug did not touch. The verdict of the study does not change: no slow stale money for a slow follower; the screen
  is hindsight-driven and passes wherever money trades.

## Agreement with the audit

- Independent recomputation on the audited family-hours (`audit/compare_rows.csv`, 30 family-hours of 19 hours, five
  families): stale profit at 5 s **1,093,776 USD (new) vs 1,089,405 (auditor), +0.4%**; upper bound of a 50 USD order
  at 5 s **6,068.6 vs 6,062.5, +0.1%**. On the 14 family-hours whose columns had been lost: 647,694 vs 644,357 and
  3,507.7 vs 3,509.6 (old tables: 0 and 0). On the 16 that had kept them the numbers are the old ones (446,082 vs
  445,048; 2,560.9 vs 2,552.9; the auditor replays on the receive clock). 26 of 30 family-hours agree within 1% and 29
  within 5% on stale profit (largest gap 7.0%), 28 within 1% and 30 within 5% on the upper bound. Confirmed events
  636 = 636.
- Scaled estimate (`audit/fix_estimate.json`): totals within 3% (upper bound 285,667 vs 278,125, +2.7%; ref60 45,436 vs
  45,893, -1.0%; stale stock at 0 / 5 / 60 s +1.4% / -0.2% / +1.2%). Per family the scaling is noisier: for the 33
  family-parts with an estimate above 500 USD a week the exact figure differs from the estimate by -43% to +136%
  (median +3%); the large families are close (tennis early 25,853 vs 27,283, late 26,762 vs 27,074; Dota 2
  5,918 / 6,392 vs 6,482 / 5,736; NHL winner 1,347 / 1,944 vs 1,204 / 1,803; weather high 619 / 1,029 vs 612 / 1,108).
- The audit's statements that the ratio ref60 / 600 s stays at about -83% and that the real-time rule is unaffected
  hold exactly (-84%; -8,949 USD a week, unchanged).

## Superseded numbers elsewhere in results.md

Every stale-stock, upper-bound, ref60 and per-event dollar figure of results.md written before this correction is
about 2.1-2.2 times too low (deep dive: tennis 5.17 -> 11.92 USD per event at 50 USD and 5 s; BTC 5m 20.53 -> 36.26;
soccer result 3.75 -> 8.78; tennis stale stock at 2 s still above t0, +52%). The "gone in 1 s / 2 s" shares moved by a
few points (weather high 98% / 98% unchanged; soccer result 44% -> 40% in 1 s). Event counts, clusters, triggers,
Table C and every real-time-rule number are unchanged. The replay check now covers 83,861 events (was 73,765, because
`chk` was also dropped in files whose first event had no reference) with the same 98.4% full match.

## Files

Code: `sweep.py` (writer fix), `refix.py`, `refix_merge.py`, `extension_json.py`, `correction_compare.py`,
`correction_tables.py`. Outputs: `out/families.json`, `out/summary.json`, `out/deepdive.json`, `out/quality.json`,
`out/tables.md`, `out/extension.json`, `out/crosscheck.json`. Data (not in git): corrected tables in
`data/exchange_sweep_books/hours/` and `ext_hours/`; old event files in `hours_old_ev/` and `ext_hours_old_ev/`;
re-run outputs and logs in `hours_fix/`, `ext_fix/`, `fix_logs/`.
