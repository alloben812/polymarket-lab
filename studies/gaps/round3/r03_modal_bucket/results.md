# R3-03 (RND1-12): is the most expensive bucket of a ladder overpriced a fixed time before the publication?

Executor: second one of the run (after a restart; the first left no number and no file besides protocol.md). Run 2026-12-01 02:04-02:53 UTC (`date -u`), 49 minutes.
Frozen inputs: `protocol.md` sha256 `962c0f45078f390d46f89417538913149d286f3d56cece3c0780dc14e91a8e66`, `round2/COMMON.md` sha256
`127c04a62d3a02612e1f2a469841832defd7fe1bbc3c6842a8d13c495071bbe8` (both at 02:04:11 UTC; the end check is at the bottom of this file). Rules were applied as written, INCONCLUSIVE conditions first.

## Verdict: KILL

Selected variant (tune period, frozen 2026-12-01 02:33:29 UTC before any report entry was computed): **grid index 4 = H 6 h, leg A (buy "No" of the modal bucket), band 0.40-0.90**, c = 0.01.
Tune D1 of that variant -1.761 USD per placed ladder (94 ladders); all eight tune variants were negative (best of eight picked by the rule).

INCONCLUSIVE conditions (none holds):

| condition | value | holds? |
|---|---|---|
| fewer than 40 placed report ladders | 94 placed (27 economics, 67 counters) | no |
| fewer than 20 report clusters | 51 clusters | no |
| prices-history missing for more than 25% of report ladders (< 3 buckets with any point in the window) | 12 of 207 = 5.8% | no |
| liveness (3) not computable for more than 25% (ladders reaching check 3) | 0 of 102 (0 of 207 overall) | no |
| no tune ladder placed in any variant | placed in all 8 variants (41-126 ladders) | no |

Deciding numbers (report period, economics + counters pooled, each placed ladder once):

| number | value | kill condition | fires? |
|---|---|---|---|
| D1 mean net USD per placed ladder (stake 10 USD) | **-0.163** (total -15.33 USD on 94 ladders) | D1 <= 0 | **yes** |
| D2 bootstrap p5 over 51 clusters (2,000 draws, seed 7); p95 is +2.819 | **-2.959** | D2 < 0 | **yes** |
| D3a total net without the family with the largest total (economics, +24.61) | **-39.94** | <= 0 | **yes** |
| D3b total net without the 3 clusters with the largest totals (2026-11-14 17h counters +60.82, 2026-10-24 16h counters +50.10, 2026-11-05 19h economics +42.21) | **-168.46** | <= 0 | **yes** |

All four kill conditions fire. KILL: RND1-12 closes with these numbers. Positive cells below (economics, tier A, the H 24 h narrow-band cell, tape entry) do not reopen it. The audit exceptions
(fewer than 20 live audited ladders, book-cost D1 <= 0) and the out-of-sample ruling only apply to a would-be CANDIDATE; for the record: 3 audited ladders were book-live, book-cost D1 negative, out-of-sample D1 -2.146 (53 ladders).

## Sample

| family | period | ladders (events) | buckets (markets) | calendar days of P |
|---|---|---|---|---|
| economics (calendar; tier A 40, tier B 43 in total) | tune (P Aug-Sep) | 31 | 218 | 12 |
| economics | report (P Oct-Nov) | 52 | 390 | 27 |
| counters | tune | 166 | 2,162 | 44 |
| counters | report | 155 | 2,043 | 42 |
| weather-temp (control, first 300 by sha1) | tune | 300 | 3,300 | 61 |
| weather-temp | report | 300 | 3,300 | 58 |

Every sample event passed the ladder test (negRisk, >= 3 markets, all binary). Not in the sample (listed in `candidates.csv`): economics events outside the calendar 114 (92 price/level
ladders without one release second, 22 other reasons), economics events that are not negRisk 72, counters with P outside both periods 3, weather events beyond the first 300 of their period 7,784 (3,677 report + 4,107 tune).
Counter window check on 10 tune events (`out/counter_window_check.csv`): rules text window end equals gamma endDate in 10 of 10. City time-zone table: `city_tz.csv`, written before any price.

## Tables

### Tune period, all 8 variants (economics + counters pooled, c = 0.01; D1 USD per placed ladder)

| variant | placed | clusters | D1 | D2 (p5) |
|---|---|---|---|---|
| v0 H24 A 0.40-0.90 | 126 | 54 | -2.614 | -4.579 |
| v1 H24 A 0.50-0.70 | 73 | 40 | -2.871 | -5.020 |
| v2 H24 B 0.40-0.90 | 122 | 52 | -4.174 | -5.865 |
| v3 H24 B 0.50-0.70 | 73 | 40 | -4.488 | -6.195 |
| **v4 H6 A 0.40-0.90 (selected)** | 94 | 46 | **-1.761** | -4.576 |
| v5 H6 A 0.50-0.70 | 41 | 27 | -3.392 | -6.445 |
| v6 H6 B 0.40-0.90 | 90 | 43 | -3.785 | -6.041 |
| v7 H6 B 0.50-0.70 | 41 | 27 | -5.533 | -7.457 |

Selected variant on the tune period by family: counters 77 ladders D1 -2.786, economics 17 ladders D1 +2.879. (`out/tune_variants.csv`, orders: `out/orders_tune_main.csv`.)

### Report period, all 8 variants (same rule, not re-selected)

| variant | placed | clusters | D1 | D2 (p5) | total | D3a | D3b |
|---|---|---|---|---|---|---|---|
| v0 H24 A 0.40-0.90 | 106 | 55 | -1.170 | -2.993 | -124.03 | -137.50 | -208.08 |
| v1 H24 A 0.50-0.70 | 45 | 32 | +0.584 | -2.515 | +26.26 | -18.90 | -39.19 |
| v2 H24 B 0.40-0.90 | 102 | 51 | -1.212 | -3.333 | -123.62 | -145.59 | -229.61 |
| v3 H24 B 0.50-0.70 | 44 | 31 | -0.827 | -3.930 | -36.40 | -55.11 | -121.53 |
| **v4 H6 A 0.40-0.90 (selected)** | 94 | 51 | **-0.163** | **-2.959** | -15.33 | -39.94 | -168.46 |
| v5 H6 A 0.50-0.70 | 33 | 26 | -0.821 | -4.400 | -27.08 | -15.12 | -89.72 |
| v6 H6 B 0.40-0.90 | 89 | 46 | -2.679 | -5.039 | -238.44 | -196.11 | -350.67 |
| v7 H6 B 0.50-0.70 | 32 | 25 | -2.175 | -5.831 | -69.59 | -40.06 | -153.62 |

One of eight report cells is positive (v1, +0.584, D2 -2.515, D3a -18.90); it was -2.871 on the tune period and was not selected.
Status counts per variant (placed / n<3 buckets / out of band / not live / leg B unparsed): `out/report_statuses.csv`. For the selected variant: 94 / 25 / 80 / 8 / 0; the capital check (5) never removed a ladder in any variant (200 USD is never short).

### Selected variant, report period, cuts

| cut | placed | clusters | D1 | D2 | total |
|---|---|---|---|---|---|
| economics | 27 | 18 | +0.911 | -3.572 | +24.61 |
| counters | 67 | 33 | -0.596 | -3.845 | -39.94 |
| economics tier A (US official calendars) | 13 | 4 | +2.935 | -2.273 | +38.15 |
| economics tier B | 14 | 14 | -0.967 | -6.977 | -13.54 |
| October | 48 | 25 | -0.703 | -3.980 | -33.75 |
| November | 46 | 26 | +0.400 | -3.786 | +18.42 |
| first half (by T, 47 ladders) | 47 | 24 | -0.505 | -4.108 | -23.75 |
| second half | 47 | 27 | +0.179 | -3.977 | +8.42 |
| outside the discovery events (not among 54 economics events of the origin study and 24 Elon events) | 53 | 27 | **-2.146** | -5.123 | -113.73 |
| inside the discovery events | 41 | 34 | +2.400 | -2.178 | +98.40 |

Share of the total carried by clusters: total is -15.33; the top 1, 3 and 10 clusters by net carry +60.82, +153.13, +370.74; the bottom 3 carry -112.98. Bootstrap 5-95% interval of D1: [-2.96, +2.82]. The positive part of the sample is the discovery events (+2.40 per ladder), the part the earlier study did not see loses -2.15 per ladder; a CANDIDATE would have needed that second number above 0 with >= 20 ladders (53 are available).

### Selected variant, report period, rule variants (all with the same placed-ladder logic)

| set | placed | D1 | D2 | total | D3a | D3b |
|---|---|---|---|---|---|---|
| main (c 0.01, liveness on) | 94 | -0.163 | -2.959 | -15.33 | -39.94 | -168.46 |
| without liveness check (3) | 102 | -0.241 | -2.827 | -24.58 | -66.55 | -177.72 |
| c = 0 | 94 | +0.244 | -2.681 | +22.90 | -11.27 | -143.44 |
| c = 0.02 | 94 | -0.534 | -3.193 | -50.18 | -65.90 | -192.56 |
| fee rate 0.04 (pre-21 Nov regime) | 94 | -0.364 | -3.098 | -34.18 | -53.38 | -182.86 |
| tape entry (last tape trade in [T-3 h, T]) | 87 (7 without a trade) | +1.319 | -2.052 | +114.74 | +32.94 | -62.64 |

Zero spread cost (c = 0) is where the sign turns, so the result depends on the cost of crossing; the tape variant is positive in D1 but its p5 is below zero and 7 ladders had no trade in the window. These rows are reported, not deciding.

### Control: weather-temp ladders, selected variant

| period | placed | clusters | D1 | D2 | total |
|---|---|---|---|---|---|
| tune | 51 | 46 | -6.534 | -8.296 | -333.25 |
| report | 25 | 25 | -2.292 | -7.029 | -57.30 |

The control is worse than the test families (D1 -2.29 vs -0.16, D2 -7.03 vs -2.96); there is no sign of a print artefact producing the effect. Only 25 report control ladders are placed (252 out of band, 23 not live).

### Hit rate of the modal bucket vs its mean print (report, H 6 h, ladders with >= 3 buckets at T; count per ladder)

| set | ladders | modal bucket resolved Yes | mean modal print |
|---|---|---|---|
| all | 182 | 0.764 | 0.772 |
| counters | 131 | 0.863 | 0.837 |
| economics | 51 | 0.510 | 0.607 |

Placed ladders of the selected variant: modal bucket won in 66 of 94 (0.702) against a mean modal print 0.704, mean cost per "No" share 0.306. In economics the modal bucket wins less often than its print (51.0% vs 60.7%, the direction of the origin story), in counters more often (86.3% vs 83.7%); pooled they cancel.

### Book audit (selected variant, leg A; 40 hours of the sha1 order, 79 distinct T hours exist; `out/audit_hours.csv`, `out/audit_ladders.csv`, `out/audit_summary.json`)

- 50 of the 94 placed ladders have T in the 40 audited hours; 49 have a book state (1 market not found in the four category files economy/politics/pop-culture/uncategorised).
- Book liveness (a `book` or `price_change` row of the market received in [T-10 min, T]): **3 live**; 0 confirmed frozen; **46 not evaluable**: their T is exactly on an hour start, so the 10-minute window lies in the previous hour file, which is outside the 40 hours (cap of 40 hours per run). The state of those books at T is opening_state (hour start).
- Real "No" ask (1 - best Yes bid) minus modelled cost (1 - print + 0.01): mean +0.0246 on the 49 ladders with book state; the ask exceeds the modelled cost by more than 0.01 in 47% (23 of 49) and by more than 0.02 in 22 of 49 (those would not be placed). Live ladders only (3): mean +0.025, 1 of 3 above +0.01.
- D1 with the book cost: live ladders 2 placed, -10.00 (n too small); all 49 with a book state: 27 placed, D1 -1.237 USD (the model on the same 27: -2.313). The book-cost D1 is negative either way. The touch size was not checked (upper bound on fills).
- Because a KILL fired, the audit exceptions (fewer than 20 live audited ladders; book-cost D1 <= 0) are not needed for the verdict; both would hold.

### Processed / not processed
Hours not processed: 39 of the 79 hours of the sha1 order (positions 41-79), protocol cap of 40 per run. Ladders not processed: those in "Sample" above. No request failed for any listed market except data-api 1 x HTTP 429 (pause 90 s, then continued) and 1 x HTTP 400 on an exploratory page size (not repeated).

## What would make this untrustworthy

Checks done:
- Recomputation of all 94 selected orders from the csv (price, cost, fee, shares, payout) from first principles: matches to 1e-3; D1 -0.16308; bootstrap re-run with seed 7 gives the same D2 (-2.9595); other seeds -2.81...-3.12.
- Payout cross-check: for every placed ladder 1 - payout of the "No" leg equals the modal bucket's own Yes payout in the hit-rate table (94 of 94).
- Print source: the protocol names the CLOB prices-history; the data-api v2 variant returns nothing before about 2026-09-02, appends a terminal point (resolution 0) that carries the settled value, and omits buckets without trades, so CLOB `batch-prices-history` was used (window ends at P - 6 h, so no point after any T is ever requested). Cross-check on 30 report tokens x 2 horizons: 58 pairs with both prints, 56 within 0.01, 2 not, 0 pairs with a CLOB print and no data-api print (`out/crosscheck_prices.csv`).
- The counters' P was checked against the rules text on 10 tune events (10 of 10 equal). Capital never bound. Liveness always computable (tapes: 152 report modal markets, 146 from disk and 6 from the API; 178 tune: 20 disk, 158 API).
- All outcomes were read only after the entries file of the period was written (`out/entries_*_*.csv` before `out/orders_*_*.csv`; the order of the tune period is in `NOTES_IMPL.md`).

Remaining weaknesses:
- The print is a last print, not an ask; c = 0.01 stands for the spread. The book audit finds the real "No" ask 0.025 above the model on average, which makes the true result worse, not better; with c = 0 D1 is +0.24 (D2 -2.68), so the sign depends on the entry price assumption. The tape-entry variant (+1.32) is the only variant in which the rule looks profitable and its entry is a trade price that may sit on either side of the spread.
- Selection of the variant on the tune period picked the least negative of eight negative cells; the tune period contains August markets found through tag filters only (tweets-markets, weather) and no August economics (no calendar rows), and counters weekly closes dominate (166 of 197 tune ladders), so tune and report are not the same mix (report 155 counters, 52 economics).
- Two of the discovery lists are approximate: 54 economics events instead of 53, 24 Elon events by the trackings filter (out-of-sample cut only).
- A cluster is family + P hour: many clusters have one ladder; economics tier A has 13 ladders in 4 clusters.
- Weather control has few placed ladders in the report period (25) because the modal print is mostly outside 0.40-0.90 six hours before the local midnight.
- The book audit could not test liveness for 46 of 49 ladders (window in the previous hour, outside the 40-hour cap); its numbers on the ask level are from opening_state, which is the book at T for those hours.
- Before the notes were written I looked at a handful of price points of a few counter tokens (Oct 14 and Aug 28 markets) in both price APIs while testing the endpoints; a few exploratory requests (gamma, data-api, clob) before `net.py` existed are not in `requests.log` (about 15). No outcome and no ladder entry of the sample was read before the freeze. Report-period prices were downloaded in the background during the tune computation; no report entry or outcome was opened before 02:33:29.
- Times in this file come from `date -u`; the 120-minute budget was counted from my start at 02:04 UTC.

## Ideas, not tested
- Economics only: leg A in the H 24 h narrow band was +0.584 in the report period (-2.871 in tune); a forward paper record on December economics ladders with recorded books would test it without the tuning problem (the protocol's next step for a CANDIDATE, here not triggered).
- Counters hit rate: the modal bucket wins more often than its price (86.3% vs 83.7%, 131 ladders) so the mirror trade (buy the modal "Yes" in counters) is a hypothesis of a few cents before costs; not tested, it would be a new idea with its own protocol.
- The difference between the print-based and the tape-based entry (-0.16 vs +1.32 per ladder) says that the entry price convention decides the sign; a replay of the books at T (not only the 3 live audited hours) for all 94 ladders would settle the price at which "No" was actually available.
- Book liveness at T for ladders whose T sits on an hour start needs the previous hour file as well; the next 39 audit hours should always include the previous hour of an on-the-hour T.

## Files
`NOTES_IMPL.md`, `NOTES_IMPL.frozen.md`, `net.py`, `lib.py`, `engine.py`, `stats_lib.py`, `s0_list_aug.py`, `s1_candidates.py`, `s2_events.py`, `s3_ladders.py`, `s4_prices.py`, `s5_tapes.py`, `s6_run.py`, `s7_report.py`,
`s8_extract.py`, `s8_analyze.py`, `s9_crosscheck.py`, `s10_tables.py`, `candidates.csv`, `ladders.csv`, `markets.csv`, `city_tz.csv`, `out/*.csv` (entries and orders per period and group, tune and report variant tables, cuts, alternatives, statuses, hit rates, control, audit), `out/tables.md`.
Large files: `data/r03_modal_bucket/` (events, ph, tapes, audit pickles; git-ignored).
Hosts touched: gamma-api.polymarket.com, data-api.polymarket.com, clob.polymarket.com (all on the allowed list), huggingface.co (the allowed recorded-book archive; its file downloads are redirected by the host itself to its cache). No robots/terms check was needed (allowed list); no 403 on any host.

## Hash check at the end of the run
`date -u` at the end: 2026-12-01 02:52:44 UTC. sha256 protocol.md `962c0f45078f390d46f89417538913149d286f3d56cece3c0780dc14e91a8e66` (unchanged); sha256 round2/COMMON.md
`127c04a62d3a02612e1f2a469841832defd7fe1bbc3c6842a8d13c495071bbe8` (unchanged). Start check: 2026-12-01 02:04:11 UTC, same hashes.
