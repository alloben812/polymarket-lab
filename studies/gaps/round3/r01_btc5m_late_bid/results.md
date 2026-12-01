# R3-01 (R08 + RND1-14): late resting bid on the leading side of BTC 5-minute markets, recorded books, queue model

Executed 2026-12-01 by two executors (the first was cut by a machine restart at about 01:33 UTC without reporting a number; the second, this file's author, took over at 01:35 UTC). Frozen rules: `protocol.md` and its rulings, `round2/COMMON.md`, `round1/COMMON.md`. Implementation decisions: `NOTES_IMPL.frozen.md` (frozen before any fill number), `NOTES_IMPL.md` (with the section "After the restart").

## Verdict

**INCONCLUSIVE.** Two INCONCLUSIVE conditions of the protocol hold; they rank above every kill condition, so no kill condition decides.

| # | INCONCLUSIVE condition (protocol order) | value | holds? |
|---|---|---|---|
| 1 | fewer than 30 processed hours | 39 processed hours (40 tags; 2026-11-30T20 not processed, no Binance closes on disk) | no |
| 2 | fewer than 300 windows passing checks (1)-(4) at T = (b) | 219 of 468 windows (5.6 per processed hour) | **yes** |
| 3 | replay match below 97% | 1294 / 1295 = 99.92% (T with no recorded row yet: 0); all T passing check (1): 99.04% | no |
| 4 | `side` check below 95% | 294485 / 393303 = 74.87% (rows where the replayed best of the relevant side is empty are left out) | **yes** |
| 5 | fewer than 30 placed orders in every 0.990 cell | placed per 0.990 cell: t1-30s 50 USD 200, t1-30s 200 USD 200, t1-10s 50 USD 200, t1-10s 200 USD 200, t1+2s 50 USD 198, t1+2s 200 USD 198 | no (neither reading) |

For information only (not used for the verdict): the kill conditions of the protocol applied to the 24 cells of the main rule give **23 of 24 cells killed**. The one cell not killed is t1-30s, 0.990, 200 USD: 200 orders placed, 1 filled market, 0 losing, total +2.0202 USD, D1 = +1.2432 USD a day, bootstrap p5 0.0 / p95 3.73. That single fill exists only because of prints priced above our level (Down bid at 0.990 = Up ask at 0.010; see the table "Independent re-computation": 4,011.78 shares printed at 0.02-0.11 while the replayed book showed the 0.010 level with about 11,900 shares ahead); counting only trades at our price the order does not fill (0.0 shares; about 9,500 shares printed at 0.010 against 12,276 ahead). No cell has a losing filled market; no (c) cell has a fill. The result is not a CANDIDATE and names no cell for the confirmation run (best_cell: none).

What is missing (the piece named by the protocol for INCONCLUSIVE): (a) windows with a defined leader: 219 passed at (b) in 39 hours; 300 needs about 54 hours at the same rate, i.e. at least 15 more hours (the next 40 hours of the sha1 order, ranks 474-513, would give about 220 more); (b) a meaning of the `side` field that the replayed displayed book supports at 95% on all trades: the best reading is taker side (74.87% exact; the swapped reading 9.95%); on the trades that can fill our orders (received in [t1 - 30 s, t1 + 120 s] at price >= 0.98 or <= 0.02) the same exact test gives 95.59% over the 25 hours that carry that counter (SELL 99.09%, BUY 91.47%), which is information, not a decision.

Run record: protocol.md sha256 `ceec7eddcf723c4cfeac2de15c60ec16d7125ce6b332eb5a3af89d62695650fb`, round2/COMMON.md sha256 `127c04a62d3a02612e1f2a469841832defd7fe1bbc3c6842a8d13c495071bbe8` at the end (2026-12-01 02:03:47 UTC); at the start (2026-12-01 01:35:11 UTC) `ceec7eddcf723c4cfeac2de15c60ec16d7125ce6b332eb5a3af89d62695650fb` and `127c04a62d3a02612e1f2a469841832defd7fe1bbc3c6842a8d13c495071bbe8`.

## Sample

- Hours: ranks 434-473 of the sha1 order = 40 tags (listed in NOTES_IMPL.md before the first download). Processed: 39. Not processed: 2026-11-30T20 (`btc1s_1130.npz` ends 2026-11-30 19:09:59 UTC; every input would be NaN; decision written in NOTES_IMPL.md before the first download). No hour was missing from the archive or failed.
- Windows (markets): 468 (39 x 12), all with gamma rows and book rows; none without a 0/1 outcome (list empty). Calendar days: 33 (2026-08-19 .. 2026-11-30); processed hours per month: 2026-08 6, 2026-09 12, 2026-10 5, 2026-11 16. D1 divides by 39/24 = 1.625 days.
- Windows are the 12 BTC 5-minute windows of each hour. The last window of an hour (t0 = hour + 55 min) is removed from every cell by check (8) `hour_edge` (NOTES_IMPL item 12: its cancel time t1 + 120 s lies beyond the downloaded hour), which lowers D1 by about 1/12 against a rule with data past the hour.

## Status counts per check (windows; first failing check of 0-4 at each T)

| T | pass 1-4 | (4) close call | (3) not live | (0) T beyond the hour | (1) no rows / stored not Up | (2) resolved |
|---|---|---|---|---|---|---|
| t1-30s | 218 | 233 | 17 | 0 | 0 | 0 |
| t1-10s | 219 | 222 | 27 | 0 | 0 | 0 |
| t1+2s | 198 | 205 | 26 | 39 | 0 | 0 |

Per cell, of the orders with a defined leader and a live book (margin 5 bp): status of the placement checks 5-8 (200 USD cells; the 50 USD cells are the same):

| cell | placed | (5) tick not proven | (6) cross | (7) capital | (8) hour edge |
|---|---|---|---|---|---|
| t1-30s @0.990 | 200 | 0 | 0 | 0 | 18 |
| t1-30s @0.991 | 65 | 148 | 0 | 0 | 5 |
| t1-30s @0.995 | 65 | 148 | 0 | 0 | 5 |
| t1-30s @0.999 | 65 | 148 | 0 | 0 | 5 |
| t1-10s @0.990 | 200 | 0 | 0 | 0 | 19 |
| t1-10s @0.991 | 84 | 127 | 0 | 0 | 8 |
| t1-10s @0.995 | 84 | 127 | 0 | 0 | 8 |
| t1-10s @0.999 | 84 | 127 | 0 | 0 | 8 |
| t1+2s @0.990 | 198 | 0 | 0 | 0 | 0 |
| t1+2s @0.991 | 98 | 100 | 0 | 0 | 0 |
| t1+2s @0.995 | 98 | 100 | 0 | 0 | 0 |
| t1+2s @0.999 | 98 | 100 | 0 | 0 | 0 |

## Deciding numbers D1, D2, D3: the 24 cells of the main rule

D1 = net USD a day = total / 1.625 days; D2 = filled markets / losing filled markets / loss share of filled shares; D3 = reach (placed orders with any fill / placed) and filled shares / ordered shares. Bootstrap: 2,000 draws over all 468 windows, seed 7, p5 / p95 of D1. `killed` = D1 < 1.00, total <= 0, or a (c) cell with a losing filled market (information only, see verdict).

| T | price | USD | placed | filled mkts | losing mkts | filled sh | ordered sh | reach | sh filled | total USD | D1 USD/day | boot p5 | boot p95 | killed |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| t1-30s | 0.99 | 50 | 200 | 1 | 0 | 50.5 | 10100.0 | 0.005 | 0.005 | 0.505 | 0.3108 | 0.0 | 0.9323 | True |
| t1-30s | 0.99 | 200 | 200 | 1 | 0 | 202.02 | 40404.0 | 0.005 | 0.005 | 2.0202 | 1.2432 | 0.0 | 3.7296 | False |
| t1-30s | 0.991 | 50 | 65 | 0 | 0 | 0.0 | 3279.25 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | True |
| t1-30s | 0.991 | 200 | 65 | 0 | 0 | 0.0 | 13117.65 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | True |
| t1-30s | 0.995 | 50 | 65 | 0 | 0 | 0.0 | 3266.25 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | True |
| t1-30s | 0.995 | 200 | 65 | 0 | 0 | 0.0 | 13065.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | True |
| t1-30s | 0.999 | 50 | 65 | 4 | 0 | 151.59 | 3253.25 | 0.0615 | 0.0466 | 0.1516 | 0.0933 | 0.0018 | 0.1866 | True |
| t1-30s | 0.999 | 200 | 65 | 4 | 0 | 518.83 | 13013.0 | 0.0615 | 0.0399 | 0.5188 | 0.3193 | 0.0018 | 0.688 | True |
| t1-10s | 0.99 | 50 | 200 | 0 | 0 | 0.0 | 10100.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | True |
| t1-10s | 0.99 | 200 | 200 | 0 | 0 | 0.0 | 40404.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | True |
| t1-10s | 0.991 | 50 | 84 | 0 | 0 | 0.0 | 4237.8 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | True |
| t1-10s | 0.991 | 200 | 84 | 0 | 0 | 0.0 | 16952.04 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | True |
| t1-10s | 0.995 | 50 | 84 | 0 | 0 | 0.0 | 4221.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | True |
| t1-10s | 0.995 | 200 | 84 | 0 | 0 | 0.0 | 16884.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | True |
| t1-10s | 0.999 | 50 | 84 | 0 | 0 | 0.0 | 4204.2 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | True |
| t1-10s | 0.999 | 200 | 84 | 0 | 0 | 0.0 | 16816.8 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | True |
| t1+2s | 0.99 | 50 | 198 | 0 | 0 | 0.0 | 9999.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | True |
| t1+2s | 0.99 | 200 | 198 | 0 | 0 | 0.0 | 39999.96 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | True |
| t1+2s | 0.991 | 50 | 98 | 0 | 0 | 0.0 | 4944.1 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | True |
| t1+2s | 0.991 | 200 | 98 | 0 | 0 | 0.0 | 19777.38 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | True |
| t1+2s | 0.995 | 50 | 98 | 0 | 0 | 0.0 | 4924.5 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | True |
| t1+2s | 0.995 | 200 | 98 | 0 | 0 | 0.0 | 19698.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | True |
| t1+2s | 0.999 | 50 | 98 | 0 | 0 | 0.0 | 4904.9 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | True |
| t1+2s | 0.999 | 200 | 98 | 0 | 0 | 0.0 | 19619.6 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | True |

All 24 cells: no losing filled market, so the loss share is 0 wherever there is a fill. Wilson 95% interval of the loss share (information; 0 losses cannot show the 1-in-1,600 rate the protocol names): losing filled markets 0 of 1 (0.990, t1-30s) [0.000, 0.794]; 0 of 4 (0.999, t1-30s) [0.000, 0.490]; losing shares 0 of 202 filled shares [0.000, 0.019]; 0 of 519 [0.000, 0.007] (shares rounded to whole numbers).

Filled orders (all of them, 5 in the whole run; 200 USD cells; the 50 USD cells fill the same orders, the smaller ones in full):

| slug | T | price | side | Q ahead (sh) | filled sh of order | first fill after T (s) | cancel | result USD |
|---|---|---|---|---|---|---|---|---|
| btc-updown-5m-1787639400 | t1-30s | 0.99 | Down | 12276.27 | 202.02 of 202.02 | 7.93 | full 7.938 s | 2.0202 |
| btc-updown-5m-1792668900 | t1-30s | 0.999 | Up | 0.0 | 1.44 of 200.2 | 47.28 | timeout 150.0 s | 0.0014 |
| btc-updown-5m-1793535000 | t1-30s | 0.999 | Down | 5883.01 | 116.99 of 200.2 | 35.098 | timeout 150.0 s | 0.117 |
| btc-updown-5m-1793535300 | t1-30s | 0.999 | Down | 1830.33 | 200.2 of 200.2 | 6.427 | full 9.133 s | 0.2002 |
| btc-updown-5m-1794241800 | t1-30s | 0.999 | Up | 0.0 | 200.2 of 200.2 | 0.801 | full 34.063 s | 0.2002 |

Time from T to the first fill: t1-30s @0.990 200 USD: 7.93 s; t1-30s @0.999 200 USD: 47.28, 35.10, 6.43, 0.80 s. No other cell has a fill.

## Queue ahead Q, 0.990 vs 0.991 (RND1-14 question), placed orders of the main rule, 200 USD cells

| T | price | placed orders | Q median (shares) | Q p90 (shares) | Q median (USD) | Q p90 (USD) |
|---|---|---|---|---|---|---|
| t1-30s | 0.990 | 200 | 34,160 | 80,586 | 33,818 | 79,780 |
| t1-30s | 0.991 | 65 | 3,789 | 6,790 | 3,755 | 6,729 |
| t1-30s | 0.995 | 65 | 250 | 740 | 249 | 736 |
| t1-30s | 0.999 | 65 | 11,304 | 27,696 | 11,292 | 27,669 |
| t1-10s | 0.990 | 200 | 37,975 | 79,856 | 37,595 | 79,058 |
| t1-10s | 0.991 | 84 | 3,397 | 6,596 | 3,367 | 6,537 |
| t1-10s | 0.995 | 84 | 270 | 898 | 269 | 894 |
| t1-10s | 0.999 | 84 | 37,018 | 73,316 | 36,981 | 73,243 |
| t1+2s | 0.990 | 198 | 116,720 | 214,224 | 115,553 | 212,082 |
| t1+2s | 0.991 | 98 | 3,334 | 6,499 | 3,304 | 6,441 |
| t1+2s | 0.995 | 98 | 279 | 729 | 278 | 725 |
| t1+2s | 0.999 | 98 | 184,628 | 251,042 | 184,444 | 250,791 |

The 0.990 level carries 34,000-117,000 shares (median) ahead of a newcomer, the 0.991 level 3,300-3,800: about a tenth. The 0.991 / 0.995 / 0.999 orders are placed only where a tick of 0.001 is proven by rows received by T (65 / 84 / 98 of about 200 orders at the three T); nothing at 0.991 or 0.995 filled in any variant of the main table. Down-leader orders sit in the Up ask book at 1 - p (0.010, 0.009, 0.005, 0.001); Up-leader orders in the Up bid book.

## Share of T where the leader's best ask is 0.999 or the bid would cross

| T | orders with a leader and live book (0.990 row) | leader's displayed ask side empty | leader's best ask 0.999 | leader's best ask >= 0.990 | bids that would cross at 0.990 / 0.991 / 0.995 / 0.999 |
|---|---|---|---|---|---|
| t1-30s | 218 | 218 | 0 | 0 | 0 / 0 / 0 / 0 |
| t1-10s | 219 | 219 | 0 | 0 | 0 / 0 / 0 / 0 |
| t1+2s | 198 | 198 | 0 | 0 | 0 / 0 / 0 / 0 |

In every order of the run the displayed ask side of the leading outcome was empty at T (recorded `best_ask` = 1.0 or no level; for a Down leader the Up bid side is empty). So no bid crosses and the share of 0.999 asks is 0 of 635 T. The leader is not offered for sale at all by T, and the competition is the queue of bids already resting.

## Variants (information only; each is a full capital pass; 24 cells each)

| variant | placed orders per 0.990 cell | cells with a fill | cells not killed | losing filled markets (all cells) | note |
|---|---|---|---|---|---|
| main | 198-200 | 4 | t1-30s 0.99 200 USD (D1 1.2432, p5 0.0) | 0 | main rule |
| nolive | 208-217 | 4 | t1-30s 0.99 200 USD (D1 1.2432, p5 0.0) | 0 | check (3) skipped |
| inlife | 18-20 | 4 | t1-30s 0.99 200 USD (D1 1.2432, p5 0.0) | 0 | kept only orders with no 10 s gap without rows of the market between T and cancel |
| opt | 198-200 | 8 | t1-30s 0.99 200 USD (D1 2.5861, p5 0.0997) | 0 | optimistic queue: size decreases at our level shrink Q |
| cv | 198-200 | 4 | t1-30s 0.99 200 USD (D1 1.2432, p5 0.0) | 0 | cancel at half margin (G >= m/2, z >= 1.5) 1.65 s after the failing second |
| m2 | 269-307 | 8 | t1-30s 0.99 200 USD (D1 1.2432, p5 0.0) | 0 | margin 2 bp |
| m10 | 109-113 | 4 | t1-30s 0.99 200 USD (D1 1.2432, p5 0.0) | 0 | margin 10 bp |

The full table (all variants, all cells) is `out/cells_all_variants.csv`. The in-life variant keeps 18-20 orders in a 0.990 cell (6-20 over all cells) because after the decision the book of a pinned market often has no row for more than 10 s (the per-order maximum gap is in `out/orders_main_*usd.csv`, column max_gap_s). The cancel variant gave the same placed orders, fills and totals as the main rule in every one of the 24 cells. Margin 2 bp: 269-307 orders per 0.990 cell, the same 0.990 and 0.999 fills as the main rule plus one 0.995 and one 0.999 fill at t1-10s; margin 10 bp: 109-113 orders, the same 0.990 fill and 2 of the 4 0.999 fills; no losing fill in either.

## Halves, months, concentration (cells with a fill)

| cell | half 1 (placed / filled / total USD) | half 2 | by month | top 1 / 3 / 10 windows' share of abs result (of net) |
|---|---|---|---|---|
| t1-30s @0.990 50 USD | 90 / 1 / 0.5050 | 110 / 0 / 0.0000 | 2026-08 34/1/0.5050; 2026-09 47/0/0.0000; 2026-10 20/0/0.0000; 2026-11 99/0/0.0000 | 1.00 (1.00) / 1.00 (1.00) / 1.00 (1.00) |
| t1-30s @0.990 200 USD | 90 / 1 / 2.0202 | 110 / 0 / 0.0000 | 2026-08 34/1/2.0202; 2026-09 47/0/0.0000; 2026-10 20/0/0.0000; 2026-11 99/0/0.0000 | 1.00 (1.00) / 1.00 (1.00) / 1.00 (1.00) |
| t1-30s @0.999 50 USD | 30 / 0 / 0.0000 | 35 / 4 / 0.1516 | 2026-08 11/0/0.0000; 2026-09 16/0/0.0000; 2026-10 8/1/0.0014; 2026-11 30/3/0.1502 | 0.33 (0.33) / 0.99 (0.99) / 1.00 (1.00) |
| t1-30s @0.999 200 USD | 30 / 0 / 0.0000 | 35 / 4 / 0.5188 | 2026-08 11/0/0.0000; 2026-09 16/0/0.0000; 2026-10 8/1/0.0014; 2026-11 30/3/0.5174 | 0.39 (0.39) / 1.00 (1.00) / 1.00 (1.00) |

Half 1 = the earlier 20 processed hours, half 2 = the later 19. The only 0.990 fill is in half 1 (August), the 0.999 fills are in half 2 (three in November, one in October); every cell with a fill is carried by 1-4 markets (top 3 windows = 99.7-100% of the absolute result).

## K (Binance TWAP) vs official priceToBeat at losing fills

No losing fill exists (0 rows in `out/losing_fills.csv`), so the comparison has no rows. `priceToBeat` and `finalPrice` were read only for that table.

## Replay match and the `side` check

- Replay match: replayed best bid and best ask of the stored token against the last `best_bid_ask` row at T for every T passing checks (0)-(3): 1294 of 1295 = 99.923%; all T that pass check (1) 99.043%.
- Meaning of `side`: taker side (BUY = the taker bought, a print at the best ask; SELL = the taker sold, at the best bid). The swapped reading (side = resting side) fits 9.95% of the trades. The choice was made on the first hour (80.25% vs 6.4%) and kept. Counts over all 393,303 stored-token trades of the 39 hours with a non-empty relevant side (the frozen test: |price - best of the relevant side at receive time - 1 ms| < 1e-6):

| reading | BUY rows | SELL rows | both |
|---|---|---|---|
| taker side, exact best (the frozen test, DECIDES) | 245730 / 333701 = 73.64% | 48755 / 59602 = 81.80% | 74.87% |
| resting side, exact best (swapped) | 34591 / 331888 = 10.42% | 3779 / 53562 = 7.06% | 9.95% |
| taker side, within one tick of the best (information) | 301036 / 333701 = 90.21% | 55870 / 59602 = 93.74% | 90.75% |
| taker side, not on the wrong side of the other best (information) | 318148 / 333701 = 95.34% | 58135 / 59602 = 97.54% | 95.67% |
| taker side, exact, only trades received in [t1 - 30 s, t1 + 120 s] at price >= 0.98 or <= 0.02, 25 of 39 hours (information) | 1545 / 1689 = 91.47% | 1967 / 1985 = 99.09% | 95.59% |

Note on the zone row: the `zone_*` counters were added to `sim.py` at 01:38 UTC after about 13 hours had been processed; the 14 hours processed before it lack them (their tags are printed by `extra_tables.py`). The `side` rows that miss the frozen test are mostly BUY prints priced above the displayed best ask or below the best bid by one or two ticks; the displayed book of the stored token does not show the matches that produced them (the archive also stores the other token's trades; see below).

## Taker volume at or through our price vs the queue ahead (information; hours processed after 01:41 UTC, 21 of 39)

From `out/queue_vs_hit_volume_200usd.csv` (766 orders of the main rule, 200 USD cells): taker-side volume at or through our price between T and the planned cancel, compared with Q. Median Q at 0.990 is 39,000-109,000 shares, the median volume that could reach us is 0 shares (p90 52-321 shares). Orders where the volume exceeded Q: t1-30s 0.990 1 of 114; 0.999 4 of 42 (2 with enough for the whole order); t1-10s 0 of 112 (0.990), 0 of 46 (0.999); t1+2s 0 of 111, 0 of 55. At 0.991 and 0.995 no order saw any volume at or through its price (0 of 42 / 46 / 55).

## Descriptive: the other token's trades

The archive stores trades of both tokens of a market as independent rows. The main rule uses only the stored (Up) token, as the protocol says. Orders that would be hit through the other token (for example a taker buying Down at 0.01 against our Up bid at 0.99) are not counted. Shares that the other token's rows near the decided prices would have added, by the same rule on those rows (no profit figure, no verdict use): t1-30s @0.999 50 USD +100.10 shares on 2 order(s); t1-30s @0.999 200 USD +400.40 shares on 2 order(s); t1-10s @0.990 50 USD +50.50 shares on 1 order(s); t1-10s @0.990 200 USD +202.02 shares on 1 order(s); t1-10s @0.999 50 USD +50.05 shares on 1 order(s); t1-10s @0.999 200 USD +200.20 shares on 1 order(s). Not enough to change any cell's class.

## Independent re-computation of every filled order

`audit_fills.py` (own replay, pandas, no `Book` class) on re-downloaded hours (2026-08-25T06, 2026-10-22T11, 2026-11-01T12, 2026-11-09T16; 4 extra archive hours, none of them a replacement): Q at T and the fills of all 5 filled orders equal the main run's numbers (Q 12,276.27 / 0.0 / 5,883.01 / 1,830.33 / 0.0; fills 13,152.51 available vs 202.02 shares ordered, 1.44, 116.99, 10,169.67 available vs 200.2 ordered, 5,815.73 available vs 200.2 ordered). Output: `out/audit_filled_orders.txt`, trade list of order 1: `out/audit_order1_trades.txt`.
Order 1 (the only 0.990 fill): in the first 8 s after T the Up ask book showed 12,276 shares at 0.010 ahead of us; the tape then printed BUY of Up at 0.11 (8 shares), 0.11 (8), 0.08 (1,294) and 0.10 (8) between +7.930 s and +7.938 s, which the rule counts as prints through our level (a through print sets Q to 0 and fills its whole size) and which filled the 202.02 shares at +7.94 s. The rule is applied as written; those prints are above the displayed best ask (0.010) with 11,900 shares still displayed there, which looks inconsistent with a taker buying against that displayed ask (the archive may show matches made through the other token's book, which this book does not display). Counting only trades at the price of our level, the order is not filled (0.0 shares; about 9,500 shares printed at 0.010 in the whole window against 12,276 ahead).

## What would make this untrustworthy

- Sample too small for its question: 468 windows, 219 with a leader at (b), 5 filled orders. A 1-in-1,600 loss rate is unmeasurable; zero losing fills means nothing about safety.
- The `side` field has no format note. The frozen check fails (74.87%), and the decision rule makes that INCONCLUSIVE; the alternative readings reported next to it are information and were not allowed to decide.
- Fills of the main rule rest on the displayed queue at T. Cancels ahead of us never move us forward; the optimistic variant (queue decreases shrink Q) raises fills from 4 to 8 cells with a fill and the (t1-30s, 0.990, 200 USD) cell to D1 2.5861 / p5 0.0997 (information; 3 filled markets) but no cell changes its class.
- Prints through our level are counted as fills of the whole print size (protocol rule). In the only 0.990 fill that is what produced the fill, against a book that still showed 11,900 shares at 0.010 (see the audit); without it the 0.990 cell has no fill and D1 = 0.
- August books can be frozen (lead1). Liveness check (3) passed for all placed orders; the in-life variant removes most of them because pinned markets send no row for more than 10 s, so liveness is weaker evidence here than it looks. The only 0.990 fill is from an August hour.
- Both tokens' trades: only the stored token's rows are used; fills through the other token's rows are not counted (descriptive upper bound above).
- `hour_edge` removes the last window of every hour from every cell (decision of the first executor, item 12, written before any number). It lowers D1 by about 1/12 and keeps the sample free of a selection by early fills; it does not touch the INCONCLUSIVE count.
- Binance proxy: the leader test uses Binance closes with the lead1 delay of 1.15 s on the receive clock; no Chainlink data. Proxy vs official: no losing fill, so no comparison.
- The post-restart counters (`zone_*`, `hit_vol`, other-token rows) cover 25 (zone) / 21 (hit volume) / 39 (other token) of 39 hours; they are information and are reported with their coverage.
- The matching-engine change in mid-December alters queues; the sample is August-November.
- Checks done: replay match 99.92% at T (1,294 / 1,295); all T passing (1) 99.04%; independent re-computation of all 5 fills (Q and fills equal, 4 re-downloaded hours); `analyze.py` re-run after the path edit gives an identical summary; outcomes were joined only after all orders and fills were written; `priceToBeat` and `finalPrice` were read only for the losing-fill table (empty); the `op` field never reached `sim.py`.

## Ideas, not tested

- A re-specified `side` check restricted to the trades that can fill an order (fill zone, extreme prices) passes at 95.59% on 25 hours; a protocol that names that population in advance would not be INCONCLUSIVE on this condition.
- The 0.990 level is 10 times deeper than the 0.991 level (median 34,000+ vs 3,300-3,800 shares); the queue at 0.991 is much shorter, yet none of the 143 covered orders at 0.991 saw a trade at or through its price in this sample; a larger sample of the 0.991 / 0.995 cells is where a queue-aware rule would have to show reach.
- Resting at 0.999 / 0.001 filled 4 times (all tiny wins, total +0.52 USD at 200 USD); the Down side at 0.001 (Up ask) fills from loser-side buyers with Q 1,800-5,900. A paper record with real orders, not recorded books, is the only way to see a newcomer's real place.
- Fills through the other token's trades, and a joint queue across both tokens, were not modelled.
- The next 40 hours of the sha1 order (ranks 474-513) would raise the passing windows to about 440 and would settle the first INCONCLUSIVE condition; the `side` condition needs a rule decision, not data.
