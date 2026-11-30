# Results: NHL match winner, follow the repricing (out-of-sample test)

**Verdict: FAIL.** Decision cell (D = 5 s, B = 50 USD, V_exit10): **-7,340 USD** from 2,296 events, 1,506 filled, in
368 games with a fill (390 games with an event, 408 games in the sample); 95% bootstrap interval over games
[-9,107, -5,517] USD; -855 USD a week [-1,060, -642].

| condition | value | holds |
|---|---|---|
| (a) at least 150 filled events from at least 40 games | 1,506 filled events in 368 games | **true** |
| (b) total above zero with bootstrap lower bound above zero | total -7,340, lower bound -9,107 | **false** |
| (c) both halves positive | first half -3,882 (204 games), second half -3,457 (204 games) | **false** |
| (d) no game carries more than 25% of the total | total is negative; the best game is +246 (nhl-dal-pit-2026-10-10) | **false** (not met: there is no positive total to share) |
| (e) total without the three best games above zero | -7,930 | **false** |

(a) holds and the total is negative, so by the protocol the lead is closed: no forward log, no money. All 30 cells of the
protocol have a negative total (table below); 24 of them have an interval entirely below zero, the other six (all
V_hold or V_mid10, mostly at D = 30 s) straddle zero. The fade control (the opposite side of the same events) loses
more. The in-sample gain does not repeat: it was a post-hoc pick.

Protocol file: `protocol.md`, sha256 `2d921ee60081371e8a6825ce31dcd292d9cdbdea1972417addb6d4957d63b04c`, checked at the
start (16:06 UTC) and again at the end (see the last line of this file); protocol.md was not edited. Implementation choices
that do not touch a definition are in `NOTES_IMPL.md`. Executed 2026-11-30 15:55-17:00 UTC by one agent.

## Reproduction gate (before any out-of-sample hour)

The same `compute.py` that ran the out-of-sample hours, on the five in-sample hours, delay 5 s, 50 USD, V_mid10 (the
auditor's version of the mark: no value when the 10-minute moment falls beyond the hour):

| hour | events | filled | USD (mine) | USD (audit) |
|---|---|---|---|---|
| 2026-11-20T01 | 18 | 10 | 38.7 | 38.7 |
| 2026-11-22T01 | 20 | 11 | 20.7 | 20.7 |
| 2026-11-26T02 | 17 | 12 | 154.3 | 154.3 |
| 2026-11-27T20 | 24 | 17 | 91.4 | 91.4 |
| 2026-11-27T22 | 20 | 15 | 48.2 | 48.2 |
| total | **99** | **65** | **+353.25** | +353.25 |

Exact match (0% difference; tolerance 3%). The gate was run at 16:04 and again at 16:53 with the final code (same result;
`compute.py` was last changed at 16:05:56, the main run started at 16:06:58). Detected events before the order filters: 105, as in the audit. Replayed best prices
against recorded `best_bid_ask` rows on these hours: 207 of 210 checks (98.6%). The same five hours valued with the
decision valuation V_exit10 (each hour alone, so exits beyond the hour are held): +25.3, +9.3, +128.0, +62.2, +24.9 =
+249.7 USD.

## Data

- Games: 408 NHL match-winner markets (family rule of `recompute.py`/`meta.py`: slug `nhl-`, sportsMarketType
  `moneyline`) with scheduled start 2026-09-19 23:00 to 2026-11-19 02:00 UTC, from the gamma series `nhl-2026` (all 408
  also in the lab's cached gamma listing; no listing market missing from gamma). The first NHL game in the archive is
  the first pre-season game, 2026-09-19 23:00 UTC. 62 games are pre-season (ESPN season type; regular season from
  2026-09-29), 346 regular season. Fee rate 0.05 and taker delay 1 s on all 408 (gamma `feeSchedule`, `secondsDelay`).
  Results: 224 games token0 lost, 184 won. File `out/games.csv` (game key, start, condition id, both tokens, results,
  fee, delay, pre-season flag; the canonical token is the one with the most recorded best-price rows in each hour, the
  per-event token is in the event rows); full table `data/nhl_repricing_follow/games.parquet`.
- Hours: 524 planned (hour files overlapping [start - 1 h, start + 4 h) of each game), 61 blocks, processed in sha1
  order of the first hour tag. **524 of 524 processed, 0 failed downloads, 0 extra hours** needed. Hugging Face answered
  429 twenty times; each was retried after 90 s and succeeded, and after the first 16 the run was restarted with 2
  instead of 3 workers (halved rate).
- Events (primary: t0 between 40 s and 3,000 s of the hour): 2,296 in 390 games; 2,479 events of all times.
- Book replay vs recorded best prices at event times (t_det and the D = 5 s order moment), receive clock: **99.56% of
  4,592 checks** (gate 97%). On the venue clock the same check gives 48.3%, because at a repricing the book moves faster
  than the receive lag; at random moments both clocks match 100% (NOTES_IMPL item 2).
- Event rows (one per event, all 10 delay-budget pairs, fills, fees, three valuations, fade and full-fill columns):
  `data/nhl_repricing_follow/ev/<hour>.parquet`.
- Variants run: the 30 protocol cells, plus the secondary tables the protocol lists (30 all-times cells, 30 fade cells,
  6 cells each for the price split, the direction split and the pre-season split, the full-fill table, per-day and
  per-game tables, the gate, the in-sample ten days). Nothing else was run.

## The 30 cells

Primary events, out-of-sample, 408 games, 8.59 weeks. Interval = 95% bootstrap over games (2,000 resamples), shown per week. "best game share" is defined only when the total is positive. V_mid10 cells leave out events whose 10-minute book was one-sided or wider than 0.10 (152 at D = 5 s).

| D s | B USD | valuation | events | filled | games filled | total USD | USD a week | 95% interval, USD a week | best game share | without top 3 | 1st half | 2nd half |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 20 | V_exit10 | 2296 | 1545 | 376 | -2,955 | -344 | [-424, -269] | n/a (total <= 0) | -3,123 | -1,728 | -1,226 |
| 1 | 20 | V_mid10 | 2144 | 1425 | 373 | -1,312 | -153 | [-214, -92] | n/a (total <= 0) | -1,449 | -679 | -633 |
| 1 | 20 | V_hold | 2296 | 1545 | 376 | -2,153 | -251 | [-464, -37] | n/a (total <= 0) | -2,887 | -1,137 | -1,015 |
| 1 | 50 | V_exit10 | 2296 | 1545 | 376 | -6,869 | -800 | [-989, -617] | n/a (total <= 0) | -7,250 | -3,890 | -2,980 |
| 1 | 50 | V_mid10 | 2144 | 1425 | 373 | -3,021 | -352 | [-494, -212] | n/a (total <= 0) | -3,350 | -1,488 | -1,532 |
| 1 | 50 | V_hold | 2296 | 1545 | 376 | -4,885 | -569 | [-1,051, -45] | n/a (total <= 0) | -6,617 | -2,717 | -2,168 |
| 2 | 20 | V_exit10 | 2296 | 1535 | 368 | -2,946 | -343 | [-428, -260] | n/a (total <= 0) | -3,145 | -1,654 | -1,293 |
| 2 | 20 | V_mid10 | 2144 | 1413 | 365 | -1,212 | -141 | [-206, -74] | n/a (total <= 0) | -1,424 | -551 | -662 |
| 2 | 20 | V_hold | 2296 | 1535 | 368 | -1,958 | -228 | [-440, -16] | n/a (total <= 0) | -2,677 | -1,040 | -918 |
| 2 | 50 | V_exit10 | 2296 | 1535 | 368 | -7,002 | -815 | [-1,008, -624] | n/a (total <= 0) | -7,468 | -3,779 | -3,222 |
| 2 | 50 | V_mid10 | 2144 | 1413 | 365 | -2,906 | -338 | [-494, -186] | n/a (total <= 0) | -3,433 | -1,202 | -1,705 |
| 2 | 50 | V_hold | 2296 | 1535 | 368 | -4,468 | -520 | [-1,018, 4] | n/a (total <= 0) | -6,122 | -2,341 | -2,127 |
| 5 | 20 | V_exit10 | 2296 | 1506 | 368 | -2,980 | -347 | [-436, -263] | n/a (total <= 0) | -3,219 | -1,600 | -1,380 |
| 5 | 20 | V_mid10 | 2144 | 1384 | 364 | -1,072 | -125 | [-195, -53] | n/a (total <= 0) | -1,375 | -397 | -674 |
| 5 | 20 | V_hold | 2296 | 1506 | 368 | -1,966 | -229 | [-453, 13] | n/a (total <= 0) | -2,859 | -844 | -1,122 |
| 5 | 50 | V_exit10 | 2296 | 1506 | 368 | -7,340 | -855 | [-1,060, -642] | n/a (total <= 0) | -7,930 | -3,882 | -3,457 |
| 5 | 50 | V_mid10 | 2144 | 1384 | 364 | -2,713 | -316 | [-489, -130] | n/a (total <= 0) | -3,442 | -927 | -1,787 |
| 5 | 50 | V_hold | 2296 | 1506 | 368 | -5,047 | -588 | [-1,143, -26] | n/a (total <= 0) | -7,086 | -2,256 | -2,791 |
| 10 | 20 | V_exit10 | 2296 | 1471 | 366 | -2,823 | -329 | [-412, -244] | n/a (total <= 0) | -3,050 | -1,541 | -1,282 |
| 10 | 20 | V_mid10 | 2144 | 1349 | 362 | -839 | -98 | [-166, -22] | n/a (total <= 0) | -1,125 | -325 | -514 |
| 10 | 20 | V_hold | 2296 | 1471 | 366 | -2,023 | -236 | [-466, -1] | n/a (total <= 0) | -2,769 | -1,070 | -953 |
| 10 | 50 | V_exit10 | 2296 | 1471 | 366 | -7,092 | -826 | [-1,031, -624] | n/a (total <= 0) | -7,646 | -3,881 | -3,211 |
| 10 | 50 | V_mid10 | 2144 | 1349 | 362 | -2,209 | -257 | [-429, -86] | n/a (total <= 0) | -2,910 | -840 | -1,370 |
| 10 | 50 | V_hold | 2296 | 1471 | 366 | -4,838 | -563 | [-1,084, -14] | n/a (total <= 0) | -6,545 | -2,625 | -2,213 |
| 30 | 20 | V_exit10 | 2296 | 1441 | 361 | -2,386 | -278 | [-370, -186] | n/a (total <= 0) | -2,699 | -1,371 | -1,015 |
| 30 | 20 | V_mid10 | 2144 | 1323 | 356 | -315 | -37 | [-115, 46] | n/a (total <= 0) | -720 | -94 | -222 |
| 30 | 20 | V_hold | 2296 | 1441 | 361 | -1,510 | -176 | [-427, 98] | n/a (total <= 0) | -2,581 | -1,043 | -468 |
| 30 | 50 | V_exit10 | 2296 | 1441 | 361 | -6,216 | -724 | [-948, -493] | n/a (total <= 0) | -6,938 | -3,502 | -2,714 |
| 30 | 50 | V_mid10 | 2144 | 1323 | 356 | -1,044 | -122 | [-322, 82] | n/a (total <= 0) | -1,983 | -275 | -769 |
| 30 | 50 | V_hold | 2296 | 1441 | 361 | -3,699 | -431 | [-1,046, 245] | n/a (total <= 0) | -6,228 | -2,403 | -1,296 |

## Secondary tables (no role in the verdict)

### Secondary: events of all times (hours stitched)

| D s | B USD | valuation | events | filled | games filled | total USD | USD a week | 95% interval, USD a week | best game share | without top 3 | 1st half | 2nd half |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 20 | V_exit10 | 2479 | 1660 | 383 | -3,063 | -357 | [-437, -274] | n/a (total <= 0) | -3,249 | -1,793 | -1,270 |
| 1 | 20 | V_mid10 | 2299 | 1522 | 379 | -1,394 | -162 | [-219, -99] | n/a (total <= 0) | -1,555 | -748 | -646 |
| 1 | 20 | V_hold | 2479 | 1660 | 383 | -2,222 | -259 | [-479, -38] | n/a (total <= 0) | -2,974 | -1,066 | -1,156 |
| 1 | 50 | V_exit10 | 2479 | 1660 | 383 | -7,111 | -828 | [-1,018, -639] | n/a (total <= 0) | -7,535 | -4,029 | -3,082 |
| 1 | 50 | V_mid10 | 2299 | 1522 | 379 | -3,207 | -373 | [-512, -230] | n/a (total <= 0) | -3,598 | -1,653 | -1,554 |
| 1 | 50 | V_hold | 2479 | 1660 | 383 | -4,944 | -576 | [-1,090, -90] | n/a (total <= 0) | -6,718 | -2,554 | -2,390 |
| 2 | 20 | V_exit10 | 2479 | 1652 | 378 | -3,094 | -360 | [-447, -278] | n/a (total <= 0) | -3,302 | -1,748 | -1,346 |
| 2 | 20 | V_mid10 | 2299 | 1513 | 373 | -1,279 | -149 | [-214, -80] | n/a (total <= 0) | -1,499 | -601 | -678 |
| 2 | 20 | V_hold | 2479 | 1652 | 378 | -2,149 | -250 | [-467, -21] | n/a (total <= 0) | -2,879 | -1,087 | -1,062 |
| 2 | 50 | V_exit10 | 2479 | 1652 | 378 | -7,371 | -858 | [-1,053, -652] | n/a (total <= 0) | -7,862 | -4,012 | -3,359 |
| 2 | 50 | V_mid10 | 2299 | 1513 | 373 | -3,077 | -358 | [-515, -189] | n/a (total <= 0) | -3,629 | -1,327 | -1,750 |
| 2 | 50 | V_hold | 2479 | 1652 | 378 | -4,898 | -570 | [-1,061, -28] | n/a (total <= 0) | -6,593 | -2,438 | -2,459 |
| 5 | 20 | V_exit10 | 2479 | 1625 | 376 | -3,045 | -354 | [-444, -265] | n/a (total <= 0) | -3,287 | -1,659 | -1,386 |
| 5 | 20 | V_mid10 | 2299 | 1484 | 370 | -1,058 | -123 | [-195, -45] | n/a (total <= 0) | -1,367 | -417 | -640 |
| 5 | 20 | V_hold | 2479 | 1625 | 376 | -2,040 | -238 | [-468, 4] | n/a (total <= 0) | -2,913 | -803 | -1,237 |
| 5 | 50 | V_exit10 | 2479 | 1625 | 376 | -7,475 | -870 | [-1,078, -651] | n/a (total <= 0) | -8,071 | -3,990 | -3,485 |
| 5 | 50 | V_mid10 | 2299 | 1484 | 370 | -2,641 | -307 | [-480, -110] | n/a (total <= 0) | -3,404 | -932 | -1,709 |
| 5 | 50 | V_hold | 2479 | 1625 | 376 | -5,156 | -600 | [-1,130, -29] | n/a (total <= 0) | -7,144 | -2,102 | -3,054 |
| 10 | 20 | V_exit10 | 2479 | 1589 | 375 | -2,937 | -342 | [-434, -255] | n/a (total <= 0) | -3,164 | -1,632 | -1,306 |
| 10 | 20 | V_mid10 | 2299 | 1449 | 368 | -868 | -101 | [-173, -24] | n/a (total <= 0) | -1,154 | -373 | -495 |
| 10 | 20 | V_hold | 2479 | 1589 | 375 | -2,045 | -238 | [-465, 3] | n/a (total <= 0) | -2,791 | -990 | -1,055 |
| 10 | 50 | V_exit10 | 2479 | 1589 | 375 | -7,375 | -859 | [-1,074, -641] | n/a (total <= 0) | -7,927 | -4,112 | -3,262 |
| 10 | 50 | V_mid10 | 2299 | 1449 | 368 | -2,304 | -268 | [-440, -79] | n/a (total <= 0) | -3,005 | -974 | -1,331 |
| 10 | 50 | V_hold | 2479 | 1589 | 375 | -4,868 | -567 | [-1,118, 37] | n/a (total <= 0) | -6,575 | -2,406 | -2,463 |
| 30 | 20 | V_exit10 | 2479 | 1561 | 371 | -2,399 | -279 | [-370, -187] | n/a (total <= 0) | -2,718 | -1,445 | -954 |
| 30 | 20 | V_mid10 | 2299 | 1425 | 364 | -238 | -28 | [-110, 69] | n/a (total <= 0) | -643 | -113 | -125 |
| 30 | 20 | V_hold | 2479 | 1561 | 371 | -1,417 | -165 | [-431, 108] | n/a (total <= 0) | -2,488 | -964 | -453 |
| 30 | 50 | V_exit10 | 2479 | 1561 | 371 | -6,288 | -732 | [-957, -497] | n/a (total <= 0) | -7,027 | -3,695 | -2,593 |
| 30 | 50 | V_mid10 | 2299 | 1425 | 364 | -866 | -101 | [-314, 118] | n/a (total <= 0) | -1,820 | -323 | -543 |
| 30 | 50 | V_hold | 2479 | 1561 | 371 | -3,456 | -402 | [-1,023, 282] | n/a (total <= 0) | -5,984 | -2,195 | -1,260 |

### Secondary: fade control (same events, opposite side)

| D s | B USD | valuation | events | filled | games filled | total USD | USD a week | 95% interval, USD a week | best game share | without top 3 | 1st half | 2nd half |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 20 | V_exit10 | 2296 | 1996 | 389 | -6,457 | -752 | [-843, -657] | n/a (total <= 0) | -6,630 | -2,681 | -3,777 |
| 1 | 20 | V_mid10 | 2144 | 1867 | 386 | -4,306 | -501 | [-576, -431] | n/a (total <= 0) | -4,444 | -1,713 | -2,592 |
| 1 | 20 | V_hold | 2296 | 1996 | 389 | -5,569 | -648 | [-935, -348] | n/a (total <= 0) | -6,643 | -3,106 | -2,463 |
| 1 | 50 | V_exit10 | 2296 | 1996 | 389 | -16,636 | -1,937 | [-2,160, -1,715] | n/a (total <= 0) | -17,044 | -7,001 | -9,635 |
| 1 | 50 | V_mid10 | 2144 | 1867 | 386 | -11,233 | -1,308 | [-1,491, -1,115] | n/a (total <= 0) | -11,572 | -4,508 | -6,725 |
| 1 | 50 | V_hold | 2296 | 1996 | 389 | -13,712 | -1,596 | [-2,254, -881] | n/a (total <= 0) | -16,240 | -7,369 | -6,343 |
| 2 | 20 | V_exit10 | 2296 | 1929 | 387 | -6,332 | -737 | [-830, -652] | n/a (total <= 0) | -6,540 | -2,627 | -3,705 |
| 2 | 20 | V_mid10 | 2144 | 1807 | 383 | -4,155 | -484 | [-561, -410] | n/a (total <= 0) | -4,348 | -1,672 | -2,483 |
| 2 | 20 | V_hold | 2296 | 1929 | 387 | -5,505 | -641 | [-915, -361] | n/a (total <= 0) | -6,500 | -3,100 | -2,406 |
| 2 | 50 | V_exit10 | 2296 | 1929 | 387 | -16,338 | -1,902 | [-2,126, -1,686] | n/a (total <= 0) | -16,833 | -6,884 | -9,454 |
| 2 | 50 | V_mid10 | 2144 | 1807 | 383 | -10,957 | -1,276 | [-1,467, -1,100] | n/a (total <= 0) | -11,395 | -4,481 | -6,476 |
| 2 | 50 | V_hold | 2296 | 1929 | 387 | -14,164 | -1,649 | [-2,294, -981] | n/a (total <= 0) | -16,512 | -7,681 | -6,483 |
| 5 | 20 | V_exit10 | 2296 | 1836 | 386 | -6,123 | -713 | [-795, -629] | n/a (total <= 0) | -6,300 | -2,554 | -3,568 |
| 5 | 20 | V_mid10 | 2144 | 1737 | 383 | -3,845 | -448 | [-521, -378] | n/a (total <= 0) | -4,007 | -1,543 | -2,302 |
| 5 | 20 | V_hold | 2296 | 1836 | 386 | -5,064 | -590 | [-873, -269] | n/a (total <= 0) | -6,290 | -3,060 | -2,004 |
| 5 | 50 | V_exit10 | 2296 | 1836 | 386 | -15,811 | -1,841 | [-2,039, -1,638] | n/a (total <= 0) | -16,243 | -6,596 | -9,216 |
| 5 | 50 | V_mid10 | 2144 | 1737 | 383 | -10,114 | -1,177 | [-1,359, -1,012] | n/a (total <= 0) | -10,459 | -4,051 | -6,062 |
| 5 | 50 | V_hold | 2296 | 1836 | 386 | -13,077 | -1,522 | [-2,198, -793] | n/a (total <= 0) | -15,815 | -7,271 | -5,806 |
| 10 | 20 | V_exit10 | 2296 | 1745 | 381 | -5,776 | -672 | [-750, -587] | n/a (total <= 0) | -5,960 | -2,440 | -3,336 |
| 10 | 20 | V_mid10 | 2144 | 1652 | 378 | -3,449 | -402 | [-471, -332] | n/a (total <= 0) | -3,601 | -1,456 | -1,993 |
| 10 | 20 | V_hold | 2296 | 1745 | 381 | -3,989 | -464 | [-776, -137] | n/a (total <= 0) | -5,423 | -2,579 | -1,411 |
| 10 | 50 | V_exit10 | 2296 | 1745 | 381 | -15,312 | -1,783 | [-1,983, -1,584] | n/a (total <= 0) | -15,704 | -6,455 | -8,857 |
| 10 | 50 | V_mid10 | 2144 | 1652 | 378 | -9,436 | -1,099 | [-1,259, -934] | n/a (total <= 0) | -9,784 | -3,956 | -5,481 |
| 10 | 50 | V_hold | 2296 | 1745 | 381 | -10,546 | -1,228 | [-1,967, -409] | n/a (total <= 0) | -13,762 | -6,121 | -4,425 |
| 30 | 20 | V_exit10 | 2296 | 1633 | 380 | -5,381 | -626 | [-711, -534] | n/a (total <= 0) | -5,672 | -2,468 | -2,913 |
| 30 | 20 | V_mid10 | 2144 | 1550 | 376 | -3,127 | -364 | [-436, -279] | n/a (total <= 0) | -3,383 | -1,494 | -1,633 |
| 30 | 20 | V_hold | 2296 | 1633 | 380 | -3,699 | -431 | [-766, -84] | n/a (total <= 0) | -5,331 | -2,784 | -915 |
| 30 | 50 | V_exit10 | 2296 | 1633 | 380 | -14,361 | -1,672 | [-1,901, -1,459] | n/a (total <= 0) | -15,012 | -6,517 | -7,844 |
| 30 | 50 | V_mid10 | 2144 | 1550 | 376 | -8,579 | -999 | [-1,180, -807] | n/a (total <= 0) | -9,161 | -4,043 | -4,536 |
| 30 | 50 | V_hold | 2296 | 1633 | 380 | -10,166 | -1,184 | [-1,948, -300] | n/a (total <= 0) | -13,960 | -7,007 | -3,159 |

### Secondary: bought side priced at or below 0.50, D = 5 s

| D s | B USD | valuation | events | filled | games filled | total USD | USD a week | 95% interval, USD a week | best game share | without top 3 | 1st half | 2nd half |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 5 | 20 | V_exit10 | 793 | 513 | 239 | -1,618 | -188 | [-262, -113] | n/a (total <= 0) | -1,899 | -771 | -846 |
| 5 | 20 | V_mid10 | 748 | 473 | 233 | -262 | -30 | [-90, 35] | n/a (total <= 0) | -570 | -20 | -242 |
| 5 | 20 | V_hold | 793 | 513 | 239 | -1,179 | -137 | [-369, 102] | n/a (total <= 0) | -2,073 | -784 | -395 |
| 5 | 50 | V_exit10 | 793 | 513 | 239 | -3,998 | -466 | [-650, -280] | n/a (total <= 0) | -4,675 | -1,848 | -2,150 |
| 5 | 50 | V_mid10 | 748 | 473 | 233 | -711 | -83 | [-230, 92] | n/a (total <= 0) | -1,454 | 10 | -720 |
| 5 | 50 | V_hold | 793 | 513 | 239 | -3,204 | -373 | [-889, 160] | n/a (total <= 0) | -5,232 | -2,082 | -1,122 |

### Secondary: bought side priced above 0.50, D = 5 s

| D s | B USD | valuation | events | filled | games filled | total USD | USD a week | 95% interval, USD a week | best game share | without top 3 | 1st half | 2nd half |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 5 | 20 | V_exit10 | 1503 | 993 | 336 | -1,362 | -159 | [-209, -108] | n/a (total <= 0) | -1,464 | -828 | -534 |
| 5 | 20 | V_mid10 | 1396 | 911 | 329 | -810 | -94 | [-127, -63] | n/a (total <= 0) | -861 | -377 | -433 |
| 5 | 20 | V_hold | 1503 | 993 | 336 | -787 | -92 | [-222, 27] | n/a (total <= 0) | -1,023 | -60 | -728 |
| 5 | 50 | V_exit10 | 1503 | 993 | 336 | -3,341 | -389 | [-510, -265] | n/a (total <= 0) | -3,594 | -2,034 | -1,307 |
| 5 | 50 | V_mid10 | 1396 | 911 | 329 | -2,002 | -233 | [-317, -159] | n/a (total <= 0) | -2,129 | -936 | -1,066 |
| 5 | 50 | V_hold | 1503 | 993 | 336 | -1,843 | -215 | [-520, 88] | n/a (total <= 0) | -2,427 | -174 | -1,669 |

### Secondary: direction up (buy the token), D = 5 s

| D s | B USD | valuation | events | filled | games filled | total USD | USD a week | 95% interval, USD a week | best game share | without top 3 | 1st half | 2nd half |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 5 | 20 | V_exit10 | 1129 | 733 | 303 | -1,345 | -157 | [-225, -90] | n/a (total <= 0) | -1,576 | -749 | -596 |
| 5 | 20 | V_mid10 | 1047 | 667 | 295 | -242 | -28 | [-78, 31] | n/a (total <= 0) | -488 | -80 | -161 |
| 5 | 20 | V_hold | 1129 | 733 | 303 | -1,946 | -227 | [-457, 2] | n/a (total <= 0) | -2,619 | -1,493 | -454 |
| 5 | 50 | V_exit10 | 1129 | 733 | 303 | -3,428 | -399 | [-567, -231] | n/a (total <= 0) | -3,970 | -1,845 | -1,583 |
| 5 | 50 | V_mid10 | 1047 | 667 | 295 | -732 | -85 | [-206, 48] | n/a (total <= 0) | -1,323 | -209 | -523 |
| 5 | 50 | V_hold | 1129 | 733 | 303 | -4,767 | -555 | [-1,049, 1] | n/a (total <= 0) | -6,295 | -3,597 | -1,170 |

### Secondary: direction down (buy the other outcome), D = 5 s

| D s | B USD | valuation | events | filled | games filled | total USD | USD a week | 95% interval, USD a week | best game share | without top 3 | 1st half | 2nd half |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 5 | 20 | V_exit10 | 1167 | 773 | 304 | -1,635 | -190 | [-255, -125] | n/a (total <= 0) | -1,821 | -851 | -785 |
| 5 | 20 | V_mid10 | 1097 | 717 | 299 | -830 | -97 | [-146, -46] | n/a (total <= 0) | -1,014 | -317 | -513 |
| 5 | 20 | V_hold | 1167 | 773 | 304 | -20 | -2 | [-246, 273] | n/a (total <= 0) | -1,052 | 649 | -669 |
| 5 | 50 | V_exit10 | 1167 | 773 | 304 | -3,912 | -455 | [-617, -300] | n/a (total <= 0) | -4,367 | -2,038 | -1,875 |
| 5 | 50 | V_mid10 | 1097 | 717 | 299 | -1,981 | -231 | [-349, -114] | n/a (total <= 0) | -2,432 | -717 | -1,264 |
| 5 | 50 | V_hold | 1167 | 773 | 304 | -280 | -33 | [-606, 596] | n/a (total <= 0) | -2,642 | 1,341 | -1,621 |

### Secondary: regular-season games, D = 5 s

| D s | B USD | valuation | events | filled | games filled | total USD | USD a week | 95% interval, USD a week | best game share | without top 3 | 1st half | 2nd half |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 5 | 20 | V_exit10 | 2123 | 1366 | 324 | -2,417 | -281 | [-363, -200] | n/a (total <= 0) | -2,656 | -1,036 | -1,380 |
| 5 | 20 | V_mid10 | 1989 | 1258 | 321 | -850 | -99 | [-166, -28] | n/a (total <= 0) | -1,153 | -176 | -674 |
| 5 | 20 | V_hold | 2123 | 1366 | 324 | -2,082 | -242 | [-444, -31] | n/a (total <= 0) | -2,886 | -960 | -1,122 |
| 5 | 50 | V_exit10 | 2123 | 1366 | 324 | -6,020 | -701 | [-903, -501] | n/a (total <= 0) | -6,610 | -2,562 | -3,457 |
| 5 | 50 | V_mid10 | 1989 | 1258 | 321 | -2,227 | -259 | [-422, -92] | n/a (total <= 0) | -2,956 | -441 | -1,787 |
| 5 | 50 | V_hold | 2123 | 1366 | 324 | -5,280 | -615 | [-1,097, -137] | n/a (total <= 0) | -7,129 | -2,489 | -2,791 |

### Secondary: pre-season games, D = 5 s

| D s | B USD | valuation | events | filled | games filled | total USD | USD a week | 95% interval, USD a week | best game share | without top 3 | 1st half | 2nd half |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 5 | 20 | V_exit10 | 173 | 140 | 44 | -563 | -66 | [-100, -35] | n/a (total <= 0) | -612 | -563 | 0 |
| 5 | 20 | V_mid10 | 155 | 126 | 43 | -222 | -26 | [-48, -3] | n/a (total <= 0) | -312 | -222 | 0 |
| 5 | 20 | V_hold | 173 | 140 | 44 | 116 | 14 | [-82, 116] | 2.27 | -433 | 116 | 0 |
| 5 | 50 | V_exit10 | 173 | 140 | 44 | -1,320 | -154 | [-233, -80] | n/a (total <= 0) | -1,436 | -1,320 | 0 |
| 5 | 50 | V_mid10 | 155 | 126 | 43 | -486 | -57 | [-112, -1] | n/a (total <= 0) | -705 | -486 | 0 |
| 5 | 50 | V_hold | 173 | 140 | 44 | 233 | 27 | [-188, 266] | 2.29 | -1,042 | 233 | 0 |

### Secondary: fill rate and P&L at an assumed full fill (D = 5 s)

| budget, valuation | events | fill rate | full-fill total USD | of it filled events | of it unfilled events | per filled event | per unfilled event |
|---|---|---|---|---|---|---|---|
| B20_V_exit10 | 2296 | 0.656 | -4,632 | -5,692 | 1,060 | -3.78 | 1.34 |
| B20_V_mid10 | 2144 | 0.646 | -2,191 | -3,617 | 1,425 | -2.61 | 1.88 |
| B20_V_hold | 2296 | 0.656 | -2,894 | -4,420 | 1,526 | -2.94 | 1.93 |
| B50_V_exit10 | 2296 | 0.656 | -11,846 | -14,415 | 2,568 | -9.57 | 3.25 |
| B50_V_mid10 | 2144 | 0.646 | -5,478 | -9,042 | 3,563 | -6.53 | 4.69 |
| B50_V_hold | 2296 | 0.656 | -7,236 | -11,051 | 3,815 | -7.34 | 4.83 |

### Per day (decision cell: D = 5 s, B = 50 USD, V_exit10; day = UTC date of the scheduled start)

| day | games | events | filled | USD |
|---|---|---|---|---|
| 2026-09-20 | 6 | 12 | 9 | 17.0 |
| 2026-09-21 | 5 | 9 | 6 | -57.2 |
| 2026-09-22 | 6 | 22 | 19 | -257.6 |
| 2026-09-23 | 4 | 19 | 16 | -288.6 |
| 2026-09-24 | 8 | 41 | 33 | -214.4 |
| 2026-09-25 | 6 | 36 | 31 | -266.8 |
| 2026-09-26 | 10 | 30 | 24 | -266.0 |
| 2026-09-27 | 1 | 4 | 2 | 13.4 |
| 2026-09-29 | 2 | 9 | 7 | -41.1 |
| 2026-09-30 | 5 | 28 | 19 | -68.6 |
| 2026-10-01 | 4 | 25 | 17 | 6.0 |
| 2026-10-02 | 7 | 24 | 16 | -119.2 |
| 2026-10-03 | 11 | 49 | 27 | -161.5 |
| 2026-10-04 | 5 | 27 | 18 | -2.3 |
| 2026-10-05 | 6 | 38 | 33 | -605.5 |
| 2026-10-06 | 6 | 50 | 22 | -79.9 |
| 2026-10-07 | 6 | 29 | 16 | -86.5 |
| 2026-10-08 | 8 | 47 | 35 | -157.7 |
| 2026-10-09 | 6 | 54 | 39 | -174.0 |
| 2026-10-10 | 13 | 74 | 50 | 261.4 |
| 2026-10-11 | 5 | 36 | 26 | -97.8 |
| 2026-10-12 | 2 | 19 | 11 | -63.0 |
| 2026-10-13 | 9 | 60 | 39 | 53.3 |
| 2026-10-14 | 9 | 64 | 35 | -348.2 |
| 2026-10-15 | 7 | 54 | 31 | 55.9 |
| 2026-10-16 | 5 | 46 | 34 | -195.4 |
| 2026-10-17 | 12 | 98 | 74 | -628.4 |
| 2026-10-18 | 5 | 24 | 14 | -5.2 |
| 2026-10-19 | 4 | 28 | 17 | -84.2 |
| 2026-10-20 | 6 | 40 | 23 | 17.5 |
| 2026-10-21 | 8 | 48 | 35 | -314.7 |
| 2026-10-22 | 6 | 33 | 17 | 51.3 |
| 2026-10-23 | 6 | 56 | 38 | -206.4 |
| 2026-10-24 | 11 | 76 | 60 | -322.2 |
| 2026-10-25 | 6 | 49 | 40 | -235.0 |
| 2026-10-26 | 3 | 10 | 2 | -1.4 |
| 2026-10-27 | 3 | 25 | 20 | 127.3 |
| 2026-10-28 | 11 | 51 | 33 | -368.0 |
| 2026-10-29 | 7 | 29 | 15 | 34.2 |
| 2026-10-30 | 9 | 64 | 40 | 15.1 |
| 2026-10-31 | 9 | 66 | 39 | -121.0 |
| 2026-11-01 | 6 | 19 | 12 | 13.0 |
| 2026-11-02 | 1 | 10 | 4 | 20.1 |
| 2026-11-03 | 4 | 39 | 29 | -104.3 |
| 2026-11-04 | 11 | 67 | 51 | -366.8 |
| 2026-11-05 | 4 | 24 | 18 | -210.3 |
| 2026-11-06 | 11 | 82 | 59 | -90.9 |
| 2026-11-07 | 6 | 33 | 20 | -36.4 |
| 2026-11-08 | 12 | 61 | 38 | -44.9 |
| 2026-11-09 | 3 | 14 | 6 | 35.5 |
| 2026-11-10 | 3 | 17 | 13 | -49.7 |
| 2026-11-11 | 7 | 42 | 22 | -30.4 |
| 2026-11-12 | 7 | 33 | 20 | -287.1 |
| 2026-11-13 | 10 | 68 | 34 | -92.7 |
| 2026-11-14 | 4 | 21 | 15 | -121.9 |
| 2026-11-15 | 12 | 75 | 45 | -492.2 |
| 2026-11-16 | 5 | 21 | 11 | 15.6 |
| 2026-11-17 | 2 | 8 | 5 | -87.8 |
| 2026-11-18 | 11 | 48 | 19 | -171.0 |
| 2026-11-19 | 3 | 11 | 3 | -52.4 |

### Ten best games (decision cell)

| game | start UTC | pre-season | events | filled | USD | market volume USD |
|---|---|---|---|---|---|---|
| nhl-dal-pit-2026-10-10 | 2026-10-10 23:00 | False | 10 | 6 | 245.7 | 143,137 |
| nhl-nsh-ott-2026-10-10 | 2026-10-10 23:00 | False | 12 | 9 | 216.1 | 98,751 |
| nhl-utah-mon-2026-11-05 | 2026-11-06 00:00 | False | 12 | 8 | 128.3 | 557,016 |
| nhl-cbj-phi-2026-10-27 | 2026-10-27 23:00 | False | 5 | 4 | 123.0 | 75,669 |
| nhl-dal-col-2026-10-14 | 2026-10-15 00:30 | False | 15 | 12 | 123.0 | 483,764 |
| nhl-wsh-ott-2026-11-10 | 2026-11-11 00:00 | False | 10 | 4 | 89.4 | 458,097 |
| nhl-nyr-tor-2026-10-22 | 2026-10-22 23:00 | False | 12 | 4 | 80.1 | 134,105 |
| nhl-ott-lak-2026-10-29 | 2026-10-30 02:00 | False | 8 | 5 | 78.5 | 586,842 |
| nhl-det-edm-2026-10-26 | 2026-10-27 01:30 | False | 13 | 11 | 78.1 | 214,687 |
| nhl-tb-wpg-2026-11-08 | 2026-11-08 23:00 | False | 2 | 2 | 63.3 | 189,328 |

### Ten worst games (decision cell)

| game | start UTC | pre-season | events | filled | USD | market volume USD |
|---|---|---|---|---|---|---|
| nhl-las-van-2026-10-04 | 2026-10-05 01:00 | False | 14 | 12 | -218.8 | 216,829 |
| nhl-pit-cbj-2026-10-09 | 2026-10-09 23:00 | False | 19 | 15 | -166.4 | 353,667 |
| nhl-phi-tb-2026-10-05 | 2026-10-05 23:00 | False | 8 | 8 | -161.9 | 115,488 |
| nhl-wpg-stl-2026-10-20 | 2026-10-21 00:00 | False | 6 | 5 | -147.6 | 119,584 |
| nhl-min-tb-2026-10-08 | 2026-10-08 23:00 | False | 10 | 8 | -138.7 | 105,225 |
| nhl-utah-lak-2026-09-22 | 2026-09-23 02:00 | True | 8 | 7 | -137.9 | 12,680 |
| nhl-fla-ana-2026-10-04 | 2026-10-05 00:00 | False | 8 | 7 | -134.1 | 246,150 |
| nhl-cbj-stl-2026-10-10 | 2026-10-10 23:00 | False | 12 | 9 | -126.1 | 53,709 |
| nhl-bos-ana-2026-10-16 | 2026-10-17 02:00 | False | 14 | 11 | -122.3 | 343,215 |
| nhl-bos-wsh-2026-09-25 | 2026-09-25 23:00 | True | 10 | 9 | -121.5 | 21,322 |

### In-sample ten days with the same code (2026-11-20..29, never part of the verdict)

All NHL match-winner games with a UTC start on 2026-11-20..29 (83 games, 87 planned hours by the same hour rule, all
processed, replay match 99.7%). Decision cell: -933 USD from 502 events,
303 filled (interval [-1,754, -25]); V_mid10 at D = 5 s, 50 USD: +53 USD from 465 events (interval per week
[-494, +645]). 22 of the 30 cells are negative. The audit's +353 came from the five busiest hours of these days; over all
87 hours of the same ten days the follower is about flat at the mid and loses after a real exit. The in-sample lead was
selection plus a mid-price valuation.

#### In-sample ten days, same code, all 30 cells (83 games, 87 planned hours, 1.42 weeks)

| D s | B USD | valuation | events | filled | games filled | total USD | USD a week | 95% interval, USD a week | best game share | without top 3 | 1st half | 2nd half |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 20 | V_exit10 | 502 | 319 | 79 | -392 | -276 | [-514, -42] | n/a (total <= 0) | -555 | -348 | -43 |
| 1 | 20 | V_mid10 | 465 | 302 | 79 | -6 | -4 | [-212, 226] | n/a (total <= 0) | -202 | -148 | 142 |
| 1 | 20 | V_hold | 502 | 319 | 79 | -571 | -403 | [-943, 209] | n/a (total <= 0) | -1,040 | -464 | -107 |
| 1 | 50 | V_exit10 | 502 | 319 | 79 | -958 | -677 | [-1,258, -108] | n/a (total <= 0) | -1,346 | -845 | -114 |
| 1 | 50 | V_mid10 | 465 | 302 | 79 | -85 | -60 | [-523, 521] | n/a (total <= 0) | -552 | -398 | 314 |
| 1 | 50 | V_hold | 502 | 319 | 79 | -1,460 | -1,031 | [-2,264, 359] | n/a (total <= 0) | -2,517 | -1,225 | -235 |
| 2 | 20 | V_exit10 | 502 | 314 | 78 | -364 | -257 | [-491, -12] | n/a (total <= 0) | -529 | -361 | -3 |
| 2 | 20 | V_mid10 | 465 | 296 | 78 | 47 | 33 | [-164, 268] | 1.82 | -154 | -138 | 185 |
| 2 | 20 | V_hold | 502 | 314 | 78 | -620 | -438 | [-975, 199] | n/a (total <= 0) | -1,079 | -580 | -40 |
| 2 | 50 | V_exit10 | 502 | 314 | 78 | -903 | -637 | [-1,192, -62] | n/a (total <= 0) | -1,297 | -896 | -7 |
| 2 | 50 | V_mid10 | 465 | 296 | 78 | 61 | 43 | [-441, 590] | 3.52 | -432 | -366 | 426 |
| 2 | 50 | V_hold | 502 | 314 | 78 | -1,405 | -992 | [-2,312, 523] | n/a (total <= 0) | -2,563 | -1,442 | 38 |
| 5 | 20 | V_exit10 | 502 | 303 | 78 | -386 | -272 | [-515, -25] | n/a (total <= 0) | -558 | -382 | -3 |
| 5 | 20 | V_mid10 | 465 | 285 | 77 | 28 | 20 | [-181, 242] | 3.02 | -180 | -149 | 177 |
| 5 | 20 | V_hold | 502 | 303 | 78 | -605 | -427 | [-958, 170] | n/a (total <= 0) | -1,059 | -577 | -28 |
| 5 | 50 | V_exit10 | 502 | 303 | 78 | -933 | -659 | [-1,238, -18] | n/a (total <= 0) | -1,356 | -943 | 9 |
| 5 | 50 | V_mid10 | 465 | 285 | 77 | 53 | 38 | [-494, 644] | 3.99 | -461 | -384 | 438 |
| 5 | 50 | V_hold | 502 | 303 | 78 | -1,402 | -990 | [-2,225, 535] | n/a (total <= 0) | -2,532 | -1,358 | -44 |
| 10 | 20 | V_exit10 | 502 | 288 | 78 | -350 | -247 | [-492, 29] | n/a (total <= 0) | -548 | -413 | 63 |
| 10 | 20 | V_mid10 | 465 | 272 | 77 | 74 | 52 | [-178, 316] | 1.30 | -160 | -171 | 245 |
| 10 | 20 | V_hold | 502 | 288 | 78 | -544 | -384 | [-957, 208] | n/a (total <= 0) | -1,027 | -631 | 87 |
| 10 | 50 | V_exit10 | 502 | 288 | 78 | -881 | -622 | [-1,221, 35] | n/a (total <= 0) | -1,369 | -1,034 | 153 |
| 10 | 50 | V_mid10 | 465 | 272 | 77 | 172 | 121 | [-399, 736] | 1.41 | -404 | -437 | 609 |
| 10 | 50 | V_hold | 502 | 288 | 78 | -1,227 | -866 | [-2,276, 685] | n/a (total <= 0) | -2,434 | -1,427 | 200 |
| 30 | 20 | V_exit10 | 502 | 275 | 78 | -300 | -211 | [-458, 61] | n/a (total <= 0) | -501 | -381 | 81 |
| 30 | 20 | V_mid10 | 465 | 259 | 77 | 125 | 88 | [-127, 339] | 0.93 | -112 | -138 | 263 |
| 30 | 20 | V_hold | 502 | 275 | 78 | -502 | -354 | [-872, 300] | n/a (total <= 0) | -917 | -499 | -2 |
| 30 | 50 | V_exit10 | 502 | 275 | 78 | -796 | -562 | [-1,118, 77] | n/a (total <= 0) | -1,259 | -952 | 156 |
| 30 | 50 | V_mid10 | 465 | 259 | 77 | 259 | 183 | [-352, 828] | 1.04 | -293 | -349 | 608 |
| 30 | 50 | V_hold | 502 | 275 | 78 | -1,241 | -876 | [-2,116, 607] | n/a (total <= 0) | -2,233 | -1,174 | -67 |



## Checks from the protocol's last section

| check | number | reading |
|---|---|---|
| Look-ahead in the event or the order | The decision uses only the best prices at detection (limit) and the book replayed at t_det + D + L. The detection row is a venue-clock row; it was received after the D = 5 s order moment for 2 of 2,296 primary events (receive lag of detection rows: median 12 ms, p99 133 ms, max 39.6 s). Their decision-cell P&L: +2.2 and -3.2 USD. | No material look-ahead. |
| Fills against orders not in the book (replay errors) | Replayed best prices equal the recorded best prices on the receive clock in 99.56% of 4,592 checks; entry VWAP never above the limit; fills never above the shown size; no order after resolution (0 events at D = 5 s fell after the resolution). | Replay sound. |
| One game or one fill carrying the total | Total negative. Best game +246 (nhl-dal-pit-2026-10-10, 6 fills); best fill +157.85; total without the best fill -7,498; 102 of 390 games positive, 266 negative; 15 of 60 days positive. | The loss is broad, not one game. |
| Fill rate that depends on the outcome | Fill rate 65.6% (1,506 of 2,296). At an assumed full fill at the limit (50 USD, V_exit10) the events that really filled lose -9.57 USD each (-14,415 in total), the events that did not fill would have made +3.25 each (+2,568). Same sign with V_mid10 (-6.53 / +4.69) and V_hold (-7.34 / +4.83). | Strong adverse selection: liquidity at the detection price is still there 6 s later mainly when the move is reverting. This is the mechanism of the loss. |
| Pre-season or thin games carrying the total | Pre-season (62 games, 140 fills): -1,320. Regular season (346 games, 1,366 fills): -6,020. Games below the median market volume (152k USD, 187 games): -3,534; the others: -3,805. | Negative in every slice. |
| Double counting of the two tokens | One stored (canonical) token per market per hour; 390 of 390 markets with events have events on one token only; 0 events within 60 s of an event on the other token of the same market. | None. |
| Any difference between the gate code and the out-of-sample code | Same `extract.py` and `compute.py` files (unchanged after 16:05:56; main run started 16:06:58). The gate hours were extracted with the sweep's market table, the out-of-sample hours with the gamma-built table; on 2026-11-27T20 both tables give the same 25 events. Gate re-run with the final code after the main run: 99 / 65 / +353.25. | None. |

Where the money goes (decision cell, 1,506 fills, 50 USD budget, average entry 44.3 USD): valued at the mid 10 minutes
later the filled positions are already -1,355 USD before fees (adverse selection plus no momentum), entry fees take
1,507, exit fees 1,243, and selling into the bid instead of the mid takes about 3,200 more.

## What a live program would face (decision cell)

- Game nights with events: 59. Events per night: median 27, maximum 107; filled orders per night: median 18, maximum 74.
- Open positions at the same time (from the fill to the exit 10 minutes later or the resolution): at most 9, so about
  450 USD of capital at 50 USD each; this fits a 200 EUR account only at 20 USD orders.
- The 10-minute exit could not be filled in full in 69 of 1,506 fills (4.6%); 10.6% of all shares bought had to be held
  to resolution because the book did not absorb them. One exit fell into the next hour file.
- The program would need about 1,500 taker round trips in two months, each paying two taker fees and a spread, for a
  loss of about 4.9 USD per filled order.

## Limitations

- One archive (PendulumFlow V3.1). Queue position is unknown and shown size is taken as fully ours, which is optimistic;
  the result is negative despite that.
- Event detection uses the recorded best prices at the venue time, as the reference implementation does; the book is
  replayed at the receive time. 2 events had a detection row received after the order moment (negligible).
- V_mid10 is missing for 152 of 2,296 events (one-sided book or spread above 0.10 at the 10-minute moment); they are
  left out of the V_mid10 cells only.
- The fee rate is the one gamma shows now (0.05); the archive's own fee field was not used. Sports were 0.05 before and
  after the 20 Nov change per NOTES.md, and maker rebates do not apply to takers.
- The week count is 8.59 weeks (first to last game start); USD a week figures scale with it.
- Halves split the 408 games at the median start; pre-season games are all in the first half.

## Ideas, not tested

- The fill-rate asymmetry suggests the opposite question: whether a resting (maker) order placed at the pre-jump price
  just after a repricing gets filled mostly on reversals that then continue. Needs queue position, which this archive
  does not give.
- A trigger that requires the book to have moved on and stayed (no liquidity left at the detection price) before
  buying would select continuing moves, but the price paid would be the later price; not tested.
- Live score feeds (goal time) against the first repricing: the repricing may already be the market's full reaction.

## Files

`build_games.py`, `gamma_games.py`, `fetch_hour.sh`, `extract.py`, `compute.py`, `driver.py`, `analyze.py`, `report.py`,
`insample_setup.py`, `NOTES_IMPL.md`, `PROGRESS.md`, `out/summary.json`, `out/games.csv`. Data (not in git):
`data/nhl_repricing_follow/` (games, planned hours, event rows `ev/`, analysis tables `analysis_oos/`, gate outputs
`gate_out/` and `gate_final/`, in-sample run `insample/`).

---
protocol.md sha256 at the end (17:00 UTC): `2d921ee60081371e8a6825ce31dcd292d9cdbdea1972417addb6d4957d63b04c` (identical to the start value).
