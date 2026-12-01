# R3-02 (R09, sports after the game: a resting bid on the decided winner): results

Executor: second executor of this run (the first was interrupted by a machine restart about 18 minutes after its launch at 2026-12-01 01:15 UTC and had reported no number; see NOTES_IMPL.md, "After the restart").
Frozen files (commit 62b889f), clock and sha256 are in the last section. Everything below is computed on the 85 Part S hour extracts and 40 Part F hours; no deciding number was computed before NOTES_IMPL.frozen.md existed (it did, from the first executor, and is unchanged).

## Verdict

**KILL.** The first kill condition fires: D3(p) is below 1.00 USD a day at all four levels (50 USD per order, one account of 200 USD, archive prints only).

| condition (in the protocol's order) | value | result |
|---|---|---|
| INCONCLUSIVE: fewer than 150 alive events | 4957 alive events (of 5670 events), 2612 games | not met |
| INCONCLUSIVE: more than 25% of events not alive | 12.6% not alive | not met |
| INCONCLUSIVE: book state at t0 missing for more than 20% of alive events | 0 of 4957 | not met |
| INCONCLUSIVE: more than 10% of alive events without a 0/1 result | 0 of 4957 | not met |
| INCONCLUSIVE: Part F hours fewer than 30 of 40 processed | 40 of 40 processed (Part S: 85 of 85) | not met |
| KILL: D3(p) < 1.00 for all four levels | D3 = 0.990: 0.781, 0.995: 0.601, 0.997: 0.434, 0.999: 0.254 USD a day | **fires** |
| KILL: D2 per market > 1.0% | 1 wrong of 4957 alive events = 0.020% (Wilson 95%: 0.004% to 0.114%) | does not fire |
| KILL: every level with D3 >= 1.00 has D4 <= 0 in a half | no level has D3 >= 1.00 | not applicable |

No level is named p*: the protocol names one only for a CANDIDATE. For reference only, the highest D3 is at 0.990 (0.781). The halves (D4) are all positive, so the sign was stable; the level of D3 is what fails.

Deciding numbers:

- **D1:** 4957 alive markets, in 2612 games (gamma events); all events 5670 markets in 2952 games. Alive by part: S 4047, F 910. Left-open (the hold was already on at the hour start): 3714 of 5670 events, 3031 of the alive ones.
- **D2:** per market 1 / 4957 = 0.020% (Wilson 95% interval 0.004% to 0.114%); per game 1 / 2612 = 0.038% (0.007% to 0.217%). All events including not-alive: 1 / 5670. The single wrong reading is listed below. With about 5,000 events the interval's upper end is 0.11%, so the wrong-reading rate is not what limits this idea; the number of fills is.
- **D3(p), 50 USD per order:** 0.990: 0.781, 0.995: 0.601, 0.997: 0.434, 0.999: 0.254 USD a day (S part 0.077, 0.154, 0.115, 0.065; F part 0.705, 0.448, 0.319, 0.189).
- **D4(p), chronological halves of the alive events (sum = D3):** 0.990: 0.294 / 0.487; 0.995: 0.301 / 0.301; 0.997: 0.180 / 0.254; 0.999: 0.123 / 0.130.
- **Data-API tape: not usable.** On the 20 validation markets 482 of 1051 API trades inside the coverage hour match an archive print = 45.9% (< 90%). By the rule written before the run, archive prints only, and every order ends at the latest at the coverage end (right-censored, counted). So all fills below are fills inside the one recorded hour of the event, from archive prints.

Reading of the number: at 0.990 the median queue ahead of the bid is 12,672 USD of displayed bids and only 4 of the 556 orders the account takes get any fill (169.78 USD filled, net 1.715 USD unscaled). The account of 200 USD holds at most four 50 USD orders and each unfilled order ties its 50 USD until its order end (up to the hour end), so 4376 of 4932 placed orders at 0.990 are skipped for capital. See "What would make this untrustworthy" for what moves the number.

## Tables

### All eight cells (queue rule, archive prints, alive events)

Fill share per taken order = filled shares / order shares, mean over the orders the account took. "closed first" = orders whose gamma closedTime lies before t0 (not placed, counted once for all cells). D3 and halves in USD a day.

| p | B | placed (not tick / not cross / closed first) | taken by account | skipped capital | fill share per taken order | orders with a fill (taken) | filled USD | net S USD | net F USD | D3 USD/day | D3 half 1 | D3 half 2 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 0.990 | 50 | 4932 (0 / 17 / 8) | 556 | 4376 | 0.0061 | 4 | 169.78 | 0.505 | 1.210 | 0.781 | 0.294 | 0.487 |
| 0.995 | 50 | 4828 (86 / 35 / 8) | 556 | 4272 | 0.0128 | 12 | 354.68 | 1.013 | 0.769 | 0.601 | 0.301 | 0.301 |
| 0.997 | 50 | 4784 (86 / 79 / 8) | 554 | 4230 | 0.0157 | 13 | 434.07 | 0.758 | 0.548 | 0.434 | 0.180 | 0.254 |
| 0.999 | 50 | 4525 (86 / 338 / 8) | 549 | 3976 | 0.0274 | 22 | 752.12 | 0.429 | 0.324 | 0.254 | 0.123 | 0.130 |
| 0.990 | 200 | 4932 (0 / 17 / 8) | 140 | 4792 | 0.0134 | 2 | 375.24 | 1.995 | 1.796 | 1.348 | 1.046 | 0.302 |
| 0.995 | 200 | 4828 (86 / 35 / 8) | 142 | 4686 | 0.0161 | 5 | 455.81 | 1.219 | 1.072 | 0.809 | 0.658 | 0.151 |
| 0.997 | 200 | 4784 (86 / 79 / 8) | 141 | 4643 | 0.0162 | 5 | 456.33 | 0.731 | 0.642 | 0.485 | 0.394 | 0.091 |
| 0.999 | 200 | 4525 (86 / 338 / 8) | 139 | 4386 | 0.0317 | 11 | 881.27 | 0.459 | 0.423 | 0.316 | 0.309 | 0.007 |

### R09 reading without queue (ahead = 0) and fill shares over all placed orders (no capital limit, archive prints inside the hour)

| level | B | D3 queue rule | D3 R09 reading (ahead = 0) | taken orders with a fill, queue rule | with a fill, R09 | fill share all placed orders, queue rule | fill share all placed, R09 |
|---|---|---|---|---|---|---|---|
| 0.990 | 50 | 0.781 | 0.918 | 4 | 6 | 0.0047 (25/4932) | 0.0094 (58/4932) |
| 0.995 | 50 | 0.601 | 0.622 | 12 | 13 | 0.0159 (97/4828) | 0.0167 (103/4828) |
| 0.997 | 50 | 0.434 | 0.434 | 13 | 13 | 0.0157 (95/4784) | 0.0161 (97/4784) |
| 0.999 | 50 | 0.254 | 2.682 | 22 | 217 | 0.0209 (127/4525) | 0.2616 (1560/4525) |
| 0.990 | 200 | 1.348 | 1.547 | 2 | 3 | 0.0038 (25/4932) | 0.0072 (58/4932) |
| 0.995 | 200 | 0.809 | 0.809 | 5 | 5 | 0.0126 (97/4828) | 0.0132 (103/4828) |
| 0.997 | 200 | 0.485 | 0.485 | 5 | 5 | 0.0125 (95/4784) | 0.0129 (97/4784) |
| 0.999 | 200 | 0.316 | 1.891 | 11 | 50 | 0.0163 (127/4525) | 0.2058 (1560/4525) |

### Queue ahead at t0, USD of displayed bids at exactly the level (shares x level)

| level | median ahead USD (all alive events) | share with 0 ahead | median ahead USD (placed orders) | share 0 (placed) | placed |
|---|---|---|---|---|---|
| 0.990 | 12672 | 0.056 | 12672 | 0.053 | 4940 |
| 0.995 | 0 | 0.921 | 0 | 0.919 | 4836 |
| 0.997 | 0 | 0.976 | 0 | 0.975 | 4792 |
| 0.999 | 12691 | 0.131 | 17822 | 0.058 | 4533 |

### Orders not placed by tick and by cross

Included in the cell table (columns "not tick / not cross"): tick excludes 82 Part S and 4 Part F alive events at 0.995, 0.997 and 0.999 (markets whose tick in force is 0.01); cross counts events whose best ask of the side at t0 is at or below the level (17 at 0.990 up to 338 at 0.999).

### Time to first fill and capital lock (filled orders of the account)

| level | B | filled orders (taken) | median s t0 to first fill | p90 s | median h t0 to closedTime | p90 h |
|---|---|---|---|---|---|---|
| 0.990 | 50 | 4 | 1732 | 2960 | 2.25 | 3.87 |
| 0.995 | 50 | 12 | 167 | 2928 | 1.70 | 2.63 |
| 0.997 | 50 | 13 | 95 | 2680 | 1.48 | 2.57 |
| 0.999 | 50 | 22 | 605 | 1569 | 2.14 | 2.61 |
| 0.990 | 200 | 2 | 1596 | 2838 | 1.25 | 1.79 |
| 0.995 | 200 | 5 | 547 | 3228 | 0.58 | 1.75 |
| 0.997 | 200 | 5 | 547 | 3228 | 0.58 | 1.75 |
| 0.999 | 200 | 11 | 673 | 3148 | 1.48 | 2.31 |

### By family and part (50 USD, queue rule; unscaled net and net scaled like D3)

| part | family | alive events | wrong readings | level | placed | taken | orders with a fill | net USD (unscaled) | net USD scaled |
|---|---|---|---|---|---|---|---|---|---|
| F | cfb-ml | 50 | 0 | 0.990 | 49 | 5 | 0 | 0.000 | 0.000 |
| F | cfb-ml | 50 | 0 | 0.995 | 49 | 5 | 0 | 0.000 | 0.000 |
| F | cfb-ml | 50 | 0 | 0.997 | 44 | 3 | 0 | 0.000 | 0.000 |
| F | cfb-ml | 50 | 0 | 0.999 | 41 | 4 | 1 | 0.050 | 0.029 |
| F | esports-cs2-ml | 132 | 0 | 0.990 | 130 | 25 | 1 | 0.505 | 0.294 |
| F | esports-cs2-ml | 132 | 0 | 0.995 | 129 | 24 | 0 | 0.000 | 0.000 |
| F | esports-cs2-ml | 132 | 0 | 0.997 | 128 | 23 | 0 | 0.000 | 0.000 |
| F | esports-cs2-ml | 132 | 0 | 0.999 | 123 | 23 | 0 | 0.000 | 0.000 |
| F | esports-dota2-ml | 31 | 0 | 0.990 | 31 | 3 | 0 | 0.000 | 0.000 |
| F | esports-dota2-ml | 31 | 0 | 0.995 | 31 | 3 | 0 | 0.000 | 0.000 |
| F | esports-dota2-ml | 31 | 0 | 0.997 | 30 | 3 | 0 | 0.000 | 0.000 |
| F | esports-dota2-ml | 31 | 0 | 0.999 | 29 | 5 | 0 | 0.000 | 0.000 |
| F | nba-ml | 16 | 0 | 0.990 | 15 | 4 | 0 | 0.000 | 0.000 |
| F | nba-ml | 16 | 0 | 0.995 | 15 | 5 | 0 | 0.000 | 0.000 |
| F | nba-ml | 16 | 0 | 0.997 | 12 | 5 | 1 | 0.150 | 0.088 |
| F | nba-ml | 16 | 0 | 0.999 | 8 | 4 | 0 | 0.000 | 0.000 |
| F | nfl-ml | 7 | 0 | 0.990 | 7 | 1 | 0 | 0.000 | 0.000 |
| F | nfl-ml | 7 | 0 | 0.995 | 7 | 1 | 0 | 0.000 | 0.000 |
| F | nfl-ml | 7 | 0 | 0.997 | 7 | 1 | 0 | 0.000 | 0.000 |
| F | nfl-ml | 7 | 0 | 0.999 | 6 | 1 | 0 | 0.000 | 0.000 |
| F | soccer-intl-ml | 89 | 0 | 0.990 | 88 | 13 | 0 | 0.000 | 0.000 |
| F | soccer-intl-ml | 89 | 0 | 0.995 | 88 | 13 | 1 | 0.050 | 0.029 |
| F | soccer-intl-ml | 89 | 0 | 0.997 | 88 | 14 | 1 | 0.057 | 0.033 |
| F | soccer-intl-ml | 89 | 0 | 0.999 | 82 | 14 | 3 | 0.060 | 0.035 |
| F | tennis-ml | 585 | 0 | 0.990 | 578 | 140 | 2 | 0.705 | 0.411 |
| F | tennis-ml | 585 | 0 | 0.995 | 571 | 141 | 4 | 0.719 | 0.419 |
| F | tennis-ml | 585 | 0 | 0.997 | 567 | 140 | 3 | 0.341 | 0.199 |
| F | tennis-ml | 585 | 0 | 0.999 | 543 | 137 | 6 | 0.214 | 0.125 |
| S | soccer-other-ml | 3840 | 1 | 0.990 | 3827 | 353 | 1 | 0.505 | 0.077 |
| S | soccer-other-ml | 3840 | 1 | 0.995 | 3735 | 351 | 7 | 1.013 | 0.154 |
| S | soccer-other-ml | 3840 | 1 | 0.997 | 3710 | 352 | 8 | 0.758 | 0.115 |
| S | soccer-other-ml | 3840 | 1 | 0.999 | 3511 | 349 | 12 | 0.429 | 0.065 |
| S | soccer-top-ml | 207 | 0 | 0.990 | 207 | 12 | 0 | 0.000 | 0.000 |
| S | soccer-top-ml | 207 | 0 | 0.995 | 203 | 13 | 0 | 0.000 | 0.000 |
| S | soccer-top-ml | 207 | 0 | 0.997 | 198 | 13 | 0 | 0.000 | 0.000 |
| S | soccer-top-ml | 207 | 0 | 0.999 | 182 | 12 | 0 | 0.000 | 0.000 |

### Events by part and family

| part | family | events | alive | left-open | wrong (alive) | wrong (all events) |
|---|---|---|---|---|---|---|
| F | cfb-ml | 52 | 50 | 29 | 0 | 0 |
| F | esports-cs2-ml | 156 | 132 | 125 | 0 | 0 |
| F | esports-dota2-ml | 33 | 31 | 22 | 0 | 0 |
| F | nba-ml | 16 | 16 | 7 | 0 | 0 |
| F | nfl-ml | 7 | 7 | 4 | 0 | 0 |
| F | soccer-intl-ml | 107 | 89 | 92 | 0 | 0 |
| F | tennis-ml | 687 | 585 | 424 | 0 | 0 |
| S | soccer-other-ml | 4401 | 3840 | 2905 | 1 | 1 |
| S | soccer-top-ml | 211 | 207 | 106 | 0 | 0 |

Stage-1 outcome per market and hour (JSON): {"F": {"hours": 40, "eligible_markets": 2417, "event": 1102, "never_hold": 1195, "hold_but_no_valid_q": 120}, "S": {"hours": 85, "eligible_markets": 7178, "never_hold": 625, "event": 5911, "hold_but_no_valid_q": 605, "no_data": 37}}

### Left-open against start-observed events (50 USD)

| level | events left-open (alive) | start-observed (alive) | taken left-open | taken start-observed | net left-open (scaled) | net start-observed (scaled) |
|---|---|---|---|---|---|---|
| 0.990 | 3031 | 1926 | 373 | 183 | 0.077 | 0.705 |
| 0.995 | 3031 | 1926 | 370 | 186 | 0.079 | 0.523 |
| 0.997 | 3031 | 1926 | 370 | 184 | 0.047 | 0.387 |
| 0.999 | 3031 | 1926 | 369 | 180 | 0.057 | 0.197 |

### Bootstrap over games and concentration (2,000 draws, seed 7, percentiles 5 and 95; games = gamma events with at least one alive event)

| level | B | D3 | bootstrap p5 | bootstrap p95 | games | top1 share of net | top3 | top10 | (abs shares top1/3/10) |
|---|---|---|---|---|---|---|---|---|---|
| 0.990 | 50 | 0.781 | 0.116 | 1.623 | 2612 | 0.38 | 0.90 | 1.00 | 0.38/0.90/1.00 |
| 0.995 | 50 | 0.601 | 0.235 | 1.024 | 2612 | 0.24 | 0.63 | 0.99 | 0.24/0.63/0.99 |
| 0.997 | 50 | 0.434 | 0.180 | 0.731 | 2612 | 0.20 | 0.61 | 0.98 | 0.20/0.61/0.98 |
| 0.999 | 50 | 0.254 | 0.142 | 0.383 | 2612 | 0.11 | 0.34 | 0.81 | 0.11/0.34/0.81 |
| 0.990 | 200 | 1.348 | 0.000 | 3.439 | 2612 | 0.78 | 1.00 | 1.00 | 0.78/1.00/1.00 |
| 0.995 | 200 | 0.809 | 0.042 | 1.974 | 2612 | 0.72 | 0.96 | 1.00 | 0.72/0.96/1.00 |
| 0.997 | 200 | 0.485 | 0.025 | 1.182 | 2612 | 0.72 | 0.96 | 1.00 | 0.72/0.96/1.00 |
| 0.999 | 200 | 0.316 | 0.071 | 0.624 | 2612 | 0.37 | 0.83 | 1.00 | 0.37/0.83/1.00 |

### Separate accounts per part (information; the protocol's account merges both parts in order of t0)

| level | B | D3 one account of both parts (deciding) | S only (own account) | F only (own account) |
|---|---|---|---|---|
| 0.990 | 50 | 0.781 | 0.077 | 1.293 |
| 0.995 | 50 | 0.601 | 0.192 | 1.033 |
| 0.997 | 50 | 0.434 | 0.160 | 0.582 |
| 0.999 | 50 | 0.254 | 0.065 | 0.363 |
| 0.990 | 200 | 1.348 | 0.302 | 2.222 |
| 0.995 | 200 | 0.809 | 0.190 | 1.209 |
| 0.997 | 200 | 0.485 | 0.114 | 0.374 |
| 0.999 | 200 | 0.316 | 0.073 | 0.130 |

### Data-API match check, 20 validation markets (rule: used only if >= 90% of API trades inside the coverage match)

| part | family | market | API trades in the coverage hour | matched | no archive print within 2 s | print near but size/price differ | archive prints in the hour |
|---|---|---|---|---|---|---|---|
| S | soccer-other-ml | 0x81abaf939f | 12 | 3 | 9 | 0 | 12 |
| S | soccer-other-ml | 0x65ca44eff7 | 11 | 2 | 7 | 2 | 11 |
| S | soccer-top-ml | 0x1e27ee2ab2 | 93 | 44 | 42 | 7 | 93 |
| S | soccer-top-ml | 0x41a80f4f81 | 183 | 97 | 55 | 31 | 183 |
| S | soccer-other-ml | 0x9c58fd2eaa | 80 | 34 | 24 | 22 | 77 |
| S | soccer-other-ml | 0xaa01d59ca4 | 49 | 26 | 15 | 8 | 49 |
| S | soccer-other-ml | 0x4b913c1e53 | 14 | 8 | 3 | 3 | 14 |
| S | soccer-top-ml | 0x42e69c6f58 | 209 | 82 | 68 | 59 | 206 |
| S | soccer-other-ml | 0x262c66171e | 31 | 17 | 10 | 4 | 30 |
| S | soccer-other-ml | 0x8bcce4be19 | 21 | 8 | 8 | 5 | 21 |
| S | soccer-other-ml | 0x84edf0081b | 12 | 6 | 3 | 3 | 12 |
| S | soccer-other-ml | 0xa484193c2a | 5 | 2 | 3 | 0 | 5 |
| S | soccer-other-ml | 0x6507b3e00a | 32 | 17 | 10 | 5 | 32 |
| S | soccer-other-ml | 0xa040a245a0 | 16 | 5 | 9 | 2 | 16 |
| F | esports-cs2-ml | 0x371fec1e5c | 7 | 4 | 3 | 0 | 7 |
| S | soccer-other-ml | 0xc8c4c00e21 | 145 | 64 | 32 | 49 | 144 |
| S | soccer-other-ml | 0xa97c7a3cb9 | 21 | 8 | 8 | 5 | 21 |
| F | tennis-ml | 0xc7280d11a7 | 51 | 21 | 24 | 6 | 51 |
| S | soccer-other-ml | 0x5f5cbe5a7b | 52 | 31 | 14 | 7 | 52 |
| S | soccer-other-ml | 0x64b06cbc0d | 7 | 3 | 3 | 1 | 7 |

Total: 482 of 1051 matched = 0.4586; with the side field compared as well: 482. Per market share (median): 0.435; markets with share >= 0.9: 0 of 20.

### API-tape reading of the orders the 50 USD account takes (information only; same orders, same ahead, eligible trades = API trades with block time in (t0, min(order end, coverage end)])

| level | taken orders | with an API tape (reached the hour start) | fills archive prints: orders with a fill / filled USD | fills API trades: orders with a fill / filled USD | net USD scaled, archive | net USD scaled, API (taken orders with a tape; others archive) |
|---|---|---|---|---|---|---|
| 0.990 | 556 | 556 | 4 / 169.78 | 3 / 119.79 | 0.781 | 0.705 |
| 0.995 | 556 | 556 | 12 / 354.68 | 11 / 304.68 | 0.601 | 0.563 |
| 0.997 | 554 | 554 | 13 / 434.07 | 12 / 384.07 | 0.434 | 0.411 |
| 0.999 | 549 | 549 | 22 / 752.12 | 21 / 722.70 | 0.254 | 0.249 |

### Capital not binding (information only): every placed order of every alive event funded separately, same fills (archive prints, queue rule)

| level | B | placed orders | orders with a fill | filled USD | net USD unscaled (S / F) | D3-equivalent USD/day | halves (by q) |
|---|---|---|---|---|---|---|---|
| 0.990 | 50 | 4932 | 25 | 1161.21 | 6.229 / 5.500 | 4.147 | 1.322 / 2.825 |
| 0.995 | 50 | 4828 | 97 | 3842.00 | 12.222 / 7.084 | 5.977 | 2.557 / 3.420 |
| 0.997 | 50 | 4784 | 95 | 3750.05 | 7.149 / 4.135 | 3.491 | 1.618 / 1.873 |
| 0.999 | 50 | 4525 | 127 | 4730.13 | 3.475 / 1.260 | 1.260 | 0.584 / 0.677 |
| 0.990 | 200 | 4932 | 25 | 3710.23 | 17.290 / 20.187 | 14.375 | 4.580 / 9.795 |
| 0.995 | 200 | 4828 | 97 | 12214.43 | 35.252 / 26.127 | 20.556 | 9.084 / 11.472 |
| 0.997 | 200 | 4784 | 95 | 11917.85 | 20.726 / 15.136 | 11.954 | 5.807 / 6.147 |
| 0.999 | 200 | 4525 | 127 | 14736.77 | 10.503 / 4.249 | 4.066 | 1.897 / 2.169 |

### Account on all events including the not-alive ones (information only), 50 USD

| events used | D3 0.990 | D3 0.995 | D3 0.997 | D3 0.999 |
|---|---|---|---|---|
| all 5670 events | 1.075 | 0.582 | 0.335 | 0.217 |
| alive only 4957 (deciding) | 0.781 | 0.601 | 0.434 | 0.254 |

### Information variants of the event rule (stage 1 re-run; order end at the coverage end, archive prints; 50 USD account)

| variant | events | alive | wrong readings (alive) / rate | D3 0.990 | D3 0.995 | D3 0.997 | D3 0.999 |
|---|---|---|---|---|---|---|---|
| base: hold 300 s, 0.980 | 5670 | 4957 | 1 of 4957 = 0.020% | 0.781 | 0.601 | 0.434 | 0.254 |
| hold 120 s, 0.980 | 5970 | 5349 | 4 of 5349 = 0.075% | -27.705 | 1.341 | 0.752 | 0.303 |
| hold 900 s, 0.980 | 4874 | 3972 | 0 of 3972 = 0.000% | 0.077 | 0.390 | 0.321 | 0.120 |
| hold 300 s, 0.970 | 5713 | 4994 | 1 of 4994 = 0.020% | 0.570 | 0.466 | 0.355 | 0.289 |
| hold 300 s, 0.990 | 5608 | 4908 | 1 of 4908 = 0.020% | 0.371 | 0.269 | 0.271 | 0.177 |


Reading of the variants (information, not part of the verdict, and a selection among five rules if used): hold 120 s gives D3 above 1.00 only at 0.995 (1.341), and at 0.990 it is -27.705 because one of its 4 wrong readings was filled; hold 900 s and the 0.970 and 0.990 thresholds stay below 1.00 at every level. The decision rule was fixed before the run (300 s, 0.980) and is not changed.

### The wrong reading (every lost event: one, listed with book and tape)

Market `scoc-kir-rut-2026-09-12-kir`, Part S, soccer-other-ml, game start 14:00 UTC, G end 15:45, event at 17:56:54 UTC on 2026-09-12, side = token 1 (the "No"), gamma result: token 0 won (outcomePrices 1/0), closedTime 21:58:57. Book: token 0 had **no bids at all**; its only asks were 10 shares at 0.01 and 30 shares at 0.02 (placed 17:51:54), so the mirrored bid of token 1 at 0.99 was 10 shares and the hold at 0.98 or more existed only because two small asks sat on the other token. There was not one trade in the market in the hour (no tape: 0 prints), one snapshot at 17:55:42 (the event was alive by that single book row in the 120 s) and at 17:58:03.853 both asks were cancelled (book exit, order end). No order in the account filled on it. It is the thin-book false hold that the protocol's traps name, not a score reversal.

## What would make this untrustworthy

Checks done are marked "checked"; the rest are limits.

1. **Archive tape against data API (checked, decisive for the rule).** The archive's last_trade_price rows match only 45.9% of the API trades of the same hour on 20 markets (per-market median 0.435, no market at 90%); most misses are API trades with no archive print within 2 s. So the archive tape is incomplete or time-shifted and fills from it are a floor. The information table "API-tape reading" replaces the archive prints by the API trades inside the same window for the 601 events the 50 USD account takes: fills do not go up (3 / 11 / 12 / 21 orders with a fill instead of 4 / 12 / 13 / 22), because the missed trades are at other prices, so the floor is not far below the API reading. This is information, not the rule: the verdict uses the archive.
2. **Order end at the coverage end (right-censoring, counted).** Every order lives at most one recorded hour. A longer window (the API tape after the hour, which the rule would allow only if the match check passed) is not testable here. The R09 hindsight number (24.6 K USD in 239 markets over a day) is a whole-day number; the queue is what this test adds.
3. **Capital is what binds, not the market (checked, information).** With capital not binding (each placed order funded separately, same fills) the D3-equivalent is above 1.00 at every level (0.990, 0.995, 0.997, 0.999; see the table), on 25 to 127 filled orders. So the KILL is a statement about one 200 USD account taking the first orders of each hour in order of t0 (most are stale left-open holds), not about the absence of fills. The protocol fixes the account; I did not change it. The separate-accounts table shows that a Part F account alone gives D3 at or above 1.00 at some levels; that is a different account and is not the verdict.
4. **Left-open events dominate (3,031 of 4,957 alive).** A hold already on at the hour start is only a lower bound of the real hold and the order is placed at hour start + 301 s, long after the game ended for many of them; they take the capital first. Start-observed events earn most of the net (table above).
5. **Few fills, concentrated.** 4 to 22 orders of the account are filled per cell; the top 3 games carry 34% to 90% of the net at 50 USD; the bootstrap interval of D3 at 0.990 is 0.116 to 1.623, so the true value could sit on either side of 1.00 at 0.990 (the p95 at 0.995 is 1.024). The rule is a point rule; the verdict follows the point value.
6. **Stage-1 replay (checked).** The replayed best bid/ask at q equals the recorded best_bid_ask row in 2,617 of 2,621 events that have a recorded row (3,049 have none); the sequential and the exact `Book.at` state differ at t0 in 254 events (best bid, best ask or size at the level). Frozen-later flag (a print with no book-type row in 600 s): 0 events; checked by hand on three hours (0 prints without a book row in 600 s).
7. **Bug found and repaired (checked).** The first executor's fetch code skipped split sports files (`.sports.p1/p2.parquet`); three of the 40 Part F hours had been extracted without their sports rows. Redone (NOTES_IMPL.md, After the restart, item 1); no other hour has split files. The first executor's `final.py` draft was not used.
8. **Tick.** Part F uses the recorded tick; in 107 Part F events (25 alive) the recorded tick is 0.001 while only 0.01 prices were seen up to t0; for Part S the tick is inferred from seen prices (no tick field in the pickles), which marks 82 alive events as 0.01-tick, where only 0.990 can be placed. A wrong inference would change the 0.995 to 0.999 cells by at most those events.
9. **Zone filter.** Only levels at or above 0.90 or at or below 0.10 are tracked; a crossed book with an ask below 0.90 is not seen (the replay agrees with recorded best_bid_ask in all but 4 comparisons, so this is not visible).
10. **Part S is not all of soccer.** Scaled by the 1,218 candidate hours as the ruling says; hours with fewer than five matches in play are outside that list. 85 of 1,218 hours (7%) and 40 of 2,365 hours (1.7%) are the samples, so the daily scale factors are 0.152 (S) and 0.582 (F) USD per USD of sample net; the F part therefore weighs 4 times more per fill. soccer-intl-ml is in Part F (reading of "other families"), not in Part S. 37 Part S markets had no rows in their hour.
11. **Family mix.** Tennis (585 alive events) and soccer-other (3,840) dominate; Dota 2 31, NBA 16, NFL 7, CFB 50. NBA and NFL are too few to say anything (the archive window has few NBA games, as the protocol warned). The family shares of the old tape turnover (Dota 27%, NBA 18%) are not reproduced in the events here.
12. **Hindsight inside the rule:** none in the event or fills (decision at q from rows received by q; fills from prints after t0). The result label (gamma outcomePrices) is used only for payoff.
13. **Time budget and restart.** Wall clock counted from the launch at 01:15 UTC; all fetching ended well before the stop at 02:55. Background helpers (event variants, information tape fetch) ran next to the one analysis process.

## Ideas, not tested

- A paper run at 0.995 or 0.997 (queue empty in 92% to 98% of the events) is the only place where the queue does not bind, but prints at or below these levels are rare; whether anyone sells there is an observation for live books, not for this archive.
- Capital per event instead of one account of 200 USD, or an account that skips stale left-open holds, would change the fills the account sees; both are new rules and need their own protocol.
- Fetch the post-hour API tape for the orders of one family (tennis) with its own match check on a longer tape; the 45.9% match here may differ by family (the two Part F validation markets matched 57% and 41%).
- Check why the archive prints miss half of the API trades in the recorded hours (time shift, mirrored legs, or recorder gaps).

## Frozen files, clock, requests, files

- `date -u` at the start of this executor: 2026-12-01 01:35:12 UTC; at the end of computing: 2026-12-01 02:16:07 UTC (the run was launched 01:15 UTC, so about 61 minutes of the 120 by the conservative count). sha256 at both times, identical:
  `protocol.md` cd01a3dd5b14c4b7dac770ce2bb0ba01555b06828aa6f9e29a8725979e2fd31f; `round2/COMMON.md` 127c04a62d3a02612e1f2a469841832defd7fe1bbc3c6842a8d13c495071bbe8; `round1/COMMON.md` 1751e69326f56dded121a7d6e128a5de1095bfd45fbae09725ff3976b11f1f38.
- Part F candidate list (2,365 hours, sha1 order, written 01:18 UTC before any row was read): `out/candidate_hours_F.csv`, sha1 b678a04f031647fb09dc0eaae6d651a78612931a. First 40 hours fetched, none failed, none replaced; all 40 processed (three of them redone after the split-file bug).
- Hosts touched (both on the allowed list of round2/COMMON.md, no robots check required): `huggingface.co` (archive tree API and archive files; 176 requests, all 200) and `data-api.polymarket.com` (public trades; 641 requests: 639 x 200, 1 x 429 followed by the 90 s pause, 1 x connection failure at the machine restart). gamma only from disk. User-Agent research-probe/1.0, at least 2.05 s between requests per host, one archive download at a time; raw hours deleted right after extraction (none left).
- Data folder (git-ignored): about 251 MB, under the 1.5 GB limit. Tapes in `tapes/` (first executor, 37) and `tapes_info/` (601, information only) hold side, price, size, time, token only.
- Files: `NOTES_IMPL.md`, `NOTES_IMPL.frozen.md` (unchanged), scripts (`build_universe.py`, `candidates_F.py`, `net.py`, `fetch_f.py`, `extract_f.py`, `events.py`, `lib.py`, `check_side.py`, `tapes.py`, `sim2.py`, `report2.py`, `report3.py`, `fetch_info_tapes.py`, `run_variants.sh`, `build_results.py`; `final.py` is the unused draft of the first executor), `out/` (`events_1..4.csv` one row per event with level, queue ahead and eligible size per level so fills can be recomputed; `orders_B50.csv`, `orders_B200.csv` one row per order taken by the account; `check_taker_side.csv`, `candidate_hours_F.csv`, `numbers.json`, `tables_generated.md`, `info_generated.md`).
